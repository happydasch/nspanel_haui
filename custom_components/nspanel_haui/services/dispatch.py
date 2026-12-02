"""Resolve service targets and dispatch work onto each app's worker."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from ..hub.app import NSPanelHAUI

_LOGGER = logging.getLogger(__name__)

# How long a service waits for the controller's answer before it reports the
# request as started: a URL pre-flight or a busy worker can take longer, and the
# dispatch is queued either way, so waiting forever would fail a call that runs.
ANSWER_TIMEOUT_SECONDS = 5.0


def _resolve_target_apps(
    hass: HomeAssistant, device_id: str | None
) -> list[tuple[str, NSPanelHAUI]]:
    """Resolve HAUI apps matching an optional HA device registry ID.

    A panel has two devices and either selects it: its ESPHome device (the
    app's ``_ha_device_id``) and the integration's own device, the one its
    update and notify entities sit on, identified by ``(DOMAIN, dev_name)``.
    The services' device selector offers only the latter.

    Returns list of (device_name, app) tuples.  If device_id is None,
    returns ALL apps across all hub entries.
    """
    from homeassistant.helpers import device_registry as dr

    identifiers: set[tuple[str, str]] = set()
    if device_id is not None:
        device = dr.async_get(hass).async_get(device_id)
        if device is not None:
            identifiers = device.identifiers

    targets: list[tuple[str, NSPanelHAUI]] = []
    for _entry_id, entry_data in hass.data.get(DOMAIN, {}).items():
        if not isinstance(entry_data, dict):
            continue
        if device_id is None:
            # device_id omitted → all apps
            for dev_name, app in entry_data.items():
                targets.append((str(dev_name), app))
            continue
        for dev_name, app in entry_data.items():
            if app._ha_device_id == device_id or (DOMAIN, str(dev_name)) in identifiers:
                targets.append((str(dev_name), app))

    return targets


def _wake_display(app: NSPanelHAUI) -> None:
    """Reset the firmware's inactivity timer before a wake action."""
    _publish_action(app, "reset_last_interaction", "0")


def _publish_action(
    app: NSPanelHAUI,
    action: str,
    value: str | dict[str, Any] | list[Any],
) -> None:
    """Publish an ESPAction to a device via its ESPHome controller."""
    esp_ctrl = app.controller.get("esphome")
    if esp_ctrl and hasattr(esp_ctrl, "esphome"):
        esp_ctrl.esphome.publish(action, value)
    else:
        _LOGGER.warning(
            "ESPHome controller missing on '%s' — cannot publish %s",
            getattr(app, "name", "?"),
            action,
        )


# ── Shared dispatch helper ──────────────────────────────────


def _resolve_required_targets(
    hass: HomeAssistant, call: ServiceCall
) -> list[tuple[str, NSPanelHAUI]]:
    """Resolve the call's targets, refusing a call that matches no panel.

    Returns:
        list: (device_name, app) for every matching panel

    Raises:
        ServiceValidationError: When no panel matches ``device``; the call
            then fails visibly instead of doing nothing.
    """
    from homeassistant.exceptions import ServiceValidationError

    device_id: str | None = call.data.get("device")
    targets = _resolve_target_apps(hass, device_id)

    if not targets:
        raise ServiceValidationError(
            f"{call.service}: no NSPanel HAUI panel matches device {device_id}; select a "
            "panel's NSPanel HAUI device or its ESPHome device"
        )
    return targets


async def _device_action(
    hass: HomeAssistant,
    call: ServiceCall,
    *,
    action: Callable[[Any, str], None],
    wake_first: bool = False,
) -> None:
    """Resolve device targets and run *action(app, dev_name)* on each.

    Resolves the ``device`` from the service call, looks up each target
    app, and dispatches *action* via the executor so HA's async loop is
    not blocked.  The action receives the full ``NSPanelHAUI`` instance so
    it can access both navigation and ESPHome controllers.

    Raises:
        ServiceValidationError: When no panel matches ``device``; the call
            then fails visibly instead of doing nothing.
    """
    for dev_name, app in _resolve_required_targets(hass, call):

        def _do(app: Any = app, dev_name: str = dev_name) -> None:
            if wake_first:
                _wake_display(app)
            try:
                action(app, dev_name)
            except Exception:
                _LOGGER.exception("%s: failed for '%s'", call.service, dev_name)

        # Queued on the app's worker without waiting: app code may itself be
        # blocked on this service call (e.g. an item action), and waiting for
        # the worker from here would deadlock it.
        app.dispatch(_do)


class _InstallAnswer:
    """A one-shot answer the app worker hands back to an awaiting service call."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._future: asyncio.Future[tuple[str, dict[str, Any]]] = loop.create_future()

    def complete(self, device_name: str, result: dict[str, Any]) -> None:
        """Hand the controller's answer to the event loop; the worker calls this."""

        def _set() -> None:
            if not self._future.done():
                self._future.set_result((device_name, result))

        self._loop.call_soon_threadsafe(_set)

    async def wait(self, timeout: float) -> tuple[str, dict[str, Any]] | None:
        """The answer, or None when the worker did not produce one in time."""
        try:
            return await asyncio.wait_for(asyncio.shield(self._future), timeout)
        except TimeoutError:
            return None


async def _install_on_targets(
    hass: HomeAssistant,
    call: ServiceCall,
    start: Callable[[Any, Callable[[dict[str, Any]], None]], None],
    error_of: Callable[[dict[str, Any]], str | None],
) -> dict[str, Any]:
    """Run an install on each target and answer with the controller's own state.

    The worker's answer is awaited (bounded by ``ANSWER_TIMEOUT_SECONDS``) so a
    refusal reaches Developer Tools and automations instead of only the log.

    Raises:
        HomeAssistantError: When a target's install did not start
        ServiceValidationError: When no panel matches ``device``
    """
    from homeassistant.exceptions import HomeAssistantError

    loop = asyncio.get_running_loop()
    answers: list[_InstallAnswer] = []
    for dev_name, app in _resolve_required_targets(hass, call):
        answer = _InstallAnswer(loop)
        answers.append(answer)

        def _do(app: Any = app, dev_name: str = dev_name, answer: _InstallAnswer = answer) -> None:
            def _on_complete(result: dict[str, Any]) -> None:
                answer.complete(dev_name, result)

            try:
                start(app, _on_complete)
            except Exception as exc:  # noqa: BLE001
                _LOGGER.exception("%s: failed for '%s'", call.service, dev_name)
                answer.complete(dev_name, {"state": "error", "last_error": str(exc)})

        app.dispatch(_do)

    answered = [
        resolved
        for resolved in await asyncio.gather(
            *(answer.wait(ANSWER_TIMEOUT_SECONDS) for answer in answers)
        )
        if resolved is not None
    ]
    for dev_name, result in answered:
        message = error_of(result)
        if message:
            raise HomeAssistantError(f"{call.service} failed for '{dev_name}': {message}")
    if not answered:
        # A worker busy with a panel action, or a pre-flight: the dispatch is
        # queued and runs after this call, so this is a start, not a failure.
        return {"state": "started"}
    return answered[0][1]

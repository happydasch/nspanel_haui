"""TFT and firmware install services."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from .dispatch import _device_action, _install_on_targets

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

_LOGGER = logging.getLogger(__name__)


async def _check_tft_url(hass: HomeAssistant, url: str) -> None:
    """Refuse a TFT URL Home Assistant cannot serve; a transport error only warns.

    The panel's silent failures are mostly the URL itself (a 404, a server
    without range support, a file the display's partition cannot hold), and
    Home Assistant can see those before the panel is sent off to download.

    Raises:
        HomeAssistantError: When the URL is unreachable or unusable
    """
    from homeassistant.exceptions import HomeAssistantError

    from ..update_url import tft_url_problem

    problem = await tft_url_problem(hass, url)
    if problem:
        raise HomeAssistantError(problem)


async def _handle_update_tft(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Install the TFT the device's firmware needs, another release, or the one at ``url``.

    Returns the update state the controller reported, so an automation can
    branch on ``started``/``installing``.

    Raises:
        HomeAssistantError: When the install did not start (see ``_install_on_targets``)
    """
    version: str | None = call.data.get("version")
    url: str | None = call.data.get("url")
    if url is not None:
        # A rejected URL raises before anything is dispatched.
        await _check_tft_url(hass, url)

    def _start(app: Any, on_complete: Callable[[dict[str, Any]], None]) -> None:
        app.start_async_tft_install(version, url, on_complete)

    def _error_of(result: dict[str, Any]) -> str | None:
        if result.get("state") == "error":
            return result.get("last_error") or "TFT update failed"
        return None

    return await _install_on_targets(hass, call, _start, _error_of)


async def _handle_update_firmware(hass: HomeAssistant, call: ServiceCall) -> None:
    """Install the offered firmware update, another release, or the image at ``url``."""
    version: str | None = call.data.get("version")
    url: str | None = call.data.get("url")

    def _update_action(app: Any, dev_name: str) -> None:
        def _on_complete(result: dict[str, Any]) -> None:
            if result.get("firmware_install_error"):
                _LOGGER.error(
                    "update_firmware failed for '%s': %s",
                    dev_name,
                    result["firmware_install_error"],
                )

        app.start_async_firmware_install(version, url, _on_complete)

    await _device_action(hass, call, action=_update_action)

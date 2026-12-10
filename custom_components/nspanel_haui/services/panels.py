"""Panel, navigation and notification services."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from ..haui.mapping.const import DEFAULT_CAMERA_MODE, DEFAULT_NOTIFICATION_SOUND
from .dispatch import _device_action, _publish_action

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

_LOGGER = logging.getLogger(__name__)


async def _handle_open_panel(hass: HomeAssistant, call: ServiceCall) -> None:
    panel_key: str = call.data["panel"]
    wakeup: bool = call.data.get("wakeup", False)

    def _open_action(app: Any, dev_name: str) -> None:
        nav = app.controller.get("navigation")
        if nav is None:
            _LOGGER.warning("open_panel: navigation missing on '%s'", dev_name)
            return
        if wakeup:
            nav.mark_awake()
        nav.reset_activity()
        nav.open_panel(panel_key)

    await _device_action(hass, call, action=_open_action, wake_first=wakeup)


async def _handle_close_panel(hass: HomeAssistant, call: ServiceCall) -> None:
    def _close_action(app: Any, dev_name: str) -> None:
        nav = app.controller.get("navigation")
        if nav is not None:
            nav.close_panel()

    await _device_action(hass, call, action=_close_action)


async def _handle_wakeup(hass: HomeAssistant, call: ServiceCall) -> None:
    def _wakeup_action(app: Any, dev_name: str) -> None:
        nav = app.controller.get("navigation")
        if nav is not None:
            # Wake is a device operation: reset the firmware interaction timer
            # (wake_first) always runs; the idle page is exited only when one
            # is actually shown. The hub's inactivity clock is a wake too.
            nav.reset_activity()
            nav.exit_idle_to_prev_or_home(app.device.config)

    await _device_action(hass, call, action=_wakeup_action, wake_first=True)


async def _handle_idle(hass: HomeAssistant, call: ServiceCall) -> None:
    def _idle_action(app: Any, dev_name: str) -> None:
        nav = app.controller.get("navigation")
        if nav is not None:
            nav.open_idle_panel(True)

    await _device_action(hass, call, action=_idle_action)


async def _handle_send_notification(hass: HomeAssistant, call: ServiceCall) -> None:
    # Goes straight to the controller: the ESPHome send_notification action
    # cannot carry force_show or timeout.
    def _notify_action(app: Any, dev_name: str) -> None:
        app.controller["notification"].add_notification(
            title=call.data["title"],
            message=call.data.get("message", ""),
            icon=call.data.get("icon", ""),
            persistent=call.data.get("persistent", False),
            force_show=call.data.get("force_show", False),
            icon_color=call.data.get("icon_color"),
            sound=call.data.get("sound", DEFAULT_NOTIFICATION_SOUND),
            text_size=call.data.get("text_size", "auto"),
            timeout=call.data.get("timeout"),
            image=call.data.get("image", ""),
            camera=call.data.get("camera", ""),
            camera_mode=call.data.get("camera_mode", DEFAULT_CAMERA_MODE),
            camera_quality=call.data.get("camera_quality", ""),
        )

    await _device_action(hass, call, action=_notify_action)


async def _handle_reset_last_interaction(hass: HomeAssistant, call: ServiceCall) -> None:
    offset: int = call.data.get("offset", 0)

    def _reset_action(app: Any, dev_name: str) -> None:
        _publish_action(app, "reset_last_interaction", str(offset))

    await _device_action(hass, call, action=_reset_action)

"""Notify platform for NSPanel HAUI.

Exposes one NotifyEntity per device, plus a persistent variant, so
automations and scripts can use the standard ``notify.send_message``
service to send notifications to the panel display.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN
from .haui.mapping.const import NOTIFY_ENTITY_SOUND
from .hub.esphome_helpers import lookup_device_registry_name

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .hub.app import NSPanelHAUI


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up notify entities for every device in this hub entry."""
    apps: dict[str, NSPanelHAUI] = hass.data[DOMAIN][config_entry.entry_id]

    entities: list[NSPanelNotifyEntity] = []
    for dev_name, app in apps.items():
        if app._ha_device_id is None:
            # Our DeviceInfo would create a bare device holding the identifier
            # that linking the ESPHome device adds later, making that link fail.
            # The entry reloads once the device is linked.
            continue
        device_name = lookup_device_registry_name(hass, dev_name)
        for persistent in (False, True):
            entities.append(
                NSPanelNotifyEntity(
                    app, dev_name, config_entry, device_name=device_name, persistent=persistent
                )
            )

    async_add_entities(entities)


class NSPanelNotifyEntity(NotifyEntity):
    """Notify entity for a single NSPanel HAUI device.

    Sends notifications to the panel display through the
    device's notification controller.
    """

    _attr_has_entity_name = True
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(
        self,
        app: NSPanelHAUI,
        dev_name: str,
        config_entry: ConfigEntry,
        *,
        device_name: str,
        persistent: bool = False,
    ) -> None:
        """Initialize the notify entity.

        Args:
            app: The NSPanelHAUI app instance for the target device.
            dev_name: ESPHome node name of the device.
            config_entry: The HA config entry for this hub.
            device_name: Name of the panel's ESPHome device, given to our device.
            persistent: When True, notification sound loops until dismissed.
        """
        self._app = app
        self._persistent = persistent

        suffix = "_persistent" if persistent else ""
        self._attr_unique_id = f"{config_entry.entry_id}_{dev_name}_notify{suffix}"

        if persistent:
            self._attr_name = "Persistent notification"
        else:
            self._attr_name = None  # inherit device name

        # Home Assistant names a device created without a name after the config
        # entry, so every panel's device would be called "NSPanel HAUI Hub".
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, dev_name)}, name=device_name)

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Queue the message on the app's worker without waiting for it.

        App code may itself be blocked on this notify call (e.g. an item
        action targeting this entity); waiting for the worker would deadlock.
        """
        self._app.dispatch(self.send_message, message, title)

    def send_message(self, message: str, title: str | None = None) -> None:
        """Send a message to the panel display; runs on the app's worker."""
        notif_ctrl = self._app.controller.get("notification")
        if notif_ctrl is None:
            return

        # The controller forces a persistent notification to show and loop its
        # sound, so this path only has to pass the flag - and the sound, which Home
        # Assistant's notify call cannot name: a notify channel that stayed silent
        # would be a regression for every script already using it.
        notif_ctrl.add_notification(
            title=title or "Home Assistant",
            message=message,
            persistent=self._persistent,
            sound=NOTIFY_ENTITY_SOUND,
        )

"""Services for the NSPanel HAUI integration.

Provides HA service calls that go through the navigation controller so the
full render pipeline runs (goto_page, page ack, settle, set_panel).

The area modules hold the handlers: ``panels`` (navigation and notifications),
``updates`` (TFT and firmware), ``images`` and ``camera``. ``schemas`` holds the
service names and call validation, ``dispatch`` resolves targets and queues the
work on each app's worker.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from ..const import DOMAIN
from .camera import _handle_start_camera_stream, _handle_stop_camera_stream
from .images import _handle_clear_image, _handle_show_image
from .panels import (
    _handle_close_panel,
    _handle_idle,
    _handle_open_panel,
    _handle_reset_last_interaction,
    _handle_send_notification,
    _handle_wakeup,
)
from .schemas import (
    SERVICE_CLEAR_IMAGE,
    SERVICE_CLEAR_IMAGE_SCHEMA,
    SERVICE_CLOSE_PANEL,
    SERVICE_DEVICE_ONLY_SCHEMA,
    SERVICE_IDLE,
    SERVICE_OPEN_PANEL,
    SERVICE_OPEN_PANEL_SCHEMA,
    SERVICE_RESET_LAST_INTERACTION,
    SERVICE_RESET_LAST_INTERACTION_SCHEMA,
    SERVICE_SEND_NOTIFICATION,
    SERVICE_SEND_NOTIFICATION_SCHEMA,
    SERVICE_SHOW_IMAGE,
    SERVICE_SHOW_IMAGE_SCHEMA,
    SERVICE_START_CAMERA_STREAM,
    SERVICE_START_CAMERA_STREAM_SCHEMA,
    SERVICE_STOP_CAMERA_STREAM,
    SERVICE_STOP_CAMERA_STREAM_SCHEMA,
    SERVICE_UPDATE_FIRMWARE,
    SERVICE_UPDATE_FIRMWARE_SCHEMA,
    SERVICE_UPDATE_TFT,
    SERVICE_UPDATE_TFT_SCHEMA,
    SERVICE_WAKEUP,
)
from .updates import _handle_update_firmware, _handle_update_tft

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def async_register_services(hass: HomeAssistant) -> None:
    """Register all nspanel_haui services (idempotent)."""
    if hass.services.has_service(DOMAIN, SERVICE_OPEN_PANEL):
        return  # all registered as one block

    from homeassistant.core import SupportsResponse

    # Only ``update_tft`` answers: it returns the controller's update state, so
    # an automation can branch on ``started``/``installing``.
    responses = {SERVICE_UPDATE_TFT: SupportsResponse.OPTIONAL}

    for name, schema, handler in (
        (SERVICE_OPEN_PANEL, SERVICE_OPEN_PANEL_SCHEMA, _handle_open_panel),
        (SERVICE_CLOSE_PANEL, SERVICE_DEVICE_ONLY_SCHEMA, _handle_close_panel),
        (SERVICE_WAKEUP, SERVICE_DEVICE_ONLY_SCHEMA, _handle_wakeup),
        (SERVICE_IDLE, SERVICE_DEVICE_ONLY_SCHEMA, _handle_idle),
        (SERVICE_SEND_NOTIFICATION, SERVICE_SEND_NOTIFICATION_SCHEMA, _handle_send_notification),
        (
            SERVICE_RESET_LAST_INTERACTION,
            SERVICE_RESET_LAST_INTERACTION_SCHEMA,
            _handle_reset_last_interaction,
        ),
        (SERVICE_UPDATE_TFT, SERVICE_UPDATE_TFT_SCHEMA, _handle_update_tft),
        (SERVICE_UPDATE_FIRMWARE, SERVICE_UPDATE_FIRMWARE_SCHEMA, _handle_update_firmware),
        (SERVICE_SHOW_IMAGE, SERVICE_SHOW_IMAGE_SCHEMA, _handle_show_image),
        (SERVICE_CLEAR_IMAGE, SERVICE_CLEAR_IMAGE_SCHEMA, _handle_clear_image),
        (
            SERVICE_START_CAMERA_STREAM,
            SERVICE_START_CAMERA_STREAM_SCHEMA,
            _handle_start_camera_stream,
        ),
        (
            SERVICE_STOP_CAMERA_STREAM,
            SERVICE_STOP_CAMERA_STREAM_SCHEMA,
            _handle_stop_camera_stream,
        ),
    ):
        hass.services.async_register(
            DOMAIN,
            name,
            partial(handler, hass),
            schema=schema,
            supports_response=responses.get(name, SupportsResponse.NONE),
        )

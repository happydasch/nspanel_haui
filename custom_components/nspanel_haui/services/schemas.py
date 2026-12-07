"""Service names and call validation for the NSPanel HAUI integration."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.helpers import config_validation as cv

from ..haui.mapping.const import (
    CAMERA_MODES,
    DEFAULT_CAMERA_MODE,
    DEFAULT_NOTIFICATION_SOUND,
    SOUND_NAMES,
)
from ..haui.picture.image_program import MAX_RUN_BUDGET, MIN_RUN_BUDGET, RUN_BUDGET
from ..haui.picture.image_stream import DEFAULT_QUALITY, QUALITY

# ── Service names ────────────────────────────────────────────
SERVICE_OPEN_PANEL = "open_panel"
SERVICE_CLOSE_PANEL = "close_panel"
SERVICE_WAKEUP = "wakeup"
SERVICE_IDLE = "idle"
SERVICE_SEND_NOTIFICATION = "send_notification"
SERVICE_RESET_LAST_INTERACTION = "reset_last_interaction"
SERVICE_UPDATE_TFT = "update_tft"
SERVICE_UPDATE_FIRMWARE = "update_firmware"
SERVICE_SHOW_IMAGE = "show_image"
SERVICE_CLEAR_IMAGE = "clear_image"
SERVICE_START_CAMERA_STREAM = "start_camera_stream"
SERVICE_STOP_CAMERA_STREAM = "stop_camera_stream"

# ── Service schemas ─────────────────────────────────────────
SERVICE_OPEN_PANEL_SCHEMA = vol.Schema(
    {
        vol.Optional("device", default=None): vol.Any(str, None),
        vol.Required("panel"): cv.string,
        vol.Optional("wakeup", default=False): cv.boolean,
    }
)
SERVICE_DEVICE_ONLY_SCHEMA = vol.Schema(
    {
        vol.Optional("device", default=None): vol.Any(str, None),
    }
)
SERVICE_UPDATE_TFT_SCHEMA = vol.Schema(
    {
        vol.Required("device"): cv.string,
        vol.Exclusive("version", "tft_source"): cv.string,
        vol.Exclusive("url", "tft_source"): cv.url,
    }
)
SERVICE_UPDATE_FIRMWARE_SCHEMA = vol.Schema(
    {
        vol.Required("device"): cv.string,
        vol.Exclusive("version", "firmware_source"): cv.string,
        vol.Exclusive("url", "firmware_source"): cv.url,
    }
)
# A colour in one of ``parse_color_value``'s formats: "#rrggbb", an RGB565
# int, [r, g, b], or "" for the popup's theme text colour.
_ICON_COLOR_SCHEMA = vol.Any(
    "",
    vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
    vol.Match(r"^#([0-9a-fA-F]{6})$"),
    vol.All(
        [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))],
        vol.Length(min=3, max=3),
    ),
)


def _one_picture_source(value: dict[str, Any]) -> dict[str, Any]:
    """Refuse a notification that names two pictures, or a camera that is not one.

    A notification shows one picture in its popup: a still ``image`` or a camera -
    live, or as one snapshot. An empty string passes the field schema, so the
    fields are read here too - both empty means no picture, which is what a script
    that forwards either field unconditionally sends. The camera's mode and
    quality are settings of the camera it draws, so they need one.

    Args:
        value: The validated service call data.

    Returns:
        The same data, for the next validator.

    Raises:
        vol.Invalid: When both fields name a picture, ``camera`` names something
            that is not a camera entity, or the mode or the quality is given
            without a camera.
    """
    image = str(value.get("image", "")).strip()
    camera = str(value.get("camera", "")).strip()
    if image and camera:
        raise vol.Invalid("give image or camera: a notification has one picture")
    if camera and not camera.startswith("camera."):
        raise vol.Invalid(f"camera is a camera entity, not {camera!r}")
    camera_mode = str(value.get("camera_mode", DEFAULT_CAMERA_MODE)).strip().lower()
    camera_quality = str(value.get("camera_quality", "")).strip().lower()
    if not camera and (camera_mode != DEFAULT_CAMERA_MODE or camera_quality):
        raise vol.Invalid("give a camera to choose its mode or its picture quality")
    return value


SERVICE_SEND_NOTIFICATION_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional("device", default=None): vol.Any(str, None),
            vol.Required("title"): cv.string,
            vol.Optional("message", default=""): cv.string,
            vol.Optional("icon", default=""): cv.string,
            vol.Optional("persistent", default=False): cv.boolean,
            vol.Optional("icon_color", default=""): _ICON_COLOR_SCHEMA,
            vol.Optional("sound", default=DEFAULT_NOTIFICATION_SOUND): vol.In(
                [*SOUND_NAMES, "none"]
            ),
            vol.Optional("force_show", default=False): cv.boolean,
            vol.Optional("text_size", default="auto"): vol.Any(
                "auto", vol.All(vol.Coerce(int), vol.Range(min=1, max=3))
            ),
            vol.Optional("timeout", default=None): vol.Any(
                None, vol.All(vol.Coerce(int), vol.Range(min=0, max=3600))
            ),
            # The notification's one picture: a still picture's address, or a
            # camera drawn live while its popup is open, or as one snapshot. Both
            # empty means none, so a script can pass either field unconditionally.
            vol.Optional("image", default=""): cv.string,
            vol.Optional("camera", default=""): vol.Any("", cv.entity_id),
            # How that camera is drawn, and which quality preset it uses: the
            # popup's own option unless the notification names one.
            vol.Optional("camera_mode", default=DEFAULT_CAMERA_MODE): vol.In(sorted(CAMERA_MODES)),
            vol.Optional("camera_quality", default=""): vol.Any("", vol.In(list(QUALITY))),
        }
    ),
    _one_picture_source,
)
SERVICE_RESET_LAST_INTERACTION_SCHEMA = vol.Schema(
    {
        vol.Optional("device", default=None): vol.Any(str, None),
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
    }
)


# An image has no default source or place: the rectangle must be given, and the
# image comes from a URL or from a file in ``<config>/www`` — exactly one of the
# two, so a call can never guess.
def _one_image_source(value: dict[str, Any]) -> dict[str, Any]:
    """Refuse a draw call that names no image, or names an empty one.

    ``vol.Exclusive`` already refuses both sources; this refuses neither, which
    would otherwise get as far as fetching nothing. An empty string passes the
    field schema (``cv.string``), so it is refused here too instead of being
    read as a URL or resolved to the ``www`` folder itself.

    Args:
        value: The validated service call data.

    Returns:
        The same data, for the next validator.

    Raises:
        vol.Invalid: When neither ``url`` nor ``path`` is given, or the one
            that is has no content.
    """
    if "url" not in value and "path" not in value:
        raise vol.Invalid("give url or path: the image to draw")
    if "url" in value and not str(value["url"]).strip():
        raise vol.Invalid("url is empty: name the image to fetch")
    if "path" in value and not str(value["path"]).strip():
        raise vol.Invalid("path is empty: name a file in www/")
    return value


SERVICE_SHOW_IMAGE_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional("device", default=None): vol.Any(str, None),
            vol.Exclusive("url", "image_source"): cv.url,
            vol.Exclusive("path", "image_source"): cv.string,
            vol.Required("x"): vol.All(vol.Coerce(int), vol.Range(min=0)),
            vol.Required("y"): vol.All(vol.Coerce(int), vol.Range(min=0)),
            vol.Required("w"): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Required("h"): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional("progressive", default=True): cv.boolean,
            vol.Optional("quality", default=RUN_BUDGET): vol.All(
                vol.Coerce(int), vol.Range(min=MIN_RUN_BUDGET, max=MAX_RUN_BUDGET)
            ),
        }
    ),
    _one_image_source,
)
SERVICE_CLEAR_IMAGE_SCHEMA = vol.Schema(
    {
        vol.Optional("device", default=None): vol.Any(str, None),
        vol.Required("x"): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Required("y"): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Required("w"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Required("h"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    }
)
SERVICE_START_CAMERA_STREAM_SCHEMA = vol.Schema(
    {
        vol.Optional("device", default=None): vol.Any(str, None),
        vol.Required("camera"): cv.entity_id,
        vol.Optional("x", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("y", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Required("w"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Required("h"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("quality", default=DEFAULT_QUALITY): vol.In(list(QUALITY)),
    }
)
SERVICE_STOP_CAMERA_STREAM_SCHEMA = vol.Schema(
    {vol.Optional("device", default=None): vol.Any(str, None)}
)

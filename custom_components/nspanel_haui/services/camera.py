"""Camera stream services for a panel."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ..haui.picture.image_stream import QUALITY, ImageStreamError
from .dispatch import _resolve_required_targets
from .images import _image_rect

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

_LOGGER = logging.getLogger(__name__)


async def _handle_start_camera_stream(hass: HomeAssistant, call: ServiceCall) -> None:
    """Draw a camera's snapshots continuously into a rectangle of a panel.

    The rectangle is checked before anything else, so a call that cannot fit the
    display fails without touching a camera - the same order ``show_image`` uses.
    The stream itself owns the frames from then on: it stops on a page change, a
    sleeping display, a panel installing a TFT, a camera that stops answering, or
    ``stop_camera_stream``. Starting it also stops whatever the panel streamed
    before, so this handler never has to know about that stream.

    Raises:
        ServiceValidationError: When the rectangle is off the display, the panel
            cannot draw yet, or an argument is outside its range.
    """
    from homeassistant.exceptions import ServiceValidationError

    from ..hub.camera_stream import CameraStream

    targets = _resolve_required_targets(hass, call)
    rects = {dev_name: _image_rect(app, call) for dev_name, app in targets}
    camera = str(call.data["camera"])
    if hass.states.get(camera) is None:
        raise ServiceValidationError(
            f"{call.service}: camera '{camera}' does not exist; pick a camera entity"
        )
    try:
        for dev_name, app in targets:
            quality = QUALITY[str(call.data["quality"])]
            stream = CameraStream(
                hass,
                app,
                entity_id=camera,
                rect=rects[dev_name],
                fps=quality.fps,
                cell=quality.cell,
                max_runs=quality.max_runs,
                first_runs=quality.first_runs,
                band=quality.band,
                progressive=True,
            )
            await stream.async_start()
            _LOGGER.info(
                "%s: camera stream from %s into %sx%s at (%s, %s), %.1f fps",
                dev_name,
                camera,
                rects[dev_name].w,
                rects[dev_name].h,
                rects[dev_name].x,
                rects[dev_name].y,
                stream.fps,
            )
    except ImageStreamError as exc:
        raise ServiceValidationError(f"{call.service}: {exc}") from exc


async def _handle_stop_camera_stream(hass: HomeAssistant, call: ServiceCall) -> None:
    """Stop the camera stream on one panel, leaving its last frame on the screen."""
    from ..hub.camera_stream import stop_stream

    for dev_name, app in _resolve_required_targets(hass, call):
        if await stop_stream(app):
            _LOGGER.info("%s: camera stream stopped by service", dev_name)
        else:
            _LOGGER.debug("%s: stop_camera_stream with no stream running", dev_name)

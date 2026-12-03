"""Image drawing and clearing services for a panel."""

from __future__ import annotations

import logging
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from ..haui.picture.image_program import (
    MAX_RECOMMENDED_CELL_PX,
    ImageProgramError,
    Rect,
    clear_run,
    display_size,
    image_plan,
)
from ..haui.version import DRAW_RUNS_FIRMWARE_VERSION, firmware_supports_draw_runs
from .dispatch import _resolve_required_targets

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from ..hub.app import NSPanelHAUI

_LOGGER = logging.getLogger(__name__)

# An image is downloaded once, on the event loop, and rasterised per panel. The
# caps keep a mistyped URL from filling memory: a 4 MiB PNG is 4000x4000, far
# past anything the display can show.
IMAGE_MAX_BYTES = 4 * 1024 * 1024
IMAGE_FETCH_TIMEOUT_SECONDS = 15
# A local image is read from the folder Home Assistant already serves at
# ``/local``, so a file dropped in ``<config>/www`` needs no web server — and
# nothing outside that folder is reachable, so a path cannot read the rest of
# the configuration directory.
IMAGE_LOCAL_ROOT = "www"


# ── Images on the panel ─────────────────────────────────────


def _image_rect(app: NSPanelHAUI, call: ServiceCall) -> Rect:
    """The rectangle to draw into, refused when this panel cannot draw it.

    Read on the event loop, like ``_resolve_target_apps``: the display model, the
    firmware version the panel reported and the update controller's install flag
    are plain reads of state the worker owns, not calls into it.

    Raises:
        ServiceValidationError: When the rectangle is off the display, the
            firmware has no ``draw_runs`` action, or a TFT install owns the display.
    """
    from homeassistant.exceptions import ServiceValidationError

    try:
        rect = Rect(
            int(call.data["x"]),
            int(call.data["y"]),
            int(call.data["w"]),
            int(call.data["h"]),
        )
    except ImageProgramError as exc:
        raise ServiceValidationError(f"{call.service}: {exc}") from exc

    width, height = display_size(app.device.is_portrait)
    if rect.right > width or rect.bottom > height:
        raise ServiceValidationError(
            f"{call.service}: a {rect.w}x{rect.h} rectangle at ({rect.x}, {rect.y}) does not fit "
            f"the {width}x{height} display of '{app.name}'"
        )

    version = (app.device.device_info or {}).get("yaml_version")
    if not firmware_supports_draw_runs(version):
        raise ServiceValidationError(
            f"{call.service}: '{app.name}' runs firmware {version or 'unknown'}, which cannot "
            f"draw an image; update it to {DRAW_RUNS_FIRMWARE_VERSION} or newer"
        )

    update = app.controller.get("update")
    if update is not None and update.tft_install_active:
        raise ServiceValidationError(
            f"{call.service}: '{app.name}' is installing a TFT — try again when it has finished"
        )
    return rect


def _page_background(app: NSPanelHAUI) -> int:
    """The RGB565 colour the panel's current page shows behind its widgets.

    ``clear_image`` paints this back, so a cleared rectangle matches the page it
    sits on rather than leaving a block of its own colour.
    """
    nav = app.controller.get("navigation")
    page = getattr(nav, "page", None) if nav is not None else None
    if page is not None:
        return int(page.get_color("background"))
    # No page drawn yet: the device theme is what the next repaint paints anyway.
    return int(app.theme.get("background"))


async def _fetch_image(hass: HomeAssistant, url: str) -> bytes:
    """Download an image for drawing, bounded in size and in time.

    Raises:
        HomeAssistantError: When the URL fails, times out or serves too much.
    """
    from aiohttp import ClientError, ClientTimeout
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    session = async_get_clientsession(hass)
    try:
        async with session.get(
            url, timeout=ClientTimeout(total=IMAGE_FETCH_TIMEOUT_SECONDS)
        ) as response:
            if response.status >= 400:
                raise HomeAssistantError(f"{url} answered HTTP {response.status}")
            # One byte over the cap is enough to know it is too large without
            # holding the whole file in memory first.
            data = await response.content.read(IMAGE_MAX_BYTES + 1)
    except TimeoutError as exc:
        raise HomeAssistantError(
            f"{url} did not answer within {IMAGE_FETCH_TIMEOUT_SECONDS} s"
        ) from exc
    except (ClientError, OSError) as exc:
        raise HomeAssistantError(f"{url} could not be fetched: {exc}") from exc

    if len(data) > IMAGE_MAX_BYTES:
        raise HomeAssistantError(
            f"{url} is larger than the {IMAGE_MAX_BYTES // (1024 * 1024)} MiB an image may be"
        )
    return data


def _image_file(hass: HomeAssistant, path: str, *, service: str) -> Path:
    """The file a ``path`` names, resolved inside ``<config>/www``.

    The folder Home Assistant serves at ``/local``, so a file dropped there needs
    no URL. ``path`` is relative to it and a leading ``www/`` is accepted, because
    both spellings appear in the documentation. Anything that resolves outside it
    — ``..``, a symlink to elsewhere — is refused: a service call must not be able
    to read the rest of the configuration directory.

    Args:
        hass: Home Assistant, for the configuration directory.
        path: The value of the call's ``path`` field.
        service: The service name, for the error message.

    Returns:
        The resolved path, which need not exist.

    Raises:
        ServiceValidationError: When the path is absolute or leaves the folder.
    """
    from homeassistant.exceptions import ServiceValidationError

    root = Path(hass.config.path(IMAGE_LOCAL_ROOT))
    raw = Path(path)
    if raw.is_absolute():
        raise ServiceValidationError(
            f"{service}: '{path}' is absolute; give a path inside {IMAGE_LOCAL_ROOT}/, "
            "for example 'logo.png'"
        )
    parts = raw.parts[1:] if raw.parts and raw.parts[0] == IMAGE_LOCAL_ROOT else raw.parts
    resolved = (root / Path(*parts)).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ServiceValidationError(
            f"{service}: '{path}' points outside {IMAGE_LOCAL_ROOT}/, which is the only "
            "folder an image may be read from"
        )
    return resolved


async def _read_image_file(hass: HomeAssistant, path: str, *, service: str) -> bytes:
    """Read a local image for drawing, bounded like a download.

    Args:
        hass: Home Assistant, for the configuration directory and the executor.
        path: The value of the call's ``path`` field.
        service: The service name, for the error messages.

    Returns:
        The image file's bytes.

    Raises:
        ServiceValidationError: When the path is refused or names no file.
        HomeAssistantError: When the file is larger than an image may be.
    """
    from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

    target = _image_file(hass, path, service=service)
    if not target.is_file():
        raise ServiceValidationError(
            f"{service}: '{path}' does not exist in {hass.config.path(IMAGE_LOCAL_ROOT)}"
        )
    size = target.stat().st_size
    if size > IMAGE_MAX_BYTES:
        raise HomeAssistantError(
            f"{path} is {size // 1024} KiB, larger than the "
            f"{IMAGE_MAX_BYTES // (1024 * 1024)} MiB an image may be"
        )
    return await hass.async_add_executor_job(target.read_bytes)


async def _read_image(hass: HomeAssistant, call: ServiceCall) -> bytes:
    """The image a draw call asks for: the file it names or the URL it fetches.

    The field's presence picks the source, not truthiness: the schema already
    refused an empty value, and a present-but-falsy one must not silently turn a
    file request into a URL lookup.

    Raises:
        ServiceValidationError: When the path is refused or names no file.
        HomeAssistantError: When the URL or the file cannot be read.
    """
    if "path" in call.data:
        return await _read_image_file(hass, str(call.data["path"]), service=call.service)
    return await _fetch_image(hass, str(call.data["url"]))


def _draw_programs(app: NSPanelHAUI, dev_name: str, programs: list[list[str]], rect: Rect) -> None:
    """Send an image to the panel as one queue of runs, coarse layers first.

    The passes are flattened rather than sent one after the other: the panel
    restarts its draw on every call, so a second call would cut the layers short
    instead of letting them finish, and each pass already paints over the one
    before it (``image_program.PROGRESSIVE_PASSES``). The hub slices the queue
    itself (``draw_wire.program_slices``).

    Runs on the app's worker: the display path records the program for the page
    replay, which is worker-owned state.
    """
    esp_ctrl = app.controller.get("esphome")
    if esp_ctrl is None or not hasattr(esp_ctrl, "draw_overlay"):
        _LOGGER.warning("%s: no ESPHome controller — the image was not drawn", dev_name)
        return
    runs = [run for program in programs for run in program]
    if runs:
        esp_ctrl.draw_overlay(runs, rect=rect)


def _clear_rect(app: NSPanelHAUI, dev_name: str, rect: Rect) -> None:
    """Paint the rectangle in the page's background colour: a single ``fill``."""
    esp_ctrl = app.controller.get("esphome")
    if esp_ctrl is None or not hasattr(esp_ctrl, "draw_overlay"):
        _LOGGER.warning("%s: no ESPHome controller — the image was not cleared", dev_name)
        return
    esp_ctrl.draw_overlay([clear_run(rect, _page_background(app))], rect=rect)


async def _handle_show_image(hass: HomeAssistant, call: ServiceCall) -> None:
    """Paint an image into a rectangle on whatever page the panel is showing.

    The image is read once for all targets — downloaded, or read from
    ``<config>/www`` — the rasterising runs in the executor (a pure function over
    the image bytes — ``app.run_off_worker`` waits for the worker and would block
    this loop), and only the send is dispatched to the panel's worker.

    Raises:
        ServiceValidationError: When no panel matches, the rectangle is off the
            display, the image cannot be decoded, the path is refused or names no
            file, or a panel cannot draw yet.
        HomeAssistantError: When the image URL cannot be fetched or the file is
            too large.
    """
    from homeassistant.exceptions import ServiceValidationError

    targets = _resolve_required_targets(hass, call)
    # Every target's rectangle is checked before anything is read.
    rects = {dev_name: _image_rect(app, call) for dev_name, app in targets}
    data = await _read_image(hass, call)
    # Both are in the schema with a declared default, and a call site that defaults
    # them again could disagree with it.
    budget: int = call.data["quality"]
    progressive: bool = call.data["progressive"]

    for dev_name, app in targets:
        rect = rects[dev_name]
        try:
            programs, cell = await hass.async_add_executor_job(
                partial(
                    image_plan,
                    data,
                    rect,
                    budget=budget,
                    progressive=progressive,
                )
            )
        except ImageProgramError as exc:
            raise ServiceValidationError(f"{call.service} for '{dev_name}': {exc}") from exc

        if cell > MAX_RECOMMENDED_CELL_PX:
            _LOGGER.warning(
                "%s: a %sx%s rectangle at %d runs draws in %d px blocks, a mosaic; draw it "
                "smaller, or use a picture background for a full-page image",
                dev_name,
                rect.w,
                rect.h,
                budget,
                cell,
            )
        app.dispatch(partial(_draw_programs, app, dev_name, programs, rect))


async def _handle_clear_image(hass: HomeAssistant, call: ServiceCall) -> None:
    """Paint a rectangle back to the page background colour.

    Only the flat colour the theme defines: on a page whose background is a
    picture the fill leaves a block, so navigating away is the way to restore it.

    Raises:
        ServiceValidationError: When no panel matches or the rectangle is off the
            display, or the firmware cannot draw.
    """
    for dev_name, app in _resolve_required_targets(hass, call):
        rect = _image_rect(app, call)
        app.dispatch(partial(_clear_rect, app, dev_name, rect))

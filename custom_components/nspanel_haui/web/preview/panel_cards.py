"""Panel-card renders: one panel drawn as its card shows it.

A card render runs a single panel through the hub's lifecycle on the shared
virtual app and returns the commands the editor's Nextion simulator replays.
It never touches the live display. Service data a page reads while drawing
(a weather forecast) is fetched before the page starts on the worker; a
camera card is planned from the followed device's frame or from a snapshot.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ...haui.page.camera import (
    DEFAULT_START_ENLARGED,
    CameraPage,
    picture_rect,
    quality_profile,
)
from ...haui.page.info import InfoPage, parse_pages
from ...haui.page.info import picture_rect as info_picture_rect
from ...haui.page.notify import NotifyPage, body_widget
from ...haui.page.notify import picture_rect as notify_picture_rect
from ...haui.picture.image_program import Rect
from ...haui.picture.image_stream import ImageStreamError, PictureQuality
from ...haui.utils.icon import parse_icon
from ...haui.utils.page import get_page_class_for_panel
from ...hub import media_cover
from ...hub.camera_stream import plan_still_frame, snapshot_size
from .panel_render import _PanelRender
from .preview_kwargs import panel_entity, preview_kwargs, real_camera
from .sample_data import PREVIEW_ENTITIES, sample_forecast, sample_snapshot
from .virtual_app import VirtualNSPanelHAUI

_LOGGER = logging.getLogger(__name__)

# Seconds a card render waits for a picture it plans before drawing it - a camera
# snapshot or an info page's address. A render is interactive and a card keeps the
# page's area empty meanwhile, so it gives up sooner than a stream, which has a panel
# to keep up to date and retries for as long as a page is shown.
CARD_SNAPSHOT_TIMEOUT = 5


async def _async_render_service_responses(
    app: VirtualNSPanelHAUI, panel_config: dict[str, Any]
) -> dict[str, Any]:
    """Fetch response data used by a card before its page runs on the worker."""
    if panel_config.get("type") != "weather" or not panel_config.get("forecast_type"):
        return {}

    entity_id = panel_config.get("item")
    if isinstance(entity_id, dict):
        entity_id = entity_id.get("item")
    if not entity_id:
        return {}

    if entity_id in PREVIEW_ENTITIES:
        return {
            "weather/get_forecasts": {
                "result": {"response": {entity_id: {"forecast": sample_forecast()}}}
            }
        }

    try:
        response = await asyncio.wait_for(
            app.hass.services.async_call(
                "weather",
                "get_forecasts",
                service_data={"type": panel_config["forecast_type"]},
                target={"entity_id": entity_id},
                blocking=True,
                return_response=True,
            ),
            timeout=30,
        )
    except TimeoutError:
        _LOGGER.warning("Card preview weather forecast timed out for %s", entity_id)
        return {}
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("Card preview weather forecast failed for %s: %s", entity_id, exc)
        return {}

    if not response:
        return {}
    return {"weather/get_forecasts": {"result": {"response": response}}}


async def _async_camera_frame(
    app: VirtualNSPanelHAUI, panel_source: Any | None, panel_config: dict[str, Any]
) -> list[str]:
    """The picture a card of a camera page or of a notification popup draws.

    A camera page paints its picture instead of describing it in widget
    commands, so a render of that page has nothing to draw without a frame.
    There are two sources, in this order:

    * The followed device, while it shows this very panel for this very
      camera: those are the fills the panel received, so the card shows what
      is on the wall. A replay that can no longer describe the area whole -
      the stream's oldest fills were trimmed, which a running stream reaches
      in under a minute - asks the stream for a whole paint, so the *next*
      render carries the picture.
    * Otherwise a snapshot of the camera itself, planned the way the panel
      plans its first frame (``plan_still_frame``): a card of a camera no
      device is showing still previews the picture, at the quality the panel
      is set to. A camera that does not answer leaves the area empty.

    A notification popup is only ever planned from a snapshot: its panel key is
    shared by every notification that popup shows, so the device's frame is not
    this card's picture - and every notification's picture is the one it names.
    """
    page_class = get_page_class_for_panel(str(panel_config.get("type", "")))
    # A notification may name its own camera quality; the page resolves the same
    # way (``NotifyPage.quality``).
    quality = quality_profile(panel_config.get("camera_quality") or panel_config.get("quality"))
    if page_class is NotifyPage:
        entity_id = str(panel_config.get("camera", "") or "")
        if not entity_id:
            # A still picture's card shows its name: the device's own program is
            # the only picture a render can replay (``_RenderApp.request_picture``).
            return []
        rect = notify_picture_rect(
            app.device.is_portrait,
            body_widget(parse_icon(str(panel_config.get("icon", "") or ""))),
        )
        return await _async_snapshot_frame(app, entity_id, rect, quality)
    if page_class is not CameraPage:
        # Matched by page, not by type: the camera popup's key is a panel type
        # of its own (``popup_camera``), and its card is a camera picture too.
        return []
    entity_id = panel_entity(panel_config)
    if panel_source is not None:
        frame = await _async_device_camera_frame(panel_source, panel_config, entity_id)
        if frame:
            return frame
    if not entity_id:
        # Nothing configured: the page says so itself and fetches nothing.
        return []
    rect = picture_rect(
        app.device.is_portrait,
        bool(panel_config.get("start_enlarged", DEFAULT_START_ENLARGED)),
    )
    return await _async_snapshot_frame(app, entity_id, rect, quality)


async def _async_device_camera_frame(
    source: Any, panel_config: dict[str, Any], entity_id: str
) -> list[str]:
    """The fills the followed device's camera page holds, when it is this one."""

    def current_frame() -> list[str]:
        page = source.controller["navigation"].page
        if page is None or page.panel is None or page.panel.get("key") != panel_config.get("key"):
            return []
        if entity_id and getattr(page, "entity_id", "") != entity_id:
            # The device is showing another camera than this card's panel.
            return []
        frame = source.camera_page_frame()
        if not frame:
            source.request_camera_page_picture()
        return frame

    try:
        frame = await source.async_run_on_worker(current_frame)
    except Exception as exc:  # noqa: BLE001 - a card renders without the device
        _LOGGER.debug("Card render: the device gave no camera frame: %s", exc)
        return []
    return list(frame or [])


async def _async_snapshot_frame(
    app: VirtualNSPanelHAUI, entity_id: str, rect: Rect, quality: PictureQuality
) -> list[str]:
    """Plan one whole picture of a camera for a card, off the event loop.

    The picture is the panel's own camera — except when the panel names one of
    the sample world's cameras: those stand in for the camera a *new* panel will be
    pointed at, so an instance that has a camera of its own previews that one
    (`real_camera`), and the drawn picture is only what remains when it has
    none. A camera that does not answer is not replaced by the drawing either:
    an empty area is the honest answer, a picture of someone else's front door is
    not.

    ``rect`` and ``quality`` are the page's own: a page that has not run yet has
    no rectangle to hand over, so the caller names the one its layout compiled and
    the profile its panel is set to.
    """
    picture = sample_snapshot(entity_id)
    target = real_camera(app.hass) if picture is not None else entity_id
    if target:
        try:
            from homeassistant.components.camera import async_get_image

            width, height = snapshot_size(rect)
            snapshot = await async_get_image(
                app.hass,
                target,
                timeout=CARD_SNAPSHOT_TIMEOUT,
                width=width,
                height=height,
            )
            picture = snapshot.content
        except Exception as exc:  # noqa: BLE001 - a card renders without the camera
            _LOGGER.warning("Card preview camera snapshot failed for %s: %s", target, exc)
            return []
    if picture is None:
        return []
    try:
        return await app.hass.async_add_executor_job(plan_still_frame, picture, rect, quality)
    except ImageStreamError as exc:
        _LOGGER.warning("Card preview picture of %s failed: %s", target or entity_id, exc)
        return []


async def _async_info_picture(
    app: VirtualNSPanelHAUI, panel_config: dict[str, Any]
) -> dict[tuple[str, Rect], list[str]]:
    """The picture an Info panel's page shows, planned before its card renders.

    An info page fetches its own picture (``InfoPage``), which a render may not
    do - it has neither the network nor the app's worker - so a card of a
    picture page had nothing to draw and showed the area empty. The picture is
    downloaded and planned here, off the event loop and bounded the way a
    camera card's snapshot is, and the render replays the program it comes back
    with (``_RenderApp.request_picture``).

    The first page is the one a render shows: the panel it builds carries no
    saved state, so ``InfoPage._saved_page`` finds no ``current_page`` either.

    Returns:
        The program keyed by the picture's address and the rectangle it was
        planned for, so a render of another page paints nothing with it.
    """
    if get_page_class_for_panel(str(panel_config.get("type", ""))) is not InfoPage:
        return {}
    pages = parse_pages(panel_config.get("pages"))
    page = pages[0] if pages else None
    if page is None or not page.is_picture:
        return {}
    rect = info_picture_rect(app.device.is_portrait)
    try:
        runs = await asyncio.wait_for(
            _plan_picture(app.hass, page.picture, rect), CARD_SNAPSHOT_TIMEOUT
        )
    except Exception as exc:  # noqa: BLE001 - a card renders without this picture
        reason = str(exc) or type(exc).__name__
        _LOGGER.warning("Card preview picture %s was not planned: %s", page.picture, reason)
        return {}
    return {(page.picture, rect): runs} if runs else {}


async def _plan_picture(hass: Any, url: str, rect: Rect) -> list[str]:
    """Download a picture and plan the program that paints it, off the event loop.

    The address is resolved the way the panel resolves it (``request_cover``), so
    an info page's ``/local/…`` path and Home Assistant's own uploaded pictures
    are fetched from the instance rather than from nowhere.
    """

    def plan() -> list[str]:
        target = media_cover.absolute_url(url, media_cover.base_url(hass))
        return media_cover.cover_runs(target, rect)

    return await hass.async_add_executor_job(plan)


async def async_render(
    app: VirtualNSPanelHAUI,
    panel_source: Any | None,
    panel_config: dict[str, Any],
    kwargs: dict[str, Any] | None = None,
    *,
    settle: float = 0.3,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Render one panel as its card shows it, without touching the live display.

    Delayed output (debounced item updates) is collected until the page
    has been quiet for ``settle`` seconds, at most ``timeout`` seconds.

    Returns:
        ``{"page": id, "before": [...], "commands": [...]}``: the commands
        sent before the page switch and those that draw the page. A render
        that the app's stop interrupted returns what the page had drawn.

    Raises:
        AppStoppedError: When the app stopped before the page started, so
            nothing was drawn (the entry unloads, Home Assistant stops).
    """
    kwargs = {**preview_kwargs(app.hass, panel_config), **(kwargs or {})}
    render_config = {**panel_config, **kwargs}
    service_responses = await _async_render_service_responses(app, render_config)
    camera_frame = await _async_camera_frame(app, panel_source, render_config)
    pictures = await _async_info_picture(app, render_config)
    render = await app.async_run_on_worker(
        lambda: _PanelRender(
            app,
            panel_config,
            kwargs,
            service_responses,
            camera_frame=camera_frame,
            pictures=pictures,
        )
    )
    loop = asyncio.get_running_loop()
    started = False
    try:
        await app.async_run_on_worker(render.start)
        started = True
        deadline = loop.time() + timeout
        count, quiet_since = len(render.commands), loop.time()
        while loop.time() < deadline and not app.stopped:
            await asyncio.sleep(0.05)
            if len(render.commands) != count:
                count, quiet_since = len(render.commands), loop.time()
            elif loop.time() - quiet_since >= settle:
                break
    finally:
        # A stopped app dropped the render with itself: its page, listeners
        # and queued output are gone, so there is nothing left to restore.
        if started and not app.stopped:
            await app.async_run_on_worker(render.stop)
    return {"page": render.page_id, "before": render.before, "commands": list(render.commands)}

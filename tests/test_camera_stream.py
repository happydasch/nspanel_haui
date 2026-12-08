"""The camera stream: what the panel receives, and every way a stream ends.

These tests drive the loop the way Home Assistant does - snapshots on the event
loop, frames on the panel's worker - against a fake app, so they pin the behaviour
a user sees: a frame is skipped while the panel is still drawing, a still scene
sends nothing, a page change or a sleeping display stops the stream, and a camera
that keeps failing ends it instead of leaving a stale picture on the wall.
"""

from __future__ import annotations

import asyncio
import io
import types
from typing import Any
from unittest.mock import ANY, AsyncMock, MagicMock, patch


# The runner imports Home Assistant lazily, so nothing has to be stubbed before it.
class _CameraUnavailable(Exception):
    """Whatever a camera raises when it cannot deliver a snapshot."""


import pytest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from custom_components.nspanel_haui.haui.picture.image_program import (  # noqa: E402
    Rect,
    decode_image,
)
from custom_components.nspanel_haui.haui.picture.image_stream import (  # noqa: E402
    DEAD_BAND,
    DEFAULT_CELL_PX,
    DEFAULT_QUALITY,
    FILLS_PER_SECOND,
    FIRST_PAINT_RUNS,
    FRAME_SECONDS,
    MAX_FRAME_RUNS,
    MIN_CELL_PX,
    MIN_FRAME_RUNS,
    QUALITY,
    STILL_PASS_RUNS,
    WHOLE_FIRST_FRAME,
    WIDEN_BAND_STEP,
    DeltaPlanner,
    ImageStreamError,
    PictureQuality,
    PlannedPass,
    slot_runs,
)
from custom_components.nspanel_haui.hub import camera_stream  # noqa: E402
from custom_components.nspanel_haui.hub.camera_stream import (  # noqa: E402
    MAX_CAMERA_FAILURES,
    MAX_SNAPSHOT_SIDE,
    SNAPSHOT_SCALE,
    CameraStream,
    StreamSettings,
    settings_for,
    snapshot_size,
)

RECT = Rect(0, 0, 64, 48)


def _frame(colour: tuple[int, int, int] = (30, 60, 90)) -> bytes:
    """One camera snapshot as a camera delivers it: an encoded picture.

    ``camera.async_get_image`` hands back bytes, not pixels, so the stream is fed
    bytes here too - a test that hands it a decoded picture hides the decode step
    (and once hid the fact that it was missing).
    """
    buffer = io.BytesIO()
    Image.new("RGB", (128, 96), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def _encode(picture: Image.Image) -> bytes:
    """A picture as a camera delivers it: encoded bytes."""
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


def _detailed_frame() -> bytes:
    """A snapshot with something to add in every layer, unlike a flat colour.

    A flat frame is complete after its coarse wash - neither the picture pass that follows
    it nor the refinement has anything left to paint - so a test that counts programs needs
    a picture whose detail arrives in steps.
    """
    picture = Image.new("RGB", (128, 96))
    pixels = picture.load()
    for y in range(96):
        for x in range(128):
            pixels[x, y] = (x * 2 % 256, y * 3 % 256, (x * 7 + y * 5) % 256)
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _no_streams_left_behind():
    """Every test starts and ends with no stream registered for any panel."""
    camera_stream._STREAMS.clear()
    yield
    camera_stream._STREAMS.clear()


def _app(*, page: str = "home", display_state: str = "on", drawing: bool = False) -> Any:
    """A panel app whose worker runs the callback inline."""
    controller = MagicMock()
    controller.drawing = drawing
    controller.draw_failures = 0
    controller.draw_stream_frame.side_effect = lambda runs, *, on_done, **kwargs: on_done(True)
    navigation = MagicMock()
    navigation.page = MagicMock(page_id=page)
    app = MagicMock()
    app.name = "panel"
    app.controller = {"navigation": navigation, "esphome": controller}
    # The state the firmware reports, which is what the stream reads: an absent one
    # is not "off" (``haui/device.py``).
    app.device.device_info = {"display_state": display_state}
    app.async_run_on_worker = AsyncMock(side_effect=lambda fn, *args: fn(*args))
    app.log = MagicMock()
    # The picture the stream asks its app for (``NSPanelHAUI.async_camera_snapshot``).
    # A camera that answers nothing, so a test that wants a frame stubs it and one
    # that does not never gets an invented picture.
    app.async_camera_snapshot = AsyncMock(side_effect=RuntimeError("no camera"))
    return app


def _hass() -> Any:
    """A Home Assistant whose executor and task factory run inline."""
    hass = MagicMock()
    hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *args: fn(*args))
    hass.async_create_task = MagicMock(side_effect=lambda coro: MagicMock())
    return hass


def _status_app() -> Any:
    """A panel app carrying only what ``get_device_status`` reads (and a stream).

    The status endpoint hands the app's own snapshot back untouched, so this is
    exactly the state the editor's Diagnostics card is built from: no connection
    history, no timers and no idle page, which are the sections it leaves out.
    """
    app = _app()
    app.controller["connection"] = types.SimpleNamespace(
        is_connected=True,
        connection_state=types.SimpleNamespace(value="connected"),
        last_connection_time=None,
        last_disconnect_reason=None,
        disconnected_since=None,
        health=lambda: None,
    )
    app.controller["update"] = None
    app.device.device_info = {}
    app.device.display_state = "on"
    app.device_config = {"device": {}}
    app._runtime_device_name = "Kitchen"
    app._last_panel_update = None
    app._timer_handles = {}
    app._timer_meta = {}
    app.get_status_logs = lambda: []
    return app


def _settings(**kwargs: Any) -> StreamSettings:
    """A stream's settings, a mid-density picture unless the caller says otherwise."""
    return StreamSettings(
        rect=kwargs.pop("rect", RECT),
        cell=kwargs.pop("cell", DEFAULT_CELL_PX),
        band=kwargs.pop("band", DEAD_BAND),
        max_runs=kwargs.pop("max_runs", slot_runs(4.0)),
        paint_runs=kwargs.pop("paint_runs", FIRST_PAINT_RUNS),
        fps=kwargs.pop("fps", 4.0),
        **kwargs,
    )


def _stream(app: Any, *, settings: StreamSettings | None = None, **kwargs: Any) -> CameraStream:
    """A stream for ``app``, registered the way ``async_start`` registers it.

    A test that models the camera page's stream passes ``cover=True`` and
    ``progressive=True``, because that stream has to compare equal to the one the
    page asks for.
    """
    on_first_frame = kwargs.pop("on_first_frame", None)
    stream = CameraStream(
        _hass(),
        app,
        entity_id="camera.front_door",
        settings=settings if settings is not None else _settings(**kwargs),
        on_first_frame=on_first_frame,
    )
    stream._page = app.controller["navigation"].page
    camera_stream._STREAMS[app.name] = stream
    return stream


def _pass(
    stream: CameraStream,
    runs: list[str] | None = None,
    *,
    planner: DeltaPlanner | None = None,
    reason: str | None = WHOLE_FIRST_FRAME,
) -> PlannedPass:
    """A pass for a test that submits one without planning a frame for it.

    The planner answers with a ``PlannedPass``; a whole paint is the default because that
    is what a stream's first pass is, and ``reason=None`` makes it a delta.
    """
    return PlannedPass(
        runs=list(runs or []),
        planner=stream.planner if planner is None else planner,
        reason=reason,
    )


def test_a_whole_paint_is_logged_with_its_reason():
    """A repaint of the whole rectangle says why it happened.

    A whole paint sends every cell of the picture again, so a viewer sees it
    redrawn. The only way to tell a repair from the first frame - or from a stream
    that keeps losing its picture - is the line the stream writes when it sends one.
    """
    from custom_components.nspanel_haui.haui.picture import image_stream

    app = _app()
    stream = _stream(app)

    stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"], reason=image_stream.WHOLE_REPAIR))

    assert any(image_stream.WHOLE_REPAIR in str(call.args[0]) for call in app.log.call_args_list), (
        app.log.call_args_list
    )


def test_a_delta_is_not_logged_as_a_whole_paint():
    """An update is the stream working; only a whole paint is worth a line."""
    app = _app()
    stream = _stream(app)

    stream._send_on_worker(_pass(stream, ["fill 0,0,8,8,1024"], reason=None))

    assert not any("whole paint" in str(call.args[0]) for call in app.log.call_args_list), (
        app.log.call_args_list
    )


def test_a_frame_is_drawn_once_and_remembered_for_the_last_record():
    """The stream hands its program to the panel, and keeps it for the replay."""
    app = _app()
    stream = _stream(app)
    runs = ["fill 0,0,64,48,1024"]

    assert stream._send_on_worker(_pass(stream, runs)) == "ok"

    app.controller["esphome"].draw_stream_frame.assert_called_once_with(
        runs, full=True, covers=RECT, external=True, on_done=ANY
    )


def test_a_frame_is_skipped_while_the_panel_is_still_drawing():
    """A frame that arrives mid-draw is dropped, never queued behind it."""
    app = _app(drawing=True)
    stream = _stream(app)

    assert stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"])) == "busy"

    app.controller["esphome"].draw_stream_frame.assert_not_called()

    current = stream.planner
    planned = stream._plan(_frame(), stream.planner.clone())
    assert planned.planner is not current
    assert current.frames == 0
    assert not current.painted

    assert stream._send_on_worker(planned) == "busy"

    assert stream.planner is current
    assert current.frames == 0
    assert not current.painted


def test_a_pass_the_panel_lost_makes_the_next_frame_a_full_paint():
    """A picture the panel only half received is painted whole again.

    A slice the display never took leaves the runs that did arrive on the screen -
    a band of the picture, not the picture - and every delta after it is planned
    against a model that says otherwise, so nothing would ever fill the rest in.
    """
    app = _app()
    stream = _stream(app)
    stream._send_on_worker(stream._plan(_frame(), stream.planner.clone()))
    assert stream.planner.painted

    app.controller["esphome"].draw_failures = 1
    stream._send_on_worker(_pass(stream, reason=None))

    planned = stream._plan(_frame(), stream.planner.clone())  # the same picture again

    assert planned.whole, "the next frame paints the rectangle whole"
    assert _unpainted(planned.runs, RECT) == 0, "every pixel of it, with nothing cleared first"


def test_the_page_that_owns_the_rectangle_can_ask_for_the_picture_whole():
    """A page that is drawn again puts its own widgets over the picture.

    The page does not replay the frame it remembers - that is a second paint path,
    stale, and cut short by the pass already in flight - it asks the stream, and
    the next frame the stream sends paints the rectangle whole.
    """
    app = _app()
    stream = _stream(app)
    stream._send_on_worker(stream._plan(_frame(), stream.planner.clone()))

    camera_stream.repaint_page_stream(app)
    assert stream._send_on_worker(stream._plan(_frame(), stream.planner.clone())) == "stale"
    planned = stream._plan(_frame(), stream.planner.clone())

    assert planned.whole


def test_no_stream_means_nothing_to_repaint():
    """A page that renders with no stream running asks nobody; its own start paints."""
    app = _app()

    camera_stream.repaint_page_stream(app)  # a no-op, not an error


@pytest.mark.parametrize("next_page", ["home", "settings"])
def test_a_page_change_ends_the_stream(next_page):
    """The picture belongs to the page it was started on."""
    app = _app(page="home")
    stream = _stream(app)
    app.controller["navigation"].page = MagicMock(page_id=next_page)

    assert stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"])) == "stop"


def test_a_sleeping_display_costs_nothing_and_wakes_whole():
    """A dark panel is not a verdict: the stream waits, then paints whole again.

    Ending the stream here left the panel frozen - a camera page is not re-rendered
    by a wake, so nothing would start it again. The frame after the wake must paint
    the rectangle whole: the panel may show anything after hours of being dark, and
    the planner's model of it is that old too.
    """
    app = _app(display_state="off")
    stream = _stream(app)

    assert stream._prepare_on_worker() == ("idle", None)
    app.controller["esphome"].draw_stream_frame.assert_not_called()
    assert camera_stream.stream_for(app) is stream, "the stream is still running"
    assert stream._repaint_pending, "the frame after the wake paints the rectangle whole"

    app.device.device_info["display_state"] = "on"
    planned = stream._plan(_frame(), stream.planner.clone())
    assert planned.whole and planned.runs, "so the picture comes back at once, not as a delta"


def test_a_reported_state_that_is_missing_is_not_off():
    """A panel that has not said anything yet may be lit; it is not dark either."""
    app = _app(display_state="")
    stream = _stream(app)

    assert stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"])) == "ok"


def test_a_panel_without_the_draw_path_ends_the_stream_instead_of_spinning():
    """A firmware too old to draw must not look like a running stream."""
    app = _app()
    del app.controller["esphome"].draw_stream_frame

    assert _stream(app)._send_on_worker(_pass(_stream(app), ["fill 0,0,64,48,1024"])) == "stop"


def test_a_stream_stops_during_a_tft_install():
    """The panel took an upload: it refuses programs, and its page is drawn again after.

    The firmware answers ``ok=false`` to everything while ``haui_disp`` is
    updating, so a stream that kept going would spend the whole install
    repainting into a refused display, one pass at a time.
    """
    app = _app()
    app.controller["update"] = types.SimpleNamespace(tft_install_active=True)
    stream = _stream(app)

    assert stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"])) == "stop"
    app.controller["esphome"].draw_stream_frame.assert_not_called()

    app.controller["update"].tft_install_active = False
    assert _stream(app)._send_on_worker(_pass(_stream(app), ["fill 0,0,64,48,1024"])) == "ok"


def test_an_image_over_the_picture_makes_the_stream_repaint_whole():
    """One owner per rectangle: another program in it leaves the model wrong.

    A service image or a page's own draw into the picture area is not part of the
    planner's model, so every delta after it would keep the ghost of what it
    painted. The stream paints the rectangle whole instead.
    """
    app = _app()
    stream = _stream(app)
    stream._send_on_worker(stream._plan(_frame(), stream.planner.clone()))
    assert stream.planner.painted

    assert camera_stream.repaint_rect(app, Rect(0, 0, 8, 8)) is None  # it asked the stream
    assert stream._send_on_worker(stream._plan(_frame(), stream.planner.clone())) == "stale"

    assert stream._plan(_frame(), stream.planner.clone()).whole, (
        "the next frame paints the rectangle whole"
    )


def test_a_viewer_asks_for_a_whole_paint_but_not_on_every_render():
    """A card renders on a schedule; a whole paint per render would flash the panel.

    The request is coalesced: never two pending, and no two within
    ``VIEWER_REPAINT_INTERVAL``. Real damage to the rectangle goes through
    ``repaint`` instead, which is neither.
    """
    app = _app()
    stream = _stream(app)

    assert stream.repaint_for_viewer() is True
    assert stream._repaint_pending
    assert stream.repaint_for_viewer() is False, "one pending paint is enough"

    stream._repaint_pending = False
    stream._viewer_repaint_at = 0.0
    assert stream.repaint_for_viewer() is True

    assert stream.repaint_for_viewer() is False, "and the next render waits its turn"


def test_the_page_that_owns_the_rectangle_is_not_put_off_by_the_viewer_window():
    """A page render damaged the picture: that repaint is never coalesced away."""
    app = _app()
    stream = _stream(app)
    stream.repaint_for_viewer()
    stream._repaint_pending = False

    camera_stream.repaint_page_stream(app)

    assert stream._repaint_pending


def test_an_image_in_another_rectangle_leaves_the_stream_alone():
    """A program that never touches the picture costs the stream nothing."""
    app = _app()
    stream = _stream(app)
    stream._send_on_worker(stream._plan(_frame(), stream.planner.clone()))

    camera_stream.repaint_rect(app, Rect(100, 100, 8, 8))

    planned = stream._plan(_frame(), stream.planner.clone())
    assert not planned.runs and not planned.whole, (
        "the picture the panel shows is still the stream's"
    )


def test_the_placeholder_goes_away_once_the_first_frame_is_drawn():
    """The page keeps its placeholder until a real frame has painted over it."""
    app = _app()
    hidden = []
    stream = _stream(app, on_first_frame=lambda: hidden.append("hidden"))

    stream._send_on_worker(_pass(stream, ["fill 0,0,64,48,1024"]))
    stream._send_on_worker(_pass(stream, ["fill 0,0,8,8,2048"]))

    assert hidden == ["hidden"]


def test_an_empty_frame_leaves_the_placeholder_alone():
    """An idle camera sends nothing, so nothing has painted over the placeholder."""
    app = _app()
    hidden = []
    stream = _stream(app, on_first_frame=lambda: hidden.append("hidden"))

    assert stream._send_on_worker(_pass(stream)) == "ok"

    assert hidden == []


def test_a_delta_does_not_claim_to_cover_the_whole_picture():
    """Replay must preserve the untouched pixels between a delta's fills."""
    app = _app()
    stream = _stream(app)
    whole = ["fill 0,0,64,48,1024", "fill 0,0,8,8,2048"]
    delta = ["fill 24,16,8,8,3999"]

    stream._send_on_worker(_pass(stream, whole))
    stream._send_on_worker(_pass(stream, delta, reason=None))

    app.controller["esphome"].draw_stream_frame.assert_called_with(
        delta, full=False, covers=None, external=True, on_done=ANY
    )


@pytest.mark.asyncio
async def test_the_page_stream_fixes_its_own_presentation(monkeypatch):
    """The page hands over an area, not a presentation, so its stream is both.

    Frames are cropped to that area - a camera's 16:9 image letterboxed into the
    portrait text area would use a third of it and show the rest as bands - and
    the area is painted whole exactly once. A periodic full paint is a visible
    flash of the whole area, and the dead band cannot drift: a cell further than
    the band from what the panel shows is repainted by itself.
    """
    app = _app()
    hass, created = _loop_hass()
    app.hass = hass
    made: list[dict[str, Any]] = []

    class _RecordingStream:
        def __init__(self, stream_hass: Any, stream_app: Any, **kwargs: Any) -> None:
            made.append(kwargs)
            self.settings = kwargs["settings"]
            self.planner = types.SimpleNamespace(cell=self.settings.cell)

        async def async_start(self) -> None:
            made[0]["started"] = True

    monkeypatch.setattr(camera_stream, "CameraStream", _RecordingStream)

    camera_stream.start_page_stream(
        app, entity_id="camera.front_door", rect=RECT, quality=QUALITY[DEFAULT_QUALITY]
    )
    assert len(created) == 1
    await created[0]

    assert made[0]["settings"].cover is True
    assert made[0]["settings"].band == QUALITY[DEFAULT_QUALITY].band, "the quality's own band"


def _loop_hass() -> tuple[Any, list[Any]]:
    """A Home Assistant that runs scheduled callbacks now and hands back its tasks."""
    created: list[Any] = []
    hass = MagicMock()
    hass.loop = MagicMock()
    hass.loop.call_soon_threadsafe = MagicMock(side_effect=lambda fn: fn())
    hass.async_create_task = MagicMock(side_effect=lambda coro: created.append(coro) or MagicMock())
    return hass, created


@pytest.mark.asyncio
async def test_a_page_start_is_scheduled_on_the_loop_not_run_on_the_worker(monkeypatch):
    """A page hands over its rectangle from the worker; the stream starts on the loop."""
    app = _app()
    hass, created = _loop_hass()
    app.hass = hass
    made: list[dict[str, Any]] = []
    quality = PictureQuality(cell=3, fps=3.0, max_runs=900)

    class _RecordingStream:
        def __init__(self, stream_hass: Any, stream_app: Any, **kwargs: Any) -> None:
            made.append(kwargs)
            self.settings = kwargs["settings"]
            self.planner = types.SimpleNamespace(cell=self.settings.cell)

        async def async_start(self) -> None:
            made[0]["started"] = True

    monkeypatch.setattr(camera_stream, "CameraStream", _RecordingStream)

    camera_stream.start_page_stream(
        app,
        entity_id="camera.front_door",
        rect=RECT,
        quality=quality,
        on_first_frame=lambda: None,
    )

    assert len(created) == 1, "the worker scheduled the work instead of awaiting it"
    await created[0]
    settings = made[0]["settings"]
    assert made[0]["entity_id"] == "camera.front_door"
    assert settings.rect == RECT
    # the quality is the whole picture: density, both budgets and the rate
    assert settings.cell == 3
    assert settings.max_runs == 900
    assert settings.fps == 3.0
    assert made[0]["on_first_frame"] is not None
    assert made[0]["started"] is True


def test_a_page_that_asks_for_the_picture_already_running_keeps_it():
    """A re-render must not restart the stream: its planner holds the picture.

    A new stream starts from a full paint, which is a flash of the whole area for
    a picture the display already shows.
    """
    app = _app()
    app.hass = _loop_hass()[0]
    quality = PictureQuality(cell=4, fps=4.0, max_runs=slot_runs(4.0))
    page = settings_for(quality, RECT, cover=True, progressive=True, external=False)
    running = _stream(app, settings=page)

    camera_stream.start_page_stream(app, entity_id="camera.front_door", rect=RECT, quality=quality)

    assert camera_stream.stream_for(app) is running
    app.hass.async_create_task.assert_not_called()
    app.controller["esphome"].cancel_stream_draw.assert_not_called()


def test_another_rectangle_drops_the_pass_the_old_one_still_painted():
    """An enlarged picture is seconds of bands, and the page took its area back.

    Left alone, the old pass keeps painting the full-screen picture over the page
    that replaced it, and the stream that owns the new area cannot send a frame
    until the panel says it is free - so the picture would be missing for as long
    as the abandoned pass would have taken.
    """
    app = _app()
    hass, _created = _loop_hass()
    # The replacement is the loop's step; this test only cares what the worker did.
    hass.async_create_task = MagicMock(side_effect=lambda coro: coro.close())
    app.hass = hass
    quality = PictureQuality(cell=4, fps=4.0, max_runs=slot_runs(4.0))
    _stream(app, fps=4.0, cell=4, cover=True, progressive=True, external=False)

    camera_stream.start_page_stream(
        app, entity_id="camera.front_door", rect=Rect(0, 0, 32, 24), quality=quality
    )

    app.controller["esphome"].cancel_stream_draw.assert_called_once_with()


@pytest.mark.asyncio
async def test_a_page_that_keeps_its_stream_survives_the_stop_it_scheduled():
    """A page that is set again stops before it starts, both in one worker turn.

    The stop is only a request until the loop acts on it, and this worker turn
    withdraws it. Without that the stop lands on the stream the same turn just
    decided to keep: the video freezes on its last frame, with no stream left to
    paint and no placeholder either.
    """
    app = _app()
    hass, created = _loop_hass()
    app.hass = hass
    quality = PictureQuality(cell=4, fps=4.0, max_runs=slot_runs(4.0))
    page = settings_for(quality, RECT, cover=True, progressive=True, external=False)
    running = _stream(app, settings=page)

    camera_stream.stop_page_stream(app)
    camera_stream.start_page_stream(app, entity_id="camera.front_door", rect=RECT, quality=quality)

    assert camera_stream.stream_for(app) is running
    for work in created:
        await work
    assert camera_stream.stream_for(app) is running, "the stop it asked for was withdrawn"


@pytest.mark.asyncio
async def test_a_start_stops_the_stream_it_replaces_once(monkeypatch):
    """Replacing is the start's own job, so both entry paths get it for free.

    The camera page and the service both replace by asking a stream to start;
    neither stops the old one first, which would be the same lookup twice.
    """
    app = _app()
    hass = _hass()
    # The loop would run the frame loop; here the task is accepted and dropped.
    hass.async_create_task = MagicMock(side_effect=lambda coro: coro.close())
    app.hass = hass
    replaced = _stream(app)
    stopped: list[CameraStream] = []
    real_stop = CameraStream.async_stop

    async def _counting_stop(stream: CameraStream) -> None:
        stopped.append(stream)
        await real_stop(stream)

    monkeypatch.setattr(CameraStream, "async_stop", _counting_stop)
    wanted = CameraStream(hass, app, entity_id="camera.back_door", settings=_settings(fps=2.0))

    await wanted.async_start()

    assert stopped == [replaced], "the replaced stream stopped exactly once"
    assert camera_stream.stream_for(app) is wanted


@pytest.mark.parametrize(
    "change",
    [
        {"cell": 3},
        {"max_runs": 900},
        {"fps": 2.0},
        {"cover": True},
    ],
)
def test_anything_that_changes_the_picture_starts_the_stream_again(change):
    """A re-render keeps the stream only when it asks for the same picture.

    The settings are what says so, so every value that decides what the panel
    shows has to be in them - a denser picture, another budget or another rate is a
    new stream, started from a full paint.
    """
    app = _app()
    running = _stream(app, fps=4.0, cell=4)

    assert _settings(**{"fps": 4.0, "cell": 4, **change}) != running.settings


def test_a_stream_that_had_to_coarsen_still_draws_what_the_page_asked_for():
    """The planner's cell grows when the display cannot keep up with the picture.

    That is the stream adapting to the panel, not a different picture: the page
    asks for the quality it stored, and a re-render asking for the same thing must
    keep the stream - starting it again paints the whole rectangle again, cell by
    cell, for a picture the display already shows.
    """
    app = _app()
    running = _stream(app, fps=4.0, cell=4)
    running.planner.cell = 6

    assert _settings(fps=4.0, cell=4) == running.settings, "the same picture, coarser"


@pytest.mark.asyncio
async def test_leaving_the_page_stops_the_stream_from_the_worker():
    """The page's cleanup is scheduled too: it must not wait for the loop."""
    app = _app()
    hass, created = _loop_hass()
    app.hass = hass
    _stream(app)

    camera_stream.stop_page_stream(app)

    assert len(created) == 1
    await created[0]
    assert camera_stream.stream_for(app) is None


@pytest.mark.asyncio
async def test_a_stopping_stream_drops_the_pass_the_panel_is_painting():
    """Cancelling the loop ends the frames, not the picture already on its way.

    A pass is seconds of bands and the slices still to send describe a rectangle
    nobody owns any more, so a stop - the service, a page that goes away, an
    unload - has to take the pass down with it.
    """
    app = _app()
    stream = _stream(app)

    await stream.async_stop()

    app.controller["esphome"].cancel_stream_draw.assert_called_once_with()


def test_leaving_a_page_with_no_stream_schedules_nothing():
    """Nothing to stop is nothing to schedule: no task for every page that leaves."""
    app = _app()
    hass, created = _loop_hass()
    app.hass = hass

    camera_stream.stop_page_stream(app)

    assert created == []


@pytest.mark.asyncio
async def test_startup_waits_for_each_ack_and_reuses_one_snapshot():
    """The passes of one frame wait for the panel, not for the frame interval.

    The layers of the arrival and the patches of detail that follow them are passes of a
    single frame: the camera is asked for it once, and each pass goes out as soon as the
    panel acknowledges the one before it - a second at High is the *next frame's* slot,
    not a wait every pass of the picture pays.
    """
    app = _app()
    stream = _stream(app, fps=1, progressive=True)
    stream._snapshot = AsyncMock(return_value=_detailed_frame())
    draws: asyncio.Queue = asyncio.Queue()
    esp = app.controller["esphome"]
    esp.draw_stream_frame.side_effect = lambda runs, *, on_done, **kwargs: draws.put_nowait(
        (runs, on_done)
    )

    task = asyncio.create_task(stream._run())
    passes = 0
    try:
        for _ in range(12):
            _runs, ack = await asyncio.wait_for(draws.get(), timeout=0.5)
            passes += 1
            assert stream._snapshot.await_count == 1, "one frame, every pass of it"
            await asyncio.sleep(0)
            assert draws.empty(), "the pass after it waits for the acknowledgement"
            ack(True)
            if not stream.planner.converging:
                break
        assert passes > 1, "the picture arrives and sharpens over several passes"
        assert any("first draw complete" in call.args[0] for call in app.log.call_args_list)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


@pytest.mark.asyncio
async def test_every_pass_of_a_flat_picture_is_a_single_fill():
    """A flat frame is one fill per pass, and a settled picture sends nothing.

    Every arrival layer paints the whole rectangle - not only what the one below it
    missed - so a flat colour is one span each time. It has no detail to add either, so
    the stream settles: no pass is ever sent empty, and none is sent at all once the
    picture is up.
    """
    app = _app()
    stream = _stream(app, fps=50, progressive=True)
    stream._snapshot = AsyncMock(return_value=_frame())
    esp = app.controller["esphome"]

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(100):
            await asyncio.sleep(0.01)
            if esp.draw_stream_frame.call_count and not stream.planner.converging:
                break
        assert stream.planner.painted, "the picture arrived"
        passes = esp.draw_stream_frame.call_count
        assert passes > 1, "it arrived in more than one layer"
        assert all(len(call.args[0]) == 1 for call in esp.draw_stream_frame.call_args_list), (
            "a flat picture is one fill per pass"
        )
        await asyncio.sleep(0.1)
        assert esp.draw_stream_frame.call_count == passes, "and nothing once it is complete"
    finally:
        stream._stopped.set()
        await task


@pytest.mark.asyncio
async def test_the_loop_sends_only_what_changed():
    """An unchanged frame costs nothing; a changed one is one program."""
    app = _app()
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(side_effect=[_frame(), _frame(), _frame((200, 40, 40))])

    task = asyncio.create_task(stream._run())
    esp = app.controller["esphome"]
    # Two draws, not three snapshots: the loop asks for the next frame while the
    # panel paints the last one, so a snapshot no draw follows is normal.
    for _ in range(200):
        await asyncio.sleep(0.01)
        if esp.draw_stream_frame.call_count >= 2:
            break
    stream._stopped.set()
    await task

    assert esp.draw_stream_frame.call_count == 2, "one full paint, then only the change"
    assert stream.counters()["frames"] == 3, (
        "the unchanged frame still counted as a frame, but sent nothing"
    )


@pytest.mark.asyncio
async def test_a_camera_that_stops_answering_keeps_trying_instead_of_ending(monkeypatch):
    """A camera that is gone must not leave the panel frozen for good.

    Ending the stream left a stale picture on the wall until someone re-opened the
    page: a cloud camera that reconnects, or an integration that reloads, never got
    a second chance. The stream backs off and keeps trying at
    ``CAMERA_RETRY_INTERVAL``, and the picture it already painted stays.
    """
    monkeypatch.setattr(camera_stream, "CAMERA_RETRY_INTERVAL", 0.05)
    app = _app()
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(side_effect=_CameraUnavailable("camera unavailable"))

    task = asyncio.create_task(stream._run())
    for _ in range(400):
        await asyncio.sleep(0.01)
        if stream._snapshot.await_count > MAX_CAMERA_FAILURES:
            break
    still_running = camera_stream.stream_for(app) is stream
    stream._stopped.set()
    await task

    assert still_running, "the stream is still there after the camera went away"
    assert stream._snapshot.await_count > MAX_CAMERA_FAILURES, "and it asked again"
    app.controller["esphome"].draw_stream_frame.assert_not_called()
    assert any("tries again every" in call.args[0] for call in app.log.call_args_list), (
        "the panel keeps its picture, and the log says why"
    )


@pytest.mark.asyncio
async def test_a_recovered_camera_answers_with_a_frame(monkeypatch):
    """A snapshot that arrives after the outage paints, and the next frames follow."""
    monkeypatch.setattr(camera_stream, "CAMERA_RETRY_INTERVAL", 0.05)
    app = _app()
    stream = _stream(app, fps=50, progressive=True)
    stream._snapshot = AsyncMock(
        side_effect=[_CameraUnavailable("camera unavailable"), _frame(), _frame((200, 40, 40))]
    )

    task = asyncio.create_task(stream._run())
    for _ in range(400):
        await asyncio.sleep(0.01)
        if app.controller["esphome"].draw_stream_frame.called:
            break
    stream._stopped.set()
    await task

    assert app.controller["esphome"].draw_stream_frame.called, "the camera came back and painted"
    assert any("answered again" in call.args[0] for call in app.log.call_args_list)


def test_the_snapshot_is_asked_for_finer_than_the_rectangle():
    """A camera is asked for a picture several times the picture area.

    One snapshot pixel per display pixel leaves a one-pixel cell nothing to average,
    so the snapshot's grain arrives as the picture's own detail and the only way the
    planner can be rid of it is to blur the picture. Asked for finer, the block
    average that *is* a cell - nine source pixels at three times the rectangle - is
    what takes the grain off, and the detail the grain was hiding survives.
    """
    rect = Rect(65, 68, 320, 240)

    width, height = snapshot_size(rect)

    assert width == rect.w * SNAPSHOT_SCALE
    assert height == rect.h * SNAPSHOT_SCALE
    assert width / height == pytest.approx(rect.w / rect.h), "the frame keeps the area's aspect"


def test_a_large_rectangle_asks_for_no_more_than_the_snapshot_ceiling():
    """Both sides scale together, so a capped request is still the area's own shape."""
    rect = Rect(0, 50, 450, 270)

    width, height = snapshot_size(rect)

    assert max(width, height) == MAX_SNAPSHOT_SIDE, "the longest side stops at the ceiling"
    assert width / height == pytest.approx(rect.w / rect.h, rel=0.01)
    assert width > rect.w and height > rect.h, "still finer than the rectangle"


@pytest.mark.asyncio
async def test_two_panels_drawing_one_camera_share_a_snapshot():
    """One camera, one fetch per share window, however many panels draw it."""
    calls: list[str] = []

    async def _picture(entity_id: str, *, width: int, height: int) -> bytes:
        calls.append(entity_id)
        return _frame()

    first_app = _app()
    first_app.async_camera_snapshot = AsyncMock(side_effect=_picture)
    first = _stream(first_app)
    # A second panel, which is what makes the share possible at all: a stream never
    # reuses a frame it fetched itself.
    second_app = _app()
    second_app.name = "panel-2"
    second_app.async_camera_snapshot = AsyncMock(side_effect=_picture)
    second = _stream(second_app)

    assert await first._snapshot() == await second._snapshot()
    assert len(calls) == 1, "the second panel reused the first panel's frame"

    # A stream never reuses its own frame: that would halve its frame rate.
    await first._snapshot()
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_a_snapshot_is_the_encoded_bytes_the_app_answers_with():
    """The app hands back the picture's bytes, not pixels.

    The stream must decode them before planning: a frame that reached the planner
    still encoded failed there, and a failure there is not a camera failure, so
    the stream died on its first frame and the page kept its placeholder.
    """
    asked: list[dict[str, Any]] = []

    async def _picture(entity_id: str, *, width: int, height: int) -> bytes:
        asked.append({"entity_id": entity_id, "width": width, "height": height})
        return _frame()

    app = _app()
    app.async_camera_snapshot = AsyncMock(side_effect=_picture)
    stream = _stream(app, fps=50)

    task = asyncio.create_task(stream._run())
    for _ in range(200):
        await asyncio.sleep(0.01)
        if app.controller["esphome"].draw_stream_frame.called:
            break
    stream._stopped.set()
    await task

    assert asked and asked[0]["entity_id"] == "camera.front_door"
    assert (asked[0]["width"], asked[0]["height"]) == snapshot_size(RECT), (
        "the camera is asked for a frame finer than the rectangle, so a cell has an average"
    )
    assert asked[0]["width"] > RECT.w, (
        "a frame the size of the rectangle is grain at the display's own pixels"
    )
    runs = app.controller["esphome"].draw_stream_frame.call_args.args[0]
    assert _unpainted(runs, RECT) == 0, "the first frame paints the whole rectangle"
    assert stream.counters()["frames"] >= 1


@pytest.mark.asyncio
async def test_a_frame_the_decoder_cannot_read_does_not_end_the_stream():
    """A truncated snapshot is one bad frame, not a dead stream."""
    app = _app()
    hidden: list[str] = []
    stream = _stream(app, fps=50, on_first_frame=lambda: hidden.append("hidden"))
    stream._snapshot = AsyncMock(side_effect=[b"not an image", _frame()])

    task = asyncio.create_task(stream._run())
    for _ in range(200):
        await asyncio.sleep(0.01)
        if stream._snapshot.await_count >= 2 and app.controller["esphome"].draw_stream_frame.called:
            break
    stream._stopped.set()
    await task

    assert app.controller["esphome"].draw_stream_frame.call_count == 1, (
        "the next frame still went out"
    )
    assert hidden == ["hidden"], "so the placeholder does go away"
    assert any("frame refused" in call.args[0] for call in app.log.call_args_list), (
        "and the refusal is logged"
    )


@pytest.mark.parametrize("change", [{"band": 12}, {"external": True}])
def test_the_settings_cover_the_dead_band_and_the_sandbox_flag(change):
    """Both decide what reaches the display, so a stream that differs is another."""
    app = _app()
    running = _stream(app, fps=4.0, cell=4, external=False)

    assert _settings(**{"fps": 4.0, "cell": 4, "external": False, **change}) != running.settings


@pytest.mark.asyncio
async def test_a_startup_pass_that_never_completes_does_not_wedge_the_loop(monkeypatch):
    """A draw nobody reports must not leave the stream awaiting a future for ever.

    The per-slice timer ends a pass on a real panel, but the loop cannot depend on
    it: a controller replaced mid-pass, or a transport that swallows a draw, would
    stop the picture mid-startup with the placeholder already gone - and nothing
    would ever say so. The wait is the pass's own length, so both halves of it are
    shrunk here.
    """
    monkeypatch.setattr(camera_stream, "STARTUP_ACK_TIMEOUT", 0.05)
    monkeypatch.setattr(camera_stream, "ACK_GRACE", 0.0)
    app = _app()
    stream = _stream(app, fps=50, progressive=True)
    stream._snapshot = AsyncMock(return_value=_frame())
    esp = app.controller["esphome"]
    esp.draw_stream_frame.side_effect = lambda runs, *, on_done, **kwargs: None

    task = asyncio.create_task(stream._run())
    for _ in range(400):
        await asyncio.sleep(0.01)
        if esp.draw_stream_frame.call_count >= 2:
            break
    stream._stopped.set()
    await task

    assert esp.draw_stream_frame.call_count >= 2, "the loop gave up on the pass and went on"
    assert any("no acknowledgement" in call.args[0] for call in app.log.call_args_list)


@pytest.mark.asyncio
async def test_a_longer_pass_is_awaited_for_its_own_length(monkeypatch):
    """The wait follows the pass's fills, not a fixed 12 s.

    A whole paint is bounded by ``paint_runs`` and the detail pass by ``MAX_PAINT_RUNS`` -
    seconds of fills, well past what a frame's slot is - so a fixed wait abandoned every
    one of them: the rectangle was repainted and the picture stayed at the density the
    first pass reached.
    """
    monkeypatch.setattr(camera_stream, "STARTUP_ACK_TIMEOUT", 0.02)
    monkeypatch.setattr(camera_stream, "ACK_GRACE", 0.3)
    app = _app()
    stream = _stream(app)
    painted: asyncio.Future[bool] = asyncio.get_running_loop().create_future()

    async def _confirm() -> None:
        await asyncio.sleep(0.1)
        painted.set_result(True)

    asyncio.get_running_loop().create_task(_confirm())
    # 65 fills is a tenth of a second of display time: past the 0.02 s wait, inside the
    # pass's own.
    assert await stream._painted(painted, _pass(stream, ["fill 0,0,1,1,1"] * 65)) is True
    assert not app.log.called, "a pass the panel confirms is not a lost one"


@pytest.mark.asyncio
async def test_a_frame_is_never_waited_for_longer_than_its_own_second(monkeypatch):
    """A delta's fence wait is one second plus the grace, whatever it reports.

    A frame's pass is bounded by ``FRAME_SECONDS`` (`MAX_FRAME_RUNS`), so a pass the panel
    never confirms must not hold the loop past that - the fixed startup wait was twelve
    seconds, and every delta that went unconfirmed cost the stream that much.
    """
    monkeypatch.setattr(camera_stream, "ACK_GRACE", 3.0)
    app = _app()
    stream = _stream(app)

    delta = _pass(stream, ["fill 0,0,1,1,1"] * 20, reason=None)
    overlong = _pass(stream, ["fill 0,0,1,1,1"] * (MAX_FRAME_RUNS * 3), reason=None)
    first = _pass(stream, ["fill 0,0,1,1,1"] * 300)
    detail = _pass(stream, ["fill 0,0,1,1,1"] * 13_000)

    assert stream._ack_timeout(delta) == pytest.approx(20 / FILLS_PER_SECOND + 3.0)
    assert stream._ack_timeout(overlong) == pytest.approx(FRAME_SECONDS + 3.0)
    # A whole paint is a one-time pass: the startup floor for a short one, its own fills
    # for the extra detail pass, which may be twenty seconds of them.
    assert stream._ack_timeout(first) == pytest.approx(camera_stream.STARTUP_ACK_TIMEOUT)
    assert stream._ack_timeout(detail) == pytest.approx(13_000 / FILLS_PER_SECOND + 3.0)
    assert stream._ack_timeout(detail) > stream._ack_timeout(overlong)


@pytest.mark.asyncio
async def test_an_unexpected_error_ends_the_stream_and_says_so():
    """A dead task would leave the page on its placeholder for ever, silently."""
    app = _app()
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(return_value=_frame())
    stream.planner.plan = MagicMock(side_effect=RuntimeError("boom"))

    task = asyncio.create_task(stream._run())
    for _ in range(200):
        await asyncio.sleep(0.01)
        if camera_stream.stream_for(app) is None:
            break
    await asyncio.wait_for(task, timeout=5)

    assert camera_stream.stream_for(app) is None, "the panel is free to start another stream"
    error = [call for call in app.log.call_args_list if call.kwargs.get("level") == "ERROR"]
    assert error, "the reason reaches the log"
    assert "boom" in error[0].args[0]


# the loop's own numbers: what a frame costs, and what a calm scene buys


def _summaries(app: Any) -> list[str]:
    """The lines a stream writes about how it is doing, not about one frame."""
    return [call.args[0] for call in app.log.call_args_list if " fps," in call.args[0]]


@pytest.mark.asyncio
async def test_a_running_stream_says_what_a_frame_costs(monkeypatch):
    """The numbers a quality is tuned against, on one line per window.

    A frame's cost is the panel's: its fills at the rate the display takes them,
    plus a snapshot, a plan and a fence. Which of them dominates is what decides
    whether a preset is worth changing, so the stream measures all four and says
    so - nothing else in the hub sees them.
    """
    monkeypatch.setattr(camera_stream, "STREAM_SUMMARY_INTERVAL", 0.05)
    app = _app()
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(return_value=_frame())

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(300):
            await asyncio.sleep(0.01)
            if _summaries(app):
                break
    finally:
        stream._stopped.set()
        await task

    line = _summaries(app)[0]
    assert " fps," in line and " fills," in line
    assert "snapshot " in line and "plan " in line and "ack " in line
    assert "cell " in line, "and the density the picture is drawn at"


@pytest.mark.asyncio
async def test_the_line_counts_the_frames_a_painting_panel_cost(monkeypatch):
    """A panel that is painting costs a window's frames, and the line says so.

    A skip is invisible otherwise: the picture simply does not move, and nothing
    says whether that was the scene, the camera or the display.
    """
    monkeypatch.setattr(camera_stream, "STREAM_SUMMARY_INTERVAL", 0.05)
    app = _app(drawing=True)
    stream = _stream(app, fps=50)

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(300):
            await asyncio.sleep(0.01)
            if _summaries(app):
                break
    finally:
        stream._stopped.set()
        await task

    line = _summaries(app)[0]
    busy = int(line.split(" busy,")[0].split()[-1])
    assert busy >= 1, line


def test_the_line_counts_the_deltas_that_widened_their_band():
    """How often a pass keeps its frame whole by widening is a number a band is tuned with.

    A stream that widens on every frame has a band too narrow for its scene; one that never
    widens has budget to spare. Neither is visible from the fills alone - a widened pass
    costs fewer of them - so the line reports it beside them.
    """
    app = _app()
    stream = _stream(app, cell=4, max_runs=MIN_FRAME_RUNS)
    frame = Image.new("RGB", (128, 96))
    pixels = frame.load()
    for y in range(96):
        for x in range(128):
            pixels[x, y] = (x * 2 % 256, y * 3 % 256, (x * 7 + y * 5) % 256)
    stream.planner.plan(frame)
    # Every cell drifted a little - more than a pass carries at the preset band - and one
    # block changed completely, so the widened pass still has something to paint.
    lifted = frame.point(lambda value: min(255, value + DEAD_BAND + WIDEN_BAND_STEP))
    ImageDraw.Draw(lifted).rectangle([0, 0, 15, 15], fill=(0, 0, 0))
    planned = stream._plan(_encode(lifted), stream.planner.clone())

    assert stream._send_on_worker(planned) == "ok"
    stream._report(0.0)
    stream._report(100.0)

    line = _summaries(app)[-1]
    assert " 1 widened," in line, line


@pytest.mark.asyncio
async def test_a_window_line_does_not_clear_what_the_diagnostics_report(monkeypatch):
    """The log reports a window, the Diagnostics card the whole stream.

    One set of totals backs both - a line reports the difference since the
    previous one, and the card reads the totals whole - so a picture quality is
    judged against the same numbers in the log and in the editor.
    """
    monkeypatch.setattr(camera_stream, "STREAM_SUMMARY_INTERVAL", 0.05)
    app = _app()
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(return_value=_frame())

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(300):
            await asyncio.sleep(0.01)
            if len(_summaries(app)) >= 2:
                break
    finally:
        stream._stopped.set()
        await task

    assert len(_summaries(app)) >= 2, "two windows were reported"
    counters = stream.counters()
    assert counters["frames"] >= 1 and counters["completed"] >= 1
    averages = stream.averages()
    assert set(averages) == {"fills", "snapshot_ms", "plan_ms", "ack_ms"}
    assert averages["fills"] > 0, "a line does not clear what a frame cost"


def test_the_card_can_say_what_the_detail_pass_is_doing():
    """A picture at three pixels has to be explainable from the card alone.

    ``pending`` is a pass that comes with the next calm frame, ``added`` is one that landed,
    ``skipped`` is one the area's own size made impossible - and a preset with no detail
    pass at all has nothing to say.
    """
    app = _app()
    plain = _stream(app, cell=3, max_runs=slot_runs(3.0))
    assert plain.detail_state is None, "Medium asks for no extra pass"

    fine = _stream(
        app, cell=MIN_CELL_PX, paint_runs=slot_runs(1.0), detail_cell=2, detail_runs=12_000
    )
    fine.planner.cell = 3
    assert fine.detail_state == "pending"
    fine.planner.cell = 2
    assert fine.detail_state == "added"
    fine.planner.cell = 3
    fine.planner._detailed = True
    assert fine.detail_state == "skipped", "spent without a finer cell it could afford"

    snapshot = camera_stream.stream_snapshot(app) or {}
    if snapshot:
        assert snapshot["detail"] == "skipped"
        assert snapshot["detail_cell"] == 2


@pytest.mark.asyncio
async def test_a_live_camera_that_never_settles_still_reaches_its_detail_cell(monkeypatch):
    """A real camera drips a few cells every frame - that must not starve the detail pass.

    Waiting for a frame with nothing in it is waiting for ever: the doorbell's snapshot
    always moves a couple of cells beyond the dead band, so the picture stayed at the cell
    the first pass reached. A calm frame's small update lets the whole pass take its place.
    """
    monkeypatch.setattr(camera_stream, "BUSY_RETRY_INTERVAL", 0.01)
    app = _app()
    stream = _stream(
        app,
        cell=MIN_CELL_PX,
        paint_runs=slot_runs(1.0),
        detail_cell=2,
        detail_runs=12_000,
        fps=50.0,
    )
    picture = decode_image(_detailed_frame())

    def _dripping() -> bytes:
        frame = picture.copy()
        frame.paste((255, 0, 0), (10, 10, 12, 12))
        return _encode(frame)

    stream._snapshot = AsyncMock(side_effect=lambda *a, **k: _dripping())
    task = asyncio.create_task(stream._run())
    try:
        for _ in range(400):
            await asyncio.sleep(0.01)
            if stream.planner.cell <= 2:
                break
    finally:
        stream._stopped.set()
        await task

    assert stream.planner.cell <= 2, "the calm frames carried the picture to two pixels"
    assert stream.detail_state == "added"


@pytest.mark.asyncio
async def test_the_numbers_the_diagnostics_read_come_from_the_live_stream(monkeypatch):
    """One stream, one set of numbers: the log line, the editor card, the bug report.

    The editor polls a panel's status, so the stream rides along with it instead of
    opening a second channel; with no stream running there is nothing to report.
    """
    app = _app()
    assert camera_stream.stream_snapshot(app) is None, "no stream, nothing to report"

    monkeypatch.setattr(camera_stream, "STREAM_SUMMARY_INTERVAL", 0.05)
    stream = _stream(app, fps=50)
    stream._snapshot = AsyncMock(return_value=_frame())

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(300):
            await asyncio.sleep(0.01)
            if _summaries(app):
                break
        # Read while it runs: a stopped stream is no longer on the panel, and the
        # card is asked about a panel that is showing one.
        snapshot = camera_stream.stream_snapshot(app)
    finally:
        stream._stopped.set()
        await task

    assert snapshot is not None, "a running stream is reported"
    assert snapshot["entity"] == "camera.front_door"
    assert snapshot["rect"] == {"x": 0, "y": 0, "w": 64, "h": 48}
    assert snapshot["fps"] == stream.fps, "the rate the page asked for"
    assert snapshot["requested_cell"] == snapshot["cell"], "a calm scene coarsened nothing"
    assert snapshot["fills"] > 0, "the fills of a frame, averaged over the stream"
    assert snapshot["frames"] >= 1 and snapshot["completed"] >= 1
    assert snapshot["rate"] > 0 and snapshot["age"] > 0
    assert camera_stream.stream_snapshot(app) is None, "and nothing once it stops"


def test_the_diagnostics_rate_counts_confirmed_draws_not_accepted_frames():
    """An idle stream polls without painting; the card must not report those as fps.

    ``frames`` counts every accepted frame, a still one included and one that may
    still be in flight; ``rate`` is the draws the panel confirmed over the stream's
    own age while that is shorter than the rate's window, which is what the
    Diagnostics card compares with the quality's rate.
    """
    app = _app()
    stream = _stream(app)
    stream._started_at = camera_stream.monotonic() - 10.0
    for _ in range(30):
        stream._stats.note_completed(0.0)
    for _ in range(90):
        stream._stats.note_accepted(0)

    snapshot = camera_stream.stream_snapshot(app)

    assert snapshot is not None
    assert snapshot["frames"] == 90 and snapshot["completed"] == 30
    assert snapshot["rate"] == 3.0, "30 confirmed draws in 10 s"
    assert snapshot["rate_window"] == 10.0, "the stream is younger than the window"


def test_the_diagnostics_rate_is_the_last_window_not_the_stream_s_whole_life(monkeypatch):
    """A rate is draws over recent seconds: a mean since the stream began hides them.

    A stream that drew thirty frames in its first half minute and nothing since has
    achieved a rate of zero, not one that keeps sliding towards it as the minutes
    pass - which is what a stream showing a still scene, a dark display or a camera
    that stopped answering would otherwise report while it is drawing again.
    """
    app = _app()
    stream = _stream(app)
    clock = [camera_stream.monotonic()]
    monkeypatch.setattr(camera_stream, "monotonic", lambda: clock[0])
    stream._started_at = clock[0]
    for _ in range(24):
        stream._stats.note_completed(0.0)
    clock[0] += 60.0

    stalled = camera_stream.stream_snapshot(app)

    assert stalled is not None
    assert stalled["age"] == 60.0 and stalled["completed"] == 24
    assert stalled["rate"] == 0.0, "no draw in the last 30 s"
    assert stalled["rate_window"] == 30.0, "the window, not the stream's life"

    for _ in range(6):
        stream._stats.note_completed(0.0)
    resumed = camera_stream.stream_snapshot(app)

    assert resumed is not None
    assert resumed["rate"] == pytest.approx(6 / 30.0), "six draws in the window"


def test_the_status_payload_carries_the_stream_with_the_rest_of_the_panel_state():
    """The Diagnostics card reads a camera page's numbers from the status it polls.

    Nothing new is served: the stream travels with the panel's state, the way the
    display and the idle page do.
    """
    from custom_components.nspanel_haui.hub.app import NSPanelHAUI

    app = _status_app()
    # Unbound, because the app here is the status method's own inputs and nothing
    # else: a MagicMock's attribute would be a mock, not the method under test.
    assert NSPanelHAUI.get_device_status(app)["camera_stream"] is None

    _stream(app)

    stream_state = NSPanelHAUI.get_device_status(app)["camera_stream"]
    assert stream_state["entity"] == "camera.front_door"
    assert stream_state["requested_cell"] == stream_state["cell"]


@pytest.mark.parametrize(
    ("fills", "expected"),
    [
        # A pass that used its whole budget is the preset's slot - the slowest a frame is
        # ever paced at.
        (slot_runs(3.0), 1 / 3.0),
        (0, 1 / 3.0),  # a camera poll, not a frame's work
        (217, 1 / 3.0),  # a pass at its budget is the slot, to the round
        (150, 150 / FILLS_PER_SECOND),
        (100, 100 / FILLS_PER_SECOND),
        (1, 1 / camera_stream.MAX_FPS),  # a cheap frame cannot flood the link
    ],
)
def test_a_frame_is_paced_on_the_pass_it_just_sent(fills, expected):
    """A preset's rate is a ceiling; the pass itself says how long the next slot is.

    The interval a preset implies used to be the sleep after every accepted frame, whether
    that frame's pass used it or not - so a moving scene left the panel idle for a quarter
    to two fifths of every frame while the camera was asked again. The pass's own length is
    what the next frame waits for, between the preset's slot (never slower) and ``MAX_FPS``
    (never faster), and an empty pass is a camera poll that keeps the preset's cadence.
    """
    stream = _stream(_app(), fps=3.0)
    planned = PlannedPass(runs=[""] * fills, planner=stream.planner)

    assert stream._pace(planned) == pytest.approx(expected)


@pytest.mark.asyncio
async def test_a_painting_panel_is_looked_at_again_within_the_interval(monkeypatch):
    """A slot frees the moment the pass ends, not one interval later.

    At High an interval is a second, so a pass that ended a tenth of one into it
    left the next frame asleep for the rest - late for nothing.
    """
    monkeypatch.setattr(camera_stream, "BUSY_RETRY_INTERVAL", 0.02)
    app = _app(drawing=True)
    stream = _stream(app, fps=1)

    task = asyncio.create_task(stream._run())
    try:
        for _ in range(60):  # 0.6 s, well inside one interval
            await asyncio.sleep(0.01)
            if stream.counters()["busy"] >= 3:
                break
    finally:
        stream._stopped.set()
        await task

    assert stream.counters()["busy"] >= 3, "the loop looked at the display again, in one interval"


@pytest.mark.asyncio
async def test_the_next_frame_is_fetched_while_the_panel_paints():
    """The snapshot overlaps the draw instead of preceding it.

    A snapshot costs the camera its own time - a cloud camera a couple of hundred
    milliseconds - and that time used to sit between two draws.
    """
    app = _app()
    stream = _stream(app)
    stream._snapshot = AsyncMock(return_value=_frame())

    stream._prefetch_next()
    assert stream._prefetch is not None, "the camera is asked while the panel paints"

    assert await stream._next_snapshot() == _frame()
    assert stream._snapshot.await_count == 1, "and that frame is the one that is sent"


@pytest.mark.asyncio
async def test_a_frame_fetched_before_a_repaint_is_not_sent():
    """A repaint says the panel may show anything, so a frame from before it is old."""
    app = _app()
    stream = _stream(app)
    stream._snapshot = AsyncMock(return_value=_frame())

    stream._prefetch_next()
    await asyncio.sleep(0)  # the fetch is under way, as it would be during a paint
    stream.repaint()
    await stream._next_snapshot()

    assert stream._snapshot.await_count == 2, "the camera was asked again instead"


@pytest.mark.asyncio
async def test_a_prefetched_frame_older_than_two_intervals_is_dropped():
    """A paint that outlasted the frame leaves nothing worth sending."""
    app = _app()
    stream = _stream(app, fps=10)  # 100 ms a frame, so the window is 200 ms
    stream._snapshot = AsyncMock(return_value=_frame())

    stream._prefetch_next()
    await asyncio.sleep(0.25)
    await stream._next_snapshot()

    assert stream._snapshot.await_count == 2


@pytest.mark.asyncio
async def test_no_frame_is_fetched_while_a_camera_is_failing():
    """A stream backing off its camera must not ask it once more per frame."""
    app = _app()
    stream = _stream(app)
    stream._failures = 1

    stream._prefetch_next()

    assert stream._prefetch is None


def test_high_adds_its_detail_pass_to_a_frame_that_has_gone_still():
    """The stream itself sends the refinement: no setting, no second frame of its own.

    The picture lands at the density its one-time budget affords, and the first frame that
    arrives with nothing moved is given the detail High asks for - a delta at the finer
    cell, so the fills are the cells the coarse picture got wrong. That is a pass of the
    frame the stream already has; only a refinement too big for one band costs the camera a
    snapshot per band, and even that is the stream's ordinary cadence.
    """
    app = _app()
    stream = _stream(
        app,
        cell=MIN_CELL_PX,
        max_runs=slot_runs(1.0),
        fps=1.0,
        paint_runs=slot_runs(1.0),
        detail_cell=2,
        detail_runs=12_000,
        cover=True,
        progressive=True,
    )
    still = _detailed_frame()

    refined: list[list[str]] = []
    for _ in range(24):
        if stream.planner.settled:
            break
        landed = stream.planner.cell
        planned = stream._plan(still, stream.planner.clone())
        stream.planner = planned.planner
        if stream.planner.cell < landed:
            refined.append(planned.runs)
        assert not planned.runs or stream.planner.runs, "a program carries its fills"

    assert refined, "the quiet frame was given the detail it was owed"
    assert stream.planner.cell == 2, "and the picture is now at two pixels"
    assert stream.planner.settled, "nothing of it is owed to a later pass"


def test_a_moving_scene_does_not_re_decide_the_cell_the_picture_was_drawn_at():
    """Motion costs cells from the pass, never a density of its own.

    A picture whose cell changed while it moved would be drawn in two cells at once - the
    coarse one where the pass ran out of budget, the fine one where it had room - which is
    exactly the broken picture a viewer reports. A busy frame sends fewer cells instead,
    and the passes after it finish the same frame at the same cell.
    """
    app = _app()
    stream = _stream(app, cell=MIN_CELL_PX, max_runs=slot_runs(4.0))
    picture = decode_image(_detailed_frame())
    still = _encode(picture)
    busy = _encode(picture.point(lambda value: min(255, value + 90)))  # type: ignore[arg-type]

    stream.planner = stream._plan(still, stream.planner.clone()).planner
    drawn_at = stream.planner.cell
    for pass_number in range(6):
        frame = busy if pass_number % 2 == 0 else still
        stream.planner = stream._plan(frame, stream.planner.clone()).planner
        assert stream.planner.cell == drawn_at, "the cell the picture was drawn at"
    for _ in range(200):
        if stream.planner.settled:
            break
        stream.planner = stream._plan(still, stream.planner.clone()).planner

    assert stream.planner.settled, "and the still frame is back on the panel"
    assert stream.planner.cell == drawn_at, "at the density the picture was drawn at"


# a card's picture: one whole paint, planned for the panel


def _detailed_frame() -> bytes:
    """A snapshot with detail in it: a flat picture cannot show a quality setting."""
    image = Image.new("RGB", (240, 135))
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            pixels[x, y] = ((x * 7 + y * 3) % 256, (x * 2) % 256, (y * 5) % 256)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _inside(rect: Rect, run: str) -> bool:
    """Whether a ``fill`` instruction stays inside ``rect``."""
    x, y, w, h = (int(value) for value in run[len("fill ") :].split(",")[:4])
    return rect.x <= x and rect.y <= y and x + w <= rect.right and y + h <= rect.bottom


def _unpainted(runs: list[str], rect: Rect) -> int:
    """How many pixels of ``rect`` a program never paints.

    A whole paint is the picture itself, with no clearing fill in front of it, so
    the pixels only add up if its spans cover the rectangle between them.
    """
    mask = bytearray(rect.w * rect.h)
    for run in runs:
        x, y, w, h = (int(value) for value in run[len("fill ") :].split(",")[:4])
        for row in range(y - rect.y, y - rect.y + h):
            start = row * rect.w + (x - rect.x)
            mask[start : start + w] = b"\x01" * w
    return mask.count(0)


@pytest.mark.asyncio
async def test_the_next_pass_is_planned_while_the_panel_paints():
    """Planning runs beside the paint, so the slot is never spent waiting for it.

    The decode and the plan of a 3x snapshot are the two slowest steps of a frame, and
    both used to sit between two passes - the display idle with a picture to show. A pass
    that leaves the picture unfinished is planned the moment the one before it goes out,
    from the same frame: the camera is not asked again for it.
    """
    app = _app()
    stream = _stream(app, fps=20, progressive=True)
    stream._snapshot = AsyncMock(return_value=_detailed_frame())
    draws: asyncio.Queue = asyncio.Queue()
    esp = app.controller["esphome"]
    esp.draw_stream_frame.side_effect = lambda runs, *, on_done, **kwargs: draws.put_nowait(
        (runs, on_done)
    )

    task = asyncio.create_task(stream._run())
    try:
        _runs, ack = await asyncio.wait_for(draws.get(), timeout=0.5)
        for _ in range(50):
            await asyncio.sleep(0.01)
            if stream._ahead is not None:
                break
        assert stream._ahead is not None, "the next pass is planned while this one paints"
        assert stream._snapshot.await_count == 1, "and it is a pass of the same frame"
        ack(True)
    finally:
        stream._stopped.set()
        await task


@pytest.mark.asyncio
async def test_a_pass_planned_before_a_repaint_is_not_sent():
    """The picture it was planned against is gone, so it goes with it."""
    app = _app()
    stream = _stream(app, fps=20, progressive=True)
    stream._snapshot = AsyncMock(return_value=_detailed_frame())
    draws: asyncio.Queue = asyncio.Queue()
    esp = app.controller["esphome"]
    esp.draw_stream_frame.side_effect = lambda runs, *, on_done, **kwargs: draws.put_nowait(
        (runs, on_done)
    )

    task = asyncio.create_task(stream._run())
    try:
        _runs, ack = await asyncio.wait_for(draws.get(), timeout=0.5)
        for _ in range(50):
            await asyncio.sleep(0.01)
            if stream._ahead is not None:
                break
        assert stream._ahead is not None
        stream.repaint()
        ack(True)
        # The pass that was ready describes a picture the panel may no longer show: the
        # stream plans again from its own state, which takes a newer frame.
        _runs, ack = await asyncio.wait_for(draws.get(), timeout=0.5)
        assert stream._snapshot.await_count == 2, "the replaced pass cost a new frame"
        ack(True)
    finally:
        stream._stopped.set()
        await task


def test_one_frame_is_decoded_once_for_all_of_its_passes():
    """A frame several passes are planned from is decoded once, not once per pass."""
    app = _app()
    stream = _stream(app)
    frame = _detailed_frame()

    with patch.object(camera_stream, "decode_image", wraps=decode_image) as decode:
        for _ in range(3):
            stream._plan(frame, stream.planner.clone())

    assert decode.call_count == 1, "the passes of a frame share its pixels"


def test_a_card_picture_is_the_whole_rectangle_in_one_paint():
    """A card replays one page once, so its picture is a whole paint of the area.

    The browser paints it rather than the panel: it has no frame rate to keep, so the
    picture is the area at the panel's own cell - one pixel a cell coarser only while a
    whole photograph does not fit ``STILL_PASS_RUNS``.
    """
    rect = Rect(12, 65, 260, 240)

    runs = camera_stream.plan_still_frame(_detailed_frame(), rect, QUALITY["mid"])

    assert runs, "the card has a picture to draw"
    assert _unpainted(runs, rect) == 0, (
        "every pixel of the area is painted, so nothing of what was there shows through"
    )
    assert all(_inside(rect, run) for run in runs), "and nothing is painted outside it"
    # The whole paint is what the still budget pays for; the refinement the picture is owed
    # goes on top of it, and stays inside the preset's own detail budget.
    assert len(runs) <= STILL_PASS_RUNS + QUALITY["mid"].detail_runs


def test_a_card_picture_follows_the_quality_the_panel_is_set_to():
    """The card shows the picture the panel would draw: a finer setting is denser."""
    rect = Rect(12, 65, 60, 48)
    frame = _detailed_frame()

    counts = {
        name: len(camera_stream.plan_still_frame(frame, rect, QUALITY[name]))
        for name in ("high", "mid", "low")
    }

    assert counts["low"] < counts["mid"] < counts["high"], counts
    assert counts["high"] <= STILL_PASS_RUNS


def test_a_card_picture_at_high_is_finer_than_at_medium():
    """A busy picture coarsens past both cells, and High's refinement is what sets it apart.

    A photograph the still budget cannot hold at either quality lands on the same cell
    twice, so the whole paint alone made High and Medium the same program - the cell a
    quality names never entered into a still. The refinement a still is owed is what a
    panel settles on, and what makes the setting visible.
    """
    rect = Rect(12, 65, 260, 240)
    frame = _detailed_frame()

    counts = {
        name: len(camera_stream.plan_still_frame(frame, rect, QUALITY[name]))
        for name in ("high", "mid", "low")
    }

    assert counts["low"] < counts["mid"] < counts["high"], counts


def test_a_card_picture_that_is_not_an_image_is_refused():
    """A camera that answers with something undecodable is a card with no picture."""
    with pytest.raises(ImageStreamError):
        camera_stream.plan_still_frame(b"not a picture", RECT, QUALITY[DEFAULT_QUALITY])


def _still_app() -> Any:
    """A panel app whose snapshot and planning stages both run inline."""

    def _off_worker(fn: Any, *, on_done: Any) -> None:
        """The real one's contract: the result or the error, on the worker."""
        try:
            result = fn()
        except BaseException as exc:  # noqa: BLE001 - delivered, not swallowed
            on_done(None, exc)
        else:
            on_done(result, None)

    app = _app()
    app.stopped = False
    app.async_camera_snapshot = AsyncMock(return_value=_frame())
    app.run_on_loop = MagicMock(side_effect=lambda coro, *, timeout: asyncio.run(coro))
    app.submit_off_worker = MagicMock(side_effect=_off_worker)
    return app


def test_a_notification_still_is_one_snapshot_planned_into_the_area():
    """A popup that asks for a still gets the moment the camera is at, in one paint."""
    app = _still_app()
    answers: list[Any] = []

    camera_stream.request_camera_picture(
        app,
        "camera.front_door",
        RECT,
        QUALITY["high"],
        lambda runs, error: answers.append((runs, error)),
    )

    runs, error = answers[0]
    assert error is None
    assert runs == camera_stream.plan_still_frame(_frame(), RECT, QUALITY["high"])
    # the camera is asked for the picture three times as fine as the rectangle
    width, height = camera_stream.snapshot_size(RECT)
    app.async_camera_snapshot.assert_awaited_once_with(
        "camera.front_door", width=width, height=height
    )


def test_a_notification_still_of_a_camera_that_does_not_answer_is_an_error():
    """The popup hears about a camera that did not deliver, and leaves the area empty."""
    app = _still_app()
    app.async_camera_snapshot = AsyncMock(side_effect=_CameraUnavailable("camera unavailable"))
    answers: list[Any] = []

    camera_stream.request_camera_picture(
        app,
        "camera.front_door",
        RECT,
        QUALITY[DEFAULT_QUALITY],
        lambda runs, error: answers.append((runs, error)),
    )

    assert isinstance(answers[0][1], _CameraUnavailable)


def test_a_notification_still_is_not_planned_for_a_stopped_app():
    app = _still_app()
    app.stopped = True
    on_done = MagicMock()

    camera_stream.request_camera_picture(app, "camera.front_door", RECT, QUALITY["mid"], on_done)

    app.submit_off_worker.assert_not_called()
    on_done.assert_not_called()

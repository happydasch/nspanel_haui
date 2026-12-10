"""Run a camera as a stream of delta frames on one panel.

A Nextion has no framebuffer and no video path: a picture is a program of ``fill``
rectangles written straight to the display, so a stream is the hub's job - fetch a
snapshot, work out what moved, send only that (``haui/picture/image_stream.py``).
This module is the loop around it: one ``asyncio`` task per streamed panel that
fetches and plans on the event loop and the executor, and hands each frame to the
panel's worker, which owns every display command.

Three rules shape the loop, and all three come from the display's limits:

* **Never queue frames.** The firmware restarts its own draw program on a new
  call, so a frame sent while the panel is still painting would cut that frame
  short. A frame that arrives while a draw is in flight is dropped instead, and
  the next one is planned from the truth about the panel - the painted model
  advances only after a draw completes.
* **The planner lives on the worker side of the decision.** Frames are planned in
  the executor (it is pure CPU: reduce the picture to a grid, merge the changed
  cells), but which frames are sent, and whether the stream may continue at all,
  is decided on the worker, where the page and the display state are owned.
* **Stop is a verdict, not an exception.** A page change, a sleeping display, a
  panel that is installing a TFT, an app that has stopped: each ends the stream
  the same way the service does. Confirmed fills are already in the page replay;
  ending the stream never paints an old picture back over them - and the pass it
  still has on its way to the panel is dropped with it, because a picture nobody
  owns any more is not worth the seconds it would take to finish.

A camera that fails is retried: a snapshot that does not arrive is one frame the
panel did not get, and after a few in a row the stream backs off and keeps trying.
Ending it instead would leave the panel frozen for as long as the outage lasts -
a doorbell that renegotiates, a camera integration that reloads - because nothing
would start it again until the page is set anew.

The same holds for a display that switches itself off: painting into a dark panel
is invisible work, so the loop idles instead of ending, and the frame after the
display comes back paints the rectangle whole (the panel may show anything by
then, and the planner's model has been idle for hours).

A frame is what the display paints; everything around it is overhead. So the loop
asks the camera for the next frame while the panel paints the last one - the
snapshot overlaps the draw instead of preceding it - it paces the next frame on the
pass it just sent rather than on the preset's interval (``CameraStream._pace``), and
it counts what each step of a frame cost. That count is the only number a picture
quality is worth tuning against, and the display is the only thing that knows it, so
the stream writes one INFO line per ``STREAM_SUMMARY_INTERVAL`` and hands the same
totals to the diagnostics (``stream_snapshot``).
"""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from time import monotonic
from typing import TYPE_CHECKING, Any, Final, NamedTuple

from PIL import Image

from ..haui.controller.esphome import DRAW_SLICE_GRACE
from ..haui.picture.image_program import ImageProgramError, Rect, decode_image
from ..haui.picture.image_stream import (
    FILLS_PER_SECOND,
    FRAME_SECONDS,
    MAX_FPS,
    MAX_PAINT_RUNS,
    MIN_FPS,
    DeltaPlanner,
    ImageStreamError,
    PictureQuality,
    PlannedPass,
)

if TYPE_CHECKING:
    from ..haui.abstract.haui_page import HAUIPage
    from .app import NSPanelHAUI

#: Snapshots a camera may miss in a row before the stream says so and slows down.
#: A camera that misses one frame - it is reconnecting, or renegotiating with its
#: doorbell - is normal and the stream rides it out at its own rate.
MAX_CAMERA_FAILURES: Final = 5
#: Seconds between attempts once a camera is ``MAX_CAMERA_FAILURES`` down. The
#: stream keeps running, so a camera that comes back paints again on its own; at
#: this cadence a dead one costs a request every half minute and a log line every
#: few minutes, instead of ending a stream nothing would restart.
CAMERA_RETRY_INTERVAL: Final = 30
#: Seconds between attempts a camera is allowed for one snapshot. A cloud camera can
#: legitimately take a couple of seconds; a stalled one must not hold the stream.
SNAPSHOT_TIMEOUT: Final = 10
#: Seconds a snapshot is reused across the streams of this hub. Two panels showing
#: the same camera at the same size asked it for a snapshot each, every frame, and
#: decoded both; within this window the second one reuses the first one's frame.
SNAPSHOT_SHARE_SECONDS: Final = 0.5
#: Seconds between two whole paints a *viewer* may ask for. A dashboard card draws
#: the page every few seconds and has no picture while the replay cannot describe
#: the area whole, so an unthrottled request per render would repaint the panel
#: continuously - and a whole paint of a camera rectangle is the visible flash the
#: camera page avoids everywhere else.
VIEWER_REPAINT_INTERVAL: Final = 10.0
#: Seconds a pass that leaves the picture unfinished - an arrival layer, the first of a
#: frame's passes - may stay unacknowledged before the loop gives up on it. The panel
#: answers each slice with a fence and the controller has its own per-slice timer, so
#: this only catches a draw nobody will ever report - and the loop must not wait for
#: one for ever (`CameraStream._painted`).
STARTUP_ACK_TIMEOUT: Final = SNAPSHOT_TIMEOUT + DRAW_SLICE_GRACE
#: Seconds beyond a pass's own draw time the loop waits for its fence. A whole paint is
#: 10 s at High - several times what a frame's slot is - so the wait is the pass's fills
#: over the display's rate, and this is what a slow link, a publish and the fence read add.
#: A delta is bounded by ``FRAME_SECONDS``, so it is waited for that plus this.
ACK_GRACE: Final = DRAW_SLICE_GRACE + 5.0
#: Seconds a frame the panel is still painting keeps the loop waiting before it
#: looks again. A frame may not be queued behind a pass, but sleeping a whole
#: interval - a second at High - for a slot that frees in a tenth of it is a frame
#: that arrives late for nothing, and at Low's 250 ms interval the wait would be
#: most of a frame's budget.
BUSY_RETRY_INTERVAL: Final = 0.1
#: Seconds between two lines of the stream's own numbers. A frame's cost is the
#: panel's - the fills at the rate the display takes them, on top of a snapshot, a
#: plan and a fence - and only the panel says which of them dominates, so the
#: stream measures all of them and reports.
STREAM_SUMMARY_INTERVAL: Final = 30.0
#: Seconds the rate the diagnostics report is measured over: the same window the summary
#: line uses, so the card and the log cannot disagree about a frame rate. A preset's rate
#: is the slowest a frame is paced at, not what it achieves (``_pace``), so a mean since
#: the stream started says nothing about now - it carries the arrival's seconds and every
#: second the display was dark.
RATE_WINDOW: Final = STREAM_SUMMARY_INTERVAL
#: The ways a frame does not reach the panel, as ``_frame_status`` and ``_send``
#: name them: the display was painting, the display was dark, the picture moved
#: while the frame was planned, or the panel refused the draw.
LOST_OUTCOMES: Final = ("busy", "idle", "stale", "failed")

#: Multiple of its rectangle a stream asks the camera a snapshot in. A frame the
#: size of the rectangle has one pixel per display pixel, so its grain reaches the
#: planner pixel by pixel and the only way to be rid of it is to blur the picture
#: itself; a frame three times as fine loses it in the ``BOX`` average the planner
#: grids it with - nine source pixels per display pixel - and keeps the detail the
#: grain was hiding. The frame's size costs the camera and the decode step, not the
#: display: a run count does not change with the frame's resolution.
SNAPSHOT_SCALE: Final = 3
#: Longest side a snapshot is asked in, so a large rectangle still asks for a frame
#: a camera answers cheaply.
MAX_SNAPSHOT_SIDE: Final = 1024
#: The area a preset's budgets are measured on: the panel's standard picture area. A
#: larger rectangle gets proportionally more fills, so the enlarged view keeps the cell
#: its quality asks for instead of a coarser one.
REFERENCE_AREA: Final = 320 * 240

#: The stream running on each panel, by app name. A panel shows one at a time:
#: a second start replaces the first, the way a second draw replaces the first.
_STREAMS: dict[str, CameraStream] = {}
#: The snapshots in flight, by entity and requested size: one camera, one fetch per
#: ``SNAPSHOT_SHARE_SECONDS``, however many panels draw it. The owner's name is kept
#: so a stream never reuses its own frame (that would halve a stream's frame rate),
#: and the entries are pruned when they are past their window.
_SNAPSHOTS: dict[tuple[str, int, int], tuple[float, bytes, str]] = {}


def _page_of(app: NSPanelHAUI) -> HAUIPage | None:
    """The page loaded on ``app``; two configured panels can share one HMI id."""
    navigation = app.controller.get("navigation")
    return navigation.page if navigation is not None else None


def snapshot_size(rect: Rect) -> tuple[int, int]:
    """The size a camera is asked for a picture of ``rect``.

    ``SNAPSHOT_SCALE`` times the rectangle, both sides scaled alike so the frame has
    the rectangle's aspect (``cover`` then crops nothing of it), and capped at
    ``MAX_SNAPSHOT_SIDE``. Every path that draws a camera picture asks this: a card
    of a panel no device shows plans the same picture the panel would.

    Args:
        rect: The picture area, in display pixels.

    Returns:
        The ``(width, height)`` to ask ``camera.async_get_image`` for.
    """
    scale = min(SNAPSHOT_SCALE, MAX_SNAPSHOT_SIDE / max(rect.w, rect.h))
    return (max(rect.w, round(rect.w * scale)), max(rect.h, round(rect.h * scale)))


def _average(total: float, count: float) -> float:
    """The mean of ``count`` samples, 0 for a window that had none."""
    return total / count if count else 0.0


def _silence(task: asyncio.Task[Any]) -> None:
    """Take a dropped task's outcome, so asyncio does not warn about it later."""
    if not task.cancelled():
        task.exception()


class _Ahead(NamedTuple):
    """A pass planned while the panel paints the one before it."""

    task: asyncio.Task[tuple[bytes, PlannedPass]]
    epoch: int
    ready: float
    #: Whether it paints the frame in flight again (a picture the display cannot take in
    #: one pass) rather than the next snapshot, so it never goes stale.
    reuse: bool


class _CameraMiss(Exception):
    """A snapshot did not arrive, or the camera refused to deliver one.

    The stream rides a missing frame out (``MAX_CAMERA_FAILURES``, then
    ``CAMERA_RETRY_INTERVAL``), so the loop has to tell one apart from a bug in the
    plan: this is only ever raised around the camera, and everything else ends the
    stream the way an unexpected error always has.
    """


class _Stats:
    """What a stream counted: every frame it painted or lost, and what a frame cost.

    A frame's cost is the panel's: the fills it paints at the rate the display takes
    them, plus a snapshot, a plan and a fence nobody sees. Which of those dominates
    decides what is worth changing, so the loop counts each of them.

    Every total runs for the whole stream, because its two readers want different
    windows from it: ``CameraStream._report`` writes one line per window and diffs the
    totals against the previous line (``window``), while the diagnostics report what a
    stream has done since it started (``averages``, ``counters``). Nothing is reset,
    so no reader can clear a number another one still needs.

    Two threads write here - the loop counts snapshots, plans and accepted frames,
    the worker counts confirmed draws and refused ones - and the diagnostics read it
    from a third. A counter increment is a read-modify-write, so every write and
    every read takes one lock: no count is lost and no reader sees half a total.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        #: When the last window opened, on the loop's clock; ``None`` until one exists.
        self.since: float | None = None
        #: Frames the panel accepted, draws it confirmed, and frames that had
        #: nothing to paint. An accepted frame may still be in flight, so it is not
        #: a draw until ``completed`` counts it; a still one draws nothing.
        self.frames = 0
        self.completed = 0
        self.unchanged = 0
        #: When each draw was confirmed, newest last and pruned to ``RATE_WINDOW``: a
        #: rate is draws over a window of time, not over a stream's whole life.
        self._drawn: deque[float] = deque()
        #: What the stream's own work cost: the fills it sent, the camera's
        #: snapshots and their time, its plans and their time, and the fences the
        #: panel answered them with.
        self.fills = 0
        self.snapshots = 0
        self.snapshot_ms = 0.0
        self.plans = 0
        self.plan_ms = 0.0
        self.ack_ms = 0.0
        #: Deltas that had to widen their band to fit their frame in one pass: how
        #: often the picture is being kept whole by a wider band rather than by
        #: truncation - the number a preset's band is argued with.
        self.widened = 0
        #: Passes that painted what moved in wash blocks: the frames a moving scene cost
        #: more than a share of their slot to draw at the picture's own cell.
        self.washed = 0
        #: Frames the stream did not paint, by why (``note_lost``).
        self.lost: dict[str, int] = dict.fromkeys(LOST_OUTCOMES, 0)
        #: Every total as it was when the last window was taken (``window``).
        self._taken: dict[str, float] = self._totals_locked()

    def _totals_locked(self) -> dict[str, float]:
        """Every total, by the name a window reports it under; the lock is held."""
        return {
            "frames": self.frames,
            "fills": self.fills,
            "snapshots": self.snapshots,
            "snapshot_ms": self.snapshot_ms,
            "plans": self.plans,
            "plan_ms": self.plan_ms,
            "acks": self.completed,
            "ack_ms": self.ack_ms,
            "widened": self.widened,
            "washed": self.washed,
            **self.lost,
        }

    def note_snapshot(self, seconds: float) -> None:
        """Count one snapshot and how long the camera took for it."""
        with self._lock:
            self.snapshots += 1
            self.snapshot_ms += seconds * 1000.0

    def note_plan(self, seconds: float) -> None:
        """Count one frame's planning, which runs in the executor."""
        with self._lock:
            self.plans += 1
            self.plan_ms += seconds * 1000.0

    def note_accepted(self, fills: int) -> None:
        """Count a frame the panel accepted, and the fills it carries.

        Acceptance is not a draw: the frame may still be in flight, and one with
        no fills (``unchanged``) paints nothing.
        """
        with self._lock:
            self.frames += 1
            self.fills += fills

    def note_unchanged(self) -> None:
        """Count a frame that found nothing to paint."""
        with self._lock:
            self.unchanged += 1

    def note_widened(self) -> None:
        """Count a delta that had to widen its band to paint its frame whole (worker)."""
        with self._lock:
            self.widened += 1

    def note_washed(self) -> None:
        """Count a pass that painted what moved in wash blocks (worker)."""
        with self._lock:
            self.washed += 1

    def note_completed(self, seconds: float) -> bool:
        """Record a completed draw, from submit to fence (worker).

        Returns:
            Whether this was the stream's first completed draw.
        """
        with self._lock:
            now = monotonic()
            self.completed += 1
            self.ack_ms += seconds * 1000.0
            self._drawn.append(now)
            while self._drawn and self._drawn[0] <= now - RATE_WINDOW:
                self._drawn.popleft()
            return self.completed == 1

    def rate(self, seconds: float) -> float:
        """Draws the panel confirmed a second over the last ``seconds``.

        Args:
            seconds: The window to count them in - the stream's age where that is
                shorter, at most ``RATE_WINDOW``, beyond which the pruned history says
                nothing.

        Returns:
            Confirmed draws a second, 0.0 before the stream has drawn anything.
        """
        with self._lock:
            now = monotonic()
            drawn = sum(1 for stamp in self._drawn if stamp > now - seconds)
        return drawn / seconds if seconds > 0 else 0.0

    def note_lost(self, outcome: str) -> None:
        """Count a frame the stream did not paint, by the outcome that says why.

        The outcomes are the ones ``_frame_status`` and ``_send`` already return -
        ``busy``, ``idle``, ``stale``, ``failed`` - so a caller passes what it was
        handed instead of mapping it onto a counter of its own.

        Args:
            outcome: One of ``LOST_OUTCOMES``.
        """
        with self._lock:
            self.lost[outcome] += 1

    def averages(self) -> dict[str, float]:
        """What one frame costs this stream: its fills, the camera, the plan, the fence.

        The mean over the stream's whole life, which is what the diagnostics
        surfaces report: the summary line's window says what the last half minute
        did, and this says what the picture quality has been achieving.

        Returns:
            ``fills`` a frame (the mean of the runs sent), ``snapshot_ms``,
            ``plan_ms`` and ``ack_ms``, each 0 before its first sample.
        """
        with self._lock:
            return {
                "fills": round(_average(self.fills, self.completed)),
                "snapshot_ms": round(_average(self.snapshot_ms, self.snapshots)),
                "plan_ms": round(_average(self.plan_ms, self.plans)),
                "ack_ms": round(_average(self.ack_ms, self.completed)),
            }

    def counters(self) -> dict[str, int]:
        """Frames accepted, confirmed and still, plus every way a frame was lost."""
        with self._lock:
            return {
                "frames": self.frames,
                "completed": self.completed,
                "unchanged": self.unchanged,
                **self.lost,
            }

    def window(self) -> dict[str, float]:
        """Every total since the last window, and the baseline that follows it.

        A line reports a window, so the numbers it names are read as a difference:
        a stream that has been up for a day would otherwise report yesterday's work.

        Returns:
            Each total since the previous call.
        """
        with self._lock:
            totals = self._totals_locked()
            taken, self._taken = self._taken, totals
        return {name: total - taken[name] for name, total in totals.items()}


@dataclass(frozen=True, slots=True)
class StreamSettings:
    """Everything that decides the picture a stream draws.

    Two streams with the same camera and settings paint the same rectangle with the
    same density, budgets and rate, so a page that asks for what is already running
    keeps the running one - and its planner, which holds the picture the display is
    showing.

    Attributes:
        rect: Where the picture goes, in display pixels.
        cell: The cell size the caller asked for. The picture is drawn at it unless its
            one-time budget cannot hold that many cells, and then at the finest cell the
            budget affords.
        band: Per-channel dead band before a cell is repainted.
        max_runs: Runs a frame's pass may cost (``slot_runs``, at most one second of fills).
        paint_runs: Runs the whole picture may cost - the pass a viewer watches it arrive
            in.
        detail_cell: The cell a refinement pass paints a quiet picture at - the cell the
            quality names - or ``None`` for a quality that never refines.
        detail_runs: Runs one such pass may cost.
        wash_cell: The finest cell a moving frame is painted at, or ``None`` for a quality
            that keeps its density while it moves.
        fps: Frames a second the stream aims for.
        cover: Crop each frame to the area instead of letterboxing it.
        progressive: Paint a coarse layer before the picture.
        external: The picture also belongs on a matching sandbox panel - what a
            service overlay is, and what the camera page's own draw is not.
    """

    rect: Rect
    cell: int
    band: int
    max_runs: int
    paint_runs: int
    fps: float
    detail_cell: int | None = None
    detail_runs: int = 0
    wash_cell: int | None = None
    cover: bool = False
    progressive: bool = False
    external: bool = True

    def planner(self) -> DeltaPlanner:
        """A planner that draws this picture into an empty rectangle."""
        return DeltaPlanner(
            self.rect,
            cell=self.cell,
            band=self.band,
            max_runs=self.max_runs,
            paint_runs=self.paint_runs,
            detail_cell=self.detail_cell,
            detail_runs=self.detail_runs,
            wash_cell=self.wash_cell,
            cover=self.cover,
            progressive=self.progressive,
        )


def settings_for(
    quality: PictureQuality,
    rect: Rect,
    *,
    cover: bool,
    progressive: bool = False,
    external: bool = True,
) -> StreamSettings:
    """The settings a stream of ``quality`` into ``rect`` draws with.

    The one place a picture quality becomes work limits, so the camera page, the
    service and a card render cannot disagree about what a preset means or about
    the budget the area gives it.

    Args:
        quality: The preset (``image_stream.QUALITY``).
        rect: The picture area, in display pixels.
        cover: Crop each frame to the area instead of letterboxing it.
        progressive: Paint a coarse layer before the picture.
        external: The picture also belongs on a matching sandbox panel.

    Returns:
        The settings, with the whole-paint budgets scaled to the area.
    """
    scale = rect.w * rect.h / REFERENCE_AREA
    return StreamSettings(
        rect=rect,
        cell=quality.cell,
        band=quality.band,
        max_runs=quality.max_runs,
        paint_runs=min(MAX_PAINT_RUNS, max(quality.max_runs, round(quality.paint_runs * scale))),
        detail_cell=quality.detail_cell,
        detail_runs=min(MAX_PAINT_RUNS, round(quality.detail_runs * scale)),
        wash_cell=quality.wash_cell,
        fps=quality.fps,
        cover=cover,
        progressive=progressive,
        external=external,
    )


class CameraStream:
    """One camera drawn continuously into one rectangle of one panel."""

    def __init__(
        self,
        hass: Any,
        app: NSPanelHAUI,
        *,
        entity_id: str,
        settings: StreamSettings,
        on_first_frame: Callable[[], None] | None = None,
    ) -> None:
        """Prepare a stream; ``async_start`` puts it to work.

        Args:
            hass: Home Assistant, for the camera snapshot and the executor.
            app: The panel's app; every display command runs on its worker.
            entity_id: The camera entity to draw.
            settings: The picture this stream draws (``settings_for``).
            on_first_frame: Called just before the first draw is submitted, so a
                page can record that its picture is up without writing to the
                display - a widget write would repaint over the pass.
        """
        self.hass = hass
        self.app = app
        self.entity_id = entity_id
        self.settings = settings
        self.rect = settings.rect
        self.fps = min(MAX_FPS, max(MIN_FPS, settings.fps))
        self.planner = settings.planner()
        self._on_first_frame = on_first_frame
        self._task: asyncio.Task[None] | None = None
        self._stopped = asyncio.Event()
        self._page: HAUIPage | None = None
        self._failures = 0
        self._picture_started = False
        #: Set by ``repaint``: the next frame this stream sends paints the whole
        #: rectangle, because the panel may no longer show the picture the planner
        #: holds.
        self._repaint_pending = False
        #: Set by ``request_stop``: the panel asked for this stream to end. A page
        #: that is set again stops before it starts - both in one worker turn - so
        #: the request is withdrawn again (``cancel_stop``) and the stream it just
        #: kept survives (``_apply_stop``).
        self._stop_requested = False
        #: Draw failures the panel reported when this stream last looked; a change
        #: means the picture it painted is no longer what the panel shows.
        self._draw_failures = 0
        self._started_at = monotonic()
        #: When a viewer last asked for a whole paint (``repaint_for_viewer``).
        self._viewer_repaint_at = 0.0
        #: What this stream counted - what each step of a frame cost since the last
        #: summary line, and every frame it painted or lost (``counters``).
        self._stats = _Stats()
        #: The snapshot fetched while the panel painted the last frame: the task,
        #: when it was asked for, and the picture epoch it was asked in (``repaint``
        #: bumps that, so a frame older than the damage it must show is dropped).
        self._prefetch: tuple[asyncio.Task[bytes], float, int] | None = None
        #: The pass planned while the panel paints the one just submitted: its task, the
        #: picture epoch it was planned in, when it was ready and whether it paints the
        #: frame in flight again (``_plan_ahead``). The frame, program and planner state
        #: are the task's result.
        self._ahead: _Ahead | None = None
        #: The frame last decoded, so the passes of one frame - an unfinished one, a
        #: layer, a layer after a repair - decode it once instead of per pass.
        self._decoded: tuple[bytes, Image.Image] | None = None
        #: Bumped by ``repaint``: a prefetched frame from an older epoch is a picture
        #: of a rectangle the panel may no longer show.
        self._epoch = 0

    @property
    def interval(self) -> float:
        """Seconds between two frames at most: the slot a preset's rate names."""
        return 1.0 / self.fps

    @property
    def busy_retry(self) -> float:
        """Seconds a frame the panel is still painting waits before it looks again.

        A frame may not be queued behind a pass, so a dropped one is retried - and the slot
        frees the moment the pass ends, not an interval later. A tenth of a second is right
        for High, whose slot is a second; at Low's sixth of a second it is most of a frame,
        so the wait follows the slot (``BUSY_RETRY_INTERVAL``).
        """
        return min(BUSY_RETRY_INTERVAL, self.interval / 4)

    @property
    def age(self) -> float:
        """Seconds since this stream started."""
        return monotonic() - self._started_at

    @property
    def rate(self) -> float:
        """Confirmed draws a second, over the last ``RATE_WINDOW`` or the stream's age.

        The number a picture quality is judged on, and the one the Diagnostics card shows
        against the quality's own. It is a window, not a mean since the stream started: the
        arrival, a dark display and a camera that stopped answering are seconds without
        draws, and averaging them in hid what the panel is doing now - at Medium the
        lifetime mean was a fifth below the rate the stream had been running at a minute in.
        """
        return self._stats.rate(min(RATE_WINDOW, self.age))

    async def async_start(self) -> None:
        """Begin streaming, replacing whatever this panel was streaming before.

        The page the stream belongs to is captured here: the picture is drawn over
        the page that is showing, so a page change ends it rather than leaving a
        video painted across a page it was never meant for.

        The stop of the replaced stream is here and nowhere else, so every entry
        path - the camera page and the service - replaces by asking a stream to
        start, and no caller has to know that a panel shows one stream at a time.
        """
        await stop_stream(self.app)
        self._page = await self.app.async_run_on_worker(self._current_page)
        _STREAMS[self.app.name] = self
        self._task = self.hass.async_create_task(self._run())

    async def async_stop(self) -> None:
        """Stop the stream, and the pass it still has on its way to the panel.

        The page keeps the fills it received - they are part of the picture on the
        display - but nothing of this stream follows them.
        """
        self._stopped.set()
        # A snapshot nobody will send is a request the camera answered for nothing,
        # and it must not outlive the stream that asked for it.
        self._drop_prefetch()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                # Awaiting the task we just cancelled raises here, and that is the
                # normal path. Only a cancellation of *this* caller goes on.
                current = asyncio.current_task()
                if current is not None and current.cancelling():
                    raise
            except Exception as exc:  # noqa: BLE001 - a dead task must not block cleanup
                self.app.log(f"camera stream: the loop ended with {exc!r}", level="DEBUG")
            self._task = None
        # Cancelling the loop stops new frames, not the pass the panel is painting:
        # the slices still to send would carry on with a picture nobody owns any
        # more, for as long as the whole pass takes (``_drop_draw_in_flight``).
        try:
            await self.app.async_run_on_worker(_drop_draw_in_flight, self.app)
        except Exception as exc:  # noqa: BLE001 - a stopped app has no display to free
            self.app.log(
                f"camera stream: a pass in flight was left to the panel: {exc!r}",
                level="DEBUG",
            )
        if _STREAMS.get(self.app.name) is self:
            del _STREAMS[self.app.name]
        counters = self.counters()
        self.app.log(
            f"camera stream from {self.entity_id} stopped: {counters['frames']} frame(s), "
            f"{counters['completed']} completed, {counters['unchanged']} unchanged, "
            f"{counters['busy']} busy skips, {counters['idle']} dark-display skips, "
            f"{counters['stale']} stale, {counters['failed']} failed draws, "
            f"cell {self.planner.cell} px"
        )

    def request_stop(self) -> None:
        """Ask for this stream to end, before the loop can act on it (worker).

        A page that is set again stops its stream and starts it again in the same
        worker turn: the stop is only a request, so the start that keeps this
        stream withdraws it (``cancel_stop``) and the picture keeps running.
        """
        self._stop_requested = True

    def cancel_stop(self) -> None:
        """Withdraw a requested stop: the page kept this stream after all (worker)."""
        self._stop_requested = False

    async def _run(self) -> None:
        """Run the frame loop, and tear the stream down however it ends.

        A stream is the only thing that knows the panel's picture area is empty:
        a task that dies quietly leaves that area empty for ever and says nothing
        about why, so an unexpected error is logged with its
        traceback and the stream is still removed.
        """
        try:
            await self._frame_loop()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a background loop must not die silently
            self.app.log(
                f"camera stream from {self.entity_id} ended by an error: {exc!r}",
                level="ERROR",
                exc_info=True,
            )
        finally:
            await self._finish()

    async def _frame_loop(self) -> None:
        """Fetch, plan and send a frame, and keep the next pass planned while it paints."""
        interval = self.interval
        loop = asyncio.get_running_loop()
        while not self._stopped.is_set():
            started = loop.time()
            # What each step of a frame cost, one line per window: a preset is only
            # worth changing against the panel's own numbers (``_report``).
            self._report(started)
            # Asked before the picture is planned: a display that is dark, or one still
            # painting, costs nothing at the camera. The worker also hands back the
            # planner to plan on, unless a pass is already planned (``_prepare_on_worker``).
            status, planner = await self.app.async_run_on_worker(self._prepare_on_worker)
            if status == "stop":
                break
            if status != "ok":
                # A frame that was already on its way belongs to the attempt this one
                # refuses; the next frame paints a newer picture anyway.
                self._drop_ahead()
                self._drop_prefetch()
                self._stats.note_lost(status)
                if status == "busy":
                    # The slot frees the moment the pass ends, not an interval later.
                    await self._sleep_until(min(started + interval, loop.time() + self.busy_retry))
                else:
                    await self._sleep_until(started + interval)
                continue
            try:
                frame, planned, snapshot_ready = await self._next_pass(planner)
            except asyncio.CancelledError:
                raise
            except ImageStreamError as exc:
                self.app.log(
                    f"camera stream: {self.entity_id} frame refused: {exc}", level="WARNING"
                )
                await self._sleep_until(started + interval)
                continue
            except _CameraMiss as exc:
                # Whatever the camera raised - Home Assistant's own error, a
                # timeout, a driver exception - it is a frame that did not arrive.
                # The stream keeps running: nothing would start it again, and the
                # panel keeps the picture it has until the camera answers. A failure
                # of the plan itself is not one of these: it is a bug, and it ends
                # the stream in ``_run`` with its traceback.
                self._failures += 1
                delay = interval
                if self._failures < MAX_CAMERA_FAILURES:
                    self.app.log(
                        f"camera stream: {self.entity_id} gave no snapshot "
                        f"({self._failures}/{MAX_CAMERA_FAILURES}): {exc}",
                        level="WARNING",
                    )
                else:
                    delay = max(interval, CAMERA_RETRY_INTERVAL)
                    if self._failures == MAX_CAMERA_FAILURES:
                        self.app.log(
                            f"camera stream: {self.entity_id} has not answered "
                            f"{self._failures} times; the panel keeps its picture and the "
                            f"stream tries again every {delay:.0f} s",
                            level="WARNING",
                        )
                await self._sleep_until(started + delay)
                continue
            if self._failures:
                self.app.log(
                    f"camera stream: {self.entity_id} answered again after "
                    f"{self._failures} missed snapshot(s)"
                )
            self._failures = 0
            # A pass that leaves the picture unfinished - an arrival layer, a frame that
            # moved more than one pass carries - is followed by the next one as soon as the
            # panel drains it: no second snapshot, no wait for the stream's frame rate. A
            # whole paint is waited for as well, because it is the pass the picture is drawn
            # at: a repair or the extra detail pass has to be confirmed before the deltas
            # are planned against the density it leaves.
            painted: asyncio.Future[bool] | None = None
            on_done: Callable[[bool], None] | None = None
            if planned.converging or planned.whole:
                painted = loop.create_future()

                def _signal(ok: bool, future: asyncio.Future[bool] = painted) -> None:
                    def _resolve() -> None:
                        if not future.done():
                            future.set_result(ok)

                    loop.call_soon_threadsafe(_resolve)

                on_done = _signal
            verdict = await self._send(planned, snapshot_ready, on_done)
            if verdict == "stop":
                break
            if verdict != "ok":
                self._stats.note_lost(verdict)
                self._drop_ahead()
                await self._sleep_until(started + interval)
                continue
            self._stats.note_accepted(len(planned.runs))
            # The next pass is planned from here on, while the panel paints this one.
            self._plan_ahead(planned, frame if planned.converging else None)
            if painted is not None and await self._painted(painted, planned):
                continue
            await self._sleep_until(started + self._pace(planned))

    async def _next_pass(self, planner: DeltaPlanner | None) -> tuple[bytes, PlannedPass, float]:
        """The next program to send, planned while the panel painted the last one.

        A frame's own time - the camera's for the snapshot and the executor's for the
        decode and the plan - used to sit between two passes, so the display waited for it
        with nothing to paint. It runs beside the paint instead (``_plan_ahead``), and
        what is left for this method is to take that result or to plan a pass nothing had
        planned for: the first one of a stream, or the one after a frame was dropped.

        Args:
            planner: The planner to plan with when nothing was planned ahead; the worker
                hands it over (``_prepare_on_worker``), ``None`` when a pass is ready.

        Returns:
            The frame, the pass that shows it, and when the frame was ready.

        Raises:
            ImageStreamError: When the frame cannot be drawn.
            Exception: Whatever the camera raised, for a frame that did not arrive.
        """
        ahead, self._ahead = self._ahead, None
        if ahead is not None:
            # A frame older than two intervals is a picture of the past - a newer one
            # exists - unless it is a pass of the frame already on its way to the panel,
            # which is exactly what finishes a picture the display cannot take at once.
            stale = not ahead.reuse and monotonic() - ahead.ready > 2 * self.interval
            if ahead.epoch == self._epoch and not stale:
                frame, planned = await ahead.task
                return frame, planned, monotonic()
            # The picture the pass was planned against is gone (``repaint``): its program
            # would keep the ghost of what the panel no longer shows.
            ahead.task.add_done_callback(_silence)
            ahead.task.cancel()
        try:
            frame = await self._next_snapshot()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - any camera failure is a missed frame
            raise _CameraMiss(exc) from exc
        snapshot_ready = monotonic()
        planned_at = monotonic()
        planned = await self.hass.async_add_executor_job(
            self._plan, frame, planner if planner is not None else self.planner.clone()
        )
        self._stats.note_plan(monotonic() - planned_at)
        return frame, planned, snapshot_ready

    def _plan_ahead(self, planned: PlannedPass, frame: bytes | None) -> None:
        """Plan the next pass now, while the panel paints the one just sent.

        A pass that leaves the picture unfinished continues with the same frame; any other
        is followed by the next snapshot. Either way the camera's time and the executor's
        overlap the paint instead of waiting for it, which is the difference between a
        stream that reaches its rate and one that adds its two slowest steps to every
        frame - and a still picture that is being sharpened does not go back to the camera
        at all.

        The program is planned on a copy of ``planned`` - the state the pass just submitted
        leaves on the panel - and it is thrown away if the picture is invalidated before it
        can be sent (``repaint``), so a pass is never planned on a picture that is gone.

        Args:
            planned: The pass just submitted; its planner is the state it leaves on the
                panel, and a copy of it is what the next pass is planned on.
            frame: The frame to plan again, or ``None`` to take the next snapshot.
        """
        if self._ahead is not None or self._stopped.is_set():
            return
        epoch = self._epoch
        base = planned.planner.clone()
        # A pass that continues the picture is planned from the frame already fetched: it
        # is the same frame, so it never goes stale waiting for a display to take it.
        reuse = frame is not None

        async def _plan_it() -> tuple[bytes, PlannedPass]:
            if frame is None:
                try:
                    picture = await self._next_snapshot()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - any camera failure is a missed frame
                    raise _CameraMiss(exc) from exc
            else:
                picture = frame
            ready = monotonic()
            next_pass = await self.hass.async_add_executor_job(self._plan, picture, base)
            self._stats.note_plan(monotonic() - ready)
            return picture, next_pass

        task = asyncio.get_running_loop().create_task(_plan_it())
        self._ahead = _Ahead(task, epoch, monotonic(), reuse)

    def _drop_ahead(self) -> None:
        """Throw away the pass that was planned while the panel painted the last one."""
        ahead, self._ahead = self._ahead, None
        if ahead is not None:
            ahead.task.add_done_callback(_silence)
            ahead.task.cancel()

    async def _painted(self, painted: asyncio.Future[bool], planned: PlannedPass) -> bool:
        """Wait for a pass that continues the picture, but never for ever.

        The wait is the pass's own length (``_ack_timeout``): a whole paint is bounded by
        ``paint_runs``, and a detail pass by ``MAX_PAINT_RUNS``, which is several seconds of
        fills. A delta is bounded by ``FRAME_SECONDS`` instead, however slow the link is -
        a frame that went unconfirmed must not hold the loop past the pass it was allowed.
        A fixed wait would give up on every pass longer than it, repaint the rectangle, and
        leave the picture at the density the first pass reached for ever (`_detail` never
        landed for exactly that reason).

        The per-slice timer ends a pass on a real panel, and the virtual firmware
        answers too, but nothing here may depend on that: a controller replaced
        mid-pass, or a transport that swallows a draw, would leave the loop
        awaiting a future nobody will resolve - mid-picture, with the page's own
        widgets already out of the way. A timeout is a pass the panel never took, which is a failed
        draw like any other.

        Args:
            painted: The future the pass resolves when the panel confirms it.
            planned: The pass being painted, for its fills and whether it is a delta.

        Returns:
            Whether the panel confirmed the pass.
        """
        runs = len(planned.runs)
        timeout = self._ack_timeout(planned)
        try:
            return await asyncio.wait_for(painted, timeout=timeout)
        except TimeoutError:
            self._stats.note_lost("failed")
            self.repaint()
            self.app.log(
                f"camera stream from {self.entity_id}: no acknowledgement for a pass of "
                f"{runs} fills within {timeout:.0f} s; painting it again",
                level="WARNING",
            )
            return False

    def _pace(self, planned: PlannedPass) -> float:
        """Seconds this frame's slot is, measured on the pass that was just sent.

        A preset's rate is a ceiling, and the interval that comes with it used to be the
        loop's sleep after every accepted frame, whether the frame's own pass used it or
        not: on a moving scene High's passes cost 0.6 s of a 1 s slot and Medium's 0.26 s
        of 0.33 s, so the panel sat idle for a quarter to two fifths of every frame while
        the camera was asked for the next one. A pass's length is its run count
        (``FILLS_PER_SECOND``), so the slot a frame needs is the one its own pass costs,
        and the loop can pace itself on the display's work instead of on the preset's name.

        What bounds it:

        * ``interval`` - the preset's slot is the slowest a frame may be paced at, so a
          preset keeps the rate it names as a floor no one falls below.
        * ``MAX_FPS`` - the fastest, so a cheap frame cannot turn a stream into a flood of
          near-empty passes. The display's work stays under ``FILLS_PER_SECOND`` either
          way: a pass fits the slot it was budgeted for (``slot_runs``).
        * an empty pass - a frame that found nothing to paint is a camera poll, not a
          frame's work, and polling at ``MAX_FPS`` would cost a snapshot ten times a second
          on a still picture. It keeps the preset's interval.

        Every part of a frame that is not the paint - the snapshot, the plan, the fence -
        still sits between two passes; the busy retry (``busy_retry``) is what bridges the
        rest of a pass that outlived its own estimate.

        Args:
            planned: The pass the panel just took.

        Returns:
            Seconds from this frame's start to the next one's.
        """
        if not planned.runs:
            return self.interval
        seconds = len(planned.runs) / FILLS_PER_SECOND
        return min(self.interval, max(1.0 / MAX_FPS, seconds))

    def _ack_timeout(self, planned: PlannedPass) -> float:
        """Seconds this pass gets before its fence is taken as lost.

        A delta is one frame's pass, which the planner bounds at ``FRAME_SECONDS`` of the
        display's time, so its wait is that second plus the grace and no more - whatever the
        runs say, a frame cannot ask the loop to sit on it longer. A whole paint is a
        one-time pass (the layers the picture arrives in, the picture, the extra detail pass)
        and is waited for its own fills, with ``STARTUP_ACK_TIMEOUT`` as the floor of the
        first one.

        Args:
            planned: The pass the loop is waiting for.

        Returns:
            Seconds to wait for it.
        """
        seconds = len(planned.runs) / FILLS_PER_SECOND
        if not planned.whole:
            # A delta is one frame's pass: the planner bounds it at ``MAX_FRAME_RUNS``, so
            # the wait is that second plus the grace however many fills it reports.
            return min(seconds, FRAME_SECONDS) + ACK_GRACE
        return max(STARTUP_ACK_TIMEOUT, seconds + ACK_GRACE)

    def _report(self, now: float) -> None:
        """Write the stream's own numbers, once per ``STREAM_SUMMARY_INTERVAL``.

        Every part of a frame is somebody else's time: the camera's for the
        snapshot, the executor's for the plan, the display's for the fills and the
        fence. A picture quality is only worth changing against those numbers, and
        nothing else in the hub sees them, so each window of streaming says what a
        frame cost and how many of them got through.

        Args:
            now: The loop's clock, which is what a window is measured on.
        """
        stats = self._stats
        if stats.since is None:
            stats.since = now
            return
        seconds = now - stats.since
        if seconds < STREAM_SUMMARY_INTERVAL:
            return
        window = stats.window()
        stats.since = now
        self.app.log(
            f"camera stream {self.entity_id}: {window['acks'] / seconds:.1f} fps, "
            f"{_average(window['fills'], window['acks']):.0f} fills, "
            f"snapshot {_average(window['snapshot_ms'], window['snapshots']):.0f} ms, "
            f"plan {_average(window['plan_ms'], window['plans']):.0f} ms, "
            f"ack {_average(window['ack_ms'], window['acks']):.0f} ms, "
            f"{window['busy']:.0f} busy, {window['idle']:.0f} dark, "
            f"{window['stale']:.0f} stale, {window['failed']:.0f} failed draws, "
            f"{window['widened']:.0f} widened, {window['washed']:.0f} washed, "
            f"cell {self.planner.cell} px"
        )

    def averages(self) -> dict[str, float]:
        """What one frame has cost this stream: fills, snapshot, plan and fence means.

        The whole stream's mean, which is what the diagnostics report; the summary
        line reports the same four over its last window.
        """
        return self._stats.averages()

    def counters(self) -> dict[str, int]:
        """How many frames this stream saw, and how many it lost, by why.

        What the stop line and the device diagnostics report, so neither has to
        know which of the stream's own fields happens to hold a counter.

        Returns:
            ``frames``, ``completed``, ``unchanged`` and one entry per
            ``LOST_OUTCOMES``.
        """
        return self._stats.counters()

    @property
    def detail_state(self) -> str | None:
        """What the refinement of this stream's picture is doing, or ``None`` for none.

        A picture that stays at a coarser cell than its quality names has to be
        explainable without reading the planner: ``pending`` is a pass that comes with the
        next calm frame or a refinement still being laid down a band at a time, ``added`` is
        the picture at the cell its quality asked for, and ``skipped`` is a refinement given
        up on - no cell finer than the one it landed on fits one pass at this size, so the
        panel's picture is as fine as it can be.
        """
        if self.settings.detail_cell is None:
            return None
        if self.planner.cell <= self.settings.detail_cell and not self.planner.refining:
            return "added"
        return "pending" if not self.planner.detail_done or self.planner.refining else "skipped"

    async def _snapshot(self) -> bytes:
        """One frame from the camera, in the camera's own encoding.

        The picture's *bytes* - the JPEG or PNG the camera produced, scaled by the
        camera when it can - not pixels, so decoding belongs to the stream's own CPU
        step (``_plan``) and never to the event loop. It is asked for
        ``snapshot_size`` - three times the rectangle - so the grain of a frame the
        size of the rectangle never reaches the planner one display pixel at a time.

        The app answers (``NSPanelHAUI.async_camera_snapshot``) rather than the camera
        component, so a panel that has no camera of its own - the editor's virtual
        one - can answer with a picture instead of a failure.

        A snapshot is shared with the hub's other streams of the same camera at the
        same size (``_SNAPSHOTS``): two panels drawing one camera asked it for a
        snapshot each, every frame, and decoded both.
        """
        width, height = snapshot_size(self.rect)
        key = (self.entity_id, width, height)
        cached = _SNAPSHOTS.get(key)
        now = monotonic()
        if cached is not None and cached[2] != self.app.name:
            taken, content, _owner = cached
            if now - taken <= SNAPSHOT_SHARE_SECONDS:
                return content
        content = await self.app.async_camera_snapshot(self.entity_id, width=width, height=height)
        self._remember_snapshot(key, monotonic(), content)
        return content

    def _remember_snapshot(self, key: tuple[str, int, int], taken: float, content: bytes) -> None:
        """Keep a snapshot for the hub's other streams, and drop the ones past their window."""
        _SNAPSHOTS[key] = (taken, content, self.app.name)
        for stale in [k for k, entry in _SNAPSHOTS.items() if taken - entry[0] > 60]:
            del _SNAPSHOTS[stale]

    async def _timed_snapshot(self) -> bytes:
        """One snapshot, timed for the summary line.

        Raises:
            Exception: Whatever the camera raised; to the loop that is a frame that
                did not arrive, and ``_next_snapshot`` hands it on unchanged.
        """
        started = monotonic()
        try:
            return await self._snapshot()
        finally:
            self._stats.note_snapshot(monotonic() - started)

    def _prefetch_next(self) -> None:
        """Ask the camera for the next frame while the panel paints this one.

        A snapshot costs the camera its own time - a cloud camera a couple of
        hundred milliseconds - and the loop used to spend that between two draws,
        so every frame cost the fetch plus the paint. Asking for the next one as
        the last one goes out puts the fetch inside the paint instead.

        Only a frame that went out opens the window, and never after a camera
        failed: a stream that is backing off its camera must not ask it more often.
        The task is the loop's own rather than ``hass.async_create_task``: the loop
        awaits it one iteration later and ``_drop_prefetch`` takes it down with the
        stream, so nothing else has to track it.
        """
        if self._prefetch is not None or self._failures:
            return
        task = asyncio.get_running_loop().create_task(self._timed_snapshot())
        self._prefetch = (task, monotonic(), self._epoch)

    def _drop_prefetch(self) -> None:
        """Throw away a prefetched frame nobody is going to send."""
        prefetch, self._prefetch = self._prefetch, None
        if prefetch is None:
            return
        task = prefetch[0]
        task.add_done_callback(_silence)
        task.cancel()

    async def _next_snapshot(self) -> bytes:
        """This frame: the snapshot fetched during the last paint, or a fresh one.

        The prefetched frame is only used while it describes what the panel is
        about to show: older than two intervals - the paint outlasted it, and a
        newer picture exists - or fetched before a ``repaint`` asked for the
        rectangle again, it is dropped and the camera asked once more.

        Raises:
            Exception: Whatever the camera raised, from this fetch or the one that
                was already in flight.
        """
        prefetch, self._prefetch = self._prefetch, None
        if prefetch is None:
            return await self._timed_snapshot()
        task, fetched_at, epoch = prefetch
        if epoch != self._epoch or monotonic() - fetched_at > 2 * self.interval:
            task.add_done_callback(_silence)
            task.cancel()
            return await self._timed_snapshot()
        return await task

    def _plan(self, frame: bytes, planner: DeltaPlanner) -> PlannedPass:
        """Decode one frame and plan the pass that shows it (executor side).

        Args:
            frame: The encoded snapshot.
            planner: A copy of this stream's planner, taken on the worker
                (``DeltaPlanner.clone``) - planning must not read state the worker
                may be replacing while it runs.

        Returns:
            The pass: the program, whether it paints the rectangle whole and why, and
            the planner state that the program would leave on the display. That state
            is only committed on the worker if the program completes; a busy display
            drops this frame and must not advance the picture the next delta compares to.

        Raises:
            ImageStreamError: When the bytes are not a decodable image, or the
                picture has no pixels. To the loop both mean the same thing: this
                frame cannot be drawn, and the next one may be fine.
        """
        try:
            return planner.plan(self._decode(frame))
        except ImageProgramError as exc:
            raise ImageStreamError(f"the frame could not be decoded: {exc}") from exc

    def _decode(self, frame: bytes) -> Image.Image:
        """The picture a snapshot carries, decoded once per frame (executor side).

        A frame lives for several passes when it cannot be painted in one, and every one
        of them needs the same pixels: decoding a 3x snapshot again for a patch of detail
        is the most expensive thing a pass could spend on itself.
        """
        cached = self._decoded
        if cached is not None and cached[0] is frame:
            return cached[1]
        image = decode_image(frame)
        self._decoded = (frame, image)
        return image

    async def _sleep_until(self, deadline: float) -> None:
        """Wait for ``deadline`` without ever sleeping past it, and stay cancellable."""
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            # The frame took longer than its slot: start the next one at once, so
            # a slow camera shows the newest picture instead of a backlog.
            return
        try:
            await asyncio.wait_for(self._stopped.wait(), timeout=remaining)
        except TimeoutError:
            pass

    async def _send(
        self,
        planned: PlannedPass,
        snapshot_ready: float,
        on_done: Callable[[bool], None] | None,
    ) -> str:
        """Submit a planned pass if its baseline is still valid."""
        try:
            return await self.app.async_run_on_worker(
                self._send_on_worker, planned, snapshot_ready, on_done
            )
        except Exception as exc:  # noqa: BLE001 - AppStoppedError and friends end the stream
            self.app.log(f"camera stream from {self.entity_id} ended: {exc}")
            return "stop"

    def _frame_status(self) -> str:
        """Check the page and draw slot on the worker, where they are owned.

        Returns:
            ``"stop"`` when this stream is over, ``"idle"`` while the display is
            dark (the stream keeps running and paints whole again when it wakes),
            ``"busy"`` while a pass is in flight, ``"ok"`` when a frame may go.
        """
        if self._stopped.is_set():
            return "stop"
        if self._current_page() is not self._page:
            self.app.log(f"camera stream from {self.entity_id}: the page changed, stopping")
            return "stop"
        if self.app.device.device_info.get("display_state") == "off":
            # Not a verdict: the display came back by itself before, and nothing
            # would restart this stream if it stopped here. Painting into a dark
            # panel is invisible work, so the frame waits (``note_lost("idle")``).
            return "idle"
        update = self.app.controller.get("update")
        if update is not None and update.tft_install_active:
            # The panel is taking a new TFT: it answers no page ack, refuses every
            # program, and reboots into a display the page is drawn on again.
            self.app.log(
                f"camera stream from {self.entity_id}: a TFT install owns the display, stopping"
            )
            return "stop"
        esp = self.app.controller.get("esphome")
        if esp is None or not hasattr(esp, "draw_stream_frame"):
            self.app.log(
                f"camera stream from {self.entity_id}: no ESPHome draw path, stopping",
                level="WARNING",
            )
            return "stop"
        return "busy" if esp.drawing else "ok"

    def _invalidate_baseline(self) -> bool:
        """Apply pending invalidation before planning or using a delta."""
        failures = self.app.controller["esphome"].draw_failures
        if not self._repaint_pending and failures == self._draw_failures:
            return False
        self._repaint_pending = False
        self._draw_failures = failures
        self.planner.repaint()
        # A pass planned against the picture the panel no longer shows is as stale as a
        # snapshot from before the damage: the epoch is what says so (``_next_pass``).
        self._epoch += 1
        return True

    def _prepare_on_worker(self) -> tuple[str, DeltaPlanner | None]:
        """Decide whether this frame may be drawn, and what to plan it against.

        Returns:
            The verdict (see ``_frame_status``) and, when it is ``"ok"``, the copy of the
            planner the frame is to be planned on - taken here, on the worker, because
            planning runs in the executor and the worker may repaint or replace the
            planner while it does. A pass that is already planned carries its own copy
            (``_plan_ahead``), and copying the models again would be the worker's time.
        """
        status = self._frame_status()
        if status == "ok":
            self._invalidate_baseline()
            if self._ahead is not None and self._ahead.epoch == self._epoch:
                return status, None
            return status, self.planner.clone()
        if status == "idle":
            # Whatever the panel shows when it comes back, the stream's model of it
            # is hours old: the first frame after the wake paints the rectangle whole.
            self._repaint_pending = True
        return status, None

    def _commit_planner(self, planned: PlannedPass) -> None:
        """Make a pass the picture the panel shows, counting what it had to make of it.

        The planner counts its own widened and washed passes, and the pass being committed
        was planned on a copy of the one it replaces: the difference is whether this pass
        widened its band or washed what moved. A pass planned from a copy of a dropped one
        carries that copy's counts, which is why this reads the difference and not the
        total.

        Args:
            planned: The pass the panel accepted.
        """
        before = self.planner.widened
        washed = self.planner.washed
        self.planner = planned.planner
        if self.planner.widened > before:
            self._stats.note_widened()
        if self.planner.washed > washed:
            self._stats.note_washed()

    def _send_on_worker(
        self,
        planned: PlannedPass,
        snapshot_ready: float | None = None,
        on_done: Callable[[bool], None] | None = None,
    ) -> str:
        """Submit a planned pass, committing its picture only on completion.

        Args:
            planned: The pass the planner planned off the worker (``_plan``). Its
                ``planner`` is committed only when the panel confirms the program, and its
                ``reason`` is what the log line names for a whole paint.
            snapshot_ready: When the frame arrived, for the first draw's timing line.
            on_done: Called with the panel's verdict, before the stream commits anything.

        Returns:
            ``"ok"``, ``"busy"``, ``"idle"``, ``"stale"`` or ``"stop"`` (``_frame_status``).
        """
        runs = planned.runs
        status = self._frame_status()
        if status == "idle":
            # The display went dark while this frame was planned: the next one after
            # the wake paints the rectangle whole (``_prepare_on_worker``).
            self._repaint_pending = True
        if status != "ok":
            return status
        if self._invalidate_baseline() and not planned.whole:
            # A page repaint may have landed during planning.
            return "stale"
        if not runs:
            self._stats.note_unchanged()
            self._commit_planner(planned)
            return "ok"

        if planned.reason is not None:
            # The one event a viewer cannot miss: a whole paint sends every cell of
            # the picture again, without a background pass in front of it. Naming
            # the reason is what tells "it redraws every so often" apart from "it
            # repaints when something changed", and "the scene calmed and asked for
            # the picture back" apart from both.
            self.app.log(
                f"camera stream from {self.entity_id}: whole paint "
                f"({planned.reason}), {len(runs)} fills"
            )

        if not self._picture_started and self._on_first_frame is not None:
            # A widget visibility command can repaint the area under it, so it
            # has to precede the fills, not the final acknowledgement.
            self._on_first_frame()
        self._picture_started = True
        submitted_at = monotonic()

        def _complete(ok: bool) -> None:
            if on_done is not None:
                on_done(ok)
            if self._stopped.is_set() or self._current_page() is not self._page:
                return
            if not ok:
                self._stats.note_lost("failed")
                self.repaint()
                return
            self._commit_planner(planned)
            # Where the frame's time went, for the stream's summary line: the same
            # number as the first draw's own line, for every draw after it.
            first = self._stats.note_completed(monotonic() - submitted_at)
            if first and snapshot_ready is not None:
                # The first completed draw is the only one whose timing says
                # anything about the stream: it is the one that put the picture
                # up. The completed count already says so, hence no second flag.
                self.app.log(
                    f"camera stream from {self.entity_id}: first draw complete, "
                    f"start to snapshot {(snapshot_ready - self._started_at) * 1000:.0f} ms, "
                    f"snapshot to submit {(submitted_at - snapshot_ready) * 1000:.0f} ms, "
                    f"submit to completion {(monotonic() - submitted_at) * 1000:.0f} ms "
                    f"({len(runs)} fills)"
                )

        self.app.controller["esphome"].draw_stream_frame(
            runs,
            full=planned.whole,
            # The rectangle a whole paint repaints: its first fill is a span of the
            # picture, not a clear covering the area, so the replay's coverage has
            # to be declared instead of read off that fill.
            covers=self.rect if planned.whole else None,
            external=self.settings.external,
            on_done=_complete,
        )
        return "ok"

    def repaint(self) -> None:
        """Paint the whole rectangle on the next frame (worker).

        The planner's model is only true while the panel shows what this stream
        painted; a page that drew the page's own widgets over the rectangle, or a
        pass the panel did not take whole, leaves it a picture the display no
        longer has. A delta planned against that keeps the ghost for ever, so the
        next frame the stream sends paints the rectangle whole - the same paint
        the first frame of a stream is.

        The request is remembered on the stream, not on the planner: planning runs
        in the executor on a copy of the planner, so a flag set there could be
        overwritten by a frame that was planned before the request was made. The
        epoch is what makes a prefetched snapshot stale: one fetched before this
        point is a picture of a rectangle the panel may no longer show.
        """
        self._epoch += 1
        self._repaint_pending = True

    def repaint_if(self, rect: Rect) -> bool:
        """Ask for a whole paint when another program painted into this rectangle.

        Returns:
            Whether the paint touched this stream's rectangle, so the caller knows
            whether its program wiped part of the picture the planner holds.
        """
        if not self.rect.overlaps(rect):
            return False
        self.repaint()
        return True

    def repaint_for_viewer(self) -> bool:
        """Ask for a whole paint because a viewer has no picture of this rectangle.

        A dashboard card renders the page and needs the fills the panel received;
        the replay cannot describe the area once the stream's oldest fills were
        trimmed (``picture_commands``), so the stream paints it whole and the next
        render carries a picture instead of an empty area.

        Coalesced twice, because a card renders on a schedule and this costs a full
        pass: a request never stacks on one already pending, and no two of them
        land within ``VIEWER_REPAINT_INTERVAL``. Real damage to the rectangle goes
        through ``repaint`` instead, which is neither coalesced nor delayed.

        Returns:
            Whether a paint was requested.
        """
        if self._repaint_pending:
            return False
        now = monotonic()
        if now - self._viewer_repaint_at < VIEWER_REPAINT_INTERVAL:
            return False
        self._viewer_repaint_at = now
        self.repaint()
        return True

    def _current_page(self) -> HAUIPage | None:
        """The loaded page instance; two configured panels can share one HMI id."""
        return _page_of(self.app)

    async def _finish(self) -> None:
        """Tear the stream down once the loop has ended for its own reasons."""
        self._drop_ahead()
        self._drop_prefetch()
        if _STREAMS.get(self.app.name) is self:
            del _STREAMS[self.app.name]
        self._stopped.set()


async def stop_stream(app: NSPanelHAUI) -> bool:
    """Stop the stream running on ``app``, if any.

    Returns:
        Whether a stream was running.
    """
    stream = _STREAMS.get(app.name)
    if stream is None:
        return False
    await stream.async_stop()
    return True


def stream_for(app: NSPanelHAUI) -> CameraStream | None:
    """The stream running on ``app``, if any.

    Every path that acts on a stream goes through ``stop_stream``, which only
    needs the verdict; this answers the question left - which stream, drawing
    what - for a test or a diagnostic run, without either reaching into the
    registry.
    """
    return _STREAMS.get(app.name)


def stream_snapshot(app: NSPanelHAUI) -> dict[str, Any] | None:
    """What the stream on this panel is drawing, or ``None`` with none running.

    The numbers its summary line logs, shaped for readers that are not the log:
    the editor's Diagnostics card asks for them with the rest of a panel's status,
    and a bug report carries the same data. Both look at a live stream they do not
    own, so this is a copy of its totals - best effort, the way ``connection`` and
    ``update`` are - and it never changes what it reads.

    Args:
        app: The panel's app.

    Returns:
        The camera it draws, the rectangle, the rate the page asked for against the
        one it achieved as confirmed draws over the last ``rate_window`` seconds, the
        cell size the display is at against the one the page gave it, what a frame
        costs (``averages``) and every frame it counted (``counters``).
    """
    stream = stream_for(app)
    if stream is None:
        return None
    rect = stream.rect
    age = stream.age
    counters = stream.counters()
    return {
        "entity": stream.entity_id,
        "rect": {"x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h},
        # A page asks for a rate and a cell size; a busy scene is what makes the
        # panel miss the first and coarsen the second. The rate is the draws the
        # panel confirmed in the last ``rate_window`` seconds: an accepted frame may
        # still be painting, and a still one (`unchanged`) paints nothing and must
        # not count as a frame achieved.
        "fps": stream.fps,
        "rate": round(stream.rate, 2),
        "rate_window": round(min(RATE_WINDOW, age), 1),
        "age": round(age, 1),
        "cell": stream.planner.cell,
        "requested_cell": stream.settings.cell,
        # The one extra pass High spends on a still picture: what it would reach, and
        # whether it is still owed, done, or was spent without a finer cell to reach. A
        # picture that stays at three pixels has to be explainable from the card alone.
        "detail_cell": stream.settings.detail_cell,
        "detail": stream.detail_state,
        "band": stream.planner.band,
        **stream.averages(),
        **counters,
    }


def plan_still_frame(frame: bytes, rect: Rect, quality: PictureQuality) -> list[str]:
    """Plan one whole picture of a camera, at a panel's own quality (off the loop).

    A card render has no display to bring up to date: it replays one page once, so the
    picture it carries is the whole rectangle at the cell size of the quality a panel on
    that page would be started with - one pixel a cell coarser only while that does not
    fit the still budget (``STILL_PASS_RUNS``, which has no frame rate to keep). A picture
    that had to coarsen still gets the preset's own refinement (``detail_cell``), painted
    in the same program, because a still has no later frame to sharpen it: the card, the
    preview and the docs screenshots therefore show the picture the panel settles on, not
    a layer of it.

    Pure and synchronous (decoding and planning are CPU), so a caller hands it to an
    executor instead of running it on the event loop.

    Args:
        frame: The camera's snapshot, in its own encoding (JPEG or PNG).
        rect: The page's picture area, in display pixels.
        quality: The panel's picture quality (``image_stream.QUALITY``).

    Returns:
        The ``fill`` instructions that paint the rectangle whole.

    Raises:
        ImageStreamError: When the bytes are not a decodable image, or the picture
            has no pixels. To a caller that means the same thing: this card has no
            picture and leaves the area empty.
    """
    planner = settings_for(quality, rect, cover=True).planner()
    try:
        image = decode_image(frame)
    except ImageProgramError as exc:
        raise ImageStreamError(f"the frame could not be decoded: {exc}") from exc
    return planner.whole(image, refine=True)


def request_camera_picture(
    app: NSPanelHAUI,
    entity_id: str,
    rect: Rect,
    quality: PictureQuality,
    on_done: Callable[[list[str], BaseException | None], None],
) -> None:
    """Draw one snapshot of a camera into ``rect`` and hand the program back (worker).

    A notification can show its camera as a still instead of a stream: the popup
    fetches no frames and owns no stream, it paints the one moment it was opened
    at. Everything is fetched and planned off the worker - a snapshot is a camera
    answering, and a picture is CPU - and ``on_done(runs, error)`` comes back on
    the worker, in order with the rest of the page's work, the way a still
    picture's does (``media_cover.request_cover``).

    Args:
        app: The panel's app.
        entity_id: The camera entity.
        rect: The body area the popup hands its picture.
        quality: The preset to plan it at, the notification's own or its popup
            option's (``image_stream.QUALITY``).
        on_done: Called with the ``fill`` instructions, or with an error when the
            camera did not answer or the picture could not be decoded.
    """
    if app.stopped:
        return
    width, height = snapshot_size(rect)
    app.submit_off_worker(
        partial(_snapshot_runs, app, entity_id, rect, quality, width, height),
        on_done=on_done,
    )


def _snapshot_runs(
    app: NSPanelHAUI,
    entity_id: str,
    rect: Rect,
    quality: PictureQuality,
    width: int,
    height: int,
) -> list[str]:
    """Fetch one frame of a camera and plan it, both off the worker (blocking)."""
    frame = app.run_on_loop(
        app.async_camera_snapshot(entity_id, width=width, height=height),
        timeout=SNAPSHOT_TIMEOUT + 5,
    )
    return plan_still_frame(frame, rect, quality)


async def stop_all_streams() -> None:
    """Stop every stream, for an integration unload."""
    for stream in list(_STREAMS.values()):
        await stream.async_stop()
    # The snapshots belong to the streams that asked for them: an integration
    # that is going away must not leave a camera's frames in a module global.
    _SNAPSHOTS.clear()


def _drop_draw_in_flight(app: NSPanelHAUI) -> None:
    """Drop a camera pass the panel is still painting (worker).

    A pass is seconds of bands, and both ways a stream ends or is replaced leave
    one behind: the page hands the rectangle over (an enlarged frame whose page
    took its buttons back is the case users see), or the stream simply stops - the
    service, a page that goes away. Left alone, that pass keeps painting the
    picture of an area nobody owns, and the stream that takes the rectangle over
    cannot send a frame until the display says it is free
    (``CameraStream._frame_status``).

    So the rest of the pass is dropped on the worker, next to the code that owns
    the display state: what is already on the wire finishes, and the first frame
    of the new rectangle follows it instead of waiting for a whole picture nobody
    wants.
    """
    controller = app.controller.get("esphome")
    if controller is not None and controller.cancel_stream_draw():
        app.log("camera stream: the pass in flight is dropped, its picture area is gone")


def start_page_stream(
    app: NSPanelHAUI,
    *,
    entity_id: str,
    rect: Rect,
    quality: PictureQuality,
    on_first_frame: Callable[[], None] | None = None,
) -> None:
    """Show a camera on the panel's current page, replacing any other stream.

    Called from the app's worker (a page hands over its picture area while it is
    being shown), so the start is scheduled on the event loop as one step: it
    must not interleave with a service call. ``CameraStream.async_start`` stops
    the stream it replaces, so the replacement is that one step, not a stop this
    function also has to make. Nothing here waits for the loop, and nothing here
    touches the display - the loop reaches back into the worker for every
    command.

    A stream that already draws the same picture is left alone - its settings are
    this call's settings, and its planner holds the picture the panel is showing,
    so replacing it would repaint a whole frame the panel already has. A page
    render therefore costs nothing once the picture is up.

    Anything else is a new picture, so the pass the old one still has on its way
    to the panel is dropped here rather than left to paint the layout that
    replaced it (``_drop_draw_in_flight``).

    Args:
        app: The panel to draw on.
        entity_id: The camera entity to draw.
        rect: The page's picture area, in display pixels.
        quality: What the page's quality setting means - the density of the
            picture, its run budgets and its rate (``image_stream.QUALITY``).
        on_first_frame: Run on the worker once the panel shows a frame.
    """
    # The page hands over an area, not a presentation, so the two things its
    # picture is are settled here. Every frame is cropped to the area: a camera's
    # 16:9 image letterboxed into the portrait text area would use a third of it
    # and show the rest as bands.
    settings = settings_for(quality, rect, cover=True, progressive=True, external=False)
    running = _STREAMS.get(app.name)
    if (
        running is not None
        and running._page is _page_of(app)
        and (running.entity_id, running.settings) == (entity_id, settings)
    ):
        # A page that is being set again stops before it starts; both run in this
        # worker turn, and the stop it asked for is scheduled for the next. Taking
        # it back here is what keeps the picture: the stop would otherwise land on
        # the stream this start just decided to keep.
        running.cancel_stop()
        return

    # A picture this panel was showing is being taken away: whatever of it is
    # still on its way to the display is dropped here, on the worker and in this
    # turn, so the new rectangle does not wait for it (``_drop_draw_in_flight``).
    _drop_draw_in_flight(app)
    wanted = CameraStream(
        app.hass, app, entity_id=entity_id, settings=settings, on_first_frame=on_first_frame
    )

    async def _replace() -> None:
        await wanted.async_start()
        app.log(
            f"camera page: {entity_id} into {rect.w}x{rect.h} at "
            f"({rect.x}, {rect.y}), {settings.fps:.1f} fps, "
            f"cell {settings.cell} px, {settings.max_runs} fills a pass"
        )

    _schedule(app, _replace)


async def _apply_stop(app: NSPanelHAUI, stream: CameraStream) -> None:
    """Stop a stream whose stop was requested and not withdrawn since.

    The request and its withdrawal both happen in one worker turn, and this runs
    on the event loop after that turn: a stream that a re-panel kept has already
    cleared the flag, and stopping it would freeze a picture nobody dropped.
    """
    if not stream._stop_requested:
        return
    stream.cancel_stop()
    if _STREAMS.get(app.name) is not stream:
        return
    await stream.async_stop()


def stop_page_stream(app: NSPanelHAUI) -> None:
    """Ask the stream a page started to end; called from the worker.

    The stop is a request until the loop acts on it, so the page that is set
    again in the same worker turn keeps its stream (``CameraStream.request_stop``).
    """
    stream = _STREAMS.get(app.name)
    if stream is None:
        return
    stream.request_stop()
    _schedule(app, lambda: _apply_stop(app, stream))


def repaint_page_stream(app: NSPanelHAUI, *, for_viewer: bool = False) -> None:
    """Ask the stream on ``app`` to paint its whole picture again (worker).

    For the page that owns the rectangle: a render puts the page's own widgets
    where the picture was, so replaying the frame the page remembers would paint a
    stale picture through a second path the stream's model knows nothing about.
    The stream paints the rectangle whole instead, and stays the only thing that
    draws there (``DeltaPlanner.repaint``).

    Args:
        app: The panel to ask.
        for_viewer: A viewer has no picture rather than the page having damaged
            one, so the request is coalesced (``CameraStream.repaint_for_viewer``).
    """
    stream = _STREAMS.get(app.name)
    if stream is None:
        return
    if for_viewer:
        stream.repaint_for_viewer()
    else:
        stream.repaint()


def repaint_rect(app: NSPanelHAUI, rect: Rect) -> None:
    """Tell the stream on ``app`` that another program painted into ``rect``.

    One owner per rectangle: a service image or a page's own draw that lands in
    the camera's area leaves the planner's model of the display wrong, and every
    delta after it would keep the ghost. Only a stream whose rectangle the paint
    overlaps is asked to repaint (``CameraStream.repaint_if``).
    """
    stream = _STREAMS.get(app.name)
    if stream is not None:
        stream.repaint_if(rect)


def _schedule(app: NSPanelHAUI, work: Callable[[], Any]) -> None:
    """Run ``work`` on the event loop as a task, from the worker or from the loop."""
    hass = app.hass
    try:
        hass.loop.call_soon_threadsafe(lambda: hass.async_create_task(work()))
    except RuntimeError:  # the loop is closed: the integration is going away
        app.log("camera page: the event loop is closed, nothing scheduled")

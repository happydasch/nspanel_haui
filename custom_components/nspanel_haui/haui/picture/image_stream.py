"""Turn camera frames into draw programs the display can take.

The display has no framebuffer and no delta instruction: a program is a sequence of
``fill`` rectangles written straight to the screen, and its time *is* its run count
(``FILLS_PER_SECOND``). Comparing two frames does not work on camera data - sensor
noise and flicker move nearly every cell - so the planner compares each frame with a
model of what it last **painted** and sends only the cells that moved. An idle camera
therefore sends nothing, and a moving subject costs its edges.

A picture is drawn at **one** cell, and every pass after it is a delta at that cell:

* **The picture** (``_arrive``): one coarse layer, so the rectangle is never empty, and
  then the frame itself at the picture's cell. A picture whose own cells do not fit its
  one-time budget (``paint_runs``) is drawn a cell or two coarser - whole, evenly, in the
  frame's own colours. Half a picture at the page's cell and half of it coarser is what a
  viewer reports as broken, so the cell gives way once, for the whole picture, and never
  again. Every pass holds the display for its length, so there are two of them and not a
  ladder of densities - the layer, and the picture.
* **The delta** (``_update``): every cell further than the dead band from the colour the
  panel shows, merged into rectangles of one colour. A frame whose moved cells cost more
  than a pass carries (``max_runs``) widens its band - a step at a time, to
  ``MAX_WIDEN_BAND`` - so the frame is painted whole inside its budget, and no cell is left
  further than that behind it. A frame that still does not fit sends what shows most and
  reports itself unfinished, so the passes after it paint the same frame: one frame is one
  bounded pass, never a long program that holds the display.
* **The wash** (``_wash``): a frame that costs more than a share of its slot
  (``MOTION_SHARE``) at the picture's cell has changed more than the display keeps up with
  there - a subject crossing the room, a camera panning - and what moved is painted at the
  preset's wash cell instead (``PictureQuality.wash_cell``): blocks, in a pass a fraction of
  a second long, so its movement reaches the panel at the rate it happens. The passes after
  it paint the detail of that area back (``_wash_owed``); a preset that names no wash cell
  keeps its density while it moves.
* **The refinement** (``_detail``): a picture that landed coarser than the cell its preset
  names is read again at the cell the preset names, in a frame that is merely calm, and the
  cells the coarser picture got wrong by more than ``DETAIL_BAND`` are painted - once per
  picture, and only when the refinement's own budget can pay for them. It is the same
  frame, so the calm frame's own updates are in it; a picture whose detail costs more than
  that budget keeps the cell it landed on.

A refinement that costs more than ``BAND_RUNS`` - a second of the display's time - is laid
down **a band at a time**: one pass paints as much of it as a frame's own second carries
and the passes after it continue, and a band is only spent on a frame that is calm, so what
moved goes out first (``_band_step``). No pass holds the display for longer than a frame's
own second - a still scene reaches its density a little slower, a moving one is never left
waiting for it.

Every span is a rectangle of cells that all carry **one** colour of the frame, so the
panel shows the frame itself reduced to the cell - never a colour the frame does not
have there. Merging neighbours that merely look alike is the cheaper answer and the one
a viewer reports as artefacts: the cells stay within the tolerance while the steps
between them do not. Colour is never traded for fills, only the cell is.

The model is valid only while the panel still shows the stream's picture: ``repaint``
paints the rectangle whole again after another program touched the area, a pass was
dropped, or the display was dark.

``plan`` is pure and synchronous - the caller decodes the frame and runs it off the
worker, which is what lets a frame be planned while the panel paints the one before it.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Final

from PIL import Image

from .cells import CellRect, cell_palette, cover_rectangles, grid_shape, grid_size, span_rect
from .image_program import Rect, cover_image, fill_run, fit_image

#: Per-channel distance a cell must move beyond before it is repainted. Large enough
#: that noise and flicker inside the band cost nothing, small enough to stay invisible
#: on the panel. A frame too large for one pass widens it (``MAX_WIDEN_BAND``).
DEAD_BAND: Final = 24
#: The dead band of the two coarser presets. A bigger cell averages more of the scene,
#: so its colour swings further between frames; the band grows with the cell instead
#: of the picture paying for noise it does not show.
MID_BAND: Final = 28
LOW_BAND: Final = 32
#: How far a delta may widen its band, and in what steps, to paint its frame whole.
#: A frame whose moved cells cost more than a pass carries was cut down to the most
#: visible of them, and the cells left out kept the colour the panel showed until
#: something else repainted the area - which in a stream nothing does. Widening until
#: the frame fits bounds that instead: the pass is one whole frame, and no cell is ever
#: left more than ``MAX_WIDEN_BAND`` behind it. The step is small so a frame fits at the
#: narrowest band that holds it, and the ceiling stays well inside what a display step
#: hides. A frame that already fits never reaches either.
WIDEN_BAND_STEP: Final = 8
MAX_WIDEN_BAND: Final = 48
#: Cell sizes a stream may use, in display pixels. One pixel is the display's own
#: resolution, so a smooth scene - a sky, a wall, a ramp - can land there; a photograph
#: costs about one fill per pixel of it, so the picture's own budget
#: (``PictureQuality.paint_runs``) decides how fine a frame is really drawn.
MIN_CELL_PX: Final = 1
MAX_CELL_PX: Final = 24
#: The cell a stream is aimed at unless a quality pins one.
DEFAULT_CELL_PX: Final = 4
#: Fills the display takes a second. A ``fill`` costs it about a millisecond and a half
#: whatever the rectangle's area, so a program's time is its run count (measured on the
#: reference panel, ``docs/develop/nextion.md``, "Measuring a panel's real draw rate").
FILLS_PER_SECOND: Final = 650
#: Longest a frame's own pass may hold the display, in seconds - the slot between two
#: frames, whatever rate a preset asks for. Everything else about a picture - the layer it
#: arrives in, the picture itself, the one extra detail pass - is a one-time pass with its
#: own budget (``paint_runs``, ``MAX_PAINT_RUNS``) and may be several times this.
FRAME_SECONDS: Final = 1.0
#: Runs a frame's pass may cost, whatever rate a preset asks for: ``FRAME_SECONDS`` at the
#: display's rate. ``slot_runs`` never returns more and the planner refuses a budget above
#: it, so a frame can never ask for a pass longer than that second - a slower frame rate
#: buys a shorter interval, never a longer pass.
MIN_FRAME_RUNS: Final = 40
MAX_FRAME_RUNS: Final = round(FRAME_SECONDS * FILLS_PER_SECOND)
#: Runs a whole picture may cost. It is painted once, in front of a panel that has
#: nothing else to show, so it may spend tens of seconds on its density - but not a
#: minute: past this the picture is drawn a cell coarser instead. It is also the ceiling of
#: the one refinement, which costs the picture's detail rather than the picture
#: (``DETAIL_BAND``): a picture that landed at three pixels of the camera page's rectangle
#: owes about a thousand fills at two, and one whose detail would cost more than this keeps
#: the cell it landed on.
MAX_PAINT_RUNS: Final = int(40 * FILLS_PER_SECOND)
#: The whole-picture budget of a stream that was not given one - the default quality's.
FIRST_PAINT_RUNS: Final = 2600
#: Runs one band of a refinement may carry: one second of the display's time, the bound a
#: frame's own pass has. A refinement is a one-time pass over a still picture, but a pass
#: holds the display for its length, so one program of every cell it wants is seconds of a
#: panel showing nothing else, of a camera that has moved on for the whole of it. A band is
#: as many of the refinement's spans as that second carries (``_band_pass``).
BAND_RUNS: Final = MAX_FRAME_RUNS
#: Passes a picture being laid down may be kept waiting by a moving scene before it takes
#: its next band anyway. A band is spent on a calm frame, so a subject in motion is painted
#: first and the picture's density follows it - but a camera that never goes quiet must
#: still be finished, and one band every this many passes converges on it.
BAND_STARVE: Final = 8
#: Frames a second a stream may ask for; a small rectangle is much cheaper than a full
#: page, and the loop drops a frame the panel cannot draw.
MIN_FPS: Final = 0.1
MAX_FPS: Final = 10.0
#: The cell the picture arrives at before its own: **one** coarse layer, so the rectangle
#: shows the scene within a fraction of a second. Every pass holds the display for its
#: length, so there is one of these and not a ladder - the layer costs 0.1-0.3 s, and the
#: pass after it is the picture. Finer than this and the wash is a picture of its own,
#: painted over a slot the frame that follows it was owed; coarser and a viewer reads the
#: blocks as the stream's resolution. A picture already coarser than this is drawn in one
#: pass.
STARTUP_CELLS: Final = (16,)
#: Runs the coarse layer may cost. It is a wash of the picture, on a panel that has nothing
#: else to paint: a layer whose own cells cost more than this is drawn coarser rather than
#: over a longer program.
ARRIVAL_RUNS: Final = 1200
#: Passes one frame may take before the caller is better off with a newer one. A frame
#: that changed everywhere needs several bounded passes, and every one of them shows a
#: picture the camera has moved on from; after this many the pass stops reporting itself
#: unfinished. What it could not paint is still missing from the model, so the delta of
#: the next frame carries it.
MAX_CHAINED_PASSES: Final = 3
#: How much of a pass a frame's update may cost and still let a refinement pass take its
#: place: a quarter of the slot. A live camera almost never sends a perfectly empty frame -
#: a few cells of sensor noise move every second - so waiting for one is waiting for ever,
#: and the picture stays coarse. A refinement pass paints the frame it replaces whole, so a
#: calm frame's updates are not lost: they are in it. A frame that needs its slot is a
#: moving scene, which keeps it.
DETAIL_CALM_SHARE: Final = 4
#: How far a cell of the finer picture may be from the colour the panel shows for it and
#: still be left alone (``_detail``). A refinement paints the detail the picture's own cell
#: could not show, not the picture again: a cell within this distance of the block behind it
#: is that same colour one cell larger, and a fill spent on it is a fill the panel spends
#: holding a still picture. A third of the narrowest dead band, so the cells left out stay
#: well under the step a viewer reads as an edge - every cell the refinement paints is the
#: finer picture's own colour and every cell it leaves is one the coarser picture already
#: showed, so nothing on the panel gets worse, and a photograph's detail costs a fifth to a
#: quarter of the fills the whole picture at that cell would.
DETAIL_BAND: Final = 8
#: Share of a frame's slot a pass at the picture's cell may cost and still be painted at
#: it. A frame that costs more changed more than the display keeps up with at that density:
#: what moved goes out at the preset's wash cell instead (``PictureQuality.wash_cell``), a
#: pass a fraction of a second long, and the passes after it paint the detail back. The
#: share is what keeps a *moving* frame out of a pass it can only just afford - a subject
#: that spends the whole slot is a second per position - while a still picture's few moved
#: cells, and a drift the wider band hides, are planned sharp either way.
MOTION_SHARE: Final = 2
#: Why a program paints its rectangle whole (``PlannedPass.reason``).
WHOLE_FIRST_FRAME: Final = "the first frame"
WHOLE_LAYER: Final = "a coarse layer of the picture"
WHOLE_REPAIR: Final = "the rectangle may no longer show the picture"
#: Runs a whole picture may carry when the browser paints it rather than the panel - a
#: card, a preview, a docs screenshot. It has no frame rate to keep, and ten seconds'
#: worth of fills is what a photograph needs to stay at three or four pixels.
STILL_PASS_RUNS: Final = 6500
#: The 8-bit value of each step of an RGB565 channel, for ``_distance``: 565 packs 5 bits
#: of red and blue and 6 of green, and comparing colours in those units would weight
#: green twice as heavily as the display does.
_R5: Final = tuple((step * 255) // 31 for step in range(32))
_G6: Final = tuple((step * 255) // 63 for step in range(64))
_B5: Final = _R5


def slot_runs(fps: float) -> int:
    """Runs a frame's pass may cost when a stream draws ``fps`` frames a second.

    A pass holds the display for its run count, so a budget above the slot between two
    frames makes a stream fall behind its own rate: the picture would then change once
    every few seconds, which is the difference between a camera view and a slideshow.
    The slot is capped at ``MAX_FRAME_RUNS``, one second of the display's time, so a slow
    rate never buys a longer pass - and a delta, which is the only pass this bounds, is
    never more than that second either way.

    Args:
        fps: Frames a second the stream aims for.

    Returns:
        The runs a frame's pass may cost at that rate, at most ``MAX_FRAME_RUNS``.
    """
    return max(MIN_FRAME_RUNS, min(MAX_FRAME_RUNS, round(FILLS_PER_SECOND / fps)))


@dataclass(frozen=True, slots=True)
class PictureQuality:
    """A panel's picture density and the work limits that follow from it.

    Attributes:
        cell: Cell size in display pixels the picture is aimed at - the display's own pixel
            at High. A frame whose own cells do not fit ``paint_runs`` is drawn whole a
            cell or two coarser.
        fps: Frames a second the stream aims for.
        max_runs: Runs a frame's pass may cost (``slot_runs``), at most one second of fills.
        paint_runs: Runs the whole picture may cost - once per stream, and again after a
            repair. It is the pass a viewer watches the picture arrive in, so it buys
            density rather than a rate.
        detail_cell: The cell a quiet picture is refined to - the finest cell the preset is
            worth, and the cell the picture is drawn at when there is time for it. ``None``
            for a preset that never refines. It is needless when the picture landed there
            already.
        detail_runs: Runs the refinement may cost. It happens in a quiet frame and only when
            nothing moved, so it buys the detail the picture's own cell had to give up; a
            picture whose detail costs more than this keeps the cell it landed on.
        wash_cell: The cell a frame that costs more than a share of its slot is painted at
            (``MOTION_SHARE``) - the blocks a moving area is shown in until the passes after
            it paint the detail back, or ``None`` for a preset that keeps its density while
            it moves.
        band: Per-channel dead band before a cell is repainted. A coarser cell covers
            more of the scene, so its colour moves further between frames; the band is
            what keeps that movement off the display.
    """

    cell: int
    fps: float
    max_runs: int
    paint_runs: int = FIRST_PAINT_RUNS
    detail_cell: int | None = None
    detail_runs: int = MAX_PAINT_RUNS
    wash_cell: int | None = None
    band: int = DEAD_BAND


#: The three quality presets; work limits, not throughput guarantees. High aims at the
#: display's own pixel (``MIN_CELL_PX``), so a smooth scene lands there and the picture is the
#: crispest the panel draws; the coarser presets trade that density for frames and widen the
#: band with it. Every preset's cell is a target, not a promise: a frame whose own cells do
#: not fit ``paint_runs`` is drawn whole one or two cells coarser - and a quiet frame then
#: takes the picture back to the cell the preset names (``detail_cell``).
QUALITY: dict[str, PictureQuality] = {
    "high": PictureQuality(
        cell=MIN_CELL_PX,
        fps=1.0,
        max_runs=slot_runs(1.0),
        paint_runs=10 * FILLS_PER_SECOND,
        # A photograph cannot be drawn at two pixels within its one-time budget, and three
        # is what a still one is worth. When the scene has gone quiet, High spends one more
        # pass on it: the same picture whole, at two pixels.
        detail_cell=2,
        # A pass at one or two pixels is a second of the display's time for a moving
        # subject, which is a slideshow. What moves is shown in 8-pixel blocks instead - a
        # twentieth of those fills - and sharpened back once it stops.
        wash_cell=8,
    ),
    "mid": PictureQuality(
        cell=3,
        fps=3.0,
        max_runs=slot_runs(3.0),
        paint_runs=4 * FILLS_PER_SECOND,
        band=MID_BAND,
        # The cell this preset names: a busy frame lands a cell or two coarser than three
        # pixels, and a quiet one gets that density back instead of keeping it for the
        # rest of the stream.
        detail_cell=3,
        wash_cell=8,
    ),
    "low": PictureQuality(
        cell=6,
        fps=6.0,
        max_runs=slot_runs(6.0),
        paint_runs=3 * FILLS_PER_SECOND,
        band=LOW_BAND,
        detail_cell=6,
    ),
}
#: The quality a panel uses when it has none stored.
DEFAULT_QUALITY: Final = "mid"


def _ladder(cell: int) -> tuple[int, ...]:
    """The cells a picture arrives in, coarse to fine, ending at the picture's own.

    Args:
        cell: The cell the picture is drawn at.

    Returns:
        Each of ``STARTUP_CELLS`` that is coarser than ``cell``, then ``cell`` - so the
        last layer *is* the picture, and no layer ever lands on one already denser.
    """
    return (*[step for step in STARTUP_CELLS if step > cell], cell)


def _wash_cells(cell: int, wash_cell: int) -> tuple[int, ...]:
    """The cells a moving frame is washed at, finest first.

    A wash is a whole block of the picture's own grid, so its cell is a multiple of the
    picture's: each block is an exact square of cells, and the model a wash leaves behind
    (``_washed``) is the block's colour over exactly those cells. Twice the picture's cell
    is the floor - a wash that is not coarser than the picture would spend a pass to paint
    what the delta already paints - and ``MAX_CELL_PX`` the ceiling.

    Args:
        cell: The cell the picture is drawn at.
        wash_cell: The finest cell the preset washes at (``PictureQuality.wash_cell``).

    Returns:
        The cells a wash may be painted at, coarsest last; empty when a picture this
        coarse has no coarser block to give.
    """
    step = max(2, -(-wash_cell // cell))
    cells = []
    block = cell * step
    while block <= MAX_CELL_PX:
        cells.append(block)
        block *= 2
    return tuple(cells)


class ImageStreamError(ValueError):
    """A stream frame could not be planned."""


@dataclass(slots=True)
class _Span:
    """A rectangle of one colour of the frame, in cells, grown as rows repeat it."""

    cover: CellRect
    rgb565: int
    #: How far the colour it paints is from what the panel shows there, in 8-bit steps -
    #: what orders the spans when a pass cannot carry all of them.
    weight: int = 0

    def run(self, rect: Rect, cell: int) -> str:
        """This span as the display instruction that paints it, in display pixels.

        Where the span sits on the display is ``cells.span_rect``: the grid was reduced
        from exactly those pixels, so the span is painted there and not at a nominal
        grid position, clipped at the rectangle's edge.

        Args:
            rect: The rectangle being painted, in display pixels.
            cell: Cell size the span's grid was reduced at.
        """
        return fill_run(*span_rect(rect, cell, self.cover), self.rgb565)


@dataclass(frozen=True, slots=True)
class PlannedPass:
    """One program, and what it leaves the display showing.

    The planner's whole answer to a frame. A caller that had to read the planner before
    and after the call - was that a whole paint, did it finish - reads one object
    instead, and the planner's own state stays its own.

    Attributes:
        runs: The ``fill`` instructions, top to bottom. An empty program means the panel
            already shows the frame and nothing should be sent.
        planner: The planner state the program leaves on the display. Commit it only when
            the panel confirmed the program: a dropped pass must not advance the picture
            the next delta is compared against.
        reason: Why the program paints the rectangle whole (one of the ``WHOLE_*``
            constants), or ``None`` when it is a delta.
        converging: Whether the program left the picture unfinished, so the caller
            continues with the same frame instead of fetching another one.
    """

    runs: list[str]
    planner: DeltaPlanner
    reason: str | None = None
    converging: bool = False

    @property
    def whole(self) -> bool:
        """Whether the program paints the rectangle whole (``reason`` says why)."""
        return self.reason is not None


class DeltaPlanner:
    """Plan the runs that bring the panel from what it shows to the newest frame.

    One planner per streamed rectangle. What it keeps is a model of the display, so the
    caller must send every program it returns and paint nothing else into the same
    rectangle.

    A picture is drawn whole in the cell its budget affords - a coarse layer first, so the
    area is never empty - and every pass after it sends the cells that moved. A delta is
    bounded by ``slot_runs``, whose ceiling is one second of the display's time
    (``MAX_FRAME_RUNS``), and it spends that budget on one whole frame by widening its band
    rather than on part of a frame; what a frame carries that way is sharpened by the passes
    that follow it, from the same frame.

    Attributes:
        cell: Cell size in display pixels the picture is drawn at - the page's own
            density, or the finest its one-time budget could afford.
        paint_runs: Runs the whole picture may cost.
        detail_cell: The cell the extra detail pass aims at, or ``None``.
        detail_runs: Runs that extra pass may cost.
        runs: Runs the last program carried.
        frames: Programs returned so far, empty ones included.
        widened: Deltas that had to widen their band to fit their frame in one pass.
        washed: Passes that painted what moved in wash blocks instead of in the picture's
            cells.
        converging: Whether the last program left the picture unfinished, so the caller
            continues with the same frame instead of fetching another one.
    """

    def __init__(
        self,
        rect: Rect,
        *,
        cell: int = DEFAULT_CELL_PX,
        band: int = DEAD_BAND,
        max_runs: int = slot_runs(3.0),
        paint_runs: int = FIRST_PAINT_RUNS,
        detail_cell: int | None = None,
        detail_runs: int = MAX_PAINT_RUNS,
        wash_cell: int | None = None,
        cover: bool = False,
        progressive: bool = False,
    ) -> None:
        """Start a stream into ``rect``.

        Args:
            rect: The rectangle to paint, in display pixels.
            cell: Cell size the picture is aimed at, clamped to
                ``MIN_CELL_PX``-``MAX_CELL_PX``.
            band: Per-channel dead band before a cell is repainted, 0-255.
            max_runs: Runs a frame's pass may cost; a budget above ``MAX_FRAME_RUNS`` (one
                second of the display's time) is refused.
            paint_runs: Runs the whole picture may cost.
            detail_cell: The cell a quiet picture is refined to, or ``None`` for no
                refinement.
            detail_runs: Runs that refinement may cost.
            wash_cell: The finest cell a moving frame is painted at, or ``None`` for a
                picture that keeps its density while it moves.
            cover: Crop the frame to the rectangle instead of letterboxing it.
            progressive: Arrive in the coarse layer instead of in the picture's own cell in
                one pass.

        Raises:
            ImageStreamError: When a setting is outside its range.
        """
        if not 0 <= band <= 255:
            raise ImageStreamError(f"dead band {band} is outside 0-255")
        if not MIN_FRAME_RUNS <= max_runs <= MAX_FRAME_RUNS:
            raise ImageStreamError(
                f"{max_runs} runs a pass is outside {MIN_FRAME_RUNS}-{MAX_FRAME_RUNS}"
            )
        if not max_runs <= paint_runs <= MAX_PAINT_RUNS:
            raise ImageStreamError(
                f"{paint_runs} runs a picture is outside {max_runs}-{MAX_PAINT_RUNS}"
            )
        if detail_cell is not None and not MIN_CELL_PX <= detail_cell <= MAX_CELL_PX:
            raise ImageStreamError(
                f"detail cell {detail_cell} is outside {MIN_CELL_PX}-{MAX_CELL_PX}"
            )
        if wash_cell is not None and not MIN_CELL_PX <= wash_cell <= MAX_CELL_PX:
            raise ImageStreamError(f"wash cell {wash_cell} is outside {MIN_CELL_PX}-{MAX_CELL_PX}")
        if not 0 <= detail_runs <= MAX_PAINT_RUNS:
            raise ImageStreamError(f"{detail_runs} runs of detail is outside 0-{MAX_PAINT_RUNS}")
        self.rect = rect
        self.band = band
        self.max_runs = max_runs
        self.paint_runs = paint_runs
        self.detail_cell = detail_cell
        self.detail_runs = detail_runs
        self.wash_cell = wash_cell
        self.cover = cover
        #: The density the picture is drawn at: the page's own, or what its budget bought.
        self.cell = min(MAX_CELL_PX, max(MIN_CELL_PX, cell))
        #: The cells the picture arrives in, coarse to fine; the last is ``cell``.
        self._ladder: tuple[int, ...] = _ladder(self.cell)
        #: The layer the next pass paints, and where a repair starts the arrival again.
        self._start = 0 if progressive else len(self._ladder) - 1
        self._step = self._start
        #: The colours the panel shows, one RGB565 per cell of the rectangle.
        self._model: list[list[int]] | None = None
        #: Set when the panel may no longer show the model (``repaint``).
        self._repaint = False
        #: Whether the refinement is over: the picture reached the cell its preset names, or
        #: ``detail_runs`` cannot afford a cell finer than the one it landed on. Once per
        #: stream rather than once per picture: a repair is a panel that lost the picture,
        #: and a stream that re-spent half a minute of fills on every repair a viewer asked
        #: for would never be idle - so a repair that lands coarse keeps the density it
        #: arrived in.
        self._detailed = False
        #: Whether the last program left the picture unfinished.
        self._converging = False
        #: Cells-row of the rectangle the picture being laid down has reached, or 0 when no
        #: picture is owed: a whole paint that costs more than a band is painted a band at
        #: a time, and this is where the next one starts (``_band_step``).
        self._band = 0
        #: Passes the band queue has been kept waiting by a moving scene (``BAND_STARVE``).
        self._band_waited = 0
        #: Whether the last pass had nothing left to do (``settled``).
        self._settled = False
        #: The frame before the last one, at the finest wash cell - the motion between two
        #: frames is what a wash answers (``_observe``), and what a preset with no wash
        #: cell never asks for.
        self._previous: list[list[int]] | None = None
        #: The pixels that changed between the last two frames, in display pixels.
        self._motion: list[Rect] = []
        #: Whether a wash left the picture coarser than the cell it is drawn at: the passes
        #: after it paint that area's detail back (``_wash_owed``).
        self._wash_owed = False
        #: Passes the frame being painted has taken so far (``MAX_CHAINED_PASSES``).
        self._chained = 0
        self.runs = 0
        self.frames = 0
        #: Deltas that had to widen their band to fit their frame (``_fitting_spans``).
        self.widened = 0
        #: Passes that painted what moved in wash blocks instead of in the picture's cells.
        self.washed = 0
        #: Why the last program was a whole paint (one of the ``WHOLE_*`` constants),
        #: ``None`` when it was a delta. Private because it is a *read* of the planner
        #: after the fact: a pass carries it (``PlannedPass.reason``).
        self._reason: str | None = None

    def clone(self) -> DeltaPlanner:
        """A copy to plan one frame on, leaving this planner untouched.

        A frame is planned off the worker while the worker may repaint or replace this
        planner; the worker commits the copy only when the program arrives whole. A row
        copy is enough - the model and the frame before it are the only mutable state.

        Returns:
            An independent planner with the same settings and model.
        """
        other = copy.copy(self)
        other._model = None if self._model is None else [row[:] for row in self._model]
        other._previous = None if self._previous is None else [row[:] for row in self._previous]
        other._motion = list(self._motion)
        return other

    @property
    def painted(self) -> bool:
        """Whether the panel is showing a picture of this stream yet."""
        return self._model is not None

    @property
    def converging(self) -> bool:
        """Whether the last program left the picture unfinished."""
        return self._converging

    @property
    def settled(self) -> bool:
        """Whether the last pass had nothing left to do: the panel shows that frame."""
        return self._settled

    @property
    def detail_done(self) -> bool:
        """Whether the refinement is over: the picture reached its cell, or cannot."""
        return self._detailed

    @property
    def refining(self) -> bool:
        """Whether a refinement is still being laid down, a band at a time.

        ``detail_done`` says the density was decided; this says the picture has the detail
        it was owed. Between the two the panel holds the detail painted so far at the cell
        its preset names and the coarser picture under the rest, which is what a viewer sees
        as the picture sharpening.
        """
        return self._band > 0

    @property
    def layers(self) -> tuple[int, ...]:
        """The cells the picture arrives in, coarse to fine; the last is the picture's."""
        return self._ladder

    def repaint(self) -> None:
        """Paint the rectangle whole on the next frame: the panel may not show it.

        Anything else that painted into the rectangle - a page's own widgets, another
        program, a dropped pass, a display that was dark - invalidates the model, and a
        delta planned against it would keep the ghost of what is gone. The arrival starts
        over: a coarse layer costs a fraction of the picture and puts something back at
        once.
        """
        self._repaint = True
        self._model = None
        self._converging = False
        self._settled = False
        self._chained = 0
        self._step = self._start
        # A picture that was half laid down is gone with the model: the arrival starts over,
        # and its own bands begin where a whole paint begins.
        self._band = 0
        self._band_waited = 0
        # Whatever moved between two frames says nothing about a rectangle the panel no
        # longer shows: the frame after a repair is planned from the picture alone.
        self._previous = None
        self._motion = []
        self._wash_owed = False

    def whole(
        self,
        image: Image.Image,
        *,
        budget: int | None = None,
        refine: bool = False,
    ) -> list[str]:
        """Paint the whole rectangle in one program: what a replayed picture needs.

        A card, a preview or a docs screenshot is painted by the browser rather than by
        the panel, so it has no frame rate to keep and no use for a picture that arrives
        in layers: it takes the rectangle in one program, in the finest cell from the
        page's own that fits ``budget``.

        Args:
            image: The decoded picture, fitted exactly as ``show_image`` draws it.
            budget: Runs the program may cost; ``STILL_PASS_RUNS`` when not given.
            refine: Add the preset's refinement (``detail_cell``) in the same program, so
                a picture the one-time budget had to coarsen still reaches the cell the
                preset is worth - the picture a panel settles on, not a layer of it. The
                refinement is dropped when it does not fit ``detail_runs``.

        Returns:
            The ``fill`` instructions, top to bottom.

        Raises:
            ImageStreamError: When the picture has no pixels.
        """
        if image.width < 1 or image.height < 1:
            raise ImageStreamError("the picture has no pixels")
        canvas = self._canvas(image)
        limit = STILL_PASS_RUNS if budget is None else budget
        cell, grid, spans = _fitted_spans(canvas, self.rect, self.cell, limit)
        self.cell = cell
        self._settle()
        runs = self._commit(grid, spans, cell, reason=WHOLE_FIRST_FRAME)
        # A replayed picture is complete: nothing of it is owed to a later pass, so the
        # refinement it is owed belongs to this one.
        self._settled = True
        if refine:
            runs += self._detail_whole(canvas)
        return runs

    def _detail_whole(self, canvas: Image.Image) -> list[str]:
        """Paint the refinement the picture ``whole`` just painted is owed, in that program.

        ``_detail`` lays a refinement down a band at a time over the frames after a quiet
        one, because a stream has to keep painting what moves meanwhile. A replay has no
        next frame, so its refinement goes out whole - and only when it fits
        ``detail_runs``, or the picture keeps the cell it landed on.

        Args:
            canvas: The frame, fitted to the rectangle.

        Returns:
            The refinement's ``fill`` instructions, ``[]`` when there is none to paint.
        """
        model = self._model
        if self.detail_cell is None or model is None or self.cell <= self.detail_cell:
            # The picture landed on the cell its preset names: there is nothing to add.
            return []
        cell = max(MIN_CELL_PX, min(self.cell - 1, self.detail_cell))
        grid = _grid(canvas, self.rect, cell)
        shown = _rescaled(model, self.rect, self.cell, cell)
        spans = _merged(grid, shown, DETAIL_BAND)
        if len(spans) > self.detail_runs:
            return []
        self.cell = cell
        self._model = _painted_after(shown, spans)
        self._settle()
        self._detailed = True
        self._wash_owed = False
        self._band = 0
        self._band_waited = 0
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, cell) for span in spans]

    def plan(self, image: Image.Image) -> PlannedPass:
        """The pass that shows ``image``, and the model updated to it.

        Args:
            image: The decoded frame, fitted exactly as ``show_image`` would draw it
                (``cover`` crops instead of letterboxing).

        Returns:
            The pass: its ``fill`` instructions, the planner state it leaves on the
            display, and whether it painted the rectangle whole. An empty program means
            the panel already shows this frame and nothing should be sent.

        Raises:
            ImageStreamError: When the frame has no pixels.
        """
        if image.width < 1 or image.height < 1:
            raise ImageStreamError("the frame has no pixels")
        canvas = self._canvas(image)
        model = self._model
        self._observe(canvas)
        if self._band and model is not None:
            # A refinement is still being laid down: the next band of it, or what moved first.
            runs = self._band_step(canvas, model)
        elif self._repaint or model is None or self._step < len(self._ladder):
            runs = self._arrive(canvas)
        else:
            runs = self._update(canvas, model)
            if (
                self._detail_owed
                and not self._wash_owed
                and len(runs) * DETAIL_CALM_SHARE <= self.max_runs
            ):
                # The picture is calm: this frame's few updates are worth less than the
                # detail the panel is missing - and the refinement paints this very frame,
                # so none of them is lost. A frame that needs its slot keeps it instead, and
                # so does a wash: blocks are what the panel shows until they are painted
                # back, and a refinement over them would leave the model ahead of the panel.
                refined = self._detail(canvas)
                if refined is not None:
                    runs = refined
        return PlannedPass(
            runs=runs,
            planner=self,
            reason=self._reason,
            converging=self._converging,
        )

    def _observe(self, canvas: Image.Image) -> None:
        """Record what moved between this frame and the one before it.

        A wash answers movement, and the model cannot say what moved: after a wash the
        panel shows blocks that differ from the frame everywhere its detail is, and a delta
        against the model cannot tell that from a subject crossing the room. Two frames can:
        reduced to wash blocks, a still camera's noise averages out to nothing, a drift stays
        inside the band, and a subject leaves two blocks' worth of change.

        Args:
            canvas: The frame, fitted to the rectangle.
        """
        if self.wash_cell is None:
            return
        # One cell for the comparison, whatever the picture's own becomes: a plane of 8-pixel
        # blocks sees the same movement whether the picture is sharpening or landing coarser,
        # and a grid that changed shape with the picture would answer nothing at all.
        cell = self.wash_cell
        frame = _grid(canvas, self.rect, cell)
        previous = self._previous
        if previous is None or grid_size(previous) != grid_size(frame):
            # The first frame of a stream, or one planned after a repair: there is nothing
            # to compare it with.
            self._motion = []
        else:
            self._motion = [
                Rect(*span_rect(self.rect, cell, span.cover))
                for span in _merged(frame, previous, self.band)
            ]
        self._previous = frame

    @property
    def _detail_owed(self) -> bool:
        """Whether this picture is still coarser than the cell its preset names.

        It is owed while the picture is drawn coarser than ``detail_cell`` and the
        refinement has not been given up on. Whether this frame is calm enough to spend a
        pass on is the caller's decision (``DETAIL_CALM_SHARE``).
        """
        return self.detail_cell is not None and not self._detailed and self.cell > self.detail_cell

    def _detail(self, canvas: Image.Image) -> list[str] | None:
        """Add the detail the picture's own cell could not show, at the cell its preset names.

        A busy picture cannot be drawn at the cell its preset names within the time the
        picture may take, so it lands a cell or two coarser and keeps its updates
        affordable. Once nothing is moving, that trade is worth undoing: the same frame read
        at the finer cell, once per picture. High's photograph lands at three pixels and is
        added to at two; Medium and Low get back the cell they name.

        What it sends is the detail, not the picture. A cell of the finer grid is painted
        only where the block the panel shows for it is further off than ``DETAIL_BAND``, so
        a flat sky or a wall costs nothing and the fills go where a viewer sees them: two
        pixels of the camera page's rectangle are 13 700 fills painted whole and about a
        thousand painted this way. Nothing it leaves behind is a guess - a cell it paints
        carries the finer picture's own colour, and a cell it leaves carries the block the
        panel already showed - so no pixel of the result is further from a whole repaint at
        that cell than the coarse picture was, and its mean error against that repaint is a
        half to a fifth of the coarse picture's.

        The cells it does paint are the ones the frame moved in too: a moved cell is
        further off than that band, so the calm frame's own updates are in this pass.

        A refinement that does not fit one pass is laid down a band at a time
        (``BAND_RUNS``), and the frames between two bands paint what moved first
        (``_band_step``).

        Args:
            canvas: The frame, fitted to the rectangle.

        Returns:
            The program, ``[]`` when the finer cell needs nothing painted, or ``None`` when
            the refinement is over without a pass - the picture keeps the cell it has.
        """
        model = self._model
        if self.detail_cell is None or model is None:
            return None
        cell = max(MIN_CELL_PX, min(self.cell - 1, self.detail_cell))
        if cell >= self.cell:
            # Nothing finer is left to aim at, so a quiet frame must not plan it again.
            self._detailed = True
            return None
        grid = _grid(canvas, self.rect, cell)
        # The picture the panel shows, read at the finer cell: every cell of it is a block
        # of the coarser one, and that block is the colour a viewer sees there.
        shown = _rescaled(model, self.rect, self.cell, cell)
        spans = _merged(grid, shown, DETAIL_BAND)
        if len(spans) > self.detail_runs:
            # The picture has more detail than a refinement may spend: it keeps the cell it
            # landed on rather than sharpening half of itself.
            self._detailed = True
            return None
        self.cell = cell
        self._settle()
        # The refinement paints this picture's detail whole at the finer cell, so no wash
        # of it is left owed: it is the pass that sharpens it.
        self._wash_owed = False
        self._detailed = True
        self._model = shown
        if not spans:
            # The coarser picture was already this one, to within the band.
            self._reason = None
            self.runs = 0
            self._settled = True
            return []
        return self._band_pass(canvas, shown, grid=grid, spans=spans)

    def _canvas(self, image: Image.Image) -> Image.Image:
        """``image`` fitted to the rectangle the way the picture is drawn."""
        if self.cover:
            return cover_image(image, self.rect, resample=Image.Resampling.BOX)
        canvas, _colour = fit_image(image, self.rect)
        return canvas

    def _arrive(self, canvas: Image.Image) -> list[str]:
        """Paint the whole rectangle: a layer of the arrival, or the picture itself.

        Nothing of this frame is on the panel - the first frame, or a repair - so every
        pass of the arrival covers the rectangle. The coarse layer puts the scene on the
        screen at once; the pass after it is the picture, in the frame's own cells.

        A pass whose cells do not fit its budget is drawn a cell coarser rather than over
        a longer program. On the last layer that decides the picture's density for the
        rest of the stream (``_fitted``).

        Args:
            canvas: The frame, fitted to the rectangle.

        Returns:
            The program.
        """
        cell = self._ladder[min(self._step, len(self._ladder) - 1)]
        last = cell <= self.cell
        budget = self.paint_runs if last else min(ARRIVAL_RUNS, self.paint_runs)
        cell, grid, spans = _fitted_spans(canvas, self.rect, cell, budget)
        self._step = min(self._step + 1, len(self._ladder))
        if last and cell != self.cell:
            # The picture did not fit its own cell: it is drawn whole one cell coarser,
            # and every delta after it is compared at that density.
            self.cell = cell
            self._settle()
        if self._repaint:
            reason = WHOLE_REPAIR
        elif self.frames == 0:
            reason = WHOLE_FIRST_FRAME
        else:
            reason = WHOLE_LAYER
        runs = self._commit(grid, spans, cell, reason=reason)
        # The layers of a picture follow each other as fast as the panel drains them:
        # there is nothing on the screen worth keeping, so waiting for a frame's slot would
        # leave the rectangle half drawn for seconds.
        self._converging = self._step < len(self._ladder)
        return runs

    def _update(self, canvas: Image.Image, model: list[list[int]]) -> list[str]:
        """One pass: the frame at the picture's cell, or in wash blocks when it is too big.

        Every cell is compared against the colour the panel shows for it, so the picture
        only ever gets truer. A frame that fits the preset band is sent at it, exactly as a
        delta always was. One that does not - a pan, a room filling with light - widens its
        band until it fits (``_fitting_spans``) and is painted whole inside its budget; that
        is what hides a drift no viewer would see.

        What the band cannot carry cheaply is movement, and a moving subject painted in the
        picture's own cells costs the slot: a second per position at High, which is a
        slideshow. So a frame that would still cost more than a share of the slot
        (``MOTION_SHARE``) is painted at the wash cell instead (``_wash``) - blocks, a
        fraction of a second - and the passes after it paint the detail back
        (``_wash_owed``).

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell.

        Returns:
            The program, empty when the panel already shows this frame.
        """
        grid = _grid(canvas, self.rect, self.cell)
        spans = _merged(grid, model, self.band)
        fitted, band = self._fitting_spans(grid, model, spans)
        washed = self._moving(canvas, model, fitted)
        if washed is not None:
            return washed
        if self._wash_owed:
            # The panel is coarse where a wash painted it: the preset band is what sharpens
            # it, cut down to the pass rather than widened, so the band cannot swallow the
            # detail the wash owed.
            self._wash_owed = len(spans) > self.max_runs
            return self._send_update(spans, self.band, model)
        return self._send_update(fitted, band, model)

    def _moving(
        self, canvas: Image.Image, model: list[list[int]], spans: list[_Span]
    ) -> list[str] | None:
        """The wash this frame deserves, or ``None`` for a frame planned at its own cell.

        Movement is what costs a pass its length: a subject crossing the room changes more
        cells than the display keeps up with at the picture's density, and painted there it
        takes the slot - a second per position at High. It is only worth a wash when there
        was movement between the last two frames (``_observe``) *and* the frame at the
        picture's cell costs more than a share of the slot (``MOTION_SHARE``); a frame the
        band could hide is planned sharp, and one with nothing to paint at all is a camera
        poll.

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell.
            spans: What the pass would paint at the band it fits - the preset's, or the
                wider one the frame needed.

        Returns:
            The wash's program, or ``None`` when the frame is not moving enough to need one.
        """
        if not self._motion or len(spans) * MOTION_SHARE <= self.max_runs:
            return None
        return self._wash(canvas, model)

    def _wash(self, canvas: Image.Image, model: list[list[int]]) -> list[str] | None:
        """Paint the blocks that moved, coarse, instead of their cells.

        A wash is what a moving frame costs when its movement is not the pass's whole
        length: a subject crossing the room is a handful of blocks rather than the hundreds
        of cells its edges cover, so it reaches the panel in a fraction of a second and the
        next frame follows at that rate. Only what moved is washed - the rest of the
        rectangle keeps the detail it had - and the blocks are the frame's own colours, so
        nothing the wash paints is a colour the camera did not send.

        The cell is the preset's wash cell, or the coarsest block that carries the movement
        in one pass. When even that cannot, the caller plans the frame as it would have
        without a wash: this returns ``None``.

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell.

        Returns:
            The program, or ``None`` when no wash cell carries it in a pass.
        """
        if self.wash_cell is None:
            return None
        for cell in _wash_cells(self.cell, self.wash_cell):
            touched = _touched(self._motion, self.rect, cell)
            if touched is None:
                continue
            spans = _merged(_grid(canvas, self.rect, cell), mask=touched)
            if 0 < len(spans) <= self.max_runs:
                return self._send_wash(spans, cell, model)
        return None

    def _send_wash(self, spans: list[_Span], cell: int, model: list[list[int]]) -> list[str]:
        """The wash pass for the blocks already found.

        Args:
            spans: The blocks that moved, at the wash cell.
            cell: The wash cell they were reduced at.
            model: The colours the panel shows, one RGB565 per cell of the picture.

        Returns:
            The program, at most one pass long.
        """
        self._model = _washed(model, self.rect, cell, self.cell, spans)
        self._wash_owed = True
        self.washed += 1
        self._reason = None
        self._converging = False
        self._chained = 0
        self._settled = False
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, cell) for span in spans]

    def _send_update(self, spans: list[_Span], band: int, model: list[list[int]]) -> list[str]:
        """The delta pass for the spans already found: one frame, inside its budget.

        Args:
            spans: What moved, at the narrowest band the frame fits at.
            band: The band they were found at - the preset's, or the widened one.
            model: The colours the panel shows, one RGB565 per cell.

        Returns:
            The program, empty when the panel already shows this frame.
        """
        if band > self.band:
            self.widened += 1
        unfinished = len(spans) > self.max_runs
        if unfinished:
            spans = _most_visible(spans, self.max_runs)
        self._chained = self._chained + 1 if unfinished else 0
        self._converging = unfinished and self._chained < MAX_CHAINED_PASSES
        if not spans:
            self._reason = None
            self.frames += 1
            self.runs = 0
            self._converging = False
            self._chained = 0
            # A picture still being laid down is not finished by an empty frame.
            self._settled = not self._band
            return []
        self._settled = False
        self._model = _painted_after(model, spans)
        self._reason = None
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, self.cell) for span in spans]

    def _band_step(self, canvas: Image.Image, model: list[list[int]]) -> list[str]:
        """One pass of a refinement that is still being laid down.

        A band is spent on a frame that is merely calm - the same test that starts the
        refinement (``DETAIL_CALM_SHARE``): a frame that moved is painted first, and the band
        follows on the next one, so the panel is never further behind the camera than the
        pass it is showing. A scene that never goes calm still gets its picture: after
        ``BAND_STARVE`` passes of movement the queue takes the next band anyway.

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell.

        Returns:
            The program: the frame's own updates, or the next band of the refinement.
        """
        grid = _grid(canvas, self.rect, self.cell)
        spans, band = self._fitting_spans(grid, model)
        washed = self._moving(canvas, model, spans)
        if washed is not None:
            return washed
        if len(spans) * DETAIL_CALM_SHARE > self.max_runs and self._band_waited < BAND_STARVE:
            self._band_waited += 1
            return self._send_update(spans, band, model)
        return self._band_pass(canvas, model, grid=grid)

    def _band_pass(
        self,
        canvas: Image.Image,
        model: list[list[int]],
        *,
        grid: list[list[int]] | None = None,
        spans: list[_Span] | None = None,
    ) -> list[str]:
        """Paint the next band of a refinement: as much of it as a frame's pass carries.

        A band is a run budget and not a block of rows: the refinement paints the cells the
        coarser picture got wrong, and those are spread as unevenly as the picture's detail
        is. So the band is cut where ``BAND_RUNS`` fills end - at a span's edge, never
        through one - and the front it leaves (``_band``) is the row the next band starts
        at, which is what makes the picture sharpen downwards instead of in patches.

        The model takes the colours this band paints and keeps the rest: a cell left out is
        within ``DETAIL_BAND`` of the finer picture, so it shows that picture to within what
        a viewer can see, and a delta against it paints what moves in it at the finer cell
        like anywhere else.

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell of the finer grid.
            grid: The frame's own cells at that density, when the caller already has them.
            spans: The cells the refinement owes, when the caller already merged them.

        Returns:
            The program: this band's rectangles.
        """
        if grid is None:
            grid = _grid(canvas, self.rect, self.cell)
        if spans is None:
            spans = _merged(grid, model, DETAIL_BAND)
        rows, _cols = grid_size(grid)
        if len(spans) > BAND_RUNS:
            # Everything still off above this row is in this pass, and a span whose top is
            # above it paints down to its own bottom: the front only ever moves forwards.
            front = max(1, spans[BAND_RUNS].cover.top)
            spans = [span for span in spans if span.cover.top < front]
        else:
            front = rows
        self._model = _painted_after(model, spans)
        self._band = front if front < rows else 0
        self._band_waited = 0
        self._reason = None
        self._repaint = False
        self._converging = False
        self._chained = 0
        self._settled = not self._band
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, self.cell) for span in spans]

    def _fitting_spans(
        self, grid: list[list[int]], model: list[list[int]], spans: list[_Span] | None = None
    ) -> tuple[list[_Span], int]:
        """What moved, at the narrowest band whose spans this pass can carry.

        The preset band is what keeps sensor noise off the display, and a frame that fits
        it is planned at it. A frame that does not would otherwise be cut down to the
        changes that show most, and every cell left out would keep the colour the panel
        shows - for ever, since nothing in a stream repaints the area. Widening the band
        costs accuracy evenly instead: the pass is then the whole frame, no cell is left
        more than the band behind it, and a still picture's noise stays under a band that
        was not widened for it.

        Args:
            grid: The cell colours of the frame.
            model: The colours the panel shows, one RGB565 per cell.
            spans: What moved at the preset band, when the caller already merged it.

        Returns:
            The spans to paint, and the band they were found at - the preset band unless
            the frame needed a wider one. When even ``MAX_WIDEN_BAND`` cannot fit the
            frame, the widest band's spans come back for the caller to truncate: they are
            the fewest and most visible ones a pass can choose between.
        """
        if spans is None:
            spans = _merged(grid, model, self.band)
        if len(spans) <= self.max_runs:
            return spans, self.band
        widest, widest_band = spans, self.band
        for band in range(self.band + WIDEN_BAND_STEP, MAX_WIDEN_BAND + 1, WIDEN_BAND_STEP):
            spans = _merged(grid, model, band)
            if len(spans) <= self.max_runs:
                return spans, band
            widest, widest_band = spans, band
        return widest, widest_band

    def _settle(self) -> None:
        """Draw this picture from now on: nothing of the arrival is still owed."""
        self._ladder = _ladder(self.cell)
        self._step = len(self._ladder)

    def _commit(
        self, grid: list[list[int]], spans: list[_Span], cell: int, *, reason: str
    ) -> list[str]:
        """Record a whole paint of the rectangle, and turn it into runs.

        Args:
            grid: The cell colours of the frame, all of them.
            spans: The rectangles that paint them; together they cover the rectangle.
            cell: The cell they were reduced at - a layer's own, or the picture's.
            reason: Why it is a whole paint.

        Returns:
            The ``fill`` instructions.
        """
        self._reason = reason
        self._repaint = False
        self._model = [row[:] for row in grid]
        self._converging = False
        self._settled = False
        self._chained = 0
        # A whole paint is every cell of the picture at its own density: nothing of a wash
        # is left owed behind it.
        self._wash_owed = False
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, cell) for span in spans]


def _grid(canvas: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """The cell colours the display would show, one RGB565 per cell.

    The reduction is ``haui/picture/cells``' - one ``BOX`` average per cell, the same one
    a still picture is drawn from - so a cell is the frame's own colour there, and the
    picture is drawn from what the frame has rather than from anything this module
    smooths. The quantisation to RGB565 is this module's: the painted model and every
    ``fill`` carry the display's 16-bit colour, and the dead band is measured on it.
    """
    return cell_palette(canvas, grid_shape(rect, cell))


def _rescaled(model: list[list[int]], rect: Rect, coarse: int, fine: int) -> list[list[int]]:
    """``model`` read at a finer cell: the colour the panel shows for each cell of it.

    A refinement compares the frame at a finer cell with what the panel shows there, and
    what the panel shows is a block of the coarser picture - one colour over several cells
    of the finer grid. Reading the block a cell sits in is what keeps that comparison
    honest where the two densities do not divide evenly into each other: the cell's own
    centre pixel is the one the block was averaged over, so the block that covers it is the
    colour a viewer sees there.

    Args:
        model: The colours the panel shows, one RGB565 per cell of the coarser grid.
        rect: The rectangle being painted, in display pixels.
        coarse: Cell size the model was reduced at.
        fine: Cell size to read it at; never coarser than ``coarse``.

    Returns:
        The same picture, one colour per cell of the finer grid.
    """
    rows, cols = grid_shape(rect, fine)
    coarse_rows, coarse_cols = grid_size(model)
    middle = fine // 2
    return [
        [
            model[min(coarse_rows - 1, (row * fine + middle) // coarse)][
                min(coarse_cols - 1, (col * fine + middle) // coarse)
            ]
            for col in range(cols)
        ]
        for row in range(rows)
    ]


def _fitted_spans(
    canvas: Image.Image, rect: Rect, cell: int, budget: int
) -> tuple[int, list[list[int]], list[_Span]]:
    """The frame's own cells at the finest cell from ``cell`` up that fits ``budget``.

    Merging colours that merely look alike is what makes a picture fit - and what turns a
    gradient into flat patches whose edges a viewer sees. A coarser cell is even, and the
    display has one resolution, so a picture gives up a whole cell and never its colours.

    Args:
        canvas: The frame, fitted to the rectangle.
        rect: The rectangle being painted.
        cell: The cell to start at.
        budget: Runs the whole picture may cost.

    Returns:
        The cell it is drawn at, its cells, and the rectangles that paint them.
    """
    while True:
        grid = _grid(canvas, rect, cell)
        spans = _merged(grid)
        if len(spans) <= budget or cell >= MAX_CELL_PX:
            return cell, grid, spans
        cell += 1


def _distance(a: int, b: int) -> int:
    """How far apart two RGB565 colours are on any one channel, in 8-bit steps."""
    return max(
        abs(_R5[(a >> 11) & 0x1F] - _R5[(b >> 11) & 0x1F]),
        abs(_G6[(a >> 5) & 0x3F] - _G6[(b >> 5) & 0x3F]),
        abs(_B5[a & 0x1F] - _B5[b & 0x1F]),
    )


def _most_visible(spans: list[_Span], budget: int) -> list[_Span]:
    """The ``budget`` spans a pass cannot do without, in the order they are painted.

    A pass that cannot carry everything that moved sends the changes a viewer notices: a
    step in colour outranks a wide, faint shift of the area, and the area is the tie-break.
    The rest of the frame follows in the passes after it, planned from the same frame.
    """
    order = sorted(
        range(len(spans)),
        key=lambda at: (spans[at].weight, spans[at].cover.width * spans[at].cover.height),
        reverse=True,
    )
    keep = set(order[:budget])
    return [span for at, span in enumerate(spans) if at in keep]


def _merged(
    grid: list[list[int]],
    painted: list[list[int]] | None = None,
    band: int = 0,
    *,
    mask: list[bytearray] | None = None,
) -> list[_Span]:
    """Merge ``grid`` into rectangles, skipping what ``painted`` already covers.

    The covering is ``cells.cover_rectangles``, the same one a still picture is drawn
    with - a stream frame and a cover must not disagree about how cells become runs.

    A span is only ever a rectangle of cells with **one** colour: the display cannot
    show a step finer than the one the frame has there, and merging cells that merely
    look alike turns a gradient into flat patches whose edges are the artefacts a
    viewer notices. Colour is never traded for fills - the cell is, by the caller.

    ``painted`` is ``None`` for a whole paint. Otherwise only cells farther than ``band``
    from their painted colour are candidates, an unchanged neighbour never joins a span,
    and each span carries the distance it paints over as its weight.

    ``mask`` is the cells a pass is allowed to paint at all, for the one pass that is not
    a comparison: a wash paints the blocks that moved (``_wash``) whatever the panel shows
    under them, because they are the blocks a moving frame has left behind.

    Args:
        grid: The cell colours of the frame.
        painted: What the panel shows, the same grid's shape.
        band: Per-channel distance a cell may be off ``painted`` and still count as
            shown; only used with ``painted``.
        mask: The cells that may be painted, ``1`` for yes; ``None`` for all of them.

    Returns:
        The rectangles, top to bottom and left to right.
    """
    rows, cols = grid_size(grid)
    weights: dict[int, list[int]] = {}

    def weight(row: int, col: int) -> int:
        """How far that cell is from the colour the panel shows there."""
        cached = weights.get(row)
        if cached is None:
            shown = grid[row] if painted is None else painted[row]
            cells = grid[row]
            # Equal cells are the common case - a calm scene, and every cell of it that
            # did not move - and the comparison is a word, where ``_distance`` expands two
            # RGB565 values through three tables.
            cached = [
                0 if shown[at] == cells[at] else _distance(shown[at], cells[at])
                for at in range(cols)
            ]
            weights[row] = cached
        return cached[col]

    def wanted(row: int, col: int) -> bool:
        """Whether that cell has to be painted at all."""
        if mask is not None and not mask[row][col]:
            return False
        return painted is None or weight(row, col) > band

    def same(row: int, col: int, origin_row: int, origin_col: int) -> bool:
        """Whether that cell has the same colour as the span's first cell."""
        return grid[row][col] == grid[origin_row][origin_col]

    return [
        _Span(
            cover,
            grid[cover.top][cover.left],
            0 if painted is None else weight(cover.top, cover.left),
        )
        for cover in cover_rectangles(
            rows,
            cols,
            same=same,
            wanted=None if painted is None and mask is None else wanted,
        )
    ]


def _touched(motion: list[Rect], rect: Rect, cell: int) -> list[bytearray] | None:
    """The cells of a ``cell``-sized grid that any of ``motion`` touches, or ``None``.

    The motion a wash answers is in display pixels, because it was found between two frames
    at the finest wash cell and a coarser wash is that same movement in bigger blocks. A
    block that any moved pixel falls in is a block the frame may have changed.

    Args:
        motion: The pixels that changed between the last two frames.
        rect: The rectangle being painted, in display pixels.
        cell: Cell size the wash would be painted at.

    Returns:
        One ``1`` per cell the movement reaches, or ``None`` when it reaches none of them.
    """
    rows, cols = grid_shape(rect, cell)
    mask = [bytearray(cols) for _ in range(rows)]
    touched = False
    for area in motion:
        top = max(0, (area.y - rect.y) // cell)
        bottom = min(rows, -(-(area.bottom - rect.y) // cell))
        left = max(0, (area.x - rect.x) // cell)
        right = min(cols, -(-(area.right - rect.x) // cell))
        for row in mask[top:bottom]:
            row[left:right] = b"\x01" * max(0, right - left)
            touched = True
    return mask if touched else None


def _washed(
    model: list[list[int]],
    rect: Rect,
    cell: int,
    picture_cell: int,
    spans: list[_Span],
) -> list[list[int]]:
    """``model`` after a wash: the block's colour over every cell of it.

    A wash paints blocks, and the model has to say what the panel shows - the block's
    colour over the cells it covers, and the picture's own cells everywhere else. The wash
    cell is always a multiple of the picture's (``_wash_cells``), so a block is a whole
    number of cells and the two grids cannot disagree about its edge.

    Args:
        model: The colours the panel shows, one RGB565 per cell, updated in place.
        rect: The rectangle being painted, in display pixels.
        cell: The wash cell the spans were reduced at.
        picture_cell: The cell the model is kept at.
        spans: The blocks the wash paints.

    Returns:
        The model, updated.
    """
    rows, cols = grid_size(model)
    block = max(1, cell // picture_cell)
    for span in spans:
        cover = span.cover
        top = cover.top * block
        left = cover.left * block
        bottom = min(rows, top + cover.height * block)
        right = min(cols, left + cover.width * block)
        for row in model[top:bottom]:
            row[left:right] = [span.rgb565] * (right - left)
    return model


def _painted_after(painted: list[list[int]], spans: list[_Span]) -> list[list[int]]:
    """The model the panel shows once ``spans`` are painted.

    Cells no span covers keep the colour they had: they were inside the dead band, so the
    panel still shows that colour, and it - not the frame - is what the next frame is
    compared against.

    Args:
        painted: The model of the panel, updated in place and returned.
        spans: The rectangles the pass paints, in the grid's coordinates.
    """
    for span in spans:
        cover = span.cover
        for row in painted[cover.top : cover.top + cover.height]:
            row[cover.left : cover.left + cover.width] = [span.rgb565] * cover.width
    return painted

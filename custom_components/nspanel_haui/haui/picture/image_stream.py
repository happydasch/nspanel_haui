"""Turn camera frames into draw programs the display can take.

The display has no framebuffer and no delta instruction: a program is a sequence of
``fill`` rectangles written straight to the screen, and its time *is* its run count
(``FILLS_PER_SECOND``). Comparing two frames does not work on camera data - sensor
noise and flicker move nearly every cell - so the planner compares each frame with a
model of what it last **painted** and sends only the cells that moved. An idle camera
therefore sends nothing, and a moving subject costs its edges.

A picture is drawn at **one** cell, and every pass after it is a delta at that cell:

* **The picture** (``_arrive``): whole-area layers, coarse to fine, so the rectangle is
  never empty, and then the frame itself in one pass. A picture whose own cells do not
  fit its one-time budget (``paint_runs``) is drawn a cell or two coarser - whole,
  evenly, in the frame's own colours. Half a picture at the page's cell and half of it
  coarser is what a viewer reports as broken, so the cell gives way once, for the whole
  picture, and never again.
* **The delta** (``_update``): every cell further than the dead band from the colour the
  panel shows, merged into rectangles of one colour. A frame that changed more than a
  pass carries (``max_runs``) sends what shows most and reports itself unfinished, so
  the passes after it paint the same frame: one frame is one bounded pass, never a long
  program that holds the display.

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
#: on the panel.
DEAD_BAND: Final = 24
#: The dead band of the two coarser presets. A bigger cell averages more of the scene,
#: so its colour swings further between frames; the band grows with the cell instead
#: of the picture paying for noise it does not show.
MID_BAND: Final = 28
LOW_BAND: Final = 32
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
#: Runs a pass may cost, whatever rate a preset asks for.
MIN_FRAME_RUNS: Final = 40
MAX_FRAME_RUNS: Final = 2400
#: Runs a whole picture may cost. It is painted once, in front of a panel that has
#: nothing else to show, so it may spend tens of seconds on its density - but not a
#: minute: past this the picture is drawn a cell coarser instead. It is also the ceiling of
#: the one extra detail pass, and it has to be generous: two pixels of the camera page's
#: own rectangle cost 13 700 fills at 320x240 and 15 900 at 296x290, and of the enlarged
#: one up to 19 700 and 23 300 - a ceiling below that is a detail pass that silently gives
#: up and a picture stuck at three pixels.
MAX_PAINT_RUNS: Final = int(40 * FILLS_PER_SECOND)
#: The whole-picture budget of a stream that was not given one - the default quality's.
FIRST_PAINT_RUNS: Final = 2600
#: Frames a second a stream may ask for; a small rectangle is much cheaper than a full
#: page, and the loop drops a frame the panel cannot draw.
MIN_FPS: Final = 0.1
MAX_FPS: Final = 10.0
#: The cells a picture arrives in, coarse to fine, in display pixels. Each layer paints
#: the whole rectangle at its own cell, and the last one is the picture itself, so the
#: panel never holds two densities of a picture at once.
STARTUP_CELLS: Final = (32, 16, 8)
#: Runs one arrival layer may cost. The layers are a preview of the picture, on a panel
#: that has nothing else to paint: a layer whose own cells cost more than this is drawn
#: coarser rather than over a longer program.
ARRIVAL_RUNS: Final = 1200
#: Passes one frame may take before the caller is better off with a newer one. A frame
#: that changed everywhere needs several bounded passes, and every one of them shows a
#: picture the camera has moved on from; after this many the pass stops reporting itself
#: unfinished. What it could not paint is still missing from the model, so the delta of
#: the next frame carries it.
MAX_CHAINED_PASSES: Final = 3
#: How much of a pass a frame's update may cost and still let the extra detail pass take
#: its place: a quarter of the slot. A live camera almost never sends a perfectly empty
#: frame - a few cells of sensor noise move every second - so waiting for one is waiting
#: for ever, and the picture stays coarse. The detail pass paints the frame it replaces
#: whole, so a calm frame's updates are not lost: they are in it. A frame that needs its
#: slot is a moving scene, which keeps it.
DETAIL_CALM_SHARE: Final = 4
#: Why a program paints its rectangle whole (``PlannedPass.reason``).
WHOLE_FIRST_FRAME: Final = "the first frame"
WHOLE_LAYER: Final = "a coarse layer of the picture"
WHOLE_DETAIL: Final = "the extra pass that adds the picture's detail"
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
    """Runs one pass may cost when a stream draws ``fps`` frames a second.

    A pass holds the display for its run count, so a budget above the slot between two
    frames makes a stream fall behind its own rate: the picture would then change once
    every few seconds, which is the difference between a camera view and a slideshow.
    Every pass is bounded by this - a layer, a delta - so no single program is ever a
    long one.

    Args:
        fps: Frames a second the stream aims for.

    Returns:
        The runs a pass may cost at that rate, clamped to what a frame budget may be.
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
        max_runs: Runs one pass may cost (``slot_runs``).
        paint_runs: Runs the whole picture may cost - once per stream, and again after a
            repair. It is the pass a viewer watches the picture arrive in, so it buys
            density rather than a rate.
        detail_cell: The cell one extra pass paints the picture at once the scene has gone
            quiet, or ``None`` for a preset that spends its detail on frames instead. It is
            needless when the picture landed there already, and never coarser than what
            ``detail_runs`` can pay for.
        detail_runs: Runs that extra pass may cost. It happens once per picture and only
            when nothing moved, so it buys the density the first pass had to give up.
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
    band: int = DEAD_BAND


#: The three quality presets; work limits, not throughput guarantees. High aims at the
#: display's own pixel (``MIN_CELL_PX``), so a smooth scene lands there and the picture is the
#: crispest the panel draws; the coarser presets trade that density for frames and widen the
#: band with it. Every preset's cell is a target, not a promise: a frame whose own cells do
#: not fit ``paint_runs`` is drawn whole one or two cells coarser.
QUALITY: dict[str, PictureQuality] = {
    "high": PictureQuality(
        cell=MIN_CELL_PX,
        fps=1.0,
        max_runs=slot_runs(1.0),
        paint_runs=10 * FILLS_PER_SECOND,
        # A photograph cannot be drawn at two pixels within its one-time budget, and three
        # is what a still one is worth. When the scene has gone quiet, High spends one more
        # pass on it: the same picture whole, at two pixels, once.
        detail_cell=2,
    ),
    "mid": PictureQuality(
        cell=3, fps=3.0, max_runs=slot_runs(3.0), paint_runs=4 * FILLS_PER_SECOND, band=MID_BAND
    ),
    "low": PictureQuality(
        cell=6, fps=6.0, max_runs=slot_runs(6.0), paint_runs=3 * FILLS_PER_SECOND, band=LOW_BAND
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

    A picture is drawn whole in the cell its budget affords - coarse layers first, so the
    area is never empty - and every pass after it sends the cells that moved. Every pass
    is bounded (``slot_runs``): what a frame cannot carry is finished by the passes that
    follow it, from the same frame.

    Attributes:
        cell: Cell size in display pixels the picture is drawn at - the page's own
            density, or the finest its one-time budget could afford.
        paint_runs: Runs the whole picture may cost.
        detail_cell: The cell the extra detail pass aims at, or ``None``.
        detail_runs: Runs that extra pass may cost.
        runs: Runs the last program carried.
        frames: Programs returned so far, empty ones included.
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
        cover: bool = False,
        progressive: bool = False,
    ) -> None:
        """Start a stream into ``rect``.

        Args:
            rect: The rectangle to paint, in display pixels.
            cell: Cell size the picture is aimed at, clamped to
                ``MIN_CELL_PX``-``MAX_CELL_PX``.
            band: Per-channel dead band before a cell is repainted, 0-255.
            max_runs: Runs one pass may cost.
            paint_runs: Runs the whole picture may cost.
            detail_cell: The cell one extra whole pass paints a quiet picture at, or
                ``None`` for no extra pass.
            detail_runs: Runs that extra pass may cost.
            cover: Crop the frame to the rectangle instead of letterboxing it.
            progressive: Arrive in the coarse layers instead of in the picture's own cell
                in one pass.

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
        if not 0 <= detail_runs <= MAX_PAINT_RUNS:
            raise ImageStreamError(f"{detail_runs} runs of detail is outside 0-{MAX_PAINT_RUNS}")
        self.rect = rect
        self.band = band
        self.max_runs = max_runs
        self.paint_runs = paint_runs
        self.detail_cell = detail_cell
        self.detail_runs = detail_runs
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
        #: Whether the extra detail pass of this stream was already spent. It is once per
        #: stream rather than once per picture: a repair is a panel that lost the picture,
        #: and a stream that re-spent twenty seconds of detail on every repair a viewer
        #: asked for would never be idle.
        self._detailed = False
        #: Whether the last program left the picture unfinished.
        self._converging = False
        #: Whether the last pass had nothing left to do (``settled``).
        self._settled = False
        #: Passes the frame being painted has taken so far (``MAX_CHAINED_PASSES``).
        self._chained = 0
        self.runs = 0
        self.frames = 0
        #: Why the last program was a whole paint (one of the ``WHOLE_*`` constants),
        #: ``None`` when it was a delta. Private because it is a *read* of the planner
        #: after the fact: a pass carries it (``PlannedPass.reason``).
        self._reason: str | None = None

    def clone(self) -> DeltaPlanner:
        """A copy to plan one frame on, leaving this planner untouched.

        A frame is planned off the worker while the worker may repaint or replace this
        planner; the worker commits the copy only when the program arrives whole. A row
        copy is enough - the model is the only mutable state.

        Returns:
            An independent planner with the same settings and model.
        """
        other = copy.copy(self)
        other._model = None if self._model is None else [row[:] for row in self._model]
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
        """Whether the one extra pass of detail was already spent or given up on."""
        return self._detailed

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

    def whole(self, image: Image.Image, *, budget: int | None = None) -> list[str]:
        """Paint the whole rectangle in one program: what a replayed picture needs.

        A card, a preview or a docs screenshot is painted by the browser rather than by
        the panel, so it has no frame rate to keep and no use for a picture that arrives
        in layers: it takes the rectangle in one program, in the finest cell from the
        page's own that fits ``budget``.

        Args:
            image: The decoded picture, fitted exactly as ``show_image`` draws it.
            budget: Runs the program may cost; ``STILL_PASS_RUNS`` when not given.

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
        # A replayed picture is complete: nothing of it is owed to a later pass.
        self._settled = True
        return runs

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
        if self._repaint or model is None or self._step < len(self._ladder):
            runs = self._arrive(canvas)
        else:
            runs = self._update(canvas, model)
            if self._detail_owed and len(runs) * DETAIL_CALM_SHARE <= self.max_runs:
                # The picture is calm: this frame's few updates are worth less than one
                # whole pass at the finer cell - and that pass paints this very frame, so
                # none of them is lost. A frame that needs its slot keeps it instead.
                runs = self._detail(canvas) or runs
        return PlannedPass(
            runs=runs,
            planner=self,
            reason=self._reason,
            converging=self._converging,
        )

    @property
    def _detail_owed(self) -> bool:
        """Whether this picture still has its one extra pass of detail in it.

        It is owed when the preset names a finer cell than the picture landed on and this
        picture has not spent it yet. Whether this frame is calm enough to spend it on is
        the caller's decision (``DETAIL_CALM_SHARE``).
        """
        return self.detail_cell is not None and not self._detailed and self.cell > self.detail_cell

    def _detail(self, canvas: Image.Image) -> list[str]:
        """Paint the quiet picture whole again, at the finest cell detail can afford.

        A photograph cannot be drawn at two pixels within the time the picture may take, so
        the picture lands at three and keeps its updates affordable. Once nothing has moved,
        that trade is worth undoing: the same picture, whole, at the finest cell
        ``detail_runs`` pays for - one pass, once per picture, in front of a panel that is
        not waiting for anything.

        Whole, and not patched: a picture that mixes two densities reads as blocks with hard
        edges, which is worse than the coarser density it started at. A pass that cannot
        even reach the next cell finer is not sent at all, and the picture stays as it is.

        Args:
            canvas: The frame, fitted to the rectangle.

        Returns:
            The program, empty when the density cannot be improved.
        """
        self._detailed = True
        target = min(self.cell - 1, self.detail_cell) if self.detail_cell is not None else self.cell
        cell, grid, spans = _fitted_spans(
            canvas, self.rect, max(MIN_CELL_PX, target), self.detail_runs
        )
        if cell >= self.cell:
            return []
        self.cell = cell
        self._settle()
        runs = self._commit(grid, spans, cell, reason=WHOLE_DETAIL)
        # The extra pass finished the picture: nothing of it is owed to a later one.
        self._settled = True
        return runs

    def _canvas(self, image: Image.Image) -> Image.Image:
        """``image`` fitted to the rectangle the way the picture is drawn."""
        if self.cover:
            return cover_image(image, self.rect, resample=Image.Resampling.BOX)
        canvas, _colour = fit_image(image, self.rect)
        return canvas

    def _arrive(self, canvas: Image.Image) -> list[str]:
        """Paint the whole rectangle: a layer of the arrival, or the picture itself.

        Nothing of this frame is on the panel - the first frame, or a repair - so every
        pass of the arrival covers the rectangle. The coarse layers put the scene on the
        screen at once; the last one is the picture, in the frame's own cells.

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
        """One pass: what moved, the most visible of it first.

        Every cell is compared against the colour the panel shows for it, so the picture
        only ever gets truer. What a frame cannot carry in one pass goes into the next one,
        planned from the same frame (``converging``): a big change arrives as a few
        pictures that grow into the frame instead of one long program nobody can
        interrupt.

        Args:
            canvas: The frame, fitted to the rectangle.
            model: The colours the panel shows, one RGB565 per cell.

        Returns:
            The program, empty when the panel already shows this frame.
        """
        grid = _grid(canvas, self.rect, self.cell)
        spans = _merged(grid, model, self.band)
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
            self._settled = True
            return []
        self._settled = False
        self._model = _painted_after(model, spans)
        self._reason = None
        self.frames += 1
        self.runs = len(spans)
        return [span.run(self.rect, self.cell) for span in spans]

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

    Args:
        grid: The cell colours of the frame.
        painted: What the panel shows, the same grid's shape.
        band: Per-channel distance a cell may be off ``painted`` and still count as
            shown; only used with ``painted``.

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
            rows, cols, same=same, wanted=None if painted is None else wanted
        )
    ]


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

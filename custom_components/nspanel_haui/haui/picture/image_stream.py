"""Turn camera frames into delta draw programs.

The display has no framebuffer and no delta instruction: a program is a sequence of
``fill`` rectangles written straight to the screen (``docs/develop/nextion.md``).
Comparing two frames does not work on camera data - sensor noise and flicker move
nearly every cell - so the planner compares each frame with a model of what it last
painted and repaints a cell only when it moved beyond ``DEAD_BAND``. An idle camera
therefore sends nothing, and a moving subject costs its edges, not its interior.

Three consequences shape the design:

* The painted model is updated by the spans actually sent, never by the frame, so
  it stays the truth about the display.
* A program may be empty; the caller then publishes nothing.
* The model is valid only while the panel still shows the stream's picture. The
  rectangle is painted whole again when the grid changes, when ``repaint`` says
  another program touched the area (or a pass was dropped, or the display was
  dark), and, if a caller asks for it, every ``refresh_every`` frames.
* A frame over the budget coarsens the cell, which is cheap for every frame after
  it - so the cell only comes back when the caller says the scene has calmed
  (``refine``), never on its own. The finer picture is painted as detail over the
  one on the panel rather than as a redraw: only the cells the coarser picture got
  wrong are drawn.

``plan`` is pure and synchronous: the caller fetches and decodes frames.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from PIL import Image

from ..utils.color import rgb565_to_rgb, rgb_to_rgb565
from .image_program import Rect, close_colours, cover_image, cover_rectangles, fill_run, fit_image

#: Per-channel distance a cell must move beyond before it is repainted. Larger
#: than the merge tolerance, so noise and flicker inside the band cost nothing,
#: and small enough to stay invisible on the panel.
DEAD_BAND: Final = 24
#: The dead band of the two coarser presets. A bigger cell averages more of the
#: scene, so its colour swings further between frames; the band grows with the
#: cell instead of the picture paying for noise it does not show.
MID_BAND: Final = 28
LOW_BAND: Final = 32
#: Per-channel distance two neighbouring cells may differ by and still share one
#: fill in a whole paint. Must stay inside ``DEAD_BAND``: the model records the
#: span's colour, so a wider merge would be repainted by the next update.
PAINT_TOLERANCE: Final = 12
#: Cell sizes a stream may use, in display pixels. One pixel is the display's own
#: resolution, which the finest quality draws at when the panel can pay for it.
MIN_CELL_PX: Final = 1
MAX_CELL_PX: Final = 24
#: The cell a stream starts at unless a quality pins one.
DEFAULT_CELL_PX: Final = 4
#: Fills the display takes a second. A ``fill`` costs it about a millisecond and a
#: half whatever the rectangle's area, so a program's time *is* its run count, and
#: a budget is what a picture may spend rather than what a quality would like to
#: draw (measured on the reference panel, ``docs/develop/nextion.md``, "Measuring a
#: panel's real draw rate").
FILLS_PER_SECOND: Final = 650
#: Runs one update may cost; a frame over it is replanned coarser or painted whole.
DEFAULT_FRAME_RUNS: Final = 1200
MIN_FRAME_RUNS: Final = 40
MAX_FRAME_RUNS: Final = 2400
#: Runs a whole paint may cost, per quality: ``FILLS_PER_SECOND`` at the seconds a
#: preset may spend on its picture. The panel paints it the whole time, so a preset
#: that asks for the display's own pixels cannot also ask for the picture at once -
#: High draws a still picture and may take the longest, Low is the one that has to
#: keep up with motion - and the detail pass (``DeltaPlanner.refine``) is what
#: finishes what the budget could not.
HIGH_PAINT_RUNS: Final = int(FILLS_PER_SECOND * 6.0)
MID_PAINT_RUNS: Final = int(FILLS_PER_SECOND * 4.0)
LOW_PAINT_RUNS: Final = int(FILLS_PER_SECOND * 3.0)
#: Runs a whole paint may cost when the caller names no quality (a still drawn by a
#: service, a card): the middle preset's ceiling.
FIRST_FRAME_RUNS: Final = MID_PAINT_RUNS
MAX_FIRST_FRAME_RUNS: Final = 12000
#: Frames per second a stream may ask for; a small rectangle is much cheaper than
#: a full page, and the loop drops a frame the panel cannot draw.
MIN_FPS: Final = 0.1
MAX_FPS: Final = 10.0
#: Frames between whole repaints, 0 for none. A whole paint sends every cell of the
#: rectangle again, which is a redraw a viewer can see (and a pass of slices); the
#: dead band already repaints drift cell by cell.
REFRESH_EVERY: Final = 0
#: Why a program paints its rectangle whole (``DeltaPlanner.full_reason``).
WHOLE_FIRST_FRAME: Final = "the first frame"
WHOLE_REPAIR: Final = "the rectangle may no longer show the picture"
WHOLE_REFRESH: Final = "the periodic refresh"
WHOLE_EVERYWHERE: Final = "the whole picture changed"
WHOLE_COARSER: Final = "a coarser cell"
#: Startup layers as ``(cell, run budget)``, coarse to fine. Each layer is a whole
#: paint of its own, so the ladder is spent before the picture is: it adds up to
#: about a second and a half at the panel's rate, which is what a viewer sees while
#: the picture is coming instead of an empty rectangle.
_STARTUP_PASSES: Final = ((32, 120), (16, 300), (8, 700))


@dataclass(frozen=True, slots=True)
class PictureQuality:
    """A panel's picture density and the work limits that follow from it.

    Attributes:
        cell: Cell size in display pixels; also the finest the picture gets.
        fps: Frames a second the stream aims for.
        max_runs: Runs one update may cost before it is painted coarser.
        first_runs: Runs the paint that shows the picture may cost.
        band: Per-channel dead band before a cell is repainted. A coarser cell
            covers more of the scene, so its colour moves further between frames;
            the band is what keeps that movement off the display.
    """

    cell: int
    fps: float
    max_runs: int
    first_runs: int
    band: int = DEAD_BAND


#: The three quality presets; work limits, not throughput guarantees. High draws
#: at the display's own resolution, so a still scene is the crispest the panel
#: gets; the coarser presets trade that for frames and widen the band with it. Each
#: preset's whole-paint ceiling is what the panel paints in the seconds it may
#: spend, never a budget the link cannot pay.
QUALITY: dict[str, PictureQuality] = {
    "high": PictureQuality(cell=1, fps=1.0, max_runs=MAX_FRAME_RUNS, first_runs=HIGH_PAINT_RUNS),
    "mid": PictureQuality(
        cell=3,
        fps=3.0,
        max_runs=DEFAULT_FRAME_RUNS,
        first_runs=MID_PAINT_RUNS,
        band=MID_BAND,
    ),
    "low": PictureQuality(cell=6, fps=6.0, max_runs=600, first_runs=LOW_PAINT_RUNS, band=LOW_BAND),
}
#: The quality a panel uses when it has none stored.
DEFAULT_QUALITY: Final = "mid"


class ImageStreamError(ValueError):
    """A stream frame could not be planned."""


@dataclass(slots=True)
class _Span:
    """A rectangle of one colour, in **cell** units, grown as rows repeat it."""

    x: int
    y: int
    w: int
    h: int
    rgb565: int

    def run(self, rect: Rect, cell: int) -> str:
        """This span as the display instruction that paints it, in display pixels.

        The last cell of a row or column is clipped to the rectangle rather than
        painted past its edge.
        """
        left = rect.x + self.x * cell
        top = rect.y + self.y * cell
        width = min(self.w * cell, rect.right - left)
        height = min(self.h * cell, rect.bottom - top)
        return fill_run(left, top, width, height, self.rgb565)


class DeltaPlanner:
    """Plan the runs that bring the panel from what it shows to the newest frame.

    One planner per streamed rectangle. The grid it keeps is the model of the
    display, so the caller must send every program it returns and paint nothing
    else into the same rectangle.

    Attributes:
        cell: Cell size in display pixels currently used; it only ever coarsens.
        runs: Runs the last program carried.
        frames: Programs returned so far, empty ones included.
        full_paints: Times the rectangle was painted whole.
        full_reason: Why the last program was a whole paint, or ``None`` for a
            delta (one of the ``WHOLE_*`` constants).
        detail: Whether the last program painted the detail a coarser picture
            left out (``refine``); it is a delta, so it never covers the area.
    """

    def __init__(
        self,
        rect: Rect,
        *,
        cell: int = DEFAULT_CELL_PX,
        band: int = DEAD_BAND,
        max_runs: int = DEFAULT_FRAME_RUNS,
        first_runs: int = FIRST_FRAME_RUNS,
        refresh_every: int = REFRESH_EVERY,
        cover: bool = False,
        progressive: bool = False,
    ) -> None:
        """Start a stream into ``rect``.

        Args:
            rect: The rectangle to paint, in display pixels.
            cell: Cell size, clamped to ``MIN_CELL_PX``-``MAX_CELL_PX``; a frame
                over the budget is painted coarser, never finer.
            band: Per-channel dead band before a cell is repainted, 0-255.
            max_runs: Runs one update may cost.
            first_runs: Runs a whole paint may cost.
            refresh_every: Frames between whole repaints; 0 disables them.
            cover: Crop the frame to the rectangle instead of letterboxing it.
            progressive: Paint coarse layers before reaching the requested grid.

        Raises:
            ImageStreamError: When a setting is outside its range.
        """
        if not 0 <= band <= 255:
            raise ImageStreamError(f"dead band {band} is outside 0-255")
        if not MIN_FRAME_RUNS <= max_runs <= MAX_FRAME_RUNS:
            raise ImageStreamError(
                f"{max_runs} runs a frame is outside {MIN_FRAME_RUNS}-{MAX_FRAME_RUNS}"
            )
        if not max_runs <= first_runs <= MAX_FIRST_FRAME_RUNS:
            raise ImageStreamError(
                f"{first_runs} runs a full paint is outside {max_runs}-{MAX_FIRST_FRAME_RUNS}"
            )
        if refresh_every < 0:
            raise ImageStreamError(f"refresh_every {refresh_every} is negative")
        self.rect = rect
        self.band = band
        self.max_runs = max_runs
        self.first_runs = first_runs
        self.refresh_every = refresh_every
        self.cover = cover
        self._startup_pass = 0 if progressive else len(_STARTUP_PASSES)
        self._startup_cell: int | None = None
        self.cell = min(MAX_CELL_PX, max(MIN_CELL_PX, cell))
        self.runs = 0
        self.frames = 0
        self.full_paints = 0
        #: Why the last program was a whole paint (one of the ``WHOLE_*``
        #: constants), ``None`` when it was a delta.
        self.full_reason: str | None = None
        #: Whether the last program carried detail a coarser picture left out.
        self.detail = False
        #: The colours the panel shows, one RGB565 per cell; ``None`` until the
        #: first frame, which is then a whole paint by definition.
        self._painted: list[list[int]] | None = None
        #: Set when the panel may no longer show the painted model (``repaint``).
        self._repaint = False
        #: Set by ``refine``: the finer cell the next frame adds detail at, if any.
        self._detail: int | None = None
        #: Frames left before a whole repaint; 0 means "the next one is whole".
        self._until_refresh = 0

    def clone(self) -> DeltaPlanner:
        """A copy to plan one frame on, leaving this planner untouched.

        A frame is planned off the worker while the worker may repaint or replace
        this planner; the worker commits the copy only when the program arrives
        whole. Row copies are enough - the painted grid is the only mutable state.

        Returns:
            An independent planner with the same settings and painted model.
        """
        other = copy.copy(self)
        other._painted = [row[:] for row in self._painted] if self._painted is not None else None
        return other

    @property
    def painted(self) -> bool:
        """Whether the panel is showing a frame of this stream yet."""
        return self._painted is not None

    @property
    def starting_up(self) -> bool:
        """Whether the last planned picture was a coarse startup layer."""
        return self._startup_cell is not None

    def repaint(self) -> None:
        """Paint the rectangle whole on the next frame: the panel may not show it.

        Anything else that painted into the rectangle - a page's own widgets,
        another program, a dropped pass, a display that was dark - invalidates the
        model; a delta planned against it would keep the ghost of what is gone.

        During startup the current coarse layer is repeated instead: the panel
        just failed a cheap pass, and the full-detail paint is the slowest one.
        """
        self._repaint = True
        if self._startup_cell is not None:
            self._startup_pass = max(0, self._startup_pass - 1)
            self._startup_cell = None

    def refine(self, cell: int) -> None:
        """Add the detail the coarser picture left out, at ``cell``: the scene calmed.

        ``plan`` coarsens the cell when an update does not fit its budget and never
        comes back - right for a scene that keeps moving, wrong for one that moved
        once. The caller that sees the stream sending nothing asks for the picture
        at the cell the page gave it. What the next frame sends is the detail, not
        a redraw: the picture at a finer cell is nearly the picture already on the
        panel, so only the cells the coarser one got wrong beyond the dead band are
        painted - a fraction of a whole paint, and no flash of the area between two
        passes. On an idle scene that program replaces nothing, because nothing
        else was going to be sent.

        Args:
            cell: The cell to draw at, clamped to ``MIN_CELL_PX``-``MAX_CELL_PX``.
                A request that is not finer than the current cell does nothing.
        """
        cell = min(MAX_CELL_PX, max(MIN_CELL_PX, cell))
        if cell >= self.cell:
            return
        self._detail = cell

    def plan(self, image: Image.Image) -> list[str]:
        """The program that shows ``image``, and the painted model updated to it.

        Args:
            image: The decoded frame, fitted exactly as ``show_image`` would draw
                it (``cover`` crops instead of letterboxing).

        Returns:
            The ``fill`` instructions, top to bottom. An empty list means the panel
            already shows this frame and nothing should be sent.

        Raises:
            ImageStreamError: When the frame has no pixels.
        """
        if image.width < 1 or image.height < 1:
            raise ImageStreamError("the frame has no pixels")
        if self.cover:
            canvas = cover_image(image, self.rect, resample=Image.Resampling.BOX)
        else:
            canvas, _colour = fit_image(image, self.rect)
        self.detail = False
        if self._detail is not None and not self._repaint and self._startup_cell is None:
            # A whole paint is already owed, or the picture is still a coarse startup
            # layer: the detail belongs on the picture, so it waits for the next frame.
            detail = self._plan_detail(canvas)
            if detail is not None:
                return detail
        if (startup := self._plan_startup(canvas)) is not None:
            return startup

        # What the panel shows at the cell this frame is planned at: the coarse layer
        # while the picture is being built up over one, and the picture itself after
        # that. ``None`` means nothing of this picture is on the panel and the
        # rectangle is due whole.
        shown = self._shown(self.cell)
        if shown is None:
            reason = WHOLE_FIRST_FRAME
        elif self._repaint:
            reason = WHOLE_REPAIR
        elif self.refresh_every > 0 and self._until_refresh <= 0:
            reason = WHOLE_REFRESH
        else:
            reason = None
        whole = reason is not None
        # A pass over a coarse startup layer is the picture being built, not an
        # update: the panel shows a coarse version of it, so a cell may be absorbed
        # into a neighbour's span within the paint tolerance - a colour it did not
        # have anyway - and the viewer sees the detail arriving.
        building = shown is not None and not whole and self._startup_cell is not None
        self.detail = building
        while True:
            grid = _grid(canvas, self.rect, self.cell)
            tolerance = PAINT_TOLERANCE if building else 0
            spans, whole, reason = self._spans_for(grid, whole, reason, shown, tolerance)
            budget = self.first_runs if whole or building else self.max_runs
            if whole and len(spans) > budget and self.cell < MAX_CELL_PX:
                # A grainy picture over its budget is drawn from its denoised grid
                # at the same cell before it is drawn a pixel coarser: the cell is
                # the detail the page asked for, the grain is not. The dead band
                # hides the averaging (`PAINT_TOLERANCE` stays inside it), so the
                # updates that follow still compare true cells against it.
                calm = _denoised(grid)
                if calm is not grid:
                    calm_spans, calm_whole, calm_reason = self._spans_for(
                        calm, whole, reason, shown, tolerance
                    )
                    if len(calm_spans) <= self.first_runs:
                        grid, spans, whole, reason = calm, calm_spans, calm_whole, calm_reason
            if len(spans) <= budget or self.cell >= MAX_CELL_PX:
                break
            self.cell += 1
            if whole:
                # A whole paint is owed - the panel may not show the picture at all -
                # so a coarser one has to paint the area again: no model is valid.
                self._painted = None
                shown = None
                self._until_refresh = 0
                reason = WHOLE_COARSER
            else:
                # The model is still what the panel shows, so the coarser pass paints
                # what is missing from it instead of the picture the frame before it
                # already put there.
                shown = self._shown(self.cell)
        if whole:
            self._repaint = False
            self.full_paints += 1
            self._until_refresh = self.refresh_every
        else:
            self._until_refresh -= 1
        # The picture is on the panel now, at this cell: the layers it was built on
        # are behind it, so the next frame plans an update and not another layer.
        self._startup_cell = None
        self.detail = building and not whole
        self.full_reason = reason
        self._painted = _painted_after(grid, spans, shown)
        self.frames += 1
        runs = [span.run(self.rect, self.cell) for span in spans]
        self.runs = len(runs)
        return runs

    def _spans_for(
        self,
        grid: list[list[int]],
        whole: bool,
        reason: str | None,
        shown: list[list[int]] | None,
        tolerance: int = 0,
    ) -> tuple[list[_Span], bool, str | None]:
        """The runs that show ``grid`` at the current cell, and whether it is whole.

        An update that changed nearly everywhere becomes a whole paint when that
        fits its own budget: painting the picture whole at this density costs less
        than a permanently coarser grid.

        Args:
            grid: The cell colours to paint.
            whole: Whether this paint covers the rectangle.
            reason: Why it is whole, or ``None`` for an update.
            shown: The colours the panel shows at this cell, ``None`` when there is
                nothing to compare against.
            tolerance: Per-channel distance two neighbouring cells may differ by and
                still share one span. Only a pass that builds the picture up over a
                coarser one may use it; an update stays exact.

        Returns:
            The runs, whether they paint the rectangle whole, and that reason.
        """
        if not whole:
            spans = _merged(grid, shown, self.band, tolerance=tolerance)
            if len(spans) > self.max_runs:
                everywhere = _full_spans(grid)
                if len(everywhere) <= self.max_runs:
                    return everywhere, True, WHOLE_EVERYWHERE
            return spans, False, reason
        return _full_spans(grid), True, reason

    def _plan_detail(self, canvas: Image.Image) -> list[str] | None:
        """Paint the detail the picture on the panel left out, at ``self._detail``.

        ``refine`` is the caller saying the scene has calmed and the page wants its
        own cell back. The picture at that finer cell is mostly the picture already
        on the panel - four cells of it are one cell of the coarser grid - so only
        the cells that differ from what is shown by more than the dead band are
        painted, merged within the paint tolerance the way every pass that builds a
        picture up over a coarser one is. That is the detail at a fraction of a whole
        paint, and it never empties the rectangle on its way (``_full_spans``
        deliberately paints no canvas first).

        The cell steps up when the detail does not fit the whole-paint budget, the
        same way ``plan`` coarsens a picture that does not fit: the request is spent
        either way, so a budget that cannot afford the detail does not replan it on
        every frame after it.

        Returns:
            The program, with the planner moved to the finer cell, or ``None`` when
            there is nothing to paint against yet or no budget affords the detail -
            the frame is then planned as the picture/update it is.
        """
        target = self._detail
        if target is None or self._painted is None:
            # Nothing on the panel to add detail to yet: the picture still to come
            # is planned at the requested cell anyway, and it gets this afterwards.
            return None
        cell = target
        while cell < self.cell:
            grid = _grid(canvas, self.rect, cell)
            shown = self._shown(cell)
            if shown is None:
                return None
            spans = _merged(grid, shown, self.band, tolerance=PAINT_TOLERANCE)
            if len(spans) <= self.first_runs:
                self._detail = None
                self.cell = cell
                self.detail = True
                self.full_reason = None
                self._painted = _painted_after(grid, spans, shown)
                self.frames += 1
                self.runs = len(spans)
                return [span.run(self.rect, cell) for span in spans]
            cell += 1
        # Nothing within the budget adds detail: the request is answered, not retried.
        self._detail = None
        return None

    def _shown(self, cell: int) -> list[list[int]] | None:
        """The painted model as it looks at ``cell``, one colour per cell.

        The model is a grid at the cell it was painted with, so a pass at another
        cell compares against the colour that covers each of its cells: the cell of
        the model its top-left corner falls in. That is what the display shows
        there, which is what the next span is compared with.
        """
        if self._painted is None:
            return None
        rows = math.ceil(self.rect.h / cell)
        cols = math.ceil(self.rect.w / cell)
        painted_rows = len(self._painted)
        painted_cols = len(self._painted[0]) if painted_rows else 0
        if (painted_rows, painted_cols) == (rows, cols):
            return [row[:] for row in self._painted]
        if not painted_rows or not painted_cols:
            return None
        down = painted_rows / rows
        across = painted_cols / cols
        return [
            [
                self._painted[min(painted_rows - 1, int(y * down))][
                    min(painted_cols - 1, int(x * across))
                ]
                for x in range(cols)
            ]
            for y in range(rows)
        ]

    def _plan_startup(self, canvas: Image.Image) -> list[str] | None:
        """Paint the next coarse layer of the picture, on top of the one before it.

        The first layer covers the rectangle - nothing of this picture is on the
        panel - and every layer after it is the same kind of pass the picture itself
        is planned as: only the cells that differ from the layer below by more than
        the dead band, merged within ``PAINT_TOLERANCE``. A layer is therefore a
        fraction of its own whole paint, and what it leaves on the panel is recorded
        in the model, so the picture built on top of it starts from what is right.

        Returns:
            The program, or ``None`` when the ladder has no layer left to paint.
        """
        while self._startup_pass < len(_STARTUP_PASSES):
            target, budget = _STARTUP_PASSES[self._startup_pass]
            self._startup_pass += 1
            cell = target
            if cell <= self.cell:
                break
            while self._startup_cell is None or cell < self._startup_cell:
                grid = _grid(canvas, self.rect, cell)
                shown = None if self._repaint else self._shown(cell)
                spans = (
                    _full_spans(grid)
                    if shown is None
                    else _merged(grid, shown, self.band, tolerance=PAINT_TOLERANCE)
                )
                if not spans:
                    # The layer below already shows this one - a flat picture skips
                    # every step of the ladder. Nothing is sent, so the pass is not
                    # spent: the next layer is planned against the same model (an
                    # empty program would leave the stream waiting for an ack of a
                    # draw nobody made).
                    break
                if len(spans) <= budget:
                    self._startup_cell = cell
                    self.frames += 1
                    if shown is None:
                        # The one paint that covers the rectangle: a replay can only
                        # describe the area from a pass that did.
                        self.full_paints += 1
                        self.full_reason = WHOLE_FIRST_FRAME
                        self._repaint = False
                    else:
                        # A layer is a delta, so it is no whole paint and says
                        # nothing; the first layer already named the startup.
                        self.full_reason = None
                    self._painted = _painted_after(grid, spans, shown)
                    self.runs = len(spans)
                    return [span.run(self.rect, cell) for span in spans]
                cell += 1
        return None


def _shape(grid: list[list[int]]) -> tuple[int, int]:
    """The grid's ``(columns, rows)``, which is all a resolution change changes."""
    return (len(grid[0]), len(grid)) if grid and grid[0] else (0, 0)


def _grid(canvas: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """The cell colours the display would show, one RGB565 per cell.

    ``BOX`` averages each cell - the same reduction ``image_program`` draws at.
    These are the frame's own colours, which is what its picture is drawn from:
    ``_denoised`` only replaces them where they would not fit the budget.
    """
    cols = math.ceil(rect.w / cell)
    rows = math.ceil(rect.h / cell)
    small = canvas.resize((cols, rows), Image.Resampling.BOX)
    # One ``tobytes`` walk instead of a ``getpixel`` per cell: the fitted picture
    # is RGB, and its bytes are exactly the triples this needs.
    pixels = small.tobytes()
    grid: list[list[int]] = []
    for row in range(rows):
        start = row * cols * 3
        grid.append(
            [
                rgb_to_rgb565((pixels[at], pixels[at + 1], pixels[at + 2]))
                for at in range(start, start + cols * 3, 3)
            ]
        )
    return grid


def _denoised(grid: list[list[int]]) -> list[list[int]]:
    """Average each cell with its neighbours within ``PAINT_TOLERANCE``.

    Sensor noise is what splits a picture into stripes. Averaging only neighbours
    inside the tolerance removes it while leaving an edge where it was, so a
    one-cell subject survives where a 3x3 median would eat it. Every neighbour it
    averages in is one the whole paint's merge would cover anyway.

    A caller gets ``grid`` itself back when the averaging changed nothing, so a
    frame that is already calm costs no second grid and needs no comparison.
    """
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    if rows < 3 or cols < 3:
        return grid
    # One flat run of channels, so the neighbours of a cell are index arithmetic
    # rather than a decoded tuple each.
    red: list[int] = []
    green: list[int] = []
    blue: list[int] = []
    for cells in grid:
        for colour in cells:
            cell_red, cell_green, cell_blue = rgb565_to_rgb(colour)
            red.append(cell_red)
            green.append(cell_green)
            blue.append(cell_blue)
    tolerance = PAINT_TOLERANCE
    averaged: list[list[int]] = []
    changed = False
    for y in range(rows):
        smoothed: list[int] = []
        for x in range(cols):
            here = y * cols + x
            red_here = red[here]
            green_here = green[here]
            blue_here = blue[here]
            total_red = total_green = total_blue = taken = 0
            for near_y in range(max(0, y - 1), min(rows, y + 2)):
                start = near_y * cols
                for at in range(start + max(0, x - 1), start + min(cols, x + 2)):
                    near_red = red[at] - red_here
                    near_green = green[at] - green_here
                    near_blue = blue[at] - blue_here
                    if (
                        -tolerance <= near_red <= tolerance
                        and -tolerance <= near_green <= tolerance
                        and -tolerance <= near_blue <= tolerance
                    ):
                        total_red += red_here + near_red
                        total_green += green_here + near_green
                        total_blue += blue_here + near_blue
                        taken += 1
            colour = grid[y][x]
            if taken > 1:
                washed = rgb_to_rgb565(
                    (total_red // taken, total_green // taken, total_blue // taken)
                )
                if washed != colour:
                    changed = True
                    colour = washed
            smoothed.append(colour)
        averaged.append(smoothed)
    return averaged if changed else grid


def _far(a: int, b: int, band: int) -> bool:
    """Whether two RGB565 colours differ by more than ``band`` on any channel."""
    return not close_colours(rgb565_to_rgb(a), rgb565_to_rgb(b), band)


def _within(a: int, b: int, tolerance: int) -> bool:
    """Whether two RGB565 colours are within ``tolerance`` on every channel.

    Equal colours answer without decoding, which is most of an update's merge.
    """
    return a == b or not _far(a, b, tolerance)


def _merged(
    grid: list[list[int]],
    painted: list[list[int]] | None = None,
    band: int = 0,
    tolerance: int = 0,
) -> list[_Span]:
    """Merge ``grid`` into rectangles, skipping what ``painted`` already covers.

    The covering is ``image_program.cover_rectangles``, the same one a still
    picture is drawn with - a stream frame and a cover must not disagree about how
    cells become runs. What a span may absorb is decided here, in RGB565.

    ``painted`` is ``None`` for a whole paint. Otherwise only cells ``_far`` from
    their painted colour are candidates, and an unchanged neighbour never joins a
    span: painting it would be wasted.

    ``tolerance`` is for a whole paint only. It merges near neighbours, which is
    safe because every cell is painted anyway; an update must stay exact, or the
    model would record a colour the panel never showed.
    """
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    wanted: Callable[[int, int], bool] | None = None
    if painted is not None:
        shown = painted

        def wanted(row: int, col: int) -> bool:
            """Whether that cell has to be painted at all."""
            return _far(shown[row][col], grid[row][col], band)

    return [
        _Span(cover.left, cover.top, cover.width, cover.height, grid[cover.top][cover.left])
        for cover in cover_rectangles(
            rows,
            cols,
            same=lambda row, col, origin_row, origin_col: _within(
                grid[row][col], grid[origin_row][origin_col], tolerance
            ),
            wanted=None if painted is None else wanted,
        )
    ]


def _full_spans(grid: list[list[int]], tolerance: int = PAINT_TOLERANCE) -> list[_Span]:
    """Merge every cell of the rectangle into runs, painting nothing first.

    A whole paint sends the picture itself. It deliberately has no clearing
    ``fill`` in front of it: one rectangle of the picture's most common colour
    would flash the whole area before the picture arrives, which is what a redraw
    of a live picture must not do. The spans - merged within ``tolerance`` - cover
    the rectangle between them, so every pixel is still painted, just never with a
    background underneath.
    """
    return _merged(grid, tolerance=tolerance)


def _painted_after(
    grid: list[list[int]],
    spans: list[_Span],
    painted: list[list[int]] | None,
) -> list[list[int]]:
    """The grid the panel shows once ``spans`` are painted.

    Cells no span covers keep the colour they had: they were inside the dead band,
    so the panel still shows that colour, and it - not the frame - is what the next
    frame is compared against.
    """
    if painted is None or _shape(painted) != _shape(grid):
        painted = [row[:] for row in grid]
    for span in spans:
        for row in painted[span.y : span.y + span.h]:
            row[span.x : span.x + span.w] = [span.rgb565] * span.w
    return painted

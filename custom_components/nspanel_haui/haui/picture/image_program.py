"""Rasterise an image into a bounded program of Nextion ``fill`` instructions.

A run is one ``fill x,y,w,h,colour`` rectangle, and its count is the image's cost:
the panel paints them one after another, so a run budget is a time budget. The
grid is never finer than one pixel per cell; the budget decides how close a large
rectangle gets to the display's own resolution.

A program paints the rectangle in two steps: one fill in the picture's most common
colour (``_dominant_colour``), then the blocks that colour does not already cover.
A progressive draw places coarse layers in front of the picture, each correcting
the one before instead of clearing, so a large image shows something immediately
and never flashes back to a flat colour between passes.

Pure and synchronous, no Home Assistant and no asyncio: the service calls it in
the executor, the firmware streams what it returns.
"""

from __future__ import annotations

import io
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final, NamedTuple

from PIL import Image, ImageDraw, UnidentifiedImageError

from ..utils.color import rgb565_to_rgb, rgb_to_rgb565
from .draw_wire import COMMAND_SPACING_MS, pack_program

# Latency is at most ``runs * COMMAND_SPACING_MS`` at the pacer's pace.
TARGET_DRAW_MS: Final = 600
RUN_BUDGET: Final = TARGET_DRAW_MS // COMMAND_SPACING_MS
# The ``quality`` service option's range, planned at the pacer's 2 ms per run.
# Raise it only together with the service range in ``services.yaml``,
# ``strings.json`` and the translations.
MIN_RUN_BUDGET: Final = 60
MAX_RUN_BUDGET: Final = 12000
# Per-channel delta that still merges into one run: cheap detail to lose.
COLOUR_TOLERANCE: Final = 8
# Above this a cell reads as a mosaic; the service warns instead of pretending a
# full-page photograph is supported.
MAX_RECOMMENDED_CELL_PX: Final = 12
# Coarse layers a progressive draw paints before the picture, as ``(cell, runs)``,
# coarsest first. A layer spends only runs the picture's plan left over. The steps
# halve, so the picture sharpens in even jumps whatever it is: on a media sleeve a
# photograph shows 16-pixel blocks after 0.1 s, 8 after 0.5 s, 4 after 1.4 s, and
# then itself - where two steps left it on 8-pixel blocks for the seven or more
# seconds the whole paint takes.
PROGRESSIVE_PASSES: Final = ((16, 320), (8, 1200), (4, 2600))
# The canvas is the picture's most common colour (``_dominant_colour``), counted
# on a sample of at most this many pixels a side.
CANVAS_SAMPLE: Final = 64
# Bits kept per channel while counting; four leaves a bucket 16 wide, the scale
# ``COLOUR_TOLERANCE`` covers.
CANVAS_BUCKET_BITS: Final = 4
# Ceiling on the source image's pixel count, checked before ``load()``: a small
# file can decode to a canvas far larger than the panel will use.
MAX_SOURCE_PIXELS: Final = 16_000_000

# Display geometry of the two TFTs (``nextion/nspanel_haui*.HMI``).
LANDSCAPE_SIZE: Final = (480, 320)
PORTRAIT_SIZE: Final = (320, 480)


class ImageProgramError(Exception):
    """An image could not be turned into a draw program."""


@dataclass(frozen=True, slots=True)
class Rect:
    """A rectangle to paint into, in display pixels, half-open like the display."""

    x: int
    y: int
    w: int
    h: int

    def __post_init__(self) -> None:
        if self.w < 1 or self.h < 1:
            raise ImageProgramError(f"rect {self.w}x{self.h} has no area to draw into")
        if self.x < 0 or self.y < 0:
            raise ImageProgramError(f"rect at ({self.x}, {self.y}) is off the display")

    @property
    def right(self) -> int:
        """First column past the rectangle."""
        return self.x + self.w

    @property
    def bottom(self) -> int:
        """First row past the rectangle."""
        return self.y + self.h

    def overlaps(self, other: Rect) -> bool:
        """Whether the two rectangles share a pixel; both are half-open."""
        return (
            self.x < other.right
            and other.x < self.right
            and self.y < other.bottom
            and other.y < self.bottom
        )


def display_size(portrait: bool) -> tuple[int, int]:
    """The visible area of a panel's display, in its own orientation."""
    return PORTRAIT_SIZE if portrait else LANDSCAPE_SIZE


@dataclass(slots=True)
class _Span:
    """A rectangle of one colour, in display pixels."""

    x: int
    y: int
    w: int
    h: int
    rgb: tuple[int, int, int]


class CellRect(NamedTuple):
    """A rectangle of one colour in grid coordinates, measured in cells.

    Attributes:
        top: First row of the rectangle.
        left: First column of the rectangle.
        height: Rows the rectangle spans.
        width: Columns the rectangle spans.
    """

    top: int
    left: int
    height: int
    width: int


def close_colours(a: tuple[int, int, int], b: tuple[int, int, int], tolerance: int) -> bool:
    """Whether two colours may become one run.

    The one definition of "the same colour" for everything that merges cells into
    ``fill`` rectangles - this module's passes and a camera stream's frames
    (``image_stream``), which work in RGB565 and decode first.
    """
    return (
        abs(a[0] - b[0]) <= tolerance
        and abs(a[1] - b[1]) <= tolerance
        and abs(a[2] - b[2]) <= tolerance
    )


def cover_rectangles(
    rows: int,
    cols: int,
    *,
    same: Callable[[int, int, int, int], bool],
    wanted: Callable[[int, int], bool] | None = None,
) -> list[CellRect]:
    """Cover the cells of a grid with rectangles of one colour, top to bottom.

    A rectangle grows right from an uncovered cell, then down over that whole width,
    and every cell it grows over is compared with the rectangle's **own** starting
    colour - never with the cell before it, which would let the error walk across
    the picture. A flat area therefore costs one run, and a photograph comes out as
    blocks rather than stripes: joining a row to the one above only where it split
    into the very same columns strips a picture into one run per row wherever
    neighbouring cells differ slightly, and the display shows that as horizontal
    lines.

    Args:
        rows: Rows in the grid.
        cols: Columns in the grid.
        same: Whether the cell at ``(row, col)`` may join a rectangle whose first
            cell is ``(origin_row, origin_col)``.
        wanted: Whether a cell has to be painted at all; ``None`` covers the whole
            grid. A rectangle only ever covers cells this allows, so an area the
            display already shows costs no run.

    Returns:
        The rectangles, top to bottom and left to right.
    """
    covered = [bytearray(cols) for _ in range(rows)]
    rects: list[CellRect] = []
    for row in range(rows):
        for col in range(cols):
            if covered[row][col] or (wanted is not None and not wanted(row, col)):
                continue
            width = 1
            while (
                col + width < cols
                and not covered[row][col + width]
                and (wanted is None or wanted(row, col + width))
                and same(row, col + width, row, col)
            ):
                width += 1
            height = 1
            while row + height < rows and all(
                not covered[row + height][col + i]
                and (wanted is None or wanted(row + height, col + i))
                and same(row + height, col + i, row, col)
                for i in range(width)
            ):
                height += 1
            for filled in covered[row : row + height]:
                filled[col : col + width] = b"\x01" * width
            rects.append(CellRect(row, col, height, width))
    return rects


def decode_image(data: bytes) -> Image.Image:
    """Decode image bytes into an RGB image.

    The dimensions are checked before ``load()``, so a small file cannot spend the
    executor's memory on a canvas no draw could address. Public because a camera
    stream receives encoded bytes and decodes one frame per tick; call it off the
    event loop.

    Raises:
        ImageProgramError: When the bytes are not a decodable image, or it decodes
            to more than ``MAX_SOURCE_PIXELS`` pixels.
    """
    if not data:
        raise ImageProgramError("the image is empty")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            width, height = opened.size
            if width * height > MAX_SOURCE_PIXELS:
                raise ImageProgramError(
                    f"the image is {width}x{height} pixels, over the {MAX_SOURCE_PIXELS} pixel cap"
                )
            opened.load()
            image = opened.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise ImageProgramError(f"the image is too large to decode: {exc}") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageProgramError(f"the image could not be decoded: {exc}") from exc
    if image.width < 1 or image.height < 1:
        raise ImageProgramError("the image has no pixels")
    return image


def _dominant_colour(picture: Image.Image) -> int:
    """The picture's most common colour, as the display's RGB565.

    Counted on a sample with ``CANVAS_BUCKET_BITS`` per channel, so the answer is
    the largest area at the scale the program is drawn at, not the one pixel value
    that happens to repeat. The bucket's mean is used, and ties go to the highest
    bucket so the answer never depends on counting order.

    Returns:
        The colour as RGB565, the value a ``fill`` instruction carries.
    """
    scale = min(1.0, CANVAS_SAMPLE / max(picture.width, picture.height))
    cols = max(1, round(picture.width * scale))
    rows = max(1, round(picture.height * scale))
    sample = picture.resize((cols, rows), Image.Resampling.BOX)
    shift = 8 - CANVAS_BUCKET_BITS
    # count, then the sums the bucket's mean comes from.
    tally: dict[tuple[int, int, int], list[int]] = {}
    raw = sample.tobytes()
    for index in range(0, len(raw), 3):
        red, green, blue = raw[index], raw[index + 1], raw[index + 2]
        key = (red >> shift, green >> shift, blue >> shift)
        entry = tally.get(key)
        if entry is None:
            tally[key] = [1, red, green, blue]
        else:
            entry[0] += 1
            entry[1] += red
            entry[2] += green
            entry[3] += blue
    _key, (count, red, green, blue) = max(tally.items(), key=lambda item: (item[1][0], item[0]))
    return rgb_to_rgb565((red // count, green // count, blue // count))


def cover_image(
    image: Image.Image,
    rect: Rect,
    *,
    resample: Image.Resampling = Image.Resampling.LANCZOS,
) -> Image.Image:
    """Crop ``image`` to ``rect``, centred, so it fills the rectangle edge to edge.

    Split out of ``fit_image`` because a stream crops every tick and needs neither
    the letterbox canvas nor the dominant colour; its clear is the most common cell
    of its own grid.

    Args:
        image: The decoded picture, any mode Pillow can convert to RGB.
        rect: Where the picture goes, in display pixels.
        resample: How the picture is scaled. ``LANCZOS`` for a still drawn once;
            ``BOX`` when the result is reduced to a grid of cells anyway, where it
            averages the replaced pixels and is several times cheaper.

    Returns:
        The ``rect.w`` x ``rect.h`` picture.
    """
    image = image.convert("RGB")
    scale = max(rect.w / image.width, rect.h / image.height)
    width = max(rect.w, round(image.width * scale))
    height = max(rect.h, round(image.height * scale))
    picture = image.resize((width, height), resample)
    left = (width - rect.w) // 2
    top = (height - rect.h) // 2
    return picture.crop((left, top, left + rect.w, top + rect.h))


def fit_image(image: Image.Image, rect: Rect, *, cover: bool = False) -> tuple[Image.Image, int]:
    """Composite ``image`` into ``rect``, letterboxed or cropped to fill, on its own colour.

    The margins take the picture's most common colour, so the clearing fill paints
    them and they cost no run. The result is opaque: a PNG with alpha must not
    punch through the page's widgets. Public for the camera stream, whose frames
    must look exactly like a still of the same picture.

    Args:
        image: The decoded picture, any mode Pillow can convert to RGB.
        rect: Where the picture goes, in display pixels.
        cover: Crop the picture to the rectangle instead of letterboxing it. A
            camera page is the case for it: margins in a tall area would spend the
            display's few pixels on empty bands instead of on the picture.

    Returns:
        The fitted canvas (``rect.w`` x ``rect.h``) and the colour it is cleared
        to, as RGB565.
    """
    image = image.convert("RGB")
    if cover:
        cropped = cover_image(image, rect)
        return cropped, _dominant_colour(cropped)
    scale = min(rect.w / image.width, rect.h / image.height)
    width = max(1, min(rect.w, round(image.width * scale)))
    height = max(1, min(rect.h, round(image.height * scale)))
    picture = image.resize((width, height), Image.Resampling.LANCZOS)
    colour = _dominant_colour(picture)
    canvas = Image.new("RGB", (rect.w, rect.h), rgb565_to_rgb(colour))
    canvas.paste(picture, ((rect.w - width) // 2, (rect.h - height) // 2))
    return canvas, colour


def _cells(canvas: Image.Image, cols: int, rows: int) -> list[list[tuple[int, int, int]]]:
    """Average the canvas down to one colour per grid cell.

    ``BOX`` averages each cell, so 1-px noise cannot cost a run of its own, and the
    averaged colour is kept: the display shows 65 536 colours, so a gradient stays
    a gradient instead of banding into a poster.
    """
    pixels = canvas.resize((cols, rows), Image.Resampling.BOX).tobytes()
    return [
        [
            (pixels[at], pixels[at + 1], pixels[at + 2])
            for at in range(row * cols * 3, (row + 1) * cols * 3, 3)
        ]
        for row in range(rows)
    ]


def _spans(
    cells: list[list[tuple[int, int, int]]],
    rect: Rect,
    cell: int,
    tolerance: int,
    canvas: tuple[int, int, int],
    painted: list[list[tuple[int, int, int]]] | None = None,
) -> list[_Span]:
    """The grid as display-pixel rectangles, drops included (``cover_rectangles``).

    The covering itself is the shared helper, so a still picture and a camera
    frame never disagree about how cells become runs; this adds what only the
    still side has - the rectangle's place on the display, and the two drops.

    Without ``painted`` the spans the canvas colour already covers are dropped: the
    clearing fill in front of the program paints them. With ``painted`` - the cell
    grid an earlier pass of the same draw left on the display - only cells beyond
    the tolerance from that state are merged at all, so a pass never repaints a cell
    that is already right. Nothing is cleared in front of such a pass, so a cell it
    leaves alone stays as it is.
    """
    rows = len(cells)
    cols = len(cells[0]) if rows else 0
    wanted: Callable[[int, int], bool] | None = None
    if painted is not None:
        shown = painted

        def wanted(row: int, col: int) -> bool:
            """Whether that cell is off from what the panel shows."""
            return not close_colours(cells[row][col], shown[row][col], tolerance)

    spans = [
        _Span(
            rect.x + cover.left * cell,
            rect.y + cover.top * cell,
            min(cover.width * cell, rect.right - (rect.x + cover.left * cell)),
            min(cover.height * cell, rect.bottom - (rect.y + cover.top * cell)),
            cells[cover.top][cover.left],
        )
        for cover in cover_rectangles(
            rows,
            cols,
            same=lambda row, col, origin_row, origin_col: close_colours(
                cells[row][col], cells[origin_row][origin_col], tolerance
            ),
            wanted=None if painted is None else wanted,
        )
    ]
    if painted is not None:
        return spans
    return [span for span in spans if not close_colours(span.rgb, canvas, tolerance)]


def fill_run(x: int, y: int, w: int, h: int, colour: int) -> str:
    """One Nextion ``fill`` instruction: a rectangle of one RGB565 colour.

    ``fill`` takes ``x,y,w,h`` - width and height, not a second corner. The wire
    format lives here so a still image (``clear_run``, ``_program``) and a stream
    frame (``image_stream``) cannot disagree about it.
    """
    return f"fill {x},{y},{w},{h},{colour}"


def clear_run(rect: Rect, colour: int) -> str:
    """One ``fill`` covering the whole rectangle, in ``colour``."""
    return fill_run(rect.x, rect.y, rect.w, rect.h, colour)


def _program(spans: Iterable[_Span]) -> list[str]:
    """``fill`` instructions for the spans, top to bottom, left to right."""
    return [fill_run(span.x, span.y, span.w, span.h, rgb_to_rgb565(span.rgb)) for span in spans]


#: How far below the bisection's answer ``_compile`` looks for a finer grid that
#: still fits. The run count is not monotone in the cell size - tolerance merging
#: and the canvas drop make a coarser grid sometimes cost more runs - so each probe
#: is a grid reduction, and the finest fitting grid wins.
_FINEST_PROBE_STEPS: Final = 8


@dataclass(frozen=True, slots=True)
class _Pass:
    """One pass of a draw: its runs, its cell, and the blocks it paints.

    ``spans`` is the pass as rectangles, which is what the next pass is planned
    against (``_painted``); a program's runs are the display's format.
    """

    runs: list[str]
    cell: int
    spans: list[_Span]


def _compile(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    min_cell: int = 1,
    max_cell: int | None = None,
    tolerance: int = COLOUR_TOLERANCE,
    painted: Image.Image | None = None,
) -> _Pass | None:
    """Find the finest grid whose program fits ``budget``.

    The cell size is found by bisection between ``min_cell`` and the rectangle's
    larger side (or ``max_cell``), then probed downwards because the run count is
    not monotone. The floor is one pixel per cell, so the result never gets finer
    than the display's own resolution, and a result is always verified against the
    budget, never truncated.

    Without ``painted`` the program clears to ``colour`` and then paints the spans
    that colour does not cover; the clear counts as one run. With ``painted`` -
    the state an earlier pass left - it paints only what that state has wrong, so
    a draw carried in passes never wipes its own picture back to the canvas.

    ``min_cell`` and ``max_cell`` bound the passes around a picture: a layer is at
    its own step or coarser, and never coarser than the pass after it. A pass that
    cannot fit those bounds returns ``None``.

    Because the run count is not monotone, the bisection's answer is probed down
    (``_FINEST_PROBE_STEPS``) and the finest grid that fits wins.

    Returns:
        The pass - its ``fill`` instructions, its cell size in display pixels and
        the blocks it paints - or ``None`` when no grid fits ``budget``.
    """
    finest = max(1, min_cell)
    worst = max(rect.w, rect.h)
    if max_cell is not None:
        worst = max(finest, min(worst, max_cell))
    base = rgb565_to_rgb(colour)
    cache: dict[int, _Pass | None] = {}

    def attempt(cell: int) -> _Pass | None:
        if cell not in cache:
            cols = math.ceil(rect.w / cell)
            rows = math.ceil(rect.h / cell)
            cache[cell] = None
            shown = _cells(painted, cols, rows) if painted is not None else None
            spans = _spans(_cells(canvas, cols, rows), rect, cell, tolerance, base, shown)
            runs = _program(spans)
            if painted is None:
                runs = [clear_run(rect, colour), *runs]
            if len(runs) <= budget:
                cache[cell] = _Pass(runs, cell, spans)
        return cache[cell]

    low, high = finest, worst
    while low < high:
        middle = (low + high) // 2
        if attempt(middle) is not None:
            high = middle
        else:
            low = middle + 1
    best = attempt(low)
    if best is None:
        return None
    for cell in range(low - 1, max(finest - 1, low - 1 - _FINEST_PROBE_STEPS), -1):
        finer = attempt(cell)
        if finer is not None:
            best = finer
    return best


def image_plan(
    data: bytes,
    rect: Rect,
    *,
    budget: int = RUN_BUDGET,
    progressive: bool = False,
    tolerance: int = COLOUR_TOLERANCE,
) -> tuple[list[list[str]], int]:
    """The programs for ``data`` and the cell size the finest one is drawn at.

    Args:
        data: The encoded image (any format Pillow decodes).
        rect: Where to paint, in display pixels.
        budget: Total run budget for the draw; latency is at most
            ``budget * COMMAND_SPACING_MS``. With ``progressive`` the layers come
            out of it, so the passes stay inside it.
        progressive: Paint coarse layers first, so the area shows something at
            once instead of staying empty until the picture arrives.
        tolerance: Per-channel delta that still merges into one run.

    Returns:
        The programs, the first one coarse, and the cell size of the finest pass.
        The first program clears the rectangle; every later one paints only the
        blocks the pass before got wrong, so the draw is never blanked back to the
        background. The last program is the picture.

    Raises:
        ImageProgramError: When the image cannot be decoded, the rect has no
            area, or the budget is outside the service option's range.
    """
    if not MIN_RUN_BUDGET <= budget <= MAX_RUN_BUDGET:
        raise ImageProgramError(
            f"budget {budget} is outside the {MIN_RUN_BUDGET}-{MAX_RUN_BUDGET} run range"
        )
    canvas, colour = fit_image(decode_image(data), rect)
    if progressive:
        return _progressive_plan(canvas, rect, colour, budget=budget, tolerance=tolerance)
    picture = _one_pass(canvas, rect, colour, budget=budget, tolerance=tolerance)
    return [picture.runs], picture.cell


def _one_pass(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    tolerance: int,
) -> _Pass:
    """The picture as the single program the whole budget buys."""
    compiled = _compile(canvas, rect, colour, budget=budget, tolerance=tolerance)
    if compiled is None:  # pragma: no cover - a single cell fits every budget
        raise ImageProgramError(f"no grid fits {budget} runs")
    return compiled


def _painted(
    colour: int,
    rect: Rect,
    previous: Image.Image | None,
    spans: Iterable[_Span],
) -> Image.Image:
    """What the rectangle shows after a pass: the state before it, with ``spans`` down.

    ``previous`` is ``None`` for the pass that clears, so the state starts at the
    canvas colour. Everything a pass drops is still covered by the pass before it,
    which is what lets the next pass be planned against this state.
    """
    painted = (
        Image.new("RGB", (rect.w, rect.h), rgb565_to_rgb(colour))
        if previous is None
        else previous.copy()
    )
    draw = ImageDraw.Draw(painted)
    for span in spans:
        left = span.x - rect.x
        top = span.y - rect.y
        # ``fill`` takes a rectangle of width and height, not a second corner.
        draw.rectangle((left, top, left + span.w - 1, top + span.h - 1), fill=span.rgb)
    return painted


def _progressive_plan(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    tolerance: int,
) -> tuple[list[list[str]], int]:
    """The picture, with coarse layers in front of it that cost it no detail.

    The picture is planned first and keeps its cell; the layers may only spend the
    runs that plan left over. Only the first pass clears: every pass after it
    corrects what the one before got wrong, so the rectangle never blinks back to
    a flat colour between passes. The passes stay inside one budget together.
    """
    picture = _one_pass(canvas, rect, colour, budget=budget, tolerance=tolerance)
    layers = _layers(
        canvas,
        rect,
        colour,
        budget=budget - len(picture.runs),
        picture=picture,
        tolerance=tolerance,
    )
    finest = picture
    while layers:
        spent = sum(len(layer.runs) for layer, _state in layers)
        over = _compile(
            canvas,
            rect,
            colour,
            budget=budget,
            min_cell=picture.cell,
            # The picture keeps the grid its own plan bought, over the layers too.
            max_cell=picture.cell,
            tolerance=tolerance,
            painted=layers[-1][1],
        )
        if over is not None and spent + len(over.runs) <= budget:
            finest = over
            break
        # The picture over this layer was dearer than the picture alone (the layer
        # guessed wrong in more places than it saved): give the layer back.
        layers.pop()
    programs = [*(layer.runs for layer, _state in layers), finest.runs]
    return _without_repeats(programs), picture.cell


def _layers(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    picture: _Pass,
    tolerance: int,
) -> list[tuple[_Pass, Image.Image]]:
    """The coarse passes in front of the picture, coarsest first, and the state each leaves.

    Each layer is at its own step or coarser, and strictly coarser than the pass
    after it. ``budget`` is what the picture's plan left over; a layer that does
    not fit is not drawn.
    """
    remaining = budget
    layers: list[tuple[_Pass, Image.Image]] = []
    painted: Image.Image | None = None
    for step, runs in PROGRESSIVE_PASSES:
        ceiling = layers[-1][0].cell - 1 if layers else None
        floor = max(step, picture.cell + 1)
        if remaining <= 0 or (ceiling is not None and floor > ceiling):
            break
        layer = _compile(
            canvas,
            rect,
            colour,
            budget=min(runs, remaining),
            min_cell=floor,
            max_cell=ceiling,
            tolerance=tolerance,
            painted=painted,
        )
        if layer is None:
            break
        painted = _painted(colour, rect, painted, layer.spans)
        layers.append((layer, painted))
        remaining -= len(layer.runs)
    return layers


def _without_repeats(programs: list[list[str]]) -> list[list[str]]:
    """Drop a pass that paints nothing, or exactly what the pass after it paints.

    A layer over a rectangle it already matches has nothing to correct, and flat
    art reaches its finest grid at every cell size: sending such a pass would
    paint one picture several times, or tell the panel to draw nothing.
    """
    kept: list[list[str]] = []
    for index, program in enumerate(programs):
        following = programs[index + 1] if index + 1 < len(programs) else None
        if program and program != following:
            kept.append(program)
    return kept


def image_runs(
    data: bytes,
    rect: Rect,
    *,
    budget: int = RUN_BUDGET,
    progressive: bool = False,
    tolerance: int = COLOUR_TOLERANCE,
) -> list[list[str]]:
    """Draw programs that paint ``data`` into ``rect``; ``image_plan`` adds the cell."""
    programs, _cell = image_plan(
        data,
        rect,
        budget=budget,
        progressive=progressive,
        tolerance=tolerance,
    )
    return programs


def program_length(runs: Iterable[str]) -> int:
    """Characters the panel receives for ``runs``: the packed program (``draw_wire``)."""
    return len(pack_program(runs))

"""Rasterise an image into a bounded program of Nextion ``fill`` instructions.

A run is one ``fill x1,y1,x2,y2,color`` instruction covering a rectangle of equal
colour, and its count is what an image costs: the panel paints them one after
another, so a budget of runs is a budget of time - at most
``draw_wire.COMMAND_SPACING_MS`` per run, the pace this plans against, while the
firmware streams a draw faster than that at the display's own
acknowledgement rate. This module's job is to spend that count without
pretending the result is a photograph: runs buy detail, so the same budget gives
a sharp icon and a coarse mosaic for a full page.

The grid is never finer than one pixel per cell, so the best a rectangle can get
is the image at the display's own resolution - and the budget is what caps how
close a large rectangle gets to it. Length is no longer a limit: the program is
sent in slices (``draw_wire.DRAW_SLICE_CHARS``), so more runs cost time and
nothing else.

The rectangle is painted in two steps. One ``fill`` covers all of it in the
picture's own most common colour (``_dominant_colour``) - the letterbox margins
and the largest flat area come free that way - and only the blocks that colour
does not already cover follow. Dropping those blocks is what a canvas buys, and
the picture's own colour is the best one available, so it is found rather than
fixed.

A **progressive** draw paints that same rectangle twice more before the picture:
coarse layers of 32- and 8-pixel blocks, each drawn over the one before it
(``PROGRESSIVE_PASSES``), so a picture that takes seconds to cross the link shows
something at once instead of leaving its area empty. The layers come out of the
runs the picture does not need, so they never cost it detail.

Pure and synchronous, no Home Assistant and no asyncio: the service calls it in
the executor, the firmware streams what it returns.
"""

from __future__ import annotations

import io
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, cast

from PIL import Image, UnidentifiedImageError

from .color import rgb565_to_rgb, rgb_to_rgb565
from .draw_wire import COMMAND_SPACING_MS, pack_program

# Latency is at most ``runs * COMMAND_SPACING_MS`` (the pacer's pace, see
# ``draw_wire``), so the run budget is a time budget in the worst case.
TARGET_DRAW_MS: Final = 600
RUN_BUDGET: Final = TARGET_DRAW_MS // COMMAND_SPACING_MS
# The ``quality`` service option's range: a coarser image in 0.12 s, or as fine
# as a caller is willing to wait. The top is a time budget, not a format or
# memory limit - the program is sliced (``draw_wire``) - planned at the pacer's
# 2 ms per run (``COMMAND_SPACING_MS``): 12 000 runs is 24 s at that pace, and a
# draw is streamed at the display's own, faster rate. The grid still cannot get
# finer than one rectangle per display pixel (a full 480x320 page at that detail
# is 153 600 pixels, so its cell size is always what the budget allows). Raise it
# only together with the service range in ``services.yaml``, ``strings.json`` and
# the translations.
MIN_RUN_BUDGET: Final = 60
MAX_RUN_BUDGET: Final = 12000
# Per-channel delta that still merges into one run. Flat art, gradients and
# anti-aliased edges are where the runs are, and this is cheap detail to lose.
COLOUR_TOLERANCE: Final = 8
# Above this a cell reads as a mosaic. The service logs a warning instead of
# pretending a full-page photograph is supported.
MAX_RECOMMENDED_CELL_PX: Final = 12
# The coarse layers a progressive draw paints before the picture itself, as
# ``(cell, runs)``: the first covers the rectangle in big blocks, the second
# sharpens them, and the picture then paints over both. A layer is drawn at its own
# cell or coarser, so the steps are the same whatever the picture is - a media
# panel's sleeve shows it in 32-pixel blocks, then in 8 - and the layers only ever
# spend runs the picture's own plan left over, so they cost it no detail
# (``_progressive_plan``).
PROGRESSIVE_PASSES: Final = ((32, 160), (8, 1200))
# The canvas the picture is composited onto is its own most common colour
# (``_dominant_colour``): the margins a letterbox leaves are then the colour it
# already is, and every block that colour covers costs no run at all - one
# clearing fill paints them (``_compile``). The histogram is counted on a sample
# of at most this many pixels a side, so it costs the same whatever the size of
# the picture and counts cells rather than single pixels, which is the scale a
# program is drawn at.
CANVAS_SAMPLE: Final = 64
# Bits kept per channel while counting: four leaves a bucket 16 wide, which is
# the +/-``COLOUR_TOLERANCE`` a cell may differ from the canvas by and still be
# counted as a block the clear already paints.
CANVAS_BUCKET_BITS: Final = 4
# Ceiling on the source image's pixel count. Pillow's own decompression-bomb
# guard sits far above this (89 million by default), and a small PNG can decode
# to gigabytes; the service downloads up to 4 MiB, so the dimension check is what
# bounds memory before ``load()``.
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
    """A rectangle of one colour, grown as rows repeat it."""

    x: int
    y: int
    w: int
    h: int
    rgb: tuple[int, int, int]


def _close(a: tuple[int, int, int], b: tuple[int, int, int], tolerance: int) -> bool:
    """Whether two colours may become one run."""
    return (
        abs(a[0] - b[0]) <= tolerance
        and abs(a[1] - b[1]) <= tolerance
        and abs(a[2] - b[2]) <= tolerance
    )


def decode_image(data: bytes) -> Image.Image:
    """Decode image bytes into an RGB image.

    The dimensions are checked before ``load()``: a 4 MiB file can describe a
    canvas far larger than the panel will ever use, and decoding it would spend
    the executor's memory on pixels no draw could address.

    Public because a camera stream receives the same encoded bytes - Home
    Assistant's ``camera.async_get_image`` hands back the picture's JPEG, not
    pixels - and must decode one frame per tick without re-encoding it just to
    reach this function through ``image_plan``. Call it off the event loop.

    Raises:
        ImageProgramError: When the bytes are not a decodable image, or the
            image decodes to more than ``MAX_SOURCE_PIXELS`` pixels.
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

    Counted on a sample (``CANVAS_SAMPLE``) with ``CANVAS_BUCKET_BITS`` per
    channel, so the answer is the colour of the largest area at the scale the
    program is drawn at instead of the one pixel value that happens to repeat,
    and the cost does not grow with the picture. The bucket's mean is the colour:
    it sits in the middle of the values that filled it, which is what the
    tolerance around the canvas covers.

    Ties go to the highest bucket, so the answer never depends on the order the
    picture's colours happened to be counted in.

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

    The camera path, split out of ``fit_image`` because a stream crops a frame
    every tick and needs neither the letterbox canvas nor the picture's dominant
    colour (its clear is the most common cell of its own grid, ``image_stream``).

    Args:
        image: The decoded picture, any mode Pillow can convert to RGB.
        rect: Where the picture goes, in display pixels.
        resample: How the picture is scaled down. ``LANCZOS`` for a still image
            drawn once; ``BOX`` where the result is reduced to a grid of cells
            anyway - it averages the pixels it replaces instead of fitting a
            windowed kernel to them, which is both the right filtering for that
            and several times cheaper (a stream does this per frame).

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

    The margins take the picture's most common colour (``_dominant_colour``)
    rather than a fixed one: they are then the colour the picture already is, so
    the clearing fill paints them and they cost no run of their own. Opaque, too
    - a PNG with alpha must not punch through the page's widgets.

    Public because a camera stream composites one frame per tick and must not
    re-encode it just to reach this through the bytes path: same letterbox or
    crop, same canvas colour, so a stream frame looks exactly like a still of the
    same picture.

    Args:
        image: The decoded picture, any mode Pillow can convert to RGB.
        rect: Where the picture goes, in display pixels.
        cover: Crop the picture to the rectangle instead of letterboxing it. A
            camera page is the case for it: the panel's picture area is far
            taller than a camera's frame, and margins there would spend the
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

    ``BOX`` averages each cell, so 1-px noise cannot cost a run of its own, and
    the averages are kept as they are: the display shows 65 536 colours, so a
    gradient stays a gradient instead of banding into a poster. The run budget is
    spent on cell size alone (``_compile``).
    """
    small = canvas.resize((cols, rows), Image.Resampling.BOX)
    return [
        [cast("tuple[int, int, int]", small.getpixel((col, row))) for col in range(cols)]
        for row in range(rows)
    ]


def _spans(
    cells: list[list[tuple[int, int, int]]],
    rect: Rect,
    cell: int,
    tolerance: int,
    canvas: tuple[int, int, int],
) -> list[_Span]:
    """Merge the cell grid into rectangles, top to bottom.

    Three merges, in the order that buys the most runs: equal cells within a row,
    a row span the next row repeats (vertical, so a flat block is one run and not
    one per row), and neighbours within ``tolerance``.

    The spans that ``canvas`` already covers are dropped at the end - the
    clearing fill in front of the program paints them (``_compile``), and
    dropping them is the whole point of choosing the canvas. Whole spans, never
    cells: a flat area is one span wherever it is, and breaking a span up to drop
    a piece of it would cost the merges that made it cheap.
    """
    spans: list[_Span] = []
    previous: dict[tuple[int, int], _Span] = {}
    for row, row_cells in enumerate(cells):
        y = rect.y + row * cell
        if y >= rect.bottom:
            break
        height = min(cell, rect.bottom - y)
        current: list[_Span] = []
        for col, rgb in enumerate(row_cells):
            x = rect.x + col * cell
            if x >= rect.right:
                break
            width = min(cell, rect.right - x)
            if current and _close(current[-1].rgb, rgb, tolerance):
                current[-1].w += width
                continue
            current.append(_Span(x, y, width, height, rgb))
        # A span grows down into the row above it when that row has one with the
        # same width and a colour within tolerance: a flat block is then one run.
        merged: dict[tuple[int, int], _Span] = {}
        for span in current:
            above = previous.get((span.x, span.w))
            if above is not None and _close(above.rgb, span.rgb, tolerance):
                above.h += span.h
                merged[(above.x, above.w)] = above
                continue
            merged[(span.x, span.w)] = span
            spans.append(span)
        # Grown spans are already in ``spans``; only new ones are appended.
        previous = merged
    spans.sort(key=lambda span: (span.y, span.x))
    return [span for span in spans if not _close(span.rgb, canvas, tolerance)]


def fill_run(x: int, y: int, w: int, h: int, colour: int) -> str:
    """One Nextion ``fill`` instruction: a rectangle of one RGB565 colour.

    The wire format lives here and nowhere else, so a still image
    (``clear_run``, ``_program``) and a stream frame (``image_stream``) cannot
    disagree about it. ``fill`` takes ``x,y,w,h`` - width and height, not a
    second corner (``fill 20,20,150,50,1024`` paints 150x50 from (20,20), per the
    instruction set). ``draw`` and ``line`` use corners; ``fill`` does not.
    """
    return f"fill {x},{y},{w},{h},{colour}"


def clear_run(rect: Rect, colour: int) -> str:
    """One ``fill`` covering the whole rectangle.

    The cheapest run there is, and the one an image program starts with: it
    paints the canvas colour over everything the blocks after it do not cover.
    ``clear_image`` sends it alone, in the page's background colour.
    """
    return fill_run(rect.x, rect.y, rect.w, rect.h, colour)


def _program(spans: Iterable[_Span]) -> list[str]:
    """``fill`` instructions for the spans, top to bottom, left to right."""
    return [fill_run(span.x, span.y, span.w, span.h, rgb_to_rgb565(span.rgb)) for span in spans]


#: How far below the bisection's answer ``_compile`` looks for a finer grid that
#: still fits. The run count is *not* monotone in the cell size - tolerance
#: merging and the canvas drop make a coarser grid sometimes cost more runs (a
#: measured photo: 162 runs at cell 6, 231 at cell 7, 242 at cell 8, 194 at cell
#: 10) - so a bisection over "does it fit" can stop at a grid that is both coarser
#: and dearer than one below it. Eight steps covers every dip measured on real
#: pictures; each probe is one grid reduction, the same work the bisection
#: already does per step.
_FINEST_PROBE_STEPS: Final = 8


def _compile(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    min_cell: int = 1,
    max_cell: int | None = None,
    tolerance: int = COLOUR_TOLERANCE,
) -> tuple[list[str], int] | None:
    """Find the finest grid whose program fits ``budget`` runs and the firmware.

    Cell size is searched by bisection - at worst one cell covers the whole
    rectangle, so a fitting size exists inside any bounds that leave room for one
    - and the search floor is one display pixel: the grid is never finer than the
    rectangle, so the best possible result is the image at the screen's own
    resolution. Every cell keeps the colour the display can show, which is where
    the remaining detail is. The result is verified, never truncated: a grid over
    the budget is made coarser instead.

    The program is the clearing fill in ``colour`` followed by the blocks of the
    grid that colour does not already cover, and the clear counts as one of the
    budget's runs. Dropping the covered cells is what makes the grid affordable:
    at the same budget it is finer than a grid that paints every cell.

    ``min_cell`` and ``max_cell`` bound the grid from both sides, and both are for
    the passes around a picture rather than for the picture itself: a progressive
    layer is drawn at its own step or coarser (``min_cell``), so its blocks really
    are blocks, and a pass may not be coarser than the one it paints over
    (``max_cell``), so a layer never replaces a sharper picture with a blunter one.
    Only a pass that cannot fit inside those bounds returns ``None`` - a caller
    with a share of the budget left can then drop it instead of painting a worse
    approximation.

    Because the run count is not monotone in the cell size, the bisection's
    answer is then probed downwards (``_FINEST_PROBE_STEPS``) and the finest grid
    that fits wins - which is what "the finest grid" in this docstring means.

    Returns:
        The ``fill`` instructions and the cell size in display pixels, or
        ``None`` when no grid between the two bounds fits ``budget``.
    """
    finest = max(1, min_cell)
    worst = max(rect.w, rect.h)
    if max_cell is not None:
        worst = max(finest, min(worst, max_cell))
    base = rgb565_to_rgb(colour)
    cache: dict[int, tuple[list[str], int] | None] = {}

    def attempt(cell: int) -> tuple[list[str], int] | None:
        if cell not in cache:
            cols = math.ceil(rect.w / cell)
            rows = math.ceil(rect.h / cell)
            cache[cell] = None
            spans = _spans(_cells(canvas, cols, rows), rect, cell, tolerance, base)
            program = [clear_run(rect, colour), *_program(spans)]
            if len(program) <= budget:
                cache[cell] = (program, cell)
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
    """The draw programs for ``data`` and the cell size the finest one is drawn at.

    Args:
        data: The encoded image (any format Pillow decodes).
        rect: Where to paint, in display pixels.
        budget: Total run budget for the draw; latency is at most
            ``budget * COMMAND_SPACING_MS``. With ``progressive`` the coarse
            layers come out of it, so the passes together stay inside it. The grid
            never gets finer than one pixel per cell, so at the top of the range a
            small rectangle is drawn at the display's own resolution.
        progressive: Paint the picture in coarse layers first, so it appears in
            ~0.1 s instead of leaving the rectangle empty for the whole draw and
            then sharpens (``PROGRESSIVE_PASSES``). A layer is not a prefix of the
            picture: it is coarser, and the pass after it paints over it.
        tolerance: Per-channel delta that still merges into one run.

    Returns:
        The programs, the first one coarse, and the cell size of the finest pass.
        Each program is a list of ``fill`` instructions that covers the whole
        rectangle on its own - one clearing fill in the picture's canvas colour,
        then the blocks that colour does not cover - so a pass never leaves a
        hole for the one after it to fill. The last program is always the one
        ``progressive=False`` returns: the layers in front of it are what the plan
        left over, and a picture that leaves nothing over is drawn once.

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
    return _one_pass(canvas, rect, colour, budget=budget, tolerance=tolerance)


def _one_pass(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    tolerance: int,
) -> tuple[list[list[str]], int]:
    """The picture as the single program the whole budget buys."""
    compiled = _compile(canvas, rect, colour, budget=budget, tolerance=tolerance)
    if compiled is None:  # pragma: no cover - a single cell fits every budget
        raise ImageProgramError(f"no grid fits {budget} runs")
    return [compiled[0]], compiled[1]


def _progressive_plan(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    tolerance: int,
) -> tuple[list[list[str]], int]:
    """The picture, with coarse layers in front of it that cost it no detail.

    The picture is planned first and keeps its grid, and the layers may only spend
    the runs that plan left over (``_layers``): a ``quality`` with no spare run is
    drawn in one pass. A preview is worth seeing, never worth a coarser picture.
    """
    picture, cell = _one_pass(canvas, rect, colour, budget=budget, tolerance=tolerance)
    layers = _layers(
        canvas,
        rect,
        colour,
        budget=budget - len(picture[0]),
        picture_cell=cell,
        tolerance=tolerance,
    )
    return _without_repeats([*(runs for runs, _cell in layers), picture[0]]), cell


def _layers(
    canvas: Image.Image,
    rect: Rect,
    colour: int,
    *,
    budget: int,
    picture_cell: int,
    tolerance: int,
) -> list[tuple[list[str], int]]:
    """The coarse passes to paint before the picture, coarsest first.

    Each is drawn at its own step or coarser (``_compile(min_cell=...)``), so the
    picture arrives in 32-pixel blocks, then in 8, and then as itself instead of
    jumping from a colour wash to the finished draw - and each is strictly coarser
    than the pass after it, so the picture never sharpens only to blur again.
    ``budget`` is what the picture's own plan left over: a layer that does not fit
    in it is not drawn at all.
    """
    remaining = budget
    layers: list[tuple[list[str], int]] = []
    for step, runs in PROGRESSIVE_PASSES:
        ceiling = layers[-1][1] - 1 if layers else None
        floor = max(step, picture_cell + 1)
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
        )
        if layer is None:
            break
        layers.append(layer)
        remaining -= len(layer[0])
    return layers


def _without_repeats(programs: list[list[str]]) -> list[list[str]]:
    """Drop a pass that paints exactly what the pass after it paints.

    Flat art reaches its finest grid at every cell size, so each layer's program is
    the same clearing fill as the picture's: sending them would paint one picture
    three times.
    """
    kept: list[list[str]] = []
    for index, program in enumerate(programs):
        following = programs[index + 1] if index + 1 < len(programs) else None
        if program != following:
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

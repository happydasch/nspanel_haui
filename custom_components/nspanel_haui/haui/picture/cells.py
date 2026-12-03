"""A picture reduced to cells, and the ``fill`` rectangles that paint them.

A cell is the picture's own colour over a square of display pixels: one colour for one
``fill`` run, averaged with ``BOX`` so that 1-px noise cannot cost a run of its own, and
kept averaged rather than quantized to a palette, so that the colour stays the frame's
own - the display shows 65 536 of them, and a palette would band a gradient into a
poster. A cell is never finer than a pixel, and a coarser one is a decision its caller
makes.

Both drawing paths reduce through here: a still picture (``image_program``) and a camera
frame (``image_stream``) hold the same cells, cover them with the same rectangles and
paint those rectangles at the same place, so the two can never disagree about what a cell
holds or about where a run sits on the display.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple

from PIL import Image

from ..utils.color import rgb_to_rgb565

if TYPE_CHECKING:
    from .image_program import Rect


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


def grid_shape(rect: Rect, cell: int) -> tuple[int, int]:
    """The ``(rows, columns)`` a grid of ``rect`` covers at ``cell`` pixels a cell.

    Args:
        rect: The area, in display pixels.
        cell: Cell size in display pixels.

    Returns:
        The grid's rows and columns; a partial last row or column is a cell too.
    """
    return (math.ceil(rect.h / cell), math.ceil(rect.w / cell))


def grid_size(grid: Sequence[Sequence[Any]]) -> tuple[int, int]:
    """The ``(rows, columns)`` of a cell grid; only a density change changes it."""
    rows = len(grid)
    return (rows, len(grid[0]) if rows else 0)


def _cells[Cell](
    canvas: Image.Image,
    shape: tuple[int, int],
    colour: Callable[[int, int, int], Cell],
) -> list[list[Cell]]:
    """Average ``canvas`` down to one cell per grid position, ``colour`` per cell.

    ``shape`` is the grid's ``(rows, columns)`` (``grid_shape``), so a caller never
    passes the two the other way round. ``BOX`` averages each cell, so 1-px noise cannot
    cost a run of its own, and the averaged colour is kept. One ``tobytes`` walk serves
    the whole grid: a ``getpixel`` per cell is the same data several times slower, and a
    picture at one pixel a cell is tens of thousands of them.
    """
    rows, cols = shape
    pixels = canvas.resize((cols, rows), Image.Resampling.BOX).tobytes()
    return [
        [
            colour(pixels[at], pixels[at + 1], pixels[at + 2])
            for at in range(row * cols * 3, (row + 1) * cols * 3, 3)
        ]
        for row in range(rows)
    ]


def cell_colours(canvas: Image.Image, shape: tuple[int, int]) -> list[list[tuple[int, int, int]]]:
    """One RGB888 colour per cell, row by row.

    A still pass merges cells whose colours are within a tolerance (``close_colours``),
    which is a comparison of the frame's own values.
    """
    return _cells(canvas, shape, lambda red, green, blue: (red, green, blue))


def cell_palette(canvas: Image.Image, shape: tuple[int, int]) -> list[list[int]]:
    """One RGB565 colour per cell, row by row: what a ``fill`` carries.

    A stream keeps its model in the display's own 16-bit colour, because that is what the
    panel shows and what every ``fill`` carries; its dead band is measured on those values.
    """
    return _cells(canvas, shape, lambda red, green, blue: rgb_to_rgb565((red, green, blue)))


def span_rect(rect: Rect, cell: int, cover: CellRect) -> tuple[int, int, int, int]:
    """The display pixels of one cell rectangle, as ``(x, y, width, height)``.

    The cells were reduced from exactly these pixels, so the span is painted there and not
    at a nominal grid position: a rectangle whose width is not a multiple of the cell has a
    last column that is narrower, and painting a nominal grid would drift those cells a
    pixel or more apart from the colours they were reduced with.

    Args:
        rect: The rectangle being painted, in display pixels.
        cell: Cell size the grid was reduced at.
        cover: The cells to paint.

    Returns:
        The ``fill`` instruction's origin and size, clipped at the rectangle's edge.
    """
    left = rect.x + cover.left * cell
    top = rect.y + cover.top * cell
    right = min(rect.right, left + cover.width * cell)
    bottom = min(rect.bottom, top + cover.height * cell)
    return (left, top, max(1, right - left), max(1, bottom - top))


def close_colours(a: tuple[int, int, int], b: tuple[int, int, int], tolerance: int) -> bool:
    """Whether two colours may become one run.

    The one definition of "the same colour" for everything that merges cells into
    ``fill`` rectangles by tolerance - a still picture's passes. A camera stream merges
    cells of one colour only: a tolerance across a moving picture is the artefact
    viewers report, the cells stay within it while the steps between them do not.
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

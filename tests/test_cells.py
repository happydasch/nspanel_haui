"""The shared drawing core: cells, the rectangles over them, and where they go.

Both drawing paths reduce through `cells` - a still picture and a camera frame - so the
facts pinned here are the ones the two must never disagree about: a cell is the frame's
average, rectangles are grown from their own origin colour, and a rectangle is painted
where its cells were reduced from.
"""

from __future__ import annotations

from PIL import Image

from custom_components.nspanel_haui.haui.picture.cells import (
    CellRect,
    cell_colours,
    cell_palette,
    close_colours,
    cover_rectangles,
    grid_shape,
    grid_size,
    span_rect,
)
from custom_components.nspanel_haui.haui.picture.image_program import Rect
from custom_components.nspanel_haui.haui.utils.color import rgb_to_rgb565


def _band(width: int, height: int) -> Image.Image:
    """A picture of two flat halves: something a cover has to grow down over."""
    picture = Image.new("RGB", (width, height), (10, 20, 30))
    picture.paste((200, 30, 30), (0, 0, width, height // 2))
    return picture


def test_a_grid_covers_the_rectangle_in_cells_however_the_last_one_is_cut():
    """A side that is not a multiple of the cell still gets its own last cell."""
    assert grid_shape(Rect(0, 0, 10, 7), 4) == (2, 3)
    assert grid_shape(Rect(0, 0, 8, 8), 2) == (4, 4)
    assert grid_size([[1, 2], [3, 4]]) == (2, 2)
    assert grid_size([]) == (0, 0)


def test_the_two_reductions_describe_the_same_cells():
    """One grid, two encodings: a stream keeps RGB565, a still pass RGB888."""
    picture = _band(9, 5)

    shape = grid_shape(Rect(0, 0, picture.width, picture.height), 3)

    colours = cell_colours(picture, shape)
    palette = cell_palette(picture, shape)

    assert palette == [[rgb_to_rgb565(cell) for cell in row] for row in colours]


def test_a_rectangle_grows_down_over_its_own_colour_and_never_rows_at_a_time():
    """The cover is what keeps a picture from being painted as horizontal lines."""
    grid = [[0] * 8 for _ in range(8)]

    rects = cover_rectangles(
        8, 8, same=lambda row, col, grow, gcol: grid[row][col] == grid[grow][gcol]
    )

    assert rects == [CellRect(top=0, left=0, height=8, width=8)], "one colour, one fill"


def test_a_wanted_cell_that_is_not_painted_breaks_a_rectangle():
    """Only cells the panel does not show yet may join a cover."""
    grid = [[0] * 4 for _ in range(4)]
    skip = {(0, 2)}

    rects = cover_rectangles(
        4,
        4,
        same=lambda row, col, grow, gcol: grid[row][col] == grid[grow][gcol],
        wanted=lambda row, col: (row, col) not in skip,
    )

    assert CellRect(top=0, left=2, height=1, width=2) not in rects
    covered = sum(rect.height * rect.width for rect in rects)
    assert covered == 15, "every cell but the one already on the panel"


def test_a_cell_rectangle_is_painted_where_its_cells_were_reduced():
    """Cells are painted at their own pixels, clipped at the rectangle's edge."""
    rect = Rect(10, 20, 10, 7)

    assert span_rect(rect, 4, CellRect(top=0, left=0, height=1, width=1)) == (10, 20, 4, 4)
    # The last column and row are narrower: the rectangle is 10x7, the cell 4.
    assert span_rect(rect, 4, CellRect(top=0, left=2, height=1, width=1)) == (18, 20, 2, 4)
    assert span_rect(rect, 4, CellRect(top=1, left=0, height=1, width=1)) == (10, 24, 4, 3)


def test_a_tolerance_compares_every_channel():
    """One channel outside the tolerance is a different colour, whatever the others."""
    assert close_colours((10, 10, 10), (14, 14, 14), 4)
    assert not close_colours((10, 10, 10), (15, 10, 10), 4)

"""The delta planner: what a camera stream actually sends to the panel.

These tests drive the planner the way a stream does - a sequence of frames - and assert
the properties the feature rests on: an idle camera sends nothing, a moving subject costs
runs for its edges, noise inside the dead band never reaches the display, every pass fits
the budget a frame slot gives it, and a picture is drawn whole at one cell rather than
piecemeal at several.
"""

from __future__ import annotations

import math
import random

import pytest
from PIL import Image, ImageDraw

from custom_components.nspanel_haui.haui.picture.image_program import (
    Rect,
    close_colours,
    cover_image,
    fit_image,
)
from custom_components.nspanel_haui.haui.picture.image_stream import (
    ARRIVAL_RUNS,
    DEAD_BAND,
    DEFAULT_CELL_PX,
    FILLS_PER_SECOND,
    FIRST_PAINT_RUNS,
    MAX_CELL_PX,
    MAX_CHAINED_PASSES,
    MIN_CELL_PX,
    MIN_FRAME_RUNS,
    QUALITY,
    STARTUP_CELLS,
    WHOLE_DETAIL,
    WHOLE_FIRST_FRAME,
    WHOLE_LAYER,
    WHOLE_REPAIR,
    DeltaPlanner,
    ImageStreamError,
    slot_runs,
)
from custom_components.nspanel_haui.haui.utils.color import rgb565_to_rgb, rgb_to_rgb565

RECT = Rect(0, 0, 240, 160)
SRC = (480, 320)


def _within(a: int, b: int, tolerance: int) -> bool:
    """Whether two RGB565 colours are within `tolerance` on every channel.

    The test's own predicate, computed from the display's colour space: an assertion
    written with the planner's own comparison could agree with a planner that had stopped
    comparing colours at all.
    """
    return close_colours(rgb565_to_rgb(a), rgb565_to_rgb(b), tolerance)


def _gradient(plane: Rect, drift: int) -> Image.Image:
    """A smooth picture whose every channel is `drift` off the previous one."""
    image = Image.new("RGB", (plane.w, plane.h))
    pixels = image.load()
    for y in range(plane.h):
        for x in range(plane.w):
            base = 60 + (x * 3) % 80
            pixels[x, y] = (base + drift, base + drift, base + drift)
    return image


def _scene(subject_x: int = 100, subject_y: int = 160) -> Image.Image:
    """A room with one person in it: textured wall, flat floor, a subject to move."""
    rnd = random.Random(7)
    wall = Image.new("RGB", (24, 18))
    wall.putdata(
        [
            (rnd.randrange(80, 150), rnd.randrange(90, 140), rnd.randrange(100, 160))
            for _ in range(24 * 18)
        ]
    )
    image = wall.resize(SRC, Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 260, SRC[0], SRC[1]], fill=(60, 60, 64))
    draw.rectangle(
        [subject_x - 20, subject_y - 20, subject_x + 20, subject_y + 90], fill=(50, 70, 120)
    )
    return image


def _noisy(image: Image.Image, sigma: float, seed: int) -> Image.Image:
    """Add sensor noise: what makes frame-to-frame diffing unusable."""
    rnd = random.Random(seed)
    noisy = image.copy()
    pixels = noisy.load()
    for y in range(SRC[1]):
        for x in range(SRC[0]):
            red, green, blue = pixels[x, y]
            shift = rnd.gauss(0, sigma)
            pixels[x, y] = (
                max(0, min(255, int(red + shift))),
                max(0, min(255, int(green + shift))),
                max(0, min(255, int(blue + shift))),
            )
    return noisy


def _photograph(rect: Rect, seed: int = 7) -> Image.Image:
    """A frame as dear to paint as a camera's: per-channel detail over a ramp."""
    rnd = random.Random(seed)
    image = Image.new("RGB", (rect.w, rect.h))
    pixels = image.load()
    for y in range(rect.h):
        for x in range(rect.w):
            base = (x * 200 // rect.w + 40, y * 200 // rect.h + 30, 128)
            pixels[x, y] = tuple(
                max(0, min(255, channel + rnd.randint(-11, 11))) for channel in base
            )
    return image


def _textured(rect: Rect, seed: int = 7, block: int = 16, grain: int = 30) -> Image.Image:
    """A frame with detail between its blocks: what a photograph has."""
    rnd = random.Random(seed)
    cols = rect.w // block + 2
    rows = rect.h // block + 2
    small = Image.new("RGB", (cols, rows))
    small.putdata(
        [
            (rnd.randrange(40, 210), rnd.randrange(40, 200), rnd.randrange(50, 190))
            for _ in range(cols * rows)
        ]
    )
    frame = small.resize((rect.w, rect.h), Image.Resampling.BICUBIC)
    pixels = frame.load()
    for y in range(rect.h):
        for x in range(rect.w):
            red, green, blue = pixels[x, y]
            shift = rnd.randint(-grain, grain)
            pixels[x, y] = (
                max(0, min(255, red + shift)),
                max(0, min(255, green + shift)),
                max(0, min(255, blue + shift)),
            )
    return frame


def _frame_cells(frame: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """The colours the frame itself has per cell, computed without the planner."""
    cols = math.ceil(rect.w / cell)
    rows = math.ceil(rect.h / cell)
    small = cover_image(frame, rect).resize((cols, rows), Image.Resampling.BOX)
    return [
        [rgb_to_rgb565(small.getpixel((col, row))) for col in range(cols)] for row in range(rows)
    ]


def _painted_cells(runs: list[str], frame: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """How often each cell of the frame is painted, asserting every fill is its colour."""
    cells = _frame_cells(frame, rect, cell)
    rows, cols = len(cells), len(cells[0])
    covered = [[0] * cols for _ in range(rows)]
    for run in runs:
        x, y, width, height, colour = (int(part) for part in run[len("fill ") :].split(","))
        first_col = (x - rect.x) // cell
        last_col = math.ceil((x - rect.x + width) / cell)
        first_row = (y - rect.y) // cell
        last_row = math.ceil((y - rect.y + height) / cell)
        for row in range(first_row, last_row):
            for col in range(first_col, last_col):
                assert cells[row][col] == colour, (
                    f"the run at ({x}, {y}) paints {colour} over the frame's {cells[row][col]}"
                )
                covered[row][col] += 1
    return covered


def _coverage(runs: list[str], rect: Rect) -> Image.Image:
    """Every pixel of `rect` the program paints."""
    mask = Image.new("L", (rect.w, rect.h), 0)
    draw = ImageDraw.Draw(mask)
    for run in runs:
        x, y, width, height, _colour = (int(field) for field in run[len("fill ") :].split(","))
        draw.rectangle(
            [x - rect.x, y - rect.y, x - rect.x + width - 1, y - rect.y + height - 1], fill=1
        )
    return mask


def _play(planner: DeltaPlanner, frame: Image.Image, limit: int = 2000) -> list[list[str]]:
    """Every pass the planner sends for `frame`, until it has nothing left to do."""
    passes: list[list[str]] = []
    for _ in range(limit):
        runs = planner.plan(frame).runs
        passes.append(runs)
        if not runs:
            return passes
    raise AssertionError(f"the planner did not settle in {limit} passes")


def _planner(quality: str, rect: Rect = RECT, **kwargs: object) -> DeltaPlanner:
    """A planner set up the way a stream of `quality` into `rect` is."""
    profile = QUALITY[quality]
    settings: dict[str, object] = {
        "cell": profile.cell,
        "band": profile.band,
        "max_runs": profile.max_runs,
        "paint_runs": profile.paint_runs,
        "detail_cell": profile.detail_cell,
        "detail_runs": profile.detail_runs,
        "cover": True,
        "progressive": True,
    }
    settings.update(kwargs)
    return DeltaPlanner(rect, **settings)  # type: ignore[arg-type]


def test_the_first_frame_paints_the_rectangle_and_an_identical_one_sends_nothing():
    """The picture arrives whole; a frame that shows what the panel shows sends nothing."""
    planner = DeltaPlanner(RECT, cell=8)

    first = planner.plan(_scene()).runs
    again = planner.plan(_scene()).runs

    assert _coverage(first, RECT).getextrema() == (1, 1), "the first pass covers the area"
    assert again == [], "nothing moved, so nothing is sent"
    assert planner.frames == 2, "the empty pass is still a frame"


def test_the_arrival_paints_the_whole_rectangle_at_each_of_its_layers():
    """Arrival is blocks sharpening, never a patch over a coarser layer.

    Each layer paints every cell of the rectangle at its own cell, so the panel never
    holds two densities at once - a layer planned against the one below it would leave the
    coarser blocks' edges wherever the two agree, which is the mosaic a viewer reports.
    """
    frame = cover_image(_scene(), RECT, resample=Image.Resampling.BOX)
    planner = _planner("mid", cover=True)
    passes = _play(planner, frame)

    layers = planner.layers
    assert len(passes) >= len(layers)
    for runs, cell in zip(passes, layers, strict=False):
        assert _coverage(runs, RECT).getextrema() == (1, 1), f"the {cell} px pass left a gap"
        covered = _painted_cells(runs, frame, RECT, cell)
        assert all(count == 1 for row in covered for count in row), (
            f"the {cell} px pass is the frame's own cells there, once each"
        )


@pytest.mark.parametrize("quality", list(QUALITY))
def test_every_pass_after_the_arrival_fits_the_slot_a_frame_gets(quality):
    """A pass holds the display for its run count, so a long one is a slideshow.

    The layers and the picture are a one-time cost - the picture arriving - and each is
    bounded by the budgets that buy density. The one extra pass of detail is bounded too.
    Every pass after that is a delta inside the frame's slot.
    """
    profile = QUALITY[quality]
    planner = _planner(quality, cover=True)
    layers = len(planner.layers)
    detail = profile.detail_runs if profile.detail_cell is not None else 0
    budgets = [min(ARRIVAL_RUNS, profile.paint_runs)] * (layers - 1)
    budgets += [profile.paint_runs, detail]
    for index, runs in enumerate(_play(planner, _textured(RECT))):
        budget = budgets[index] if index < len(budgets) else profile.max_runs
        assert len(runs) <= budget, f"{len(runs)} runs in pass {index}, budgeted {budget}"


def test_a_picture_is_drawn_whole_at_the_cell_its_budget_affords():
    """The picture arrives in one pass at one density - never in patches at two.

    The coarse layers in front of it are each whole as well, so no pass ever leaves part
    of the rectangle at one cell and the rest at another: that mixture is what a viewer
    reports as a broken picture, and no detail painted on top of it repairs the edges.
    """
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = DeltaPlanner(plane, cell=MIN_CELL_PX, paint_runs=9000, cover=True, progressive=True)

    passes = _play(planner, frame)

    assert len(passes) == len(planner.layers) + 1, "the layers, then the picture itself"
    assert planner.cell == MIN_CELL_PX, "the budget paid for the page's own cell"
    assert passes[-1] == [], "and then the stream goes quiet"
    for runs in passes[:-1]:
        assert _coverage(runs, plane).getextrema() == (1, 1), "every pass covers the area"


def test_a_smooth_frame_is_drawn_at_the_display_s_own_pixel():
    """High asks for one pixel per block, and a ramp costs little enough to get it."""
    plane = Rect(0, 0, 64, 48)
    planner = _planner("high", rect=plane, cover=True, paint_runs=12_000)

    _play(planner, _gradient(plane, 0))

    assert planner.cell == MIN_CELL_PX, "the smooth frame landed on the display's own pixel"


def test_high_spends_one_extra_pass_on_the_detail_it_could_not_afford():
    """The picture lands where its time allows; once quiet, it is repainted finer.

    A photograph cannot be drawn at two pixels within the time a picture may take, so High
    lands at three and keeps its updates cheap. A calm scene is worth the density back: one
    more whole pass, at two pixels, in the frame's own cells.
    """
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=12_000)

    passes = _play(planner, frame)
    landed = [len(runs) for runs in passes]
    detail = passes[-2]

    assert planner.detail_cell == 2
    assert detail, "the quiet scene was repainted finer"
    assert planner.cell == 2, "and the picture is now at two pixels"
    assert planner.settled
    assert _coverage(detail, plane).getextrema() == (1, 1), "the extra pass is the whole area"
    covered = _painted_cells(detail, frame, plane, 2)
    assert all(count == 1 for row in covered for count in row), "every cell at the finer one"
    assert landed.index(len(detail)) > 0, "and it comes after the picture, not instead of it"


def test_the_extra_pass_comes_while_the_scene_is_merely_calm():
    """A live camera never sends a perfectly empty frame, so calm is enough.

    A doorbell moves a few cells every second: waiting for a frame with nothing at all in
    it is waiting for ever, and the picture stayed coarse because of it. A frame whose
    update costs a sliver of the slot lets the whole pass take its place - and that pass
    paints this very frame, so none of those cells is lost.
    """
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=12_000)
    for _ in range(len(planner.layers)):
        planner.plan(frame)

    reasons = []
    for step in range(6):
        # a couple of cells of noise, never an empty frame
        noisy = frame.copy()
        noisy.paste((255, 0, 0), (step * 4, 4, step * 4 + 4, 8))
        planned = planner.plan(noisy)
        reasons.append(planned.reason)
        assert planned.runs, "every frame paints something"

    assert WHOLE_DETAIL in reasons, "the calm frame was repainted at the finer cell"
    assert planner.cell == 2


def test_a_frame_that_needs_its_slot_keeps_its_updates():
    """A moving scene is not traded for detail: its pass is what a viewer needs now."""
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=12_000)
    for _ in range(len(planner.layers)):
        planner.plan(frame)

    moved = frame.point(lambda value: min(255, value + 120))  # type: ignore[arg-type]
    planned = planner.plan(moved)

    assert planned.reason != WHOLE_DETAIL, "a big change keeps the pass it needs"
    assert len(planned.runs) <= planner.max_runs
    assert planner.cell == 3, "the picture is still at the cell it landed on"


def test_the_extra_pass_is_spent_once_per_stream():
    """A still camera does not keep repainting itself finer: one pass, then silence."""
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=12_000)

    passes = _play(planner, frame)
    again = [planner.plan(frame) for _ in range(3)]

    assert [planned.runs for planned in again] == [[], [], []], (
        "nothing is owed after the detail pass"
    )
    assert len(passes) - 1 == len(planner.layers) + 1, "the layers, the picture, the detail"


def test_a_preset_without_an_extra_pass_never_sends_one():
    """Medium and Low spend their time on frames, so their picture is what it is."""
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("mid", rect=plane)

    passes = _play(planner, frame)

    assert planner.detail_cell is None
    assert len(passes) == len(planner.layers) + 1, "the layers and the picture, nothing else"


def test_no_extra_pass_when_its_budget_cannot_reach_a_finer_cell():
    """A detail budget too small for even one cell finer sends nothing, not a patch."""
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=MIN_FRAME_RUNS)
    for _ in range(len(planner.layers)):
        planner.plan(frame)
    _play(planner, frame)
    landed = planner.cell

    assert planner.plan(frame).runs == [], "the picture is done at the cell it landed on"
    assert planner.cell == landed, "and a pass never makes it coarser to fake detail"


def test_the_extra_pass_says_why_it_is_a_whole_paint():
    """The line the stream logs names it, like every other whole paint."""
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = _planner("high", rect=plane, paint_runs=900, detail_runs=12_000)
    reasons = []
    for _ in range(40):
        if planner.settled:
            break
        reasons.append(planner.plan(frame).reason)

    assert WHOLE_DETAIL in reasons


def test_a_picture_too_busy_for_its_cell_is_drawn_a_cell_coarser_whole():
    """A frame whose cells do not fit its budget gives up a cell, never its colours.

    Merging colours that merely look alike would fit the same pass, and it is what turns a
    gradient into flat patches whose edges a viewer sees. The picture is drawn one cell
    coarser instead - evenly, whole, and in the frame's own colours.
    """
    plane = Rect(0, 0, 96, 64)
    frame = _textured(plane)
    planner = DeltaPlanner(plane, cell=MIN_CELL_PX, paint_runs=300, cover=True, progressive=True)

    passes = _play(planner, frame)

    picture = passes[-2]
    assert planner.cell > MIN_CELL_PX, "the density gave way, not the budget"
    assert len(picture) <= 300
    assert _coverage(picture, plane).getextrema() == (1, 1), "the whole picture, one cell"
    covered = _painted_cells(picture, frame, plane, planner.cell)
    assert all(count == 1 for row in covered for count in row), "each cell once, in its colour"


def test_a_moving_subject_costs_runs_for_its_edges_not_the_whole_rectangle():
    """What moved is what is painted: a subject in the middle is a few dozen fills."""
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene())

    moved = planner.plan(_scene(subject_x=140)).runs

    cells = _painted_cells(moved, _scene(subject_x=140), RECT, 8)
    painted = sum(1 for row in cells for count in row if count)
    assert 0 < painted < sum(len(row) for row in cells) // 4, "only the subject's own cells"


def test_noise_inside_the_dead_band_costs_less_than_a_real_change():
    """A dead band is what makes sensor noise cheap: a cell that barely moved is not sent."""
    planner = DeltaPlanner(RECT, cell=8, band=DEAD_BAND)
    frame = _scene()
    planner.plan(frame)

    noisy = sum(len(planner.plan(_noisy(frame, 2.0, seed)).runs) for seed in range(3))
    moved = len(planner.plan(frame.point(lambda value: min(255, value + 60))).runs)  # type: ignore[arg-type]

    assert noisy == 0, "noise inside the band costs nothing"
    assert moved > 0, "and a real change is what the band does not hide"


def test_an_idle_camera_keeps_its_density_and_stops_sending():
    """Nothing moved and nothing is owed, so the stream goes quiet."""
    planner = _planner("mid", cover=True, paint_runs=12_000)
    _play(planner, _scene())

    assert planner.settled, "the picture is on the panel"
    assert planner.cell == QUALITY["mid"].cell, "at the density the page asked for"
    assert planner.plan(_scene()).runs == []


def test_a_repaint_paints_the_whole_rectangle_again():
    """A picture the panel may no longer show is not left to the deltas."""
    planner = DeltaPlanner(RECT, cell=8)
    first = planner.plan(_scene())
    assert planner.plan(_scene()).runs == [], "nothing moved, so nothing is sent"

    planner.repaint()
    again = planner.plan(_scene())

    assert again.runs == first.runs, "the same picture, sent again"
    assert first.whole and again.whole, "both paint the rectangle whole"
    assert planner.plan(_scene()).runs == [], "and the picture is current again"


def test_a_repaint_starts_the_arrival_over():
    """A repair is the cheapest pass that puts something back: the coarsest layer again."""
    planner = DeltaPlanner(RECT, cell=4, progressive=True)
    first = planner.plan(_scene())
    assert planner.converging, "the rest of the arrival is still owed"

    planner.repaint()
    repeated = planner.plan(_scene())

    assert repeated.runs == first.runs, "the arrival starts again at its coarsest layer"


def test_a_full_paint_leaves_no_pixel_of_the_rectangle_unpainted():
    """The picture is the whole area, background included - what a delta needs."""
    planner = DeltaPlanner(RECT, cell=8)

    first = planner.plan(_scene()).runs
    planner.repaint()
    again = planner.plan(_scene(subject_x=140)).runs

    for runs, where in ((first, "the first frame"), (again, "a repaint")):
        assert _coverage(runs, RECT).getextrema() == (1, 1), f"{where} left a gap"


def test_every_painted_run_is_inside_the_rectangle_and_ordered_top_to_bottom():
    """A program must not paint outside its rectangle, and reads as a scan."""
    planner = DeltaPlanner(Rect(16, 8, 120, 80), cell=6)
    runs = planner.plan(_scene()).runs

    tops = []
    for run in runs:
        x, y, width, height, _colour = (int(field) for field in run[len("fill ") :].split(","))
        assert 16 <= x and x + width <= 136, "outside the rectangle's columns"
        assert 8 <= y and y + height <= 88, "outside its rows"
        tops.append(y)

    assert tops == sorted(tops), "painted top to bottom"


def test_a_painted_run_carries_the_display_colour_of_the_cell():
    """Every fill is one RGB565 of the frame: no colour the panel cannot show."""
    plane = Rect(0, 0, 8, 4)
    image = Image.new("RGB", (plane.w, plane.h), (255, 0, 0))

    runs = DeltaPlanner(plane, cell=1, cover=True).plan(image).runs

    assert len(runs) == 1
    assert runs[0].endswith(f",{rgb_to_rgb565((255, 0, 0))}")


def test_rgb888_variations_in_one_rgb565_bucket_make_one_display_colour():
    """The planner merges what the Nextion can show, not source RGB888 noise."""
    plane = Rect(0, 0, 8, 4)
    colours = ((40, 80, 120), (47, 83, 127))
    display_colour = rgb_to_rgb565(colours[0])
    assert rgb_to_rgb565(colours[1]) == display_colour
    image = Image.new("RGB", (plane.w, plane.h))
    image.putdata([colours[(x + y) % 2] for y in range(plane.h) for x in range(plane.w)])

    runs = DeltaPlanner(plane, cell=1, cover=True).plan(image).runs

    assert len(runs) == 1
    assert runs[0].endswith(f",{display_colour}")


def test_a_pass_too_small_for_the_change_keeps_the_most_visible_of_it():
    """A truncated pass sends the changes that show, not the top of the frame.

    A frame whose every cell moved a little, and one block that changed completely: a
    budget for a third of them is spent on the block, wherever it is in the rectangle -
    which is what keeps a moving subject in front of a slow, faint drift of the room.
    """
    plane = Rect(0, 0, 96, 64)
    planner = DeltaPlanner(plane, cell=8, band=DEAD_BAND, max_runs=MIN_FRAME_RUNS)
    frame = _textured(plane, block=8, grain=8)
    planner.plan(frame)
    changed = frame.point(lambda value: min(255, value + 40))  # type: ignore[arg-type]
    block = Rect(0, 56, 8, 8)
    ImageDraw.Draw(changed).rectangle(
        [block.x, block.y, block.right - 1, block.bottom - 1], fill=(0, 0, 0)
    )

    runs = planner.plan(changed).runs

    assert len(runs) == MIN_FRAME_RUNS, "the pass is exactly its budget"
    assert any(_touches(run, block) for run in runs), "the block that changed is in it"
    assert planner.converging, "and the rest of the frame is owed"


def _touches(run: str, area: Rect) -> bool:
    """Whether a ``fill`` instruction paints any pixel of ``area``."""
    x, y, width, height = (int(field) for field in run[len("fill ") :].split(",")[:4])
    return x < area.right and x + width > area.x and y < area.bottom and y + height > area.y


def test_a_gradient_keeps_its_own_steps_instead_of_becoming_flat_patches():
    """A merge tolerance chops a ramp into patches whose edges are the artefacts."""
    from custom_components.nspanel_haui.haui.picture.image_stream import _grid, _merged

    plane = Rect(0, 0, 120, 24)
    frame = Image.new("RGB", (plane.w, plane.h))
    pixels = frame.load()
    for x in range(plane.w):
        shade = 20 + x
        for y in range(plane.h):
            pixels[x, y] = (shade, shade, shade)

    grid = _grid(cover_image(frame, plane, resample=Image.Resampling.BOX), plane, 1)
    spans = _merged(grid)

    bands = {span.rgb565 for span in spans}
    assert len(bands) == len({colour for row in grid for colour in row}), (
        "every display colour of the ramp is painted, or the ramp lost steps"
    )
    assert max(span.cover.width for span in spans) <= 8, "a wide band of one colour is a flat patch"


def test_equal_cells_merge_into_tall_rectangles_rather_than_one_fill_per_row():
    """A flat area is one fill: rows are joined over the same columns, not per row."""
    plane = Rect(0, 0, 32, 32)
    image = Image.new("RGB", (32, 32), (10, 200, 30))

    runs = DeltaPlanner(plane, cell=4, cover=True).plan(image).runs

    assert len(runs) == 1
    _x, _y, width, height, _colour = (int(part) for part in runs[0][len("fill ") :].split(","))
    assert (width, height) == (32, 32), "one rectangle for one colour"


def test_a_frame_and_a_still_picture_are_merged_by_the_same_cover():
    """A stream frame and a cover must not disagree about how cells become runs."""
    from custom_components.nspanel_haui.haui.picture.cells import cover_rectangles
    from custom_components.nspanel_haui.haui.picture.image_stream import _grid, _merged

    frame = _textured(RECT)
    grid = _grid(cover_image(frame, RECT, resample=Image.Resampling.BOX), RECT, 4)

    spans = _merged(grid)
    rects = cover_rectangles(
        len(grid),
        len(grid[0]),
        same=lambda row, col, grow, gcol: grid[row][col] == grid[grow][gcol],
    )

    assert [span.cover for span in spans] == list(rects)


@pytest.mark.parametrize("cell", [MIN_CELL_PX - 5, MIN_CELL_PX, DEFAULT_CELL_PX, 999])
def test_the_cell_size_is_clamped_instead_of_refused(cell):
    """A caller that asks for an unusable density gets the nearest usable one."""
    planner = DeltaPlanner(RECT, cell=cell)

    assert MIN_CELL_PX <= planner.cell <= MAX_CELL_PX


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"band": -1}, "dead band"),
        ({"band": 256}, "dead band"),
        ({"max_runs": MIN_FRAME_RUNS - 1}, "runs a pass"),
        ({"max_runs": 100_000}, "runs a pass"),
        ({"paint_runs": MIN_FRAME_RUNS}, "runs a picture"),
        ({"paint_runs": 100_000}, "runs a picture"),
    ],
)
def test_an_impossible_setting_is_refused_by_name(kwargs, message):
    """A bad budget must not become a stream that silently paints nothing."""
    with pytest.raises(ImageStreamError, match=message):
        DeltaPlanner(RECT, **kwargs)


def test_a_pass_budget_is_the_slot_between_two_frames():
    """The budget follows the frame rate: a pass that outlasts its slot is a slideshow."""
    for quality, profile in QUALITY.items():
        assert profile.max_runs == slot_runs(profile.fps), quality
        assert abs(profile.max_runs - round(FILLS_PER_SECOND / profile.fps)) <= 1, quality


def test_the_finest_quality_aims_at_the_display_s_own_pixel():
    """High asks for one display pixel per cell - the finest the panel can show.

    Asking is not getting: a photograph costs about one fill per pixel of it, so the
    picture's own budget draws a busy frame a cell or two coarser, and the diagnostics
    reports the cell it landed on. A smooth scene does land on the display's own pixel.
    """
    assert QUALITY["high"].cell == 1, "the finest preset is the display's own pixel"
    assert QUALITY["high"].cell == MIN_CELL_PX
    assert DeltaPlanner(RECT, cell=0).cell == MIN_CELL_PX, "a request below it is clamped"
    assert QUALITY["mid"].cell > QUALITY["high"].cell
    assert QUALITY["low"].cell > QUALITY["mid"].cell


@pytest.mark.parametrize("quality", list(QUALITY))
def test_the_layers_end_at_the_picture_s_own_cell(quality):
    """The last layer is the picture: no layer lands on a density already finer than it."""
    cell = QUALITY[quality].cell
    planner = DeltaPlanner(RECT, cell=cell, progressive=True)

    assert planner.layers[-1] == cell, "the picture itself is the last layer"
    assert list(planner.layers) == sorted(set(planner.layers), reverse=True), "coarse to fine"
    assert set(planner.layers[:-1]) <= set(STARTUP_CELLS), "the ones in front are the ladder"


@pytest.mark.parametrize("quality", list(QUALITY))
def test_a_gradient_that_drifts_inside_the_band_sends_nothing(quality):
    """A picture that drifts by less than the band costs the panel nothing."""
    plane = Rect(0, 0, 64, 48)
    profile = QUALITY[quality]
    planner = DeltaPlanner(plane, cell=profile.cell, band=profile.band, cover=True)
    _play(planner, _gradient(plane, 0))
    assert planner.settled

    assert planner.plan(_gradient(plane, profile.band // 3)).runs == []


def test_a_clone_plans_without_touching_the_planner_it_came_from():
    """A frame is planned on a copy, so the worker's planner is not written off it."""
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene())

    copy = planner.clone()
    copy.plan(_scene(subject_x=170))
    copy.repaint()

    assert planner._model != copy._model, "the copy moved on its own"
    assert not planner._repaint, "and a repaint asked of the copy is not the original's"
    assert planner.frames + 1 == copy.frames


def test_a_whole_paint_says_why_it_is_one():
    """Every whole paint names its reason, so a log line can tell them apart."""
    planner = DeltaPlanner(RECT, cell=8, progressive=True)
    assert planner.plan(_scene()).reason == WHOLE_FIRST_FRAME, "the first pass of a stream"

    planner.repaint()
    assert planner.plan(_scene()).reason == WHOLE_REPAIR, "after something else painted the area"

    layer = _planner("mid", rect=RECT)
    layer.plan(_scene())
    assert layer.plan(_scene()).reason == WHOLE_LAYER, "a layer of the arrival"


def test_a_frame_that_changed_everywhere_is_finished_over_the_passes_after_it():
    """More moved than one pass carries: it sends what shows most and says so.

    A picture that changed everywhere used to be painted again coarser - a whole area of
    blocks for a frame that had only to be patched. The pass keeps its budget, the frame
    is what the passes after it finish, and each of them is planned again from the same
    frame: no second snapshot, and no trace of the frame before.
    """
    plane = Rect(0, 0, 96, 64)
    planner = DeltaPlanner(plane, cell=MIN_CELL_PX, max_runs=400, cover=True, progressive=True)
    frame = _textured(plane)
    _play(planner, frame)
    assert planner.settled
    changed = frame.point(lambda value: min(255, value + 90))  # type: ignore[arg-type]

    runs = planner.plan(changed).runs

    assert 0 < len(runs) <= planner.max_runs, "one bounded pass"
    assert planner.converging, "and it reports the frame unfinished"
    assert not planner.settled
    passes = 1
    while planner.converging:
        planner.plan(changed)
        passes += 1
    assert passes <= MAX_CHAINED_PASSES, "a frame is chased for a bounded number of passes"


def test_a_busy_scene_still_spends_one_bounded_pass_on_what_moved():
    """A panning picture keeps the pass short: that trickle is why a camera is watchable."""
    frame = _scene()
    planner = DeltaPlanner(RECT, cell=4, max_runs=600, cover=True)

    planner.plan(frame)
    for x in range(4, 60, 4):
        runs = planner.plan(_scene(subject_x=100 + x)).runs
        assert 0 < len(runs) <= 600, f"{len(runs)} runs for a moving scene"


def test_whole_paints_the_rectangle_in_one_program_for_a_replay():
    """A card is replayed, not streamed: it takes the picture in a single program."""
    frame = _textured(RECT)
    planner = DeltaPlanner(RECT, cell=2, cover=True)

    runs = planner.whole(frame, budget=20_000)

    assert _coverage(runs, RECT).getextrema() == (1, 1), "the area, whole"
    assert planner.cell == 2, "at the density asked for when the budget pays for it"
    assert planner.settled


def test_whole_paints_coarser_when_the_replay_budget_cannot_hold_the_density():
    """A replay that would be thousands of runs is drawn one cell coarser instead."""
    frame = _textured(RECT)
    planner = DeltaPlanner(RECT, cell=MIN_CELL_PX, cover=True)

    runs = planner.whole(frame, budget=300)

    assert len(runs) <= 300
    assert planner.cell > MIN_CELL_PX, "the density gave way, not the budget"


def test_a_cropped_frame_fills_the_rectangle_instead_of_banding_it():
    """A wide frame in a tall area is cropped, so no band of empty margins is painted."""
    plane = Rect(0, 0, 80, 120)
    frame = Image.new("RGB", (160, 60), (10, 20, 30))
    ImageDraw.Draw(frame).rectangle([0, 20, 159, 39], fill=(200, 30, 30))

    runs = DeltaPlanner(plane, cell=2, cover=True).plan(frame).runs

    assert _coverage(runs, plane).getextrema() == (1, 1)
    assert len({run.rsplit(",", 1)[1] for run in runs}) <= 2, "only the crop is painted"


def test_a_fit_image_keeps_the_margins_the_picture_s_own_colour():
    """A letterboxed frame is drawn like a still one, margins and all."""
    plane = Rect(0, 0, 80, 120)
    frame = Image.new("RGB", (160, 40), (200, 30, 30))
    canvas, colour = fit_image(frame, plane)

    runs = DeltaPlanner(plane, cell=4).plan(frame).runs

    assert _coverage(runs, plane).getextrema() == (1, 1)
    assert canvas.size == (plane.w, plane.h), "the canvas is the rectangle"
    assert rgb_to_rgb565((200, 30, 30)) == colour, "and its margins are the picture's colour"


def test_the_defaults_are_one_frame_of_a_full_page_rectangle():
    """A planner with no settings is a mid-density stream of a page-sized area."""
    planner = DeltaPlanner(RECT)

    assert planner.cell == DEFAULT_CELL_PX
    assert planner.max_runs == slot_runs(3.0)
    assert planner.paint_runs == FIRST_PAINT_RUNS

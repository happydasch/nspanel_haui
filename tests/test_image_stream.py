"""The delta planner: what a camera stream actually sends to the panel.

These tests drive the planner the way a stream does - a sequence of frames - and
assert the properties the feature rests on: an idle camera sends nothing, a moving
subject costs runs proportional to what moved, noise and flicker inside the dead
band never reach the display, and a frame over the budget makes the picture
coarser instead of slower.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from custom_components.nspanel_haui.haui.picture.image_program import Rect, cover_image, fit_image
from custom_components.nspanel_haui.haui.picture.image_stream import (
    DEAD_BAND,
    DEFAULT_CELL_PX,
    DEFAULT_FRAME_RUNS,
    FIRST_FRAME_RUNS,
    MAX_CELL_PX,
    MAX_FIRST_FRAME_RUNS,
    MIN_CELL_PX,
    MIN_FRAME_RUNS,
    QUALITY,
    DeltaPlanner,
    ImageStreamError,
    _within,
)
from custom_components.nspanel_haui.haui.utils.color import rgb565_to_rgb, rgb_to_rgb565
from custom_components.nspanel_haui.hub.camera_stream import snapshot_size

RECT = Rect(0, 0, 240, 160)
SRC = (480, 320)


def _gradient(plane: Rect, drift: int) -> Image.Image:
    """A smooth picture whose every channel is ``drift`` off the previous one."""
    image = Image.new("RGB", (plane.w, plane.h))
    pixels = image.load()
    for y in range(plane.h):
        for x in range(plane.w):
            base = 60 + (x * 3) % 80
            pixels[x, y] = (base + drift, base + drift, base + drift)
    return image


def _scene(subject_x: int = 100, subject_y: int = 160, flicker: float = 0.0) -> Image.Image:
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
    if flicker:
        pixels = image.load()
        for y in range(SRC[1]):
            for x in range(SRC[0]):
                red, green, blue = pixels[x, y]
                pixels[x, y] = (
                    min(255, int(red * (1 + flicker))),
                    min(255, int(green * (1 + flicker))),
                    min(255, int(blue * (1 + flicker))),
                )
    return image


def _noisy(image: Image.Image, sigma: float, seed: int) -> Image.Image:
    """Add sensor noise: what makes frame-to-frame diffing unusable."""
    rnd = random.Random(seed)
    noisy = image.copy()
    pixels = noisy.load()
    for y in range(0, SRC[1]):
        for x in range(0, SRC[0]):
            red, green, blue = pixels[x, y]
            shift = rnd.gauss(0, sigma)
            pixels[x, y] = (
                max(0, min(255, int(red + shift))),
                max(0, min(255, int(green + shift))),
                max(0, min(255, int(blue + shift))),
            )
    return noisy


def _photograph(rect: Rect, seed: int = 7) -> Image.Image:
    """A frame as dear to paint as a camera's: per-channel detail over a ramp.

    Deterministic noise from a fixed seed - the shape a snapshot has, and the one
    that decides whether a quality's budget buys its own cell or one coarser.
    """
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


def _frame_cells(frame: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """The colours the frame itself has per cell, computed without the planner.

    ``image_stream._grid`` is deliberately not used: a test that asserted against
    it would agree with any smoothing that had crept back into it.
    """
    cols = math.ceil(rect.w / cell)
    rows = math.ceil(rect.h / cell)
    small = cover_image(frame, rect).resize((cols, rows), Image.Resampling.BOX)
    return [
        [rgb_to_rgb565(small.getpixel((col, row))) for col in range(cols)] for row in range(rows)
    ]


def test_the_first_frame_paints_the_rectangle_and_an_identical_one_sends_nothing():
    """A stream starts with a still image and then costs nothing while nothing moves."""
    planner = DeltaPlanner(RECT)

    first = planner.plan(_scene())

    assert planner.full_paints == 1
    assert first, "the first frame has to paint something"
    assert not first[0].startswith(f"fill {RECT.x},{RECT.y},{RECT.w},{RECT.h},"), (
        "the picture is not painted over a background clear first"
    )
    assert _coverage(first, RECT).getextrema() == (1, 1), "every pixel of it is painted"
    assert planner.plan(_scene()) == []


def test_a_moving_subject_costs_runs_for_its_edges_not_the_whole_rectangle():
    """What moves is painted; the flat interior that did not move is not."""
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene(subject_x=100))

    moved = planner.plan(_scene(subject_x=116))

    house = math.ceil(RECT.w / planner.cell) * math.ceil(RECT.h / planner.cell)
    assert moved, "a subject that walked 16 px must be repainted somewhere"
    assert len(moved) < house // 4, f"{len(moved)} runs for a 16 px move is not a delta"


def test_noise_and_flicker_inside_the_dead_band_never_reach_the_display():
    """The whole point of the painted model: jitter is not a change."""
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene())

    jittered = planner.plan(_noisy(_scene(flicker=0.02), sigma=4, seed=1))

    assert len(jittered) <= 4, f"{len(jittered)} runs for a flickering, noisy subject"


def test_a_picture_that_changed_everywhere_is_painted_whole_at_its_own_detail():
    """One big change is a whole paint, not a permanent step down in density.

    A light switching on, a camera's night mode changing: the frame is over an
    update's budget everywhere, and answering that with a coarser grid for the rest
    of the stream is how a picture ends up a mosaic because of one moment.
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import WHOLE_EVERYWHERE

    rect = Rect(0, 0, 240, 160)
    calm = _photograph(rect)
    # A light comes on: every pixel of the scene moves, so an update - which merges
    # only cells of the very same colour - would paint every cell on its own, while
    # a whole paint of the same picture merges within the paint tolerance.
    brighter = calm.point(lambda value: min(255, value + 40))
    planner = DeltaPlanner(rect, cell=4, max_runs=600, first_runs=FIRST_FRAME_RUNS)
    planner.plan(calm)
    settled = planner.cell

    runs = planner.plan(brighter)

    assert planner.cell == settled, "one busy frame must not coarsen the stream"
    assert planner.full_reason == WHOLE_EVERYWHERE
    assert len(runs) <= planner.first_runs
    assert planner.plan(brighter) == [], "and the picture is current again"


def test_a_scene_that_is_simply_too_busy_still_coarsens():
    """A frame too big even as a whole paint is what a coarser grid is for."""
    from custom_components.nspanel_haui.haui.picture.image_stream import WHOLE_COARSER

    planner = DeltaPlanner(RECT, cell=2, max_runs=MIN_FRAME_RUNS, first_runs=MIN_FRAME_RUNS)

    planner.plan(_scene())

    assert planner.cell > 2
    assert planner.full_reason == WHOLE_COARSER


def test_a_frame_over_the_budget_is_replanned_coarser_before_it_is_sent():
    """A stream never spends more than its budget; it loses detail instead."""
    planner = DeltaPlanner(RECT, cell=4, max_runs=300, first_runs=300)

    runs = planner.plan(_scene())

    assert planner.cell > 4, "a frame over the budget has to be replanned coarser"
    assert len(runs) <= 300 or planner.cell == MAX_CELL_PX
    assert _coverage(runs, RECT).getextrema() == (1, 1), (
        "the replanned frame is still one full paint, not a fine one plus a repaint"
    )
    assert planner.full_paints == 1


def test_an_update_never_exceeds_its_own_budget():
    """A delta is what has to be cheap; the full paint that showed the picture is not."""
    planner = DeltaPlanner(RECT, cell=2, max_runs=120)

    for step in range(6):
        before = planner.full_paints
        runs = planner.plan(_noisy(_scene(subject_x=100 + step * 12), sigma=20, seed=step))
        budget = planner.first_runs if planner.full_paints > before else planner.max_runs
        assert len(runs) <= budget or planner.cell == MAX_CELL_PX, (
            f"frame {step}: {len(runs)} runs at cell {planner.cell}, budget {budget}"
        )


def test_an_idle_camera_keeps_its_cell_size_and_stops_sending():
    """Nothing to sharpen means nothing to repaint, so the resolution settles."""
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene())
    settled = planner.cell

    for _ in range(6):
        assert planner.plan(_scene()) == []

    assert planner.cell == settled
    assert planner.full_paints == 1


def test_a_repaint_paints_the_whole_rectangle_again():
    """A picture the panel may no longer show is not left to the deltas.

    Every cell painted again is what only a full paint sends, and a stream never
    sends one by itself: without this, anything that painted over the rectangle - a
    page's own widgets, a pass the panel dropped - left the deltas composing on top
    of it.
    """
    planner = DeltaPlanner(RECT, cell=8)
    first = planner.plan(_scene())
    assert planner.plan(_scene()) == [], "nothing moved, so nothing is sent"

    planner.repaint()
    again = planner.plan(_scene())

    assert again == first, "the same picture, sent again"
    assert planner.full_paints == 2
    assert planner.plan(_scene()) == [], "and the picture is current again"


def test_a_repaint_during_startup_repeats_the_current_layer():
    """A pass that failed mid-startup is painted again, at the same coarseness.

    Jumping to the full-detail picture would be the slowest paint there is, on a
    panel that has just shown it cannot keep up with a coarse one.
    """
    image = _scene()
    planner = DeltaPlanner(RECT, cell=4, progressive=True)
    first = planner.plan(image)
    assert planner.starting_up

    planner.repaint()
    repeated = planner.plan(image)

    assert planner.starting_up, "the coarse layer is being painted again"
    assert repeated == first, "the layer that was not acknowledged, sent again"


def _coverage(runs: list[str], rect: Rect) -> Image.Image:
    """Every pixel of ``rect`` the program paints, in the order it paints them."""
    mask = Image.new("L", (rect.w, rect.h), 0)  # the page, before the program
    draw = ImageDraw.Draw(mask)
    for run in runs:
        x, y, width, height, _colour = (int(field) for field in run[len("fill ") :].split(","))
        draw.rectangle(
            [x - rect.x, y - rect.y, x - rect.x + width - 1, y - rect.y + height - 1], fill=1
        )
    return mask


def _display_blocks(frame: Image.Image, rect: Rect, cell: int) -> list[list[int]]:
    """The colour the display shows at each ``cell``-pixel block of ``rect``.

    The reduction the display does - ``BOX`` over the block, quantised to its colour
    - computed without ``image_stream._grid``, so a test that asserts against it
    cannot agree with whatever that grid had become.
    """
    canvas = cover_image(frame, rect, resample=Image.Resampling.BOX)
    cols = math.ceil(rect.w / cell)
    rows = math.ceil(rect.h / cell)
    raw = canvas.resize((cols, rows), Image.Resampling.BOX).tobytes()
    return [
        [
            rgb_to_rgb565((raw[at], raw[at + 1], raw[at + 2]))
            for at in range(row * cols * 3, (row + 1) * cols * 3, 3)
        ]
        for row in range(rows)
    ]


@pytest.mark.parametrize("rect", [Rect(0, 52, 480, 268), Rect(0, 52, 320, 428)])
def test_progressive_start_builds_each_layer_on_the_one_before_it(rect):
    """Each pass paints only what the one before it got wrong, never the area again.

    ``plan`` coarsens instead of repainting, so the ladder's first layer is what puts
    something on an empty panel and every pass after it - the picture itself included
    - is planned against what is already there (``DeltaPlanner._shown``). Punched one
    after another they show the picture: no cell ends up further from the frame's own
    colour than the dead band, which is the promise a skipped cell makes.
    """
    settings = dict(cell=4, cover=True)
    # The page's own frame, so the grid the planner sees and the one asserted against
    # are the same reduction of the same pixels.
    image = cover_image(_scene(), rect, resample=Image.Resampling.BOX)
    planner = DeltaPlanner(rect, **settings, progressive=True)

    first = planner.plan(image)
    assert _coverage(first, rect).getextrema() == (1, 1), "the first layer is the whole area"
    passes = [first]
    while planner.starting_up:
        passes.append(planner.plan(image))

    assert len(passes) == 4
    for runs in passes[1:]:
        assert _coverage(runs, rect).getextrema() != (1, 1), (
            "a pass over the picture already on the panel repaints only what is wrong"
        )

    layered = Image.new("RGB", (rect.w, rect.h))
    for runs in passes:
        draw = ImageDraw.Draw(layered)
        for run in runs:
            x, y, width, height, colour = map(int, run.removeprefix("fill ").split(","))
            draw.rectangle(
                (x - rect.x, y - rect.y, x - rect.x + width - 1, y - rect.y + height - 1),
                rgb565_to_rgb(colour),
            )

    cells = _display_blocks(image, rect, planner.cell)
    for row, colours in enumerate(cells):
        for col, colour in enumerate(colours):
            shown = rgb_to_rgb565(layered.getpixel((col * planner.cell, row * planner.cell)))
            assert _within(shown, colour, DEAD_BAND), (
                f"cell ({col}, {row}) is further from the frame than the dead band allows"
            )

    assert planner.plan(image) == [], "and the panel shows the picture, so nothing follows"


def test_a_full_paint_leaves_no_pixel_of_the_rectangle_unpainted():
    """The picture is the whole area, background included - what a delta needs.

    A frame that showed only the cells it thought had changed would leave the
    page's own background showing through wherever it did not paint, so a full
    paint has to cover every pixel. It does so with the picture's own blocks: there
    is no clear in front of them to fall back on.
    """
    planner = DeltaPlanner(RECT, cell=8)

    first = planner.plan(_scene())
    planner.repaint()
    again = planner.plan(_scene(subject_x=140))

    for runs, where in ((first, "the first frame"), (again, "a repaint")):
        assert _coverage(runs, RECT).getextrema() == (1, 1), f"{where} left a gap"


def test_every_painted_run_is_inside_the_rectangle_and_ordered_top_to_bottom():
    """A program must not paint outside its rectangle, and reads as a scan."""
    planner = DeltaPlanner(Rect(16, 8, 120, 80), cell=6)
    runs = planner.plan(_scene())

    tops = []
    for run in runs:
        x, y, width, height, _colour = (int(field) for field in run[len("fill ") :].split(","))
        assert x >= 16 and y >= 8
        assert x + width <= 136 and y + height <= 88
        tops.append(y)

    assert tops == sorted(tops)


def test_a_painted_run_carries_the_display_colour_of_the_cell():
    """The wire wants RGB565: the value a fill instruction carries on the panel."""
    planner = DeltaPlanner(RECT, cell=8)
    image = Image.new("RGB", SRC, (255, 0, 0))

    runs = planner.plan(image)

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

    runs = DeltaPlanner(plane, cell=1, cover=True).plan(image)

    assert len(runs) == 1
    assert runs[0].endswith(f",{display_colour}")


@pytest.mark.parametrize("rect", [Rect(0, 0, 320, 240), Rect(0, 0, 450, 270)])
@pytest.mark.parametrize("image_name", ["cat", "dog_1", "dog_2"])
def test_high_quality_progressive_photos_finish_at_two_pixels_or_finer(rect, image_name):
    """High includes its startup layers when budgeting a textured picture.

    These texture-heavy samples exposed the old six-second High picture budget:
    some settled on three-pixel cells. Use the camera's actual snapshot size and play
    every progressive pass: each fill carries the panel's RGB565 colour, and the final
    high-quality layer must preserve at least two-pixel detail.
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import _STARTUP_PASSES
    from custom_components.nspanel_haui.hub.camera_stream import snapshot_size

    root = Path(__file__).resolve().parents[1]
    source = root / "nextion" / "src_images" / "bkg" / f"{image_name}.png"
    frame = Image.open(source).convert("RGB").resize(snapshot_size(rect), Image.Resampling.LANCZOS)
    profile = QUALITY["high"]
    planner = DeltaPlanner(
        rect,
        cell=profile.cell,
        band=profile.band,
        max_runs=profile.max_runs,
        first_runs=profile.first_runs,
        cover=True,
        progressive=True,
    )
    fills_by_pass = []
    while True:
        runs = planner.plan(frame)
        fills_by_pass.append(len(runs))
        if not planner.starting_up:
            break

    assert len(fills_by_pass) >= len(_STARTUP_PASSES) + 1
    startup_budget = sum(budget for _, budget in _STARTUP_PASSES)
    assert sum(fills_by_pass) <= profile.first_runs + startup_budget
    assert planner.cell <= 2


@pytest.mark.parametrize("cell", [MIN_CELL_PX - 5, MIN_CELL_PX, DEFAULT_CELL_PX, 999])
def test_the_cell_size_is_clamped_instead_of_refused(cell):
    """A caller that asks for an unusable detail level gets the nearest usable one."""
    planner = DeltaPlanner(RECT, cell=cell)

    assert MIN_CELL_PX <= planner.cell <= MAX_CELL_PX


def _dot(x: int) -> Image.Image:
    """A picture that changes in one small place: cheap enough to sharpen on."""
    image = Image.new("RGB", (240, 160), (30, 40, 50))
    ImageDraw.Draw(image).rectangle([x, 40, x + 12, 52], fill=(240, 240, 240))
    return image


def test_a_pinned_density_is_the_finest_the_picture_gets():
    """A quality pins its density: the picture never sharpens past what was asked.

    Sharpening throws the painted model away and costs a full paint, so a stream
    asked for a coarse picture must not spend that on detail nobody chose. The
    service's ``cell`` is a starting point; a panel's quality is not.
    """
    planner = DeltaPlanner(RECT, cell=6, max_runs=DEFAULT_FRAME_RUNS, first_runs=FIRST_FRAME_RUNS)

    for x in range(0, 40, 2):
        planner.plan(_dot(x))

    assert planner.cell == 6


def test_a_finer_grid_that_cannot_fit_keeps_the_current_picture():
    """A cheap moving patch must not send the unchanged background over and over."""
    rect = Rect(0, 0, 96, 64)
    background = Image.new("RGB", (96, 64))
    for y in range(0, 64, 4):
        for x in range(0, 96, 4):
            ImageDraw.Draw(background).rectangle(
                (x, y, x + 3, y + 3),
                fill=((41 * x + 17 * y) % 256, (23 * x + 43 * y) % 256, 112),
            )
    planner = DeltaPlanner(rect, cell=8, max_runs=64, first_runs=110)
    planner.plan(background)

    for x in range(0, 80, 8):
        frame = background.copy()
        ImageDraw.Draw(frame).rectangle((x, 24, x + 7, 31), fill="white")
        assert 0 < len(planner.plan(frame)) <= 4, "send the patch, not a full repaint"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"band": -1}, "dead band"),
        ({"band": 256}, "dead band"),
        ({"max_runs": MIN_FRAME_RUNS - 1}, "runs a frame"),
        ({"max_runs": 100_000}, "runs a frame"),
        ({"max_runs": 800, "first_runs": 400}, "runs a full paint"),
    ],
)
def test_an_impossible_setting_is_refused_by_name(kwargs, message):
    """A settings mistake fails where it is made, not as a wrong picture."""
    with pytest.raises(ImageStreamError, match=message):
        DeltaPlanner(RECT, **kwargs)


def test_the_defaults_are_one_frame_of_a_full_page_rectangle():
    """The defaults have to be sendable in one draw without tuning."""
    planner = DeltaPlanner(Rect(0, 0, 480, 320))

    assert planner.cell == DEFAULT_CELL_PX
    assert planner.max_runs == DEFAULT_FRAME_RUNS
    assert planner.first_runs > planner.max_runs, "the picture gets the larger budget"


def test_a_full_paint_spends_more_than_an_update_so_the_picture_is_sharp():
    """The picture's detail comes from the frame that shows it, not from a delta."""
    rect = Rect(0, 0, 480, 268)
    sharp = DeltaPlanner(rect, cell=3, max_runs=400, first_runs=FIRST_FRAME_RUNS)
    thrifty = DeltaPlanner(rect, cell=3, max_runs=400, first_runs=400)

    runs = sharp.plan(_scene())
    thrifty.plan(_scene())

    assert len(runs) > thrifty.max_runs, "more than an update may cost - it is the picture"
    assert len(runs) <= FIRST_FRAME_RUNS
    assert sharp.cell < thrifty.cell, "the larger budget keeps the finer picture"


def test_a_cropped_frame_fills_the_rectangle_instead_of_banding_it():
    """A landscape frame in a tall area: crop to the picture, do not paint bands."""
    rect = Rect(0, 0, 120, 200)
    frame = Image.new("RGB", (320, 180), (0, 0, 200))
    ImageDraw.Draw(frame).rectangle([0, 0, 9, 179], fill=(255, 0, 0))

    covered, _ = fit_image(frame, rect, cover=True)
    letterboxed, _ = fit_image(frame, rect, cover=False)

    def reds(image: Image.Image) -> int:
        red, green, _blue = image.split()
        return sum(
            1 for r, g in zip(red.tobytes(), green.tobytes(), strict=True) if r > 200 and g < 60
        )

    assert covered.size == (rect.w, rect.h)
    assert reds(covered) == 0, "the crop takes the picture's middle as the whole area"
    assert reds(letterboxed) > 0, "the letterbox keeps the picture's full width"


def test_a_clone_plans_without_touching_the_planner_it_came_from():
    """A frame is planned on a copy, so the worker's planner is not written off it.

    Planning runs in the executor while the worker may repaint or replace the
    planner; the copy is what a clone is for, and it must share nothing planning
    writes.
    """
    planner = DeltaPlanner(RECT, cell=8)
    planner.plan(_scene())

    copy = planner.clone()
    copy.plan(_scene(subject_x=170))
    copy.repaint()

    assert planner._painted != copy._painted, "the copy moved on its own"
    assert not planner._repaint, "and a repaint asked of the copy is not the original's"
    assert planner.frames + 1 == copy.frames


def test_an_update_merge_never_mixes_two_display_colours():
    """An update's merge is exact, and that is what keeps its model true.

    An update paints the cells that changed, so joining a changed cell with a
    neighbour that is already right on the panel would repaint that neighbour for
    nothing - and the neighbour's cell would be overwritten with a colour that is
    not it. A **whole** paint is the opposite case and merges within
    ``PAINT_TOLERANCE`` (``test_a_whole_paint_merges_neighbours_within_the_paint_tolerance``).
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import _merged

    rnd = random.Random(11)
    grid = [[rgb_to_rgb565((rnd.randrange(0, 40, 8), 32, 64)) for _ in range(9)] for _ in range(6)]
    painted = [[0] * 9 for _ in range(6)]

    spans = _merged(grid, painted, DEAD_BAND)

    assert spans, "the fixture has to merge into something"
    for span in spans:
        for row in range(span.y, span.y + span.h):
            for col in range(span.x, span.x + span.w):
                assert grid[row][col] == span.rgb565, (
                    f"the span at ({span.x}, {span.y}) paints {span.rgb565} over {grid[row][col]}"
                )


def test_a_whole_paint_merges_neighbours_within_the_paint_tolerance():
    """A whole paint covers every cell anyway, so near colours may share one fill.

    This is what decides a photograph's detail: merged exactly, a 2 px picture of
    the camera page's landscape area costs 15 400-16 600 fills against ``high``'s
    12 000, so the planner coarsens it to 3 px. Nothing a span covers may be off by
    more than ``PAINT_TOLERANCE``, and that tolerance has to stay inside
    ``DEAD_BAND``: the next update compares each cell with what was painted over it,
    so a merge wider than the band would be repainted again for the merge's sake.
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import (
        PAINT_TOLERANCE,
        _full_spans,
        _within,
    )

    assert PAINT_TOLERANCE <= DEAD_BAND, "a merge the dead band cannot hide would churn"
    rnd = random.Random(5)
    grid = [
        [
            rgb_to_rgb565((rnd.randrange(30, 34) * 8, rnd.randrange(30, 34) * 4, 96))
            for _ in range(9)
        ]
        for _ in range(6)
    ]

    exact = _full_spans(grid, tolerance=0)
    whole = _full_spans(grid)

    assert len(whole) < len(exact), "merging within the tolerance has to save fills"
    for span in whole:
        for row in range(span.y, span.y + span.h):
            for col in range(span.x, span.x + span.w):
                assert _within(grid[row][col], span.rgb565, PAINT_TOLERANCE), (
                    f"the span at ({span.x}, {span.y}) is off by more than the tolerance"
                )


@pytest.mark.parametrize("quality", list(QUALITY))
def test_a_whole_paint_of_a_photograph_keeps_the_quality_s_own_cell(quality):
    """Each quality draws the picture the docs promise, not one cell coarser.

    The grid is the camera page's own landscape area (320x240), and the frame is the
    one a stream is fed: the camera is asked for a picture ``SNAPSHOT_SCALE`` times
    the rectangle (``snapshot_size``), so its grain goes in the block average that
    is a cell and the picture keeps the colour and the edges a snapshot has - the
    case an exact merge leaves one fill per cell for, where a coarser budget shows
    up as a page drawing 3 px where it promised 2 and never coming back to it.
    """
    profile = QUALITY[quality]
    plane = Rect(0, 0, 320, 240)
    planner = DeltaPlanner(
        plane,
        cell=profile.cell,
        max_runs=profile.max_runs,
        first_runs=profile.first_runs,
        cover=True,
        progressive=True,
    )

    frame = _photograph(Rect(0, 0, *snapshot_size(plane)))
    runs = planner.plan(frame)
    while planner.starting_up:  # the startup ladder comes first, at its own budgets
        runs = planner.plan(frame)

    assert planner.cell == profile.cell, "the picture is coarser than the quality asked for"
    assert len(runs) <= profile.first_runs


def test_the_finest_quality_draws_one_block_per_display_pixel():
    """The finest quality is the display's own resolution, not half of it.

    A cell is what the picture's detail is: at two pixels a face is drawn from a
    quarter of the pixels the area has, and no budget can hand them back. The
    rectangle a page gives it is therefore gridded one block per display pixel,
    which is also the floor ``plan`` refuses to go below.
    """
    profile = QUALITY["high"]

    assert math.ceil(RECT.w / profile.cell) == RECT.w, "one block per display pixel"
    assert profile.cell == MIN_CELL_PX, "and nothing may be finer than it"


def test_a_frame_at_the_display_s_own_resolution_is_drawn_coarser_rather_than_paid_for():
    """One snapshot pixel per display pixel is grain no budget at that density buys.

    A frame the size of the rectangle leaves a one-pixel cell nothing to average,
    so its noise *is* the picture there: 35 874 fills for a 320x240 photograph
    against 2 944 once the noise has an average of its own. The paint coarsens the
    cell instead of smoothing the picture, and what keeps a stream out of that case
    is the *frame's* size - the hub asks the camera for one finer than the rectangle
    (``camera_stream.snapshot_size``), whose ``BOX`` average leaves the grain behind.
    """
    profile = QUALITY["high"]
    plane = Rect(0, 0, 320, 240)
    planner = DeltaPlanner(
        plane,
        cell=profile.cell,
        max_runs=profile.max_runs,
        first_runs=profile.first_runs,
        cover=True,
    )

    runs = planner.plan(_photograph(plane))

    assert planner.cell > profile.cell, "the frame's grain is not the detail High asks for"
    assert len(runs) <= profile.first_runs


def test_the_grain_of_a_frame_is_the_camera_s_to_take_off_not_the_planner_s():
    """A step in the picture is painted where the picture put it.

    Nothing smooths the frame before it is gridded: a filter here would soften the
    one density that is the display's own resolution, and the grain of a snapshot is
    what the *frame's* size takes off (the hub asks the camera for one finer than
    the rectangle, ``camera_stream.snapshot_size``).
    """
    plane = Rect(0, 0, 40, 32)
    frame = Image.new("RGB", (plane.w, plane.h), (240, 240, 240))
    ImageDraw.Draw(frame).rectangle([20, 0, plane.w, plane.h], fill=(8, 8, 8))
    planner = DeltaPlanner(plane, cell=QUALITY["high"].cell, cover=True)

    painted = {int(run.rsplit(",", 1)[1]) for run in planner.plan(frame)}

    assert rgb_to_rgb565((240, 240, 240)) in painted
    assert rgb_to_rgb565((8, 8, 8)) in painted, "the step was averaged away"


def test_a_whole_paint_keeps_the_frame_own_colours_when_it_fits_its_budget():
    """A picture is drawn from the frame's cells, not from an average of them.

    The smoothing that removes sensor noise also flattens fine structure, so it is
    what a paint falls back to when the frame's own cells do not fit - a frame that
    fits is drawn in the colours it has, at the cell the quality asked for.
    """
    plane = Rect(0, 0, 96, 64)
    planner = DeltaPlanner(
        plane,
        cell=2,
        max_runs=DEFAULT_FRAME_RUNS,
        first_runs=FIRST_FRAME_RUNS,
        cover=True,
    )

    runs = planner.plan(_photograph(plane))

    cells = _frame_cells(_photograph(plane), plane, planner.cell)
    for run in runs[1:]:  # the clear covers the rectangle in its most common cell
        x, y, _width, _height, colour = (int(part) for part in run.split(" ")[1].split(","))
        assert colour == cells[(y - plane.y) // planner.cell][(x - plane.x) // planner.cell], (
            f"the run at ({x}, {y}) carries a colour the frame does not have there"
        )


def test_a_grainy_whole_paint_loses_its_noise_before_it_loses_its_cell():
    """Over the budget, the frame is smoothed at its own cell before it is coarsened.

    The cell is the detail the page chose; the grain is not. Only a frame whose
    smoothed cells *also* do not fit is painted one pixel coarser.
    """
    plane = Rect(0, 0, 120, 90)
    # Between the frame's own cells at 2 px (439 fills) and its smoothed ones (316).
    planner = DeltaPlanner(plane, cell=2, max_runs=300, first_runs=380, cover=True)

    runs = planner.plan(_photograph(plane))

    assert planner.cell == 2, "a grainy picture gave up a pixel of detail"
    cells = _frame_cells(_photograph(plane), plane, planner.cell)
    painted = {int(run.rsplit(",", 1)[1]) for run in runs}
    assert painted - {colour for row in cells for colour in row}, "the grain was not dropped"


def test_a_calm_grid_is_not_rebuilt_by_the_smoothing():
    """Nothing to average means the caller keeps its own grid, not a copy of it."""
    from custom_components.nspanel_haui.haui.picture.image_stream import _denoised

    grid = [[rgb_to_rgb565((40, 44, 48)) for _ in range(5)] for _ in range(5)]

    assert _denoised(grid) is grid


def _room(rect: Rect) -> Image.Image:
    """A calm camera view: a dim, smooth wall, a dark floor, one bright window.

    Smooth on purpose - the stripes were never the picture, they were the sensor.
    """
    image = Image.new("RGB", (rect.w * 2, rect.h * 2))
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            level = 30 + 18 * (image.height - y) // image.height
            pixels[x, y] = (level, level + 4, level + 12)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, rect.h * 2 * 3 // 4, image.width, image.height], fill=(28, 30, 34))
    draw.rectangle([40, 70, 70, 100], fill=(190, 190, 180))
    return image


def _column_noise(image: Image.Image, sigma: float, seed: int) -> Image.Image:
    """Sensor noise a camera really has: per pixel, plus a per-column offset.

    The column offset is what a cheap IR sensor and a rolling shutter give you -
    the same shift down a whole column - so it survives the cell's BOX averaging
    and reaches the grid as a real colour difference. That is what the panel then
    draws, one row at a time.
    """
    rnd = random.Random(seed)
    offsets = [rnd.gauss(0, sigma * 1.4) for _ in range(image.width)]
    noisy = image.copy()
    pixels = noisy.load()
    for y in range(image.height):
        for x in range(image.width):
            red, green, blue = pixels[x, y]
            shift = offsets[x] + rnd.gauss(0, sigma * 2)
            pixels[x, y] = (
                max(0, min(255, int(red + shift))),
                max(0, min(255, int(green + shift))),
                max(0, min(255, int(blue + shift))),
            )
    return noisy


def test_a_noisy_frame_is_not_painted_as_one_row_per_stripe():
    """The picture a camera sends must not come out as horizontal bands.

    A photograph's neighbouring cells differ slightly, so merging within a row and
    then requiring the next row to split identically left one fill per cell per
    row: 266 of the 305 fills of a noisy night frame were a single row high, and
    that is what the panel showed as stripes. Rectangles grow down as well as
    right now - on the grainy grid too, which is what a night frame's paint falls
    back to (``_denoised``).
    """
    from custom_components.nspanel_haui.haui.picture.image_program import cover_image
    from custom_components.nspanel_haui.haui.picture.image_stream import (
        PAINT_TOLERANCE,
        _denoised,
        _grid,
        _merged,
    )

    rect = Rect(0, 0, 240, 160)
    frame = _column_noise(_room(rect), sigma=6, seed=3)
    grid = _denoised(_grid(cover_image(frame, rect, resample=Image.Resampling.BOX), rect, 4))

    spans = _merged(grid, tolerance=PAINT_TOLERANCE)

    rows = math.ceil(rect.h / 4)
    stripes = sum(1 for span in spans if span.h == 1)
    assert len(spans) < rows, (
        f"{len(spans)} fills for {rows} rows: a picture painted row by row is exactly "
        "what showed as horizontal lines"
    )
    assert stripes < len(spans) / 2, f"{stripes} of {len(spans)} fills are one row high"


def test_a_frame_and_a_still_picture_are_merged_by_the_same_cover():
    """One rectangle cover for both, so a cover and a camera frame cannot disagree.

    A still picture and a stream frame both turn a cell grid into ``fill``
    rectangles, and the merge that fixed the camera's horizontal lines is the one
    a media sleeve or an info picture is drawn with
    (``image_program.cover_rectangles``). Same grid in, same rectangles out - only
    the colour the two sides speak differs.
    """
    from custom_components.nspanel_haui.haui.picture import image_program
    from custom_components.nspanel_haui.haui.picture.image_stream import (
        PAINT_TOLERANCE,
        _merged,
    )

    rnd = random.Random(13)
    grid = [
        [
            rgb_to_rgb565((rnd.randrange(20, 200, 4), rnd.randrange(20, 200, 4), 96))
            for _ in range(12)
        ]
        for _ in range(9)
    ]
    rect = Rect(0, 0, 12, 9)
    # A canvas no cell is within the tolerance of, so the still side drops nothing.
    canvas = (255, 0, 255)

    cells = [[rgb565_to_rgb(colour) for colour in row] for row in grid]
    still = image_program._spans(cells, rect, 1, PAINT_TOLERANCE, canvas)
    frame = _merged(grid, tolerance=PAINT_TOLERANCE)

    assert {(span.x, span.y, span.w, span.h) for span in still} == {
        (span.x, span.y, span.w, span.h) for span in frame
    }


def test_the_smoothing_keeps_a_subject_one_cell_across():
    """Noise is averaged away, a small subject is not: that is why it filters by tolerance.

    A plain 3x3 median cannot tell a one-cell noise spike from a one-cell subject
    and eats both, which would take the rings and the birds out of a picture.
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import _denoised

    grid = [[rgb_to_rgb565((40, 44, 48)) for _ in range(9)] for _ in range(7)]
    subject = rgb_to_rgb565((236, 236, 236))
    grid[3][4] = subject

    smoothed = _denoised(grid)

    assert smoothed[3][4] == subject
    assert smoothed[0][0] == grid[0][0], "the flat background is unchanged"


def test_a_whole_paint_says_why_it_is_one():
    """A redraw stops being a mystery: the program names its own reason.

    A whole paint is the only thing a stream cannot make invisible - it sends the
    whole picture again, cell by cell - so every path that decides on one has to be
    distinguishable in the log, and a delta has to say nothing at all.
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import (
        WHOLE_COARSER,
        WHOLE_FIRST_FRAME,
        WHOLE_REPAIR,
    )

    planner = DeltaPlanner(RECT, cell=8)
    assert planner.plan(_scene()), "the first frame paints"
    assert planner.full_reason == WHOLE_FIRST_FRAME

    planner.plan(_scene(subject_x=140))
    assert planner.full_reason is None, "a delta is not a whole paint"

    planner.repaint()
    planner.plan(_scene(subject_x=140))
    assert planner.full_reason == WHOLE_REPAIR

    coarse = DeltaPlanner(RECT, cell=4, max_runs=MIN_FRAME_RUNS, first_runs=MIN_FRAME_RUNS)
    coarse.plan(_scene())
    assert coarse.full_reason == WHOLE_COARSER, "the cell was coarsened to fit the budget"


def test_a_stream_does_not_paint_its_rectangle_whole_without_invalidation():
    """Ordinary camera motion stays incremental until the picture is invalidated."""
    planner = DeltaPlanner(RECT, cell=8)

    planner.plan(_scene())
    for step in range(1, 30):
        planner.plan(_scene(subject_x=100 + step, flicker=step / 400))

    assert planner.full_paints == 1, "only the first frame painted the rectangle whole"


def test_each_quality_carries_a_band_its_cell_can_hide():
    """A coarser cell moves further between frames, so its band grows with it.

    A 6-pixel cell averages six times the scene a 2-pixel one does, so its colour
    swings further between frames and a band tuned for the finest picture churns on
    it. High keeps the band the display was tuned at, and every band stays wider
    than the merge a whole paint makes - a narrower one would be repainted for the
    merge's sake (``test_a_whole_paint_merges_neighbours_within_the_paint_tolerance``).
    """
    from custom_components.nspanel_haui.haui.picture.image_stream import PAINT_TOLERANCE

    assert QUALITY["high"].band == DEAD_BAND
    assert QUALITY["high"].band <= QUALITY["mid"].band <= QUALITY["low"].band
    for profile in QUALITY.values():
        assert PAINT_TOLERANCE <= profile.band <= 255


def test_a_step_inside_the_band_is_never_repainted():
    """The band is the promise an update rests on, and it is exact.

    A cell that moved less than the band is a cell the panel already shows closely
    enough; one that moved further is repainted, whatever its neighbours did.
    """
    plane = Rect(0, 0, 40, 32)
    planner = DeltaPlanner(plane, cell=2, cover=True)
    planner.plan(Image.new("RGB", (plane.w, plane.h), (100, 100, 100)))

    inside = DEAD_BAND - 8
    assert planner.plan(Image.new("RGB", (plane.w, plane.h), (100 + inside,) * 3)) == [], (
        "a step inside the band costs nothing"
    )

    assert planner.plan(Image.new("RGB", (plane.w, plane.h), (160, 160, 160))), (
        "a step beyond it is painted"
    )


@pytest.mark.parametrize("quality", list(QUALITY))
def test_a_gradient_that_drifts_inside_the_band_sends_nothing(quality):
    """A picture that drifts less than the band is the picture the panel shows.

    This is what a wider band buys on a coarser cell: a smooth scene moves every
    cell a little, and a band that is too narrow answers with one fill per cell -
    the stripes a gradient shows on a stream that is paying for its own noise.
    """
    profile = QUALITY[quality]
    plane = Rect(0, 0, 60, 40)
    planner = DeltaPlanner(
        plane,
        cell=profile.cell,
        band=profile.band,
        max_runs=profile.max_runs,
        first_runs=profile.first_runs,
        cover=True,
    )

    planner.plan(_gradient(plane, 0))

    # A quarter of the band: well inside it even after the display's 5-bit
    # quantisation, which is what turns 8-bit drift into a bigger step.
    assert planner.plan(_gradient(plane, max(1, profile.band // 4))) == [], (
        "a drift inside the band costs nothing"
    )
    assert planner.plan(_gradient(plane, profile.band + 32)), "beyond it the cells are painted"


def _textured(rect: Rect, seed: int = 7, block: int = 16, grain: int = 30) -> Image.Image:
    """A frame with detail between its blocks: what a photograph has.

    Value noise - neighbouring blocks near enough to merge - plus per-pixel grain,
    which is what a one-pixel cell is made of. Its budget is a real picture's: too
    dear to paint whole at the finest cell, a fraction of that as detail over the
    coarser one.
    """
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


def test_a_refine_paints_the_detail_the_coarse_picture_left_out():
    """The inverse of coarsening: the picture's own cell, painted as detail.

    ``plan`` coarsens the cell when a picture does not fit its whole-paint budget
    and never comes back, because a coarser picture is cheaper every frame after
    it. A scene that has calmed down is the one case where that is the wrong trade
    and the caller says so - but the picture at the finer cell is nearly the one
    already on the panel, so the pass paints the cells the coarse one got wrong
    instead of the rectangle again, and it stops at the finest cell its own budget
    pays for.
    """
    plane = Rect(0, 0, 320, 240)
    profile = QUALITY["high"]
    planner = DeltaPlanner(
        plane,
        cell=profile.cell,
        band=profile.band,
        max_runs=profile.max_runs,
        first_runs=profile.first_runs,
        cover=True,
    )
    frame = _textured(plane)
    coarse = planner.plan(frame)
    coarse_cell = planner.cell
    assert coarse_cell > profile.cell, "High's own pixels do not fit one whole paint"
    assert _coverage(coarse, plane).getextrema() == (1, 1), "the picture on the panel"
    paints = planner.full_paints

    planner.refine(profile.cell)
    detail = planner.plan(frame)

    assert coarse_cell > planner.cell > profile.cell, (
        "the pass reaches a finer cell, not the finest"
    )
    assert planner.detail, "the program is the detail, not a redraw of the picture"
    assert planner.full_paints == paints, "and it paints no rectangle whole"
    assert _coverage(detail, plane).getextrema() != (1, 1), (
        "the coarse picture is not painted over again"
    )
    whole = DeltaPlanner(
        plane,
        cell=profile.cell,
        band=profile.band,
        max_runs=profile.max_runs,
        first_runs=MAX_FIRST_FRAME_RUNS,
        cover=True,
    ).plan(frame)
    assert len(detail) * 4 < len(whole), "the detail is a fraction of the whole picture"

    # Every run carries the colour the frame itself has there: the pass is the
    # picture at the finer cell, not a smear of the coarser one.
    blocks = _display_blocks(frame, plane, planner.cell)
    for run in detail:
        x, y, _width, _height, colour = (int(part) for part in run[len("fill ") :].split(","))
        assert colour == blocks[(y - plane.y) // planner.cell][(x - plane.x) // planner.cell], (
            f"the detail at ({x}, {y}) is a colour the frame does not have there"
        )

    assert planner.plan(frame) == [], "and the scene is still, so nothing follows it"


def test_a_detail_never_coarsens_the_picture_and_is_answered_once():
    """A request steps the cell down, never up, and a spent one is not replanned.

    The detail is bounded by the whole-paint budget the way the picture is, so a
    stream that cannot afford the page's cell stops at one the budget does afford -
    and asking again is the caller's business (``_refine_if_calm``), not something
    the planner repeats on every calm frame by itself.
    """
    plane = Rect(0, 0, 320, 240)
    planner = DeltaPlanner(
        plane, cell=8, max_runs=MIN_FRAME_RUNS, first_runs=MIN_FRAME_RUNS, cover=True
    )
    frame = _scene(flicker=0.2)
    planner.plan(frame)
    coarse = planner.cell
    planner.refine(2)
    planner.plan(frame)

    assert planner.cell < coarse, "the pass spends what the budget affords"
    reached = planner.cell
    assert planner.detail
    assert planner.full_paints == 1, "a request costs no whole paint either"

    planner.plan(frame)

    assert planner.cell == reached, "answered once, not replanned every frame"

"""Tests for the image-preview renderer (``scripts/image_program``).

The script exists to judge a rectangle and a ``quality`` budget offline, so the
tests pin what the sheet contains — one tile per pass plus the reference — and
stop there: the rasteriser's own numbers are ``tests/test_image_program.py``.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from custom_components.nspanel_haui.haui.page.media import ICON_RECT
from custom_components.nspanel_haui.haui.picture.image_program import Rect, display_size
from custom_components.nspanel_haui.hub.media_cover import COVER_RUN_BUDGET, COVER_TOLERANCE
from scripts.image_program.gen_image_preview import (
    load_image,
    main,
    render_preview,
)


def _png_bytes(size: tuple[int, int] = (8, 8)) -> bytes:
    image = Image.new("RGB", size, (255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _detail_png(size: int = 120) -> bytes:
    """A picture whose full detail needs far more than a coarse pass's budget.

    Random colour blocks survive a downscale, so cell 1 is thousands of runs and
    the coarse grid really is coarser than the full one - which is what a
    progressive draw is for. (A one-pixel checkerboard does not: averaged down it
    is flat grey, so the coarse pass already reaches the finest grid the tolerance
    merge allows and there is nothing left to sharpen.)
    """
    rnd = random.Random(3)
    image = Image.new("RGB", (size, size), (12, 12, 16))
    drawing = ImageDraw.Draw(image)
    for y in range(0, size, 8):
        for x in range(0, size, 8):
            drawing.rectangle(
                [x, y, x + 7, y + 7],
                fill=(rnd.randrange(20, 240), rnd.randrange(20, 240), rnd.randrange(20, 240)),
            )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _checkerboard_png(size: int = 40) -> bytes:
    """A PNG with no flat area: every grid costs close to one run per cell."""
    image = Image.new("RGB", (size, size), (0, 0, 0))
    drawing = ImageDraw.Draw(image)
    for y in range(size):
        for x in range(size):
            if (x + y) % 2:
                drawing.point((x, y), fill=(255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _render(tmp_path: Path, **overrides):
    kwargs = {
        "data": _png_bytes(),
        "rect": Rect(10, 10, 40, 40),
        "budget": 300,
        "progressive": False,
        "portrait": False,
        "scale": 1,
        "out": tmp_path / "sheet.png",
    }
    kwargs.update(overrides)
    return render_preview(**kwargs)


def test_a_render_writes_the_reference_and_one_tile_per_pass(tmp_path):
    out = tmp_path / "sheet.png"

    passes = _render(tmp_path)

    assert [name for name, _runs in passes] == ["full"]
    assert all(run.startswith("fill ") for run in passes[0][1])
    # The reference tile, then the pass.
    width, height = display_size(False)
    with Image.open(out) as sheet:
        assert sheet.size == (width * 2 + 8, height)


def test_a_progressive_render_draws_the_coarse_layers_first(tmp_path):
    rect = Rect(10, 10, 120, 120)
    passes = _render(
        tmp_path,
        data=_detail_png(),
        rect=rect,
        progressive=True,
        budget=600,
    )

    names = [name for name, _runs in passes]
    assert names[:-1] == [f"layer {index + 1}" for index in range(len(names) - 1)]
    assert names[-1] == "full"
    # Each layer is a cheaper program than the picture: it is a coarser grid of the
    # same rectangle, drawn so something is on the display before the picture is.
    picture = passes[-1][1]
    layers = [runs for _name, runs in passes[:-1]]
    assert layers
    assert all(0 < len(layer) < len(picture) for layer in layers)
    # Only the first pass clears the rectangle (``image_program``): the picture
    # paints over the layers instead of blanking them, which is why its runs start
    # with a block rather than a whole-rectangle fill.
    clear = f"{rect.x},{rect.y},{rect.w},{rect.h}"
    clears = [
        run
        for _name, runs in passes
        for run in runs
        if run.split(" ")[1].rsplit(",", 1)[0] == clear
    ]
    assert clears == [layers[0][0]]
    assert all(run.startswith("fill ") for run in [*layers[0], *picture])


def test_the_pass_tile_is_the_picture_the_panel_would_paint(tmp_path):
    """The sheet's pass tile is the program replayed, not a second rasteriser.

    Flat art at one pixel per cell is what the display shows exactly, so the tile
    has to be the reference tile pixel for pixel - a clearing fill in the wrong
    colour, or a block the program leaves out, fails here before a panel sees it.
    """
    image = Image.new("RGB", (20, 20), (250, 250, 250))
    ImageDraw.Draw(image).rectangle((10, 0, 19, 9), fill=(200, 30, 30))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    data = buffer.getvalue()
    out = tmp_path / "sheet.png"

    _render(tmp_path, data=data, rect=Rect(0, 0, 20, 20), budget=300, scale=1, out=out)

    width, height = display_size(False)
    with Image.open(out) as sheet:
        reference = sheet.crop((0, 0, width, height))
        painted = sheet.crop((width + 8, 0, 2 * width + 8, height))
        assert painted.tobytes() == reference.tobytes()


def test_a_portrait_render_uses_the_portrait_display(tmp_path):
    out = tmp_path / "portrait.png"

    _render(tmp_path, portrait=True, out=out)

    width, height = display_size(True)
    with Image.open(out) as sheet:
        assert sheet.size == (width * 2 + 8, height)


def test_a_rect_off_the_display_is_refused(tmp_path):
    from custom_components.nspanel_haui.haui.picture.image_program import ImageProgramError

    with pytest.raises(ImageProgramError):
        _render(tmp_path, rect=Rect(470, 10, 40, 40))


def test_the_command_line_writes_the_sheet_and_returns_zero(tmp_path):
    source = tmp_path / "logo.png"
    source.write_bytes(_png_bytes())
    out = tmp_path / "cli.png"

    assert main([str(source), "--out", str(out), "--w", "40", "--h", "40", "--scale", "1"]) == 0

    assert out.is_file()


def test_the_command_line_fails_on_a_file_that_is_no_image(tmp_path, capsys):
    source = tmp_path / "notes.txt"
    source.write_text("not an image")

    assert main([str(source), "--out", str(tmp_path / "x.png")]) == 1

    # The reason is the whole point of the exit status being 1, not a traceback.
    assert "could not be decoded" in capsys.readouterr().err


def test_the_cover_recipe_is_the_sleeve_the_panel_draws_a_cover_in(tmp_path, capsys):
    """``--cover`` draws the media page's sleeve, with the numbers the page uses.

    A cover is planned with its own budget and tolerance (``hub/media_cover.py``),
    so a sheet rendered with ``show_image``'s defaults understates how far the
    sleeve's picture collapses. The summary line names what was drawn with.
    """
    source = tmp_path / "cover.png"
    source.write_bytes(_png_bytes())

    assert main([str(source), "--cover", "--portrait", "--out", str(tmp_path / "c.png")]) == 0

    sleeve = ICON_RECT["portrait"]
    out = capsys.readouterr().out
    assert f"rect at ({sleeve.x}, {sleeve.y}) {sleeve.w}x{sleeve.h}" in out
    assert f"{COVER_RUN_BUDGET} runs at tolerance {COVER_TOLERANCE}" in out


def test_a_cover_sheet_follows_the_orientation_and_the_flags_beside_it(tmp_path, capsys):
    source = tmp_path / "cover.png"
    source.write_bytes(_png_bytes())

    assert main([str(source), "--cover", "--out", str(tmp_path / "c.png")]) == 0
    sleeve = ICON_RECT["landscape"]
    assert f"rect at ({sleeve.x}, {sleeve.y}) {sleeve.w}x{sleeve.h}" in capsys.readouterr().out

    assert (
        main(
            [
                str(source),
                "--cover",
                "--tolerance",
                "0",
                "--budget",
                "120",
                "--w",
                "40",
                "--out",
                str(tmp_path / "d.png"),
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "120 runs at tolerance 0" in out, "a flag named beside --cover still wins"
    assert f"rect at ({sleeve.x}, {sleeve.y}) 40x{sleeve.h}" in out


def test_a_render_merges_within_the_tolerance_it_is_given(tmp_path):
    """The tolerance is a knob here, not the module's default: a wider one merges more.

    ``show_image`` uses ``COLOUR_TOLERANCE`` and a cover the wider
    ``COVER_TOLERANCE``; a sheet rendered with the wrong one shows a picture the
    panel does not draw.
    """
    data = _detail_png()
    exact = _render(tmp_path, data=data, rect=Rect(10, 10, 120, 120), budget=800, tolerance=0)
    merged = _render(tmp_path, data=data, rect=Rect(10, 10, 120, 120), budget=800, tolerance=40)

    assert len(merged[-1][1]) < len(exact[-1][1])


def test_a_local_file_is_read_from_disk(tmp_path):
    """A path is loaded as it is; ``load_image`` only fetches ``http(s)``."""
    source = tmp_path / "logo.png"
    source.write_bytes(_png_bytes())

    assert load_image(str(source)) == source.read_bytes()

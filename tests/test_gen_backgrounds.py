"""The committed background tiles are the current render of their source pictures.

Both HMIs import these PNGs as picture resources and ``gen_virtual_layout`` renders
the editor's preview pictures from them, so a tile a source picture no longer
renders is a display and a preview showing different artwork.
"""

from __future__ import annotations

import shutil

import pytest

from scripts.backgrounds import gen_backgrounds


def test_committed_tiles_match_their_sources():
    assert gen_backgrounds.main(["--check"]) == 0


@pytest.fixture
def source(tmp_path, monkeypatch):
    """A private source and output directory, so a test writes nothing committed."""
    source_dir = tmp_path / "src_images" / "bkg"
    source_dir.mkdir(parents=True)
    picture = source_dir / "light.png"
    shutil.copy(gen_backgrounds.SRC_DIR / "light.png", picture)
    monkeypatch.setattr(gen_backgrounds, "ROOT", tmp_path)
    monkeypatch.setattr(gen_backgrounds, "SRC_DIR", source_dir)
    monkeypatch.setattr(gen_backgrounds, "OUT_DIR", tmp_path / "images" / "bkg")
    monkeypatch.setattr(gen_backgrounds, "DOCS_DIR", tmp_path / "docs" / "assets" / "backgrounds")
    return picture


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_written_tile_passes_the_check(orientation, source):
    gen_backgrounds.write(source.stem)
    assert (gen_backgrounds.OUT_DIR / orientation / "light.png").exists()
    assert gen_backgrounds.check(source.stem) == []


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_written_tile_comes_with_a_gallery_thumbnail(orientation, source):
    """The docs gallery shows the same render as the display, only smaller."""
    from PIL import Image

    gen_backgrounds.write(source.stem)
    thumbnail = gen_backgrounds.DOCS_DIR / orientation / "light.png"
    assert Image.open(thumbnail).size == gen_backgrounds.THUMB_SIZES[orientation]


def test_check_reports_a_gallery_thumbnail_of_another_picture(source):
    from PIL import Image

    gen_backgrounds.write(source.stem)
    stale = gen_backgrounds.DOCS_DIR / "landscape" / "light.png"
    Image.new("RGB", gen_backgrounds.THUMB_SIZES["landscape"], (1, 2, 3)).save(stale, "PNG")
    problems = gen_backgrounds.check(source.stem)
    assert any("is not the current render" in problem for problem in problems)


def test_check_reports_a_missing_gallery_thumbnail(source):
    gen_backgrounds.write(source.stem)
    (gen_backgrounds.DOCS_DIR / "portrait" / "light.png").unlink()
    problems = gen_backgrounds.check(source.stem)
    assert any(problem.startswith("missing ") and "backgrounds" in problem for problem in problems)


def test_a_picture_without_a_source_picture_is_only_documented(tmp_path, monkeypatch):
    """The plain dark fill has no artwork, so its hand-drawn tile only gets a thumbnail."""
    from PIL import Image

    monkeypatch.setattr(gen_backgrounds, "ROOT", tmp_path)
    monkeypatch.setattr(gen_backgrounds, "SRC_DIR", tmp_path / "src_images" / "bkg")
    monkeypatch.setattr(gen_backgrounds, "OUT_DIR", tmp_path / "images" / "bkg")
    monkeypatch.setattr(gen_backgrounds, "DOCS_DIR", tmp_path / "docs" / "assets" / "backgrounds")
    gen_backgrounds.SRC_DIR.mkdir(parents=True)
    tile = gen_backgrounds.OUT_DIR / "landscape" / "dark.png"
    tile.parent.mkdir(parents=True)
    Image.new("RGB", gen_backgrounds.SIZES["landscape"], (27, 27, 27)).save(tile, "PNG")
    before = tile.read_bytes()

    assert [output.path for output in gen_backgrounds.outputs("dark")] == [
        gen_backgrounds.DOCS_DIR / "landscape" / "dark.png"
    ]
    gen_backgrounds.write("dark")
    assert tile.read_bytes() == before
    thumbnail = gen_backgrounds.DOCS_DIR / "landscape" / "dark.png"
    assert Image.open(thumbnail).size == gen_backgrounds.THUMB_SIZES["landscape"]
    assert gen_backgrounds.check("dark") == []


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_check_reports_a_tile_that_is_not_the_render_of_its_source(orientation, source):
    from PIL import Image, ImageOps

    gen_backgrounds.write(source.stem)
    stale = gen_backgrounds.OUT_DIR / orientation / "light.png"
    ImageOps.invert(Image.open(stale).convert("RGB")).save(stale, "PNG")
    problems = gen_backgrounds.check(source.stem)
    assert any("not the current render" in problem for problem in problems)


def test_check_reports_a_file_that_is_not_a_picture(source):
    gen_backgrounds.OUT_DIR.mkdir(parents=True)
    (gen_backgrounds.OUT_DIR / "landscape").mkdir()
    (gen_backgrounds.OUT_DIR / "landscape" / "light.png").write_bytes(b"not a picture")
    problems = gen_backgrounds.check(source.stem)
    assert any("is not a readable picture" in problem for problem in problems)


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_a_tile_re_encoded_to_the_same_pixels_passes(orientation, source):
    """Two zlib builds write different bytes for the same PNG: only pixels count."""
    from PIL import Image

    gen_backgrounds.write(source.stem)
    tile = gen_backgrounds.OUT_DIR / orientation / "light.png"
    Image.open(tile).convert("RGB").save(tile, "PNG", compress_level=1)
    assert gen_backgrounds.check(source.stem) == []


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_check_reports_a_tile_one_pixel_off_its_source(orientation, source):
    from PIL import Image

    gen_backgrounds.write(source.stem)
    tile = gen_backgrounds.OUT_DIR / orientation / "light.png"
    picture = Image.open(tile).convert("RGB")
    picture.putpixel((0, 0), (1, 2, 3))
    picture.save(tile, "PNG")
    problems = gen_backgrounds.check(source.stem)
    assert any("not the current render" in problem for problem in problems)


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_check_reports_a_tile_of_the_wrong_size(orientation, source):
    from PIL import Image

    gen_backgrounds.write(source.stem)
    tile = gen_backgrounds.OUT_DIR / orientation / "light.png"
    Image.open(tile).resize((10, 10)).save(tile, "PNG")
    problems = gen_backgrounds.check(source.stem)
    assert any("its source renders" in problem for problem in problems)


def test_check_reports_a_missing_tile(source):
    problems = gen_backgrounds.check(source.stem)
    assert problems and all(problem.startswith("missing ") for problem in problems)


def test_a_picture_composed_per_orientation_wins_over_the_shared_one(source):
    """Art drawn as both a landscape and a portrait scene keeps both compositions."""
    from PIL import Image

    portrait = gen_backgrounds.SRC_DIR / "portrait"
    portrait.mkdir()
    Image.new("RGB", (320, 480), (200, 30, 30)).save(portrait / "light.png")

    assert gen_backgrounds.sources()["light"]["portrait"] == portrait / "light.png"
    assert gen_backgrounds.sources()["light"]["landscape"] == source
    tile = gen_backgrounds.render("light")["portrait"]
    assert tile.size == (320, 480)
    assert tile.getpixel((0, 0)) == (200, 30, 30)

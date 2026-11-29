"""Media cover art: which address is fetched, and the program a cover becomes.

The download is the only part that touches the network, so a test replaces it and
checks what the page gets: fills that stay inside the icon's rectangle.
"""

import io
import random

import pytest

from custom_components.nspanel_haui.haui.utils.image_program import (
    PROGRESSIVE_PASSES,
    Rect,
    image_plan,
)
from custom_components.nspanel_haui.hub import media_cover
from custom_components.nspanel_haui.hub.media_cover import (
    MediaCoverError,
    absolute_url,
    cover_runs,
)

_RECT = Rect(12, 68, 50, 50)

#: The two sleeves a cover is drawn into (``haui/page/media.py`` ``ICON_RECT``):
#: the landscape page's, beside its track rail, and the portrait page's wider one.
_SLEEVES = (Rect(12, 72, 170, 170), Rect(76, 150, 166, 166))


def _png(size=(16, 16), colour=(200, 30, 30)):
    """A PNG of one colour, as the hub's picture decoder expects it."""
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


def _photo(size=(120, 120)):
    """A PNG with real detail in it: a colour ramp, a disc and a block."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", size)
    width, height = size
    for y in range(height):
        for x in range(width):
            image.putpixel((x, y), (x * 255 // width, y * 255 // height, 128))
    draw = ImageDraw.Draw(image)
    draw.ellipse((10, 10, width // 2, height // 2), fill=(240, 200, 30))
    draw.rectangle((width // 3, height // 2, width - 10, height - 10), fill=(20, 30, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _photograph(size=(170, 170)):
    """A PNG as dear to draw as a photograph: fine detail over a smooth ramp.

    Deterministic noise, from a fixed seed, on top of a two-way gradient - the
    shape a cover's detail has, and the one the run budget decides between a 2 px
    mosaic and one fill per pixel.
    """
    from PIL import Image

    rnd = random.Random(7)
    image = Image.new("RGB", size)
    width, height = size
    for y in range(height):
        for x in range(width):
            base = (x * 200 // width + 40, y * 200 // height + 30, 128)
            image.putpixel((x, y), tuple(max(0, min(255, c + rnd.randint(-11, 11))) for c in base))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _fills(rect, *args, **kwargs):
    """The ``(x, y, w, h)`` each run of a program paints."""
    boxes = []
    for run in cover_runs(*args, **kwargs):
        assert run.startswith("fill "), run
        x, y, w, h, _colour = run.removeprefix("fill ").split(",")
        boxes.append((int(x), int(y), int(w), int(h)))
    return boxes


def test_a_full_url_is_fetched_as_it_is():
    assert absolute_url("http://radio.example/cover.png", "http://ha.local:8123") == (
        "http://radio.example/cover.png"
    )


def test_a_path_on_home_assistant_is_resolved_against_its_address():
    assert absolute_url("/api/media_player_proxy/x?token=1", "http://ha.local:8123/") == (
        "http://ha.local:8123/api/media_player_proxy/x?token=1"
    )


def test_a_path_without_an_address_is_refused():
    """Home Assistant reports no internal URL: say so instead of guessing one."""
    with pytest.raises(MediaCoverError):
        absolute_url("/api/media_player_proxy/x", "")


def test_a_cover_is_painted_inside_the_icon_rectangle(monkeypatch):
    monkeypatch.setattr(media_cover, "_download", lambda url: _png())

    boxes = _fills(_RECT, "http://radio.example/cover.png", _RECT)

    assert boxes
    for x, y, w, h in boxes:
        assert _RECT.x <= x and x + w <= _RECT.right
        assert _RECT.y <= y and y + h <= _RECT.bottom


def test_a_cover_costs_at_most_its_run_budget(monkeypatch):
    monkeypatch.setattr(media_cover, "_download", lambda url: _png((160, 160), (12, 120, 200)))

    runs = cover_runs("http://radio.example/cover.png", _RECT, budget=60)

    assert len(runs) <= 60


def test_a_cover_appears_whole_before_it_sharpens(monkeypatch):
    """Coarse layers first, so the sleeve shows the picture at once and then refines.

    Each pass opens with a clearing fill of the whole rectangle, so the passes are
    where those fills are: the layers, then the picture over them. The middle one
    is what a single coarse layer would miss - it is already recognisable, where
    the first is a wash of big blocks.
    """
    monkeypatch.setattr(media_cover, "_download", lambda url: _photo())

    boxes = _fills(_RECT, "http://radio.example/cover.png", _RECT)

    whole = (_RECT.x, _RECT.y, _RECT.w, _RECT.h)
    passes = [index for index, box in enumerate(boxes) if box == whole]

    assert len(passes) == len(PROGRESSIVE_PASSES) + 1
    assert passes == sorted(set(passes)), "each pass starts after the one before it"
    assert passes[-1] < len(boxes), "the picture has blocks of its own after its clear"


def test_a_picture_is_covered_coarsely_wherever_a_page_draws_it(monkeypatch):
    """Every picture path starts with small passes, at its page's own rectangle.

    ``cover_runs`` is what draws both a media player's cover (``media.ICON_RECT``)
    and an info panel's picture (``info.PICTURE_RECT``), and the picture area is
    several times a sleeve: it takes seconds at the panel's fill rate, so the
    coarse layers are the only thing on the display until it arrives. The two
    rectangles are read from the pages, so a page that moves its picture area is
    checked at the size it really draws.
    """
    from custom_components.nspanel_haui.haui.page import info, media

    areas = [*media.ICON_RECT.values(), *info.PICTURE_RECT.values()]
    for area in areas:
        monkeypatch.setattr(
            media_cover,
            "_download",
            lambda url, size=(area.w, area.h): _photo(size),
        )
        whole = (area.x, area.y, area.w, area.h)
        boxes = _fills(area, "http://radio.example/cover.png", area)
        # Each pass opens by clearing its whole rectangle, so the clearing fills are
        # where the passes begin: the coarse layers, then the picture over them.
        wide = [index for index, box in enumerate(boxes) if box == whole]

        assert len(wide) == len(PROGRESSIVE_PASSES) + 1, (
            f"{area}: {len(wide)} clearing fills, wanted a layer per step and the picture"
        )
        assert 0 < wide[1] <= PROGRESSIVE_PASSES[0][1], f"{area}: the first layer is big"
        assert wide[-1] < len(boxes), f"{area}: nothing sharpens the coarse layers"


@pytest.mark.parametrize("rect", _SLEEVES, ids=("landscape", "portrait"))
def test_a_photographic_cover_is_drawn_as_a_picture_not_a_mosaic(rect):
    """The default budget is what decides the sleeve's detail (``COVER_RUN_BUDGET``).

    A sleeve is 170 px square in landscape and 166 px in portrait, so a 2 px cell
    - what this budget buys before it is worth the wire - still reads as a mosaic
    on a photograph. On the ``show_image`` default of 300 runs the same picture is
    10-11 px blocks. The cover's budget and tolerance are one decision: lower
    either and this test fails.
    """
    _programs, cell = image_plan(
        _photograph((rect.w, rect.h)),
        rect,
        budget=media_cover.COVER_RUN_BUDGET,
        progressive=True,
        tolerance=media_cover.COVER_TOLERANCE,
    )

    assert cell == 1


def test_a_flat_cover_spends_a_fraction_of_its_budget(monkeypatch):
    """The budget is a cap: a station logo stops at one pixel per cell, cheaply."""
    sleeve = _SLEEVES[0]
    monkeypatch.setattr(
        media_cover, "_download", lambda url: _png((sleeve.w, sleeve.h), (12, 120, 200))
    )

    runs = cover_runs("http://radio.example/cover.png", sleeve)

    assert len(runs) < media_cover.COVER_RUN_BUDGET // 2


def test_a_url_that_is_not_a_picture_is_refused(monkeypatch):
    monkeypatch.setattr(media_cover, "_download", lambda url: b"not a picture")

    with pytest.raises(MediaCoverError):
        cover_runs("http://radio.example/cover.png", _RECT)


def test_a_cover_url_that_is_not_http_is_refused():
    """The URL is an integration's ``entity_picture``: it fetches nothing but a picture.

    The scheme is checked before the request, so a string that names something else
    fails here instead of leaving ``requests`` to decide what to do with it.
    """
    with pytest.raises(MediaCoverError, match="http"):
        media_cover._download("file:///etc/passwd")

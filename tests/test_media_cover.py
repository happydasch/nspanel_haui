"""Media cover art: which address is fetched, and the program a cover becomes.

The download is the only part that touches the network, so a test replaces it and
checks what the page gets: fills that stay inside the icon's rectangle.
"""

import io
import random

import pytest

from custom_components.nspanel_haui.haui.page.media import ICON_RECT
from custom_components.nspanel_haui.haui.picture.image_program import (
    PROGRESSIVE_PASSES,
    Rect,
    image_plan,
    image_runs,
)
from custom_components.nspanel_haui.hub import media_cover
from custom_components.nspanel_haui.hub.media_cover import (
    MediaCoverError,
    absolute_url,
    cover_runs,
)

_RECT = Rect(12, 68, 50, 50)

#: The two sleeves a cover is drawn into, as the page declares them (``media.ICON_RECT``):
#: the landscape page's, beside its track rail, and the portrait page's wider one. Read
#: from the page instead of written here, so a test always draws where the panel draws.
_SLEEVES = (ICON_RECT["landscape"], ICON_RECT["portrait"])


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


def _boxes(runs):
    """The ``(x, y, w, h)`` each ``fill`` of a program paints."""
    boxes = []
    for run in runs:
        assert run.startswith("fill "), run
        x, y, w, h, _colour = run.removeprefix("fill ").split(",")
        boxes.append((int(x), int(y), int(w), int(h)))
    return boxes


def _fills(rect, *args, **kwargs):
    """The ``(x, y, w, h)`` each run of a program paints."""
    return _boxes(cover_runs(*args, **kwargs))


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


class _Hub:
    """The little of the hub ``request_cover`` touches: its state, log and pool."""

    stopped = False

    def __init__(self):
        self.hass = None
        self.logs = []

    def log(self, msg, **kwargs):
        self.logs.append(msg)

    def submit_off_worker(self, fn, *args, on_done=None):
        raise AssertionError("a picture with no address to fetch it from is not fetched")


def test_a_picture_the_hub_cannot_resolve_still_answers_the_page(monkeypatch):
    """The page holds the sleeve for the picture it asked for, so every request answers.

    A player's ``entity_picture`` path with no internal URL to resolve it against
    fails before any download; the page is answered with the error, so its icon
    goes back in instead of the previous track's cover staying up for ever.
    """
    monkeypatch.setattr(media_cover, "base_url", lambda hass: "")
    app = _Hub()
    answers = []

    media_cover.request_cover(
        app,
        "/api/media_player_proxy/media_player.kitchen",
        _RECT,
        lambda runs, error: answers.append((runs, error)),
    )

    assert len(answers) == 1
    runs, error = answers[0]
    assert runs == []
    assert isinstance(error, MediaCoverError)
    assert "no internal URL" in app.logs[0]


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

    The rectangle is cleared exactly once, by the first layer: every pass after it
    corrects the blocks the one before got wrong instead of wiping the sleeve back
    to the canvas colour, so a photographic cover is never a flat background for
    the seconds its finer pass takes to cross the link. The middle layer is what a
    single coarse layer would miss - it is already recognisable, where the first
    one is a wash of big blocks.
    """
    monkeypatch.setattr(media_cover, "_download", lambda url: _photo())

    boxes = _fills(_RECT, "http://radio.example/cover.png", _RECT)

    whole = (_RECT.x, _RECT.y, _RECT.w, _RECT.h)
    assert boxes[0] == whole, "the clear comes first"
    assert boxes.count(whole) == 1, "the sleeve is cleared once per draw, not per pass"
    # The layers and the picture still paint their blocks after it.
    assert len(boxes) > len(PROGRESSIVE_PASSES)


@pytest.mark.parametrize("rect", _SLEEVES, ids=("landscape", "portrait"))
def test_the_first_pass_is_the_picture_and_not_a_wash(rect):
    """The first layer is what a sleeve shows until the sharper passes arrive.

    A sleeve is 170 px square on both models, so the ladder's first step
    (``PROGRESSIVE_PASSES``) is a tenth of it: 16-pixel blocks read as the picture,
    where 32-pixel ones are a wash of five or six. A photograph's first layer starts
    a block in each of the sleeve's eleven columns and rows - a 32-pixel one only in
    six - so the blocks are measured off the runs instead of the constant.
    """
    programs = image_runs(
        _photograph((rect.w, rect.h)),
        rect,
        budget=media_cover.COVER_RUN_BUDGET,
        progressive=True,
        tolerance=media_cover.COVER_TOLERANCE,
    )

    assert len(programs) > 1, "nothing sharpens the first layer"
    boxes = _boxes(programs[0])[1:]  # the clearing fill covers the whole sleeve
    assert len({x for x, _y, _w, _h in boxes}) >= 8
    assert len({y for _x, y, _w, _h in boxes}) >= 8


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

        # One clearing fill per draw, in front of everything else: the layers paint
        # over each other instead of wiping the area between passes.
        assert boxes[0] == whole, f"{area}: the clear is not the first run"
        assert boxes.count(whole) == 1, f"{area}: {boxes.count(whole)} clearing fills"
        assert len(boxes) > 1, f"{area}: nothing sharpens the coarse layers"


@pytest.mark.parametrize("rect", _SLEEVES, ids=("landscape", "portrait"))
def test_a_photographic_cover_is_drawn_as_a_picture_not_a_mosaic(rect):
    """The default budget is what decides the sleeve's detail (``COVER_RUN_BUDGET``).

    A sleeve is 170 px square on both models, so a 2 px cell - what this budget
    buys before it is worth the wire - still reads as a mosaic on a photograph. On
    the ``show_image`` default of 300 runs the same picture is 10-11 px blocks. The
    cover's budget and tolerance are one decision: lower either and this test fails.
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


# the programs a card replays


def test_a_cover_program_is_kept_under_the_picture_it_paints():
    """A card asks for a picture by URL, and gets only the one the panel really drew.

    Another track's program, and the same picture planned for another rectangle,
    are not an answer: a card replays what is on the wall, or shows the icon.
    """
    sleeve = ICON_RECT["landscape"]
    covers = media_cover.CoverPrograms()
    covers.remember("http://radio.example/cover.png", sleeve, ["fill 12,76,170,170,16"])

    assert covers.program("http://radio.example/cover.png", sleeve) == ["fill 12,76,170,170,16"]
    assert covers.program("http://radio.example/other.png", sleeve) == []
    assert covers.program("http://radio.example/cover.png", _RECT) == []


def test_only_the_last_few_cover_programs_are_kept():
    """A program is thousands of fills, so the cache is a handful, not a history."""
    sleeve = ICON_RECT["landscape"]
    covers = media_cover.CoverPrograms(limit=2)
    for name in ("a", "b", "c"):
        covers.remember(f"http://radio.example/{name}.png", sleeve, [f"fill 12,76,170,170,{name}"])

    assert covers.program("http://radio.example/a.png", sleeve) == []
    assert covers.program("http://radio.example/b.png", sleeve)
    assert covers.program("http://radio.example/c.png", sleeve)


def test_a_picture_that_was_never_drawn_keeps_nothing():
    """No URL is the player publishing none, and a failed pass has no runs."""
    sleeve = ICON_RECT["landscape"]
    covers = media_cover.CoverPrograms()
    covers.remember("", sleeve, ["fill 12,76,170,170,16"])
    covers.remember("http://radio.example/cover.png", sleeve, [])

    assert covers.program("http://radio.example/cover.png", sleeve) == []

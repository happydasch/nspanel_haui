"""The info panel: its own pages of text or pictures, and the pager that turns them.

Assertions are on the display commands and on what the page asks the hub for, not
on the page's bookkeeping: a page is what the display shows.
"""

import json
from pathlib import Path

from support.page_app import PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.page.info import (
    _FNC_NEXT_PAGE,
    _FNC_PREV_PAGE,
    _TEXT_BOXES,
    PICTURE_RECT,
    InfoPage,
    PageContent,
    parse_pages,
    picture_label,
)
from custom_components.nspanel_haui.haui.utils.image_program import Rect
from custom_components.nspanel_haui.haui.utils.text import fit_text
from custom_components.nspanel_haui.haui.version import DRAW_RUNS_FIRMWARE_VERSION

LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"
_PICTURE = "/local/hallway.jpg"
# Fills more than one page of the smallest font in the page's text area.
LONG = "The bins go out on Tuesday evening, and the garden waste every other week. " * 3


def _show(pages, *, portrait=False, firmware=True, title="Info"):
    app = PageApp({}, portrait=portrait)
    app.device.device_info = {"yaml_version": DRAW_RUNS_FIRMWARE_VERSION} if firmware else {}
    page = InfoPage(app, {"page_id": InfoPage.DESCRIPTOR.page_id})
    page.set_panel(HAUIPanel(app, {"type": "info", "title": title, "pages": pages}))
    return app, page


def _turn(page, fnc_name):
    page.callback_function_component(fnc_name, fnc_name)


def _clear(app):
    app.controller["esphome"].cmds.clear()


def _commands(app):
    return app.cmds


# what a line is


def test_a_line_is_a_text_page_and_a_marked_line_is_a_picture_page():
    entries = parse_pages(
        "Doors are locked after 22:00.\n"
        "image: /local/hallway.jpg\n"
        "text: Bins go out on Tuesday.\n"
        "image: https://example.com/plan.png"
    )

    assert entries == [
        PageContent(text="Doors are locked after 22:00."),
        PageContent(picture="/local/hallway.jpg"),
        PageContent(text="Bins go out on Tuesday."),
        PageContent(picture="https://example.com/plan.png"),
    ]


def test_a_line_that_only_looks_like_a_prefix_stays_text():
    """A time or an ordinary word before a colon is not a content marker."""
    assert parse_pages("12:30 dinner\nnote: this stays as it is") == [
        PageContent(text="12:30 dinner"),
        PageContent(text="note: this stays as it is"),
    ]


def test_blank_lines_and_an_empty_picture_are_skipped():
    assert parse_pages("first\n\n  \nimage:\nlast") == [
        PageContent(text="first"),
        PageContent(text="last"),
    ]


def test_a_list_of_lines_is_read_the_same_way():
    assert parse_pages(["first", "image: /local/x.jpg"]) == [
        PageContent(text="first"),
        PageContent(picture="/local/x.jpg"),
    ]


def test_a_pictures_label_is_its_file_name():
    assert picture_label("http://ha:8123/local/hallway.jpg") == "hallway.jpg"
    assert picture_label("/local/a%20b.png?token=1") == "a b.png"
    assert picture_label("http://ha:8123/") == "http://ha:8123/"


# where a picture goes


def test_the_picture_area_and_text_box_are_the_ones_both_hmis_compile():
    """A picture is drawn where, and as large as, the page's own text widget is."""
    for orientation in ("landscape", "portrait"):
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        info = next(page for page in layout["pages"].values() if page["name"] == "info")
        text = next(c["attrs"] for c in info["components"] if c["name"] == "tText")

        rect = PICTURE_RECT[orientation]
        assert rect == Rect(text["x"], text["y"], text["w"], text["h"]), orientation
        box = _TEXT_BOXES[orientation]
        assert (box.width, box.height, box.border, box.max_len) == (
            text["w"],
            text["h"],
            text["borderw"],
            text["txt_maxl"],
        ), orientation


def test_a_picture_page_asks_the_hub_for_the_picture_in_that_area():
    app, page = _show(f"first\nimage: {_PICTURE}")
    _clear(app)

    _turn(page, _FNC_NEXT_PAGE)

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert app.cover_requests[0]["rect"] == PICTURE_RECT["landscape"]
    # the widget names the picture until it is painted
    assert 'tText.txt="hallway.jpg"' in _commands(app)
    assert "vis tText,1" in _commands(app)


def test_the_painted_picture_takes_the_placeholder_away():
    app, page = _show(f"image: {_PICTURE}")
    _clear(app)

    app.cover(["fill 12,65,10,10,1"])

    assert _commands(app) == ["fill 12,65,10,10,1", "vis tText,0"]


def test_a_portrait_panel_paints_the_portrait_picture_area():
    app, _page = _show(f"image: {_PICTURE}", portrait=True)

    assert app.cover_requests[0]["rect"] == PICTURE_RECT["portrait"]


def test_a_picture_that_arrives_after_the_page_turned_away_is_dropped():
    app, page = _show(f"image: {_PICTURE}\nsecond")
    _clear(app)
    _turn(page, _FNC_NEXT_PAGE)

    app.cover_requests[0]["on_done"](["fill 12,65,10,10,1"], None)

    assert "fill 12,65,10,10,1" not in _commands(app)
    assert "vis tText,0" not in _commands(app)


def test_a_picture_that_cannot_be_drawn_leaves_its_name_up():
    app, _page = _show(f"image: {_PICTURE}")
    _clear(app)

    app.cover(None, RuntimeError("404"))

    assert not [cmd for cmd in _commands(app) if cmd.startswith("fill")]
    assert "vis tText,0" not in _commands(app)


def test_a_firmware_without_the_draw_action_shows_the_name_and_fetches_nothing():
    app, _page = _show(f"image: {_PICTURE}", firmware=False)

    assert app.cover_requests == []
    assert 'tText.txt="hallway.jpg"' in _commands(app)


def test_a_refresh_leaves_the_picture_alone():
    app, page = _show(f"image: {_PICTURE}")
    app.cover(["fill 12,65,10,10,1"])
    _clear(app)

    page.render_panel(page.panel)

    # a refresh repaints the title, not the area the picture is painted in
    assert [cmd for cmd in _commands(app) if "tText" in cmd] == []
    assert len(app.cover_requests) == 1, "the picture is asked for once"


# paging


def test_each_line_is_one_page_with_a_counter():
    app, page = _show("first\nsecond")

    assert 'tTitle.txt="Info (1/2)"' in _commands(app)
    assert 'tText.txt="first"' in _commands(app)

    _clear(app)
    _turn(page, _FNC_NEXT_PAGE)
    assert 'tTitle.txt="Info (2/2)"' in _commands(app)
    assert 'tText.txt="second"' in _commands(app)

    _clear(app)
    _turn(page, _FNC_PREV_PAGE)
    assert 'tTitle.txt="Info (1/2)"' in _commands(app)
    assert 'tText.txt="first"' in _commands(app)


def test_an_arrow_shows_only_towards_a_page_that_exists():
    app, page = _show("first\nsecond")

    assert "vis btMode3,0" in _commands(app), "no page before the first"
    assert "vis btMode4,1" in _commands(app)

    _clear(app)
    _turn(page, _FNC_NEXT_PAGE)

    assert "vis btMode3,1" in _commands(app)
    assert "vis btMode4,0" in _commands(app), "no page after the last"


def test_a_turn_past_the_ends_changes_nothing():
    app, page = _show("only")
    _clear(app)

    _turn(page, _FNC_PREV_PAGE)
    _turn(page, _FNC_NEXT_PAGE)

    assert _commands(app) == []


def test_a_single_page_has_no_counter_and_no_arrows():
    app, _page = _show("only")

    assert 'tTitle.txt="Info"' in _commands(app)
    assert "vis btMode4,1" not in _commands(app)
    assert "vis btMode3,1" not in _commands(app)


def test_no_pages_says_so():
    app, _page = _show("")

    assert 'tText.txt="No pages configured"' in _commands(app)
    assert 'tTitle.txt="Info"' in _commands(app)


def test_a_text_that_does_not_fit_takes_the_pages_it_needs():
    app, page = _show(LONG)
    box = _TEXT_BOXES["landscape"]
    pages = len(fit_text(LONG, 1, box))
    assert pages > 1

    assert f'tTitle.txt="Info (1/{pages})"' in _commands(app)
    assert "tText.font=1" in _commands(app), "the smallest font, so the pages stay few"

    _clear(app)
    _turn(page, _FNC_NEXT_PAGE)
    assert f'tTitle.txt="Info (2/{pages})"' in _commands(app)

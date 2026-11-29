"""The info panel: one text or one picture, and the shortcut row under it.

Assertions are on the display commands and on what the page asks the hub for, not
on the page's bookkeeping: a page is what the display shows.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

from support.page_app import PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.page.info import (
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
# Longer than the page's area holds at the smallest font.
LONG = "The bins go out on Tuesday evening, and the garden waste every other week. " * 3


def _show(pages, *, portrait=False, firmware=True, title="Info", log=None, **panel_cfg):
    app = PageApp({}, portrait=portrait)
    if log is not None:
        app.log = log
    app.device.device_info = {"yaml_version": DRAW_RUNS_FIRMWARE_VERSION} if firmware else {}
    page = InfoPage(app, {"page_id": InfoPage.DESCRIPTOR.page_id})
    cfg = {"type": "info", "title": title, "pages": pages}
    cfg.update(panel_cfg)
    page.set_panel(HAUIPanel(app, cfg))
    return app, page


def _clear(app):
    app.controller["esphome"].cmds.clear()


def _commands(app):
    return app.cmds


# what a line is


def test_a_line_is_a_text_and_a_marked_line_is_a_picture():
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
    assert parse_pages("\n\nimage:   \n  \nkeep me\n") == [PageContent(text="keep me")]


def test_a_list_of_lines_is_read_the_same_way():
    assert parse_pages(["first", {"item": "second\nthird"}]) == [
        PageContent(text="first"),
        PageContent(text="second"),
        PageContent(text="third"),
    ]


def test_a_pictures_label_is_its_file_name():
    assert picture_label("/local/hallway.jpg") == "hallway.jpg"
    assert picture_label("https://example.com/a/b/plan.png?v=2") == "plan.png"
    assert picture_label("https://example.com") == "https://example.com"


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


def test_the_panel_asks_the_hub_for_its_picture_in_that_area():
    app, _page = _show(f"image: {_PICTURE}")

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert app.cover_requests[0]["rect"] == PICTURE_RECT["landscape"]
    # the widget names the picture until it is painted
    assert 'tText.txt="hallway.jpg"' in _commands(app)
    assert "vis tText,1" in _commands(app)


def test_the_painted_picture_takes_the_placeholder_away():
    app, _page = _show(f"image: {_PICTURE}")
    _clear(app)

    app.cover(["fill 12,65,10,10,1"])

    assert _commands(app) == ["fill 12,65,10,10,1", "vis tText,0"]


def test_a_portrait_panel_paints_the_portrait_picture_area():
    app, _page = _show(f"image: {_PICTURE}", portrait=True)

    assert app.cover_requests[0]["rect"] == PICTURE_RECT["portrait"]


def test_a_picture_that_arrives_after_the_panel_is_gone_is_dropped():
    app, page = _show(f"image: {_PICTURE}")
    _clear(app)

    page.stop_panel(page.panel)

    app.cover(["fill 12,65,10,10,1"], None)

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


# what the page shows


def _text_cmd(text):
    """The command that puts ``text`` in the area: the display breaks lines with CR."""
    return 'tText.txt="' + text.replace("\n", "\\r") + '"'


def test_the_panels_lines_make_one_text():
    app, _page = _show("Doors are locked after 22:00.\nBins go out on Tuesday.")

    assert _text_cmd("Doors are locked after 22:00.\nBins go out on Tuesday.") in _commands(app)


def test_the_text_takes_the_largest_font_that_holds_it():
    app, _page = _show("Doors are locked.")

    assert "tText.font=3" in _commands(app)


def test_a_long_text_is_cut_to_the_screen_and_says_so_in_the_log():
    """The page has no pager, so what does not fit cannot be shown."""
    log = MagicMock()
    app, _page = _show(LONG, log=log)
    box = _TEXT_BOXES["landscape"]
    shown = next(cmd for cmd in _commands(app) if cmd.startswith("tText.txt="))

    assert "tText.font=1" in _commands(app), "the smallest font, so as much fits as possible"
    assert shown == _text_cmd(fit_text(LONG, 1, box)[0])
    assert any("cut after the first screen" in call.args[0] for call in log.call_args_list)


def test_a_picture_beside_a_text_shows_the_first_line_and_says_so_in_the_log():
    log = MagicMock()
    app, _page = _show(f"Doors are locked.\nimage: {_PICTURE}", log=log)

    assert app.cover_requests == [], "only the first line is shown"
    assert 'tText.txt="Doors are locked."' in _commands(app)
    assert any("cannot share it" in call.args[0] for call in log.call_args_list)


def test_no_content_says_so():
    app, _page = _show("")

    assert 'tText.txt="Nothing to show"' in _commands(app)
    assert 'tTitle.txt="Info"' in _commands(app)


def test_the_title_is_the_panels_own_with_no_counter():
    app, _page = _show("first\nsecond")

    assert 'tTitle.txt="Info"' in _commands(app)


# the shortcut row


def test_the_six_buttons_show_the_panels_items():
    app, _page = _show("Doors are locked.", items=["light.hall", "switch.fan"])

    shown = [cmd for cmd in _commands(app) if cmd.startswith("vis bEntity")]
    assert "vis bEntity1,1" in shown and "vis bEntity2,1" in shown
    assert "vis bEntity3,0" in shown and "vis bEntity6,0" in shown


def test_a_shortcut_press_executes_its_item():
    app, page = _show("Doors are locked.", items=["light.hall"])
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("bEntity1", "item")

    assert [item.get_item_id() for item in executed] == ["light.hall"]

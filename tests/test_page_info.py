"""The info panel: pages of a text or a picture, and the shortcut row under them.

Assertions are on the display commands and on what the page asks the hub for, not
on the page's bookkeeping: a page is what the display shows.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

from support.page_app import PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.icons import ICO_NEXT_PAGE
from custom_components.nspanel_haui.haui.page.info import (
    _NEXT_PAGE,
    _TEXT_BOXES,
    DEFAULT_PAGES,
    PICTURE_RECT,
    InfoPage,
    PageContent,
    parse_pages,
    picture_label,
)
from custom_components.nspanel_haui.haui.utils.icon import get_icon, parse_text_icons
from custom_components.nspanel_haui.haui.picture.image_program import Rect
from custom_components.nspanel_haui.haui.utils.text import fit_text
from custom_components.nspanel_haui.haui.version import DRAW_RUNS_FIRMWARE_VERSION

LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"
_PICTURE = "/local/hallway.jpg"
# Longer than the page's area holds at the smallest font.
LONG = "The bins go out on Tuesday evening, and the garden waste every other week. " * 3
# Two pages, as the editor stores them.
_TWO_TEXTS = [
    {"type": "text", "text": "Doors are locked."},
    {"type": "text", "text": "Bins go out."},
]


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


def _next(app, page):
    """Press the header's next-page button, the way the display reports it."""
    _clear(app)
    page.callback_function_component(page.COMPONENTS.fnc_right_sec.name, _NEXT_PAGE)


# what a page is


def test_a_line_is_a_text_and_a_marked_line_is_a_picture():
    entries = parse_pages(
        "Doors are locked.\n"
        "image: /local/hallway.jpg\n"
        "text: Bins go out.\n"
        "image: https://example.com/plan.png"
    )

    assert entries == [
        PageContent(text="Doors are locked."),
        PageContent(picture="/local/hallway.jpg"),
        PageContent(text="Bins go out."),
        PageContent(picture="https://example.com/plan.png"),
    ]


def test_a_saved_text_keeps_the_one_screen_it_was():
    """A panel saved before the option became a list still shows one page."""
    assert parse_pages("12:30 dinner\nnote: this stays as it is") == [
        PageContent(text="12:30 dinner\nnote: this stays as it is")
    ]


def test_a_legacy_list_of_lines_is_one_page_too():
    assert parse_pages(["first", {"item": "second\nthird"}]) == [
        PageContent(text="first\nsecond\nthird")
    ]


def test_blank_lines_and_an_empty_picture_are_skipped():
    assert parse_pages("\n\nimage:   \n  \nkeep me\n") == [PageContent(text="keep me")]


def test_each_stored_entry_is_a_page_and_its_own_lines_stay_together():
    assert parse_pages(
        [
            {"type": "text", "text": "Doors are locked.\nBins go out."},
            {"type": "image", "image": "/local/hallway.jpg"},
            {"type": "text", "text": "text: a line that only looks marked"},
        ]
    ) == [
        PageContent(text="Doors are locked.\nBins go out."),
        PageContent(picture="/local/hallway.jpg"),
        PageContent(text="text: a line that only looks marked"),
    ]


def test_a_stored_entry_that_holds_nothing_is_no_page():
    assert parse_pages(
        [
            {"type": "text", "text": "   "},
            {"type": "image", "image": ""},
            {"type": "text", "text": "keep"},
        ]
    ) == [PageContent(text="keep")]


def test_a_saved_line_beside_stored_entries_is_not_read_as_one():
    """A panel edited or hand-written half-way is read, never a failed parse."""
    assert parse_pages([{"type": "image", "image": _PICTURE}, "image: /local/other.jpg"]) == [
        PageContent(picture=_PICTURE)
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
    app, _page = _show([{"type": "image", "image": _PICTURE}])

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert app.cover_requests[0]["rect"] == PICTURE_RECT["landscape"]
    # the widget names the picture until it is painted
    assert 'tText.txt="hallway.jpg"' in _commands(app)
    assert "vis tText,1" in _commands(app)


def test_the_painted_picture_takes_the_placeholder_away_before_its_first_fill():
    """Hiding the text area repaints its rectangle, so it cannot land under the pass.

    Only a plan's first pass covers the area; every pass after it paints just the
    blocks the one before got wrong (``image_program``), so a repaint beneath a
    running pass stays as a hole the picture never fills.
    """
    app, _page = _show([{"type": "image", "image": _PICTURE}])
    _clear(app)

    app.cover(["fill 12,65,10,10,1"])

    assert _commands(app) == ["vis tText,0", "fill 12,65,10,10,1"]


def test_a_portrait_panel_paints_the_portrait_picture_area():
    app, _page = _show([{"type": "image", "image": _PICTURE}], portrait=True)

    assert app.cover_requests[0]["rect"] == PICTURE_RECT["portrait"]


def test_a_picture_that_arrives_after_the_panel_is_gone_is_dropped():
    app, page = _show([{"type": "image", "image": _PICTURE}])
    _clear(app)

    page.stop_panel(page.panel)

    app.cover(["fill 12,65,10,10,1"], None)

    assert "fill 12,65,10,10,1" not in _commands(app)
    assert "vis tText,0" not in _commands(app)


def test_a_picture_that_cannot_be_drawn_leaves_its_name_up():
    app, _page = _show([{"type": "image", "image": _PICTURE}])
    _clear(app)

    app.cover(None, RuntimeError("404"))

    assert not [cmd for cmd in _commands(app) if cmd.startswith("fill")]
    assert "vis tText,0" not in _commands(app)


def test_a_firmware_without_the_draw_action_shows_the_name_and_fetches_nothing():
    app, _page = _show([{"type": "image", "image": _PICTURE}], firmware=False)

    assert app.cover_requests == []
    assert 'tText.txt="hallway.jpg"' in _commands(app)


def test_a_refresh_leaves_the_picture_alone():
    app, page = _show([{"type": "image", "image": _PICTURE}])
    app.cover(["fill 12,65,10,10,1"])
    _clear(app)

    page.render_panel(page.panel)

    # a refresh repaints the title, not the area the picture is painted in
    assert [cmd for cmd in _commands(app) if "tText" in cmd] == []
    assert len(app.cover_requests) == 1, "the picture is asked for once"


# one page at a time


def _text_cmd(text):
    """The command that puts `text` in the area: the display breaks lines with CR."""
    return 'tText.txt="' + text.replace("\n", "\\r") + '"'


def test_more_than_one_page_puts_a_next_page_button_on_the_header():
    app, _page = _show(_TWO_TEXTS)

    assert f'bFncRSec.txt="{ICO_NEXT_PAGE}"' in _commands(app)


def test_one_page_leaves_that_button_to_the_notification_indicator():
    app, _page = _show("Doors are locked.")

    assert f'bFncRSec.txt="{ICO_NEXT_PAGE}"' not in _commands(app)


def test_the_first_page_is_the_one_the_panel_starts_on():
    app, _page = _show(_TWO_TEXTS)

    assert _text_cmd("Doors are locked.") in _commands(app)
    assert _text_cmd("Bins go out.") not in _commands(app)


def test_pressing_the_button_shows_the_next_page():
    app, page = _show(_TWO_TEXTS)

    _next(app, page)

    assert _text_cmd("Bins go out.") in _commands(app)
    assert _text_cmd("Doors are locked.") not in _commands(app)


def test_the_last_page_turns_back_to_the_first():
    app, page = _show(_TWO_TEXTS)
    _next(app, page)

    _next(app, page)

    assert _text_cmd("Doors are locked.") in _commands(app)


def test_the_panel_comes_back_on_the_page_it_was_left_on():
    app, page = _show(_TWO_TEXTS)
    _next(app, page)
    _clear(app)

    again = InfoPage(app, {"page_id": InfoPage.DESCRIPTOR.page_id})
    again.set_panel(page.panel)

    assert _text_cmd("Bins go out.") in _commands(app)


def test_a_panel_saved_on_a_page_it_no_longer_has_starts_at_the_first():
    app, page = _show(_TWO_TEXTS)
    _next(app, page)
    page.panel.set_state("current_page", 7)
    _clear(app)

    again = InfoPage(app, {"page_id": InfoPage.DESCRIPTOR.page_id})
    again.set_panel(page.panel)

    assert _text_cmd("Doors are locked.") in _commands(app)


def test_every_page_takes_the_largest_font_that_holds_it():
    """A page is one screen, so a long next page does not shrink the first one."""
    app, page = _show(
        [{"type": "text", "text": "Doors are locked."}, {"type": "text", "text": LONG}]
    )

    assert "tText.font=3" in _commands(app)

    _next(app, page)

    assert "tText.font=1" in _commands(app)


def test_a_text_is_still_cut_when_one_page_alone_is_too_long():
    log = MagicMock()
    app, _page = _show(LONG, log=log)
    box = _TEXT_BOXES["landscape"]
    shown = next(cmd for cmd in _commands(app) if cmd.startswith("tText.txt="))

    assert "tText.font=1" in _commands(app), "the smallest font, so as much fits as possible"
    assert shown == _text_cmd(fit_text(LONG, 1, box)[0])
    assert any("cut after the first screen" in call.args[0] for call in log.call_args_list)


def test_a_picture_page_and_a_text_page_follow_each_other():
    app, page = _show(
        [
            {"type": "image", "image": _PICTURE},
            {"type": "text", "text": "Bins go out."},
        ]
    )
    app.cover(["fill 12,65,10,10,1"])

    _next(app, page)

    # the text widget comes back and covers the area the picture was painted in
    assert _text_cmd("Bins go out.") in _commands(app)
    assert "vis tText,1" in _commands(app)


def test_turning_back_to_a_picture_page_paints_it_again():
    app, page = _show(
        [
            {"type": "image", "image": _PICTURE},
            {"type": "text", "text": "Bins go out."},
        ]
    )
    app.cover(["fill 12,65,10,10,1"])
    _next(app, page)

    _next(app, page)

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, _PICTURE]


def test_a_picture_the_panel_no_longer_shows_is_not_painted_over_it():
    app, page = _show(
        [
            {"type": "image", "image": _PICTURE},
            {"type": "text", "text": "Bins go out."},
        ]
    )

    _next(app, page)
    app.cover(["fill 12,65,10,10,1"])

    assert "fill 12,65,10,10,1" not in _commands(app)
    assert "vis tText,0" not in _commands(app)


def _hold_pass(app):
    """Have the display take the next picture pass and keep painting it.

    A pass is seconds of bands - the whole window in which the page may change its
    content - so the page has to be able to cut it; ``finish_draw()`` is the display
    confirming the last slice on its own.
    """
    controller = app.controller["esphome"]
    controller.draw_stream_frame = controller.hold_draw
    return controller


def test_turning_the_page_cuts_the_pass_that_paints_the_picture():
    """Pagination keeps the display on the same page: nothing else ends the pass.

    The slices still to send would paint the previous page's picture over the text
    that replaced it, for as long as the whole pass took.
    """
    app, page = _show(
        [
            {"type": "image", "image": _PICTURE},
            {"type": "text", "text": "Bins go out."},
        ]
    )
    controller = _hold_pass(app)
    app.cover(["fill 12,65,10,10,1"])

    _next(app, page)

    assert controller.draw_cancels == 1


def test_turning_to_the_next_picture_cuts_the_pass_that_paints_this_one():
    """The next page's picture owns the area: the old pass must not paint into it."""
    app, page = _show(
        [
            {"type": "image", "image": _PICTURE},
            {"type": "image", "image": "/local/kitchen.jpg"},
        ]
    )
    controller = _hold_pass(app)
    app.cover(["fill 12,65,10,10,1"])

    _next(app, page)

    assert controller.draw_cancels == 1
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, "/local/kitchen.jpg"]


def test_a_page_render_with_no_pass_of_its_own_cuts_nothing():
    """A service image drawn onto the page is somebody else's picture to finish."""
    app, page = _show([{"type": "text", "text": "Bins go out."}])
    controller = app.controller["esphome"]

    page.render_panel(page.panel)
    page.render_panel(page.panel)

    assert controller.draw_cancels == 0


def test_leaving_the_page_cuts_the_pass_that_paints_its_picture():
    """The panel is gone: the rest of the pass would paint the panel that comes next."""
    app, page = _show([{"type": "image", "image": _PICTURE}])
    controller = _hold_pass(app)
    app.cover(["fill 12,65,10,10,1"])

    page.set_panel(None)

    assert controller.draw_cancels == 1


def test_a_picture_whose_pass_was_cut_is_asked_for_again():
    """A cut leaves half a picture on the display, so the page repaints it."""
    app, page = _show([{"type": "image", "image": _PICTURE}])
    _hold_pass(app)
    app.cover(["fill 12,65,10,10,1"])
    page.set_panel(None)

    page.set_panel(
        HAUIPanel(
            app,
            {
                "type": "info",
                "title": "Info",
                "pages": [{"type": "image", "image": _PICTURE}],
            },
        )
    )

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, _PICTURE]


def test_no_content_says_so():
    app, _page = _show("")

    assert 'tText.txt="Nothing to show"' in _commands(app)
    assert 'tTitle.txt="Info"' in _commands(app)


def test_a_panel_with_no_pages_yet_shows_the_demo():
    """A panel the user has not written yet shows what a page can be."""
    app, _page = _show(None)

    assert 'tText.txt="Nothing to show"' not in _commands(app)
    # the demo is more than one page, so the header offers the next one
    assert f'bFncRSec.txt="{ICO_NEXT_PAGE}"' in _commands(app)


def test_every_demo_page_fits_the_area_of_both_displays():
    """The demo is read on the panel, so no page of it may be cut."""
    for orientation, box in _TEXT_BOXES.items():
        for page in parse_pages(DEFAULT_PAGES):
            text, unknown = parse_text_icons(page.text)
            assert not unknown, orientation
            assert any(len(fit_text(text, font, box)) <= 1 for font in (3, 2, 1)), (
                orientation,
                page.text,
            )


def test_a_text_naming_an_icon_shows_that_icons_glyph():
    app, _page = _show([{"type": "text", "text": "mdi:lightbulb Hall light"}])

    assert _text_cmd(f"{get_icon('mdi:lightbulb')} Hall light") in _commands(app)


def test_an_icon_name_no_icon_matches_stays_as_it_was_written():
    log = MagicMock()
    app, _page = _show([{"type": "text", "text": "mdi:no-such-icon here"}], log=log)

    assert _text_cmd("mdi:no-such-icon here") in _commands(app)
    assert any("mdi:no-such-icon" in call.args[0] for call in log.call_args_list), (
        "a name nothing matches is said in the log, not drawn as an alert glyph"
    )


def test_the_title_is_the_panels_own_with_no_counter():
    app, _page = _show(_TWO_TEXTS)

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

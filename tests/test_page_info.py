"""The info panel: pages of a text or a picture, and the shortcut row under them.

Assertions are on the display commands and on what the page asks the hub for, not
on the page's bookkeeping: a page is what the display shows.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.abstract.mixins.entity_bar_mixin import (
    LABEL_BOXES,
    LABEL_FONT,
)
from custom_components.nspanel_haui.haui.mapping.icons import ICO_NEXT_PAGE
from custom_components.nspanel_haui.haui.page.info import (
    _NEXT_PAGE,
    _TEXT_BOXES,
    DEFAULT_PAGES,
    PICTURE_RECT,
    InfoPage,
    PageContent,
    parse_pages,
)
from custom_components.nspanel_haui.haui.utils.icon import get_icon, parse_text_icons
from custom_components.nspanel_haui.haui.picture.image_program import Rect
from custom_components.nspanel_haui.haui.utils.text import TextBox, fit_text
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
# One page, for the tests that are not about paging.
_ONE_TEXT = [{"type": "text", "text": "Doors are locked."}]


def _show(
    pages, *, portrait=False, firmware=True, title="Info", log=None, entities=None, **panel_cfg
):
    app = PageApp(entities or {}, portrait=portrait)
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


def test_an_entry_of_no_known_kind_is_no_page():
    """A hand-written entry is read as far as it is one of the two kinds."""
    assert parse_pages(
        [{"item": "light.hall"}, {"type": "image", "image": _PICTURE}, "image: /local/x.jpg"]
    ) == [PageContent(picture=_PICTURE)]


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


def test_a_picture_page_writes_nothing_into_the_area():
    """No name, no address: the area holds the picture and nothing else."""
    app, _page = _show([{"type": "image", "image": _PICTURE}])

    assert "vis tText,0" in _commands(app), "the widget goes before the first fill"
    assert not [cmd for cmd in _commands(app) if cmd.startswith("tText.txt")]


def test_the_painted_picture_meets_an_area_nothing_writes_to():
    """A repaint under a running pass would stay a hole the rest of the picture never fills.

    Only a plan's first pass covers the area; every pass after it paints just the
    blocks the one before got wrong (``image_program``). The widget went in the
    render, so the pass is the only thing that lands there.
    """
    app, _page = _show([{"type": "image", "image": _PICTURE}])
    _clear(app)

    app.cover(["fill 12,65,10,10,1"])

    assert _commands(app) == ["fill 12,65,10,10,1"]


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


def test_a_picture_that_cannot_be_drawn_leaves_the_area_empty():
    app, _page = _show([{"type": "image", "image": _PICTURE}])
    _clear(app)

    app.cover(None, RuntimeError("404"))

    assert not [cmd for cmd in _commands(app) if cmd.startswith("fill")]
    assert not [cmd for cmd in _commands(app) if cmd.startswith("tText.txt")]


def test_a_firmware_without_the_draw_action_fetches_nothing_and_writes_nothing():
    """An older panel cannot paint the picture, and nothing stands in for it."""
    app, _page = _show([{"type": "image", "image": _PICTURE}], firmware=False)

    assert app.cover_requests == []
    assert not [cmd for cmd in _commands(app) if cmd.startswith("tText.txt")]
    assert any("cannot draw an image" in message for message in app.logs)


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
    app, _page = _show(_ONE_TEXT)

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
    app, _page = _show([{"type": "text", "text": LONG}], log=log)
    box = _TEXT_BOXES["landscape"]
    shown = next(cmd for cmd in _commands(app) if cmd.startswith("tText.txt="))

    assert "tText.font=1" in _commands(app), "the smallest font, so as much fits as possible"
    assert shown == _text_cmd(fit_text(LONG, 1, box)[0])
    assert any("cut after the first screen" in call.args[0] for call in log.call_args_list)


def test_each_text_page_takes_the_size_it_pins():
    """Two pages of one panel: one follows its text, the other keeps the size it was given."""
    app, page = _show(
        [
            {"type": "text", "text": "Doors are locked.", "size": "1"},
            {"type": "text", "text": "Bins go out."},
        ]
    )

    assert "tText.font=1" in _commands(app)

    _clear(app)
    _next(app, page)

    assert "tText.font=3" in _commands(app), "the page without a size is fitted on its own"


def test_a_page_that_pins_a_size_is_cut_at_that_size():
    log = MagicMock()
    app, _page = _show([{"type": "text", "text": LONG, "size": "3"}], log=log)
    box = _TEXT_BOXES["landscape"]
    shown = next(cmd for cmd in _commands(app) if cmd.startswith("tText.txt="))

    assert "tText.font=3" in _commands(app)
    assert shown == _text_cmd(fit_text(LONG, 3, box)[0])
    assert any("cut after the first screen" in call.args[0] for call in log.call_args_list)


def test_a_page_without_a_size_is_fitted_on_its_own():
    """A panel saved before pages had a size keeps the automatic fitting."""
    app, _page = _show([{"type": "text", "text": "Doors are locked."}])

    assert "tText.font=3" in _commands(app)


def test_a_size_this_build_does_not_know_falls_back_to_automatic():
    assert parse_pages([{"type": "text", "text": "Doors are locked.", "size": "9"}]) == [
        PageContent(text="Doors are locked.")
    ]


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


def test_pages_that_are_no_list_of_entries_say_so():
    """A value this build cannot read is logged, not shown as an empty panel."""
    log = MagicMock()
    app, _page = _show("image: /local/hallway.jpg", log=log)

    assert 'tText.txt="Nothing to show"' in _commands(app)
    assert any("no list of text or picture entries" in call.args[0] for call in log.call_args_list)


def test_no_content_says_so():
    app, _page = _show([])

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
    app, _page = _show(_ONE_TEXT, items=["light.hall", "switch.fan"])

    shown = [cmd for cmd in _commands(app) if cmd.startswith("vis bEntity")]
    assert "vis bEntity1,1" in shown and "vis bEntity2,1" in shown
    assert "vis bEntity3,0" in shown and "vis bEntity6,0" in shown


def test_a_skipped_shortcut_keeps_its_button_empty():
    """A skip entry holds its place in the row; the next item keeps its own."""
    app, _page = _show(_ONE_TEXT, items=["light.hall", "skip", "switch.fan"])

    shown = [cmd for cmd in _commands(app) if cmd.startswith("vis bEntity")]
    assert "vis bEntity1,1" in shown
    assert "vis bEntity2,0" in shown
    assert "vis bEntity3,1" in shown
    assert 'bEntity3.txt="' in " ".join(_commands(app))


def test_a_shortcut_press_executes_its_item():
    app, page = _show(_ONE_TEXT, items=["light.hall"])
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("bEntity1", "item")

    assert [item.get_item_id() for item in executed] == ["light.hall"]


# the label under each shortcut

_LABELLED = {
    "light.hall": Entity("on", {"friendly_name": "Hall"}),
    "sensor.temp": Entity("21", {"friendly_name": "Temp", "unit_of_measurement": "°C"}),
}


def test_a_shortcut_label_shows_its_items_reading():
    """The label under a button carries the value the item shows everywhere else."""
    app, _page = _show(_ONE_TEXT, items=["light.hall", "sensor.temp"], entities=_LABELLED)

    assert 'tEntity1.txt="On"' in _commands(app)
    assert 'tEntity2.txt="21°C"' in _commands(app)
    assert "vis tEntity1,1" in _commands(app) and "vis tEntity2,1" in _commands(app)


def test_a_slot_without_an_item_hides_its_label():
    app, _page = _show(_ONE_TEXT, items=["light.hall", "skip"], entities=_LABELLED)

    assert "vis tEntity2,0" in _commands(app)
    assert "vis tEntity3,0" in _commands(app)


def test_a_reading_too_wide_for_the_label_loses_its_unit():
    """A 50 px label cuts nothing it can show without the unit instead."""
    entities = {"sensor.temp": Entity("21.5", {"unit_of_measurement": "°C"})}
    app, _page = _show(_ONE_TEXT, items=["sensor.temp"], entities=entities)

    assert 'tEntity1.txt="21.5"' in _commands(app)


def test_the_shortcut_labels_are_the_widgets_both_hmis_compile():
    """A label is fitted to the widget the HMI holds, not to a guess."""
    for orientation in ("landscape", "portrait"):
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        for page_name in ("info", "clock", "camera"):
            page = next(p for p in layout["pages"].values() if p["name"] == page_name)
            labels = [c for c in page["components"] if c["name"].startswith("tEntity")]
            assert len(labels) == 6, (orientation, page_name)
            for label in labels:
                attrs = label["attrs"]
                assert LABEL_BOXES[orientation] == TextBox(
                    attrs["w"], attrs["h"], attrs["borderw"], attrs["txt_maxl"]
                ), (orientation, label["name"])
                assert LABEL_FONT == attrs["font"], (orientation, label["name"])

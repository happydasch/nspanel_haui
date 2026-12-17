"""The camera page: which camera it shows, where the picture goes, and when.

The page hands its picture area to the hub's stream and keeps nothing written in
it while the first frame is on its way: the area is fills, never text. The frames
themselves are the stream's (see ``tests/test_camera_stream.py``). Assertions are
on the display commands and on what the page asks the hub for.
"""

import json
from pathlib import Path

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.icons import ICO_ZOOM
from custom_components.nspanel_haui.haui.page.camera import (
    FULL_RECT,
    PICTURE_RECT,
    QUALITY_CHOICES,
    CameraPage,
    picture_rect,
    quality_profile,
)
from custom_components.nspanel_haui.haui.page.info import InfoPage
from custom_components.nspanel_haui.haui.picture.image_program import Rect
from custom_components.nspanel_haui.haui.picture.image_stream import DEFAULT_QUALITY, QUALITY

CAMERA = "camera.door"
LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"


def _show(*, portrait: bool = False, item: dict | None = None, **panel_cfg):
    app = PageApp({CAMERA: Entity("streaming", {"friendly_name": "Front Door"})}, portrait=portrait)
    cfg = {"type": "camera", "item": item if item is not None else {"item": CAMERA}}
    cfg.update(panel_cfg)
    panel = HAUIPanel(app, cfg)
    page = CameraPage(app, {"page_id": 20})
    page.set_panel(panel)
    return app, page


# the shortcut row


def _with_items(*entity_ids, **panel_cfg):
    """A camera panel whose button row lists ``entity_ids``."""
    entities = {CAMERA: Entity("streaming", {"friendly_name": "Front Door"})}
    for entity_id in entity_ids:
        entities[entity_id] = Entity("on", {"friendly_name": entity_id})
    app = PageApp(entities)
    page = CameraPage(app, {"page_id": 20})
    page.set_panel(
        HAUIPanel(app, {"type": "camera", "item": {"item": CAMERA}, "items": list(entity_ids)})
    )
    return app, page


def _visible(app, name):
    """Whether the last ``vis`` command for ``name`` shows it."""
    shown = [cmd for cmd in app.cmds if cmd.startswith(f"vis {name},")]
    return bool(shown) and shown[-1] == f"vis {name},1"


def test_the_button_row_shows_one_item_per_slot_and_hides_the_rest():
    app, _page = _with_items("light.hall", "switch.fan")

    assert _visible(app, "bEntity1") and _visible(app, "bEntity2")
    for name in ("bEntity3", "bEntity4", "bEntity5", "bEntity6"):
        assert not _visible(app, name), name


def test_a_button_row_press_executes_its_item():
    """The row's buttons are the panel's own shortcuts, not the camera's controls."""
    app, page = _with_items("light.hall")
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("bEntity1", "item")

    assert [item.get_item_id() for item in executed] == ["light.hall"]


def test_a_hotspot_over_a_shortcut_runs_the_same_item():
    """The whole shortcut taps: the display reports the hotspot over button and label."""
    app, page = _with_items("light.hall", "switch.fan")
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("oEntity2", "item")

    assert [item.get_item_id() for item in executed] == ["switch.fan"]


def test_a_hotspot_follows_its_slot_and_draws_nothing_of_its_own():
    """A hotspot goes with the button it covers and has no text, icon or colour."""
    app, _page = _with_items("light.hall")

    assert _visible(app, "oEntity1")
    assert not _visible(app, "oEntity2")
    written = [cmd for cmd in app.cmds if cmd.startswith("oEntity")]
    assert written == [cmd for cmd in written if cmd.startswith("vis ")], written


def test_the_button_row_sits_flat_on_the_page():
    """A shortcut is not a switch: no card behind the icon, only a press lifts."""
    app, _page = _with_items("light.hall")
    theme = app.theme

    assert f"bEntity1.bco={theme.get('background')}" in app.cmds
    assert f"bEntity1.bco={theme.get('component_background')}" not in app.cmds
    assert f"bEntity1.bco2={theme.get('component_pressed')}" in app.cmds


def test_the_row_offers_only_the_slots_the_page_has():
    """Every page with the row offers all six slots; the media page has its star instead."""
    for page_class in (CameraPage, InfoPage):
        assert len(page_class.ENTITY_BAR) == 6, page_class.__name__


def test_every_slot_has_the_label_widget_the_hmis_compile():
    """A labelled page names one label per button, in the same slot order."""
    assert len(CameraPage.ENTITY_LABELS) == len(CameraPage.ENTITY_BAR)
    for name in CameraPage.ENTITY_LABELS:
        assert getattr(CameraPage.COMPONENTS, name, None) is not None, name


def test_a_page_with_hotspots_names_one_per_slot():
    """A hotspot covers one shortcut, so the page carries one per button."""
    for page_class in (CameraPage, InfoPage):
        assert len(page_class.ENTITY_OVERLAYS) in (0, len(page_class.ENTITY_BAR)), (
            page_class.__name__
        )
        for name in page_class.ENTITY_OVERLAYS:
            assert getattr(page_class.COMPONENTS, name, None) is not None, name


def test_a_shortcut_label_shows_its_items_reading():
    """The label under a button carries the value the item shows everywhere else."""
    app, _page = _with_items("light.hall", "switch.fan")

    assert 'tEntity1.txt="On"' in app.cmds
    assert 'tEntity2.txt="On"' in app.cmds
    assert _visible(app, "tEntity1") and _visible(app, "tEntity2")


def test_a_label_without_an_item_is_hidden():
    """An empty slot's label goes with its button; the button after it keeps its place."""
    app, _page = _with_items("light.hall")

    assert not _visible(app, "tEntity2")
    assert not _visible(app, "tEntity6")


def test_every_listed_slot_is_a_widget_of_the_page():
    for page_class in (CameraPage, InfoPage):
        for name in page_class.ENTITY_BAR:
            assert getattr(page_class.COMPONENTS, name, None) is not None or (
                getattr(page_class.ENTITY_COMPONENTS, name, None) is not None
            ), f"{page_class.__name__}.{name}"


# what the page hands to the stream


def test_page_streams_the_selected_camera_into_its_picture_area():
    app, _page = _show()

    assert len(app.camera_streams) == 1
    started = app.camera_streams[0]
    assert started["entity_id"] == CAMERA
    assert started["rect"] == PICTURE_RECT["landscape"]
    assert started["quality"] == QUALITY[DEFAULT_QUALITY], "the panel's default quality"


def test_portrait_panel_paints_the_portrait_picture_area():
    app, page = _show(portrait=True)

    assert app.camera_streams[0]["rect"] == PICTURE_RECT["portrait"]
    assert page.picture_rect == PICTURE_RECT["portrait"]
    # the picture is the camera page's text area, inside the display
    rect = app.camera_streams[0]["rect"]
    assert rect.x + rect.w <= 320
    assert rect.y + rect.h <= 480


def test_quality_option_reaches_the_stream():
    """The panel's quality is what decides the density of the picture."""
    app, _page = _show(quality="low")

    assert app.camera_streams[0]["quality"] == QUALITY["low"]


def test_every_quality_the_editor_offers_has_a_profile():
    """A choice without a profile is a panel that cannot draw its picture."""
    offered = [value for value, _label in QUALITY_CHOICES]

    assert DEFAULT_QUALITY in offered, "the default is one of the choices"
    for value in offered:
        assert value in QUALITY, f"{value!r} is offered but has no profile"
    assert [profile.cell for profile in QUALITY.values()], "each profile sets a density"
    # Finer means smaller cells: the setting a user picks says so.
    assert QUALITY["high"].cell < QUALITY[DEFAULT_QUALITY].cell < QUALITY["low"].cell


def test_an_unknown_quality_falls_back_and_says_so(monkeypatch):
    """Only a hand-edited config can hold one; the page still has to draw."""
    logged: list[tuple[str, str]] = []
    monkeypatch.setattr(
        CameraPage,
        "log",
        lambda self, message, **kwargs: logged.append((message, kwargs.get("level", ""))),
    )

    app, _page = _show(quality="ultra")

    assert app.camera_streams[0]["quality"] == QUALITY[DEFAULT_QUALITY]
    assert any(
        "unknown picture quality" in message and level == "WARNING" for message, level in logged
    ), "a value the editor does not offer is not silently swallowed"


def test_a_refresh_neither_paints_the_picture_nor_starts_a_stream():
    """A refresh repaints widgets, not the page: the picture is still on the display.

    Painting it again would flash the whole area for a picture the panel already
    shows, and the page would repaint itself whenever anything refreshes it - a
    notification, a snapshot restore, a drain recovery. The stream is the panel's,
    not the render's: it was asked for when the panel started.
    """
    app, page = _show()
    app.camera_frame = ["fill 0,0,480,268,1024"]
    page.picture_shown()  # the first frame arrived
    app.camera_paints.clear()
    app.cmds.clear()

    page.refresh_panel()

    assert app.camera_paints == [], "a refresh draws no picture"
    assert not [cmd for cmd in app.cmds if "tView" in cmd], (
        "and writes nothing into the area it already holds"
    )
    assert len(app.camera_streams) == 1, "the stream was started by the panel"


def test_the_picture_is_painted_once_even_across_many_renders():
    """Two refreshes in a row must not paint the frame twice either."""
    app, page = _show()
    app.camera_frame = ["fill 0,0,480,268,1024"]
    page.set_panel(page.panel)  # the first render: the frame is painted
    app.camera_paints.clear()

    page.refresh_panel()
    page.refresh_panel()

    assert app.camera_paints == []


# the zoom button: the picture over the whole content


def _zoom_press(page):
    """Press the header's zoom button, the way a release reaches the page."""
    page.callback_function_component("fnc_btn_right_sec", "zoom")


def test_the_header_offers_a_zoom_button():
    """The same loupe the QR page gives its big code, on the same slot."""
    app, _page = _show()

    assert f'bFncRSec.txt="{ICO_ZOOM}"' in app.cmds, "the zoom icon is on the button"
    assert "vis bFncRSec,1" in app.cmds, "and the button is shown"


def test_the_zoom_button_enlarges_the_picture_over_the_whole_content():
    app, page = _show()

    _zoom_press(page)

    assert page.picture_rect == FULL_RECT["landscape"]
    assert app.camera_streams[-1]["rect"] == FULL_RECT["landscape"], (
        "the stream was asked for the enlarged rectangle"
    )
    assert page.suspends_auto_page() is True, "the enlarged picture does not time out"
    assert page.suspends_auto_dimming() is True, "and it stays lit while it is watched"


def test_an_enlarged_picture_hides_the_page_buttons_and_gives_them_back():
    """A hidden widget takes no touch; a picture painted over one takes nothing."""
    app, page = _with_items("light.hall")
    app.cmds.clear()

    _zoom_press(page)

    assert not _visible(app, "bEntity1"), "the row is out of the picture's way"
    assert not _visible(app, "oEntity1"), "and its hotspot, which takes the taps"
    assert page.picture_rect == FULL_RECT["landscape"]

    app.cmds.clear()
    _zoom_press(page)

    assert _visible(app, "bEntity1"), "and comes back with the page"
    assert _visible(app, "oEntity1"), "with its hotspot"
    assert page.picture_rect == PICTURE_RECT["landscape"], "the page is its old self"
    assert page.suspends_auto_page() is False
    assert page.suspends_auto_dimming() is False, "and it dims like any other page again"


def test_starting_enlarged_needs_no_press():
    app, page = _show(start_enlarged=True)

    assert app.camera_streams[0]["rect"] == FULL_RECT["landscape"]
    assert page.suspends_auto_page() is True
    assert page.suspends_auto_dimming() is True, "the option holds the display lit too"


def test_a_render_while_enlarged_leaves_the_button_row_out():
    """A state change redraws the row: with the picture over it, it stays hidden."""
    app, page = _with_items("light.hall")
    _zoom_press(page)
    app.cmds.clear()

    page.refresh_panel()
    page.update_entity_bar()  # what an item's state change calls

    assert not [cmd for cmd in app.cmds if cmd == "vis bEntity1,1"]
    assert not [cmd for cmd in app.cmds if cmd == "vis tEntity1,1"], "its label goes too"


def test_toggling_clears_what_the_other_layout_left_behind():
    """The old picture covers pixels the new one does not: they go back to the page."""
    app, page = _show()
    app.cmds.clear()

    _zoom_press(page)

    assert [cmd for cmd in app.cmds if cmd.startswith("fill 0,50,")], (
        "the content area was painted in the page colour"
    )


def test_the_enlarged_area_is_the_content_below_the_header():
    """Both models: the whole visible width, below the header, to the last row."""
    # the landscape bezel hides x >= 450, so the content is 450 wide, not 480
    for orientation, width, height in (
        ("landscape", 450, 320),
        ("portrait", 320, 480),
    ):
        full = FULL_RECT[orientation]
        small = PICTURE_RECT[orientation]

        assert (full.x, full.w) == (0, width), f"{orientation}: the visible width"
        assert full.y == 50, f"{orientation}: the header stays reachable"
        assert full.y + full.h == height, f"{orientation}: down to the last row"
        assert (
            full.x <= small.x
            and full.y <= small.y
            and small.x + small.w <= full.x + full.w
            and small.y + small.h <= full.y + full.h
        ), f"{orientation}: the normal picture area is part of the enlarged one"


def test_each_press_toggles_the_picture_area():
    """One stream per rectangle: the page never asks for the one it already has."""
    app, page = _show(start_enlarged=True)

    _zoom_press(page)  # shrinks it
    _zoom_press(page)  # and back

    assert [call["rect"] for call in app.camera_streams] == [
        FULL_RECT["landscape"],
        PICTURE_RECT["landscape"],
        FULL_RECT["landscape"],
    ]


# title and placeholder


def test_header_shows_the_camera_name():
    app, _page = _show()

    assert 'tTitle.txt="Front Door"' in app.cmds


def test_header_keeps_the_panel_title_when_it_has_one():
    app, _page = _show(title="Doorbell")

    assert 'tTitle.txt="Doorbell"' in app.cmds


def test_header_names_the_page_when_the_panel_controls_no_camera():
    app, _page = _show(item={})

    assert 'tTitle.txt="Camera"' in app.cmds


def test_the_picture_area_says_nothing_until_a_frame_arrives():
    """Neither the camera's name nor a word about waiting for it goes in the area."""
    app, _page = _show()

    assert not _visible(app, "tView"), "the area is the picture's, and it is empty"
    assert not [cmd for cmd in app.cmds if cmd.startswith("tView.txt")]


def test_a_render_with_a_frame_paints_the_picture_and_writes_no_text():
    """The render is what a preview and a card replay, so the picture is part of it."""
    app = PageApp({CAMERA: Entity("streaming", {"friendly_name": "Front Door"})})
    app.camera_frame = ["fill 0,0,480,268,1024"]
    panel = HAUIPanel(app, {"type": "camera", "item": {"item": CAMERA}})
    page = CameraPage(app, {"page_id": 20})

    page.set_panel(panel)

    assert app.camera_paints == [["fill 0,0,480,268,1024"]]
    assert "vis tView,0" in app.cmds, "nothing is written where the picture goes"
    assert not [cmd for cmd in app.cmds if cmd.startswith("tView.txt")]


def test_a_page_drawn_again_repaints_its_picture_whole():
    """A page that is drawn again shows its own background where the picture was.

    The frame the stream painted last may be minutes old - the deltas since are
    planned against a newer picture - so the page asks the stream for a whole
    paint instead of replaying it.
    """
    app, page = _show()
    app.camera_frame = ["fill 0,0,480,268,1024"]
    page.picture_shown()  # a picture is up
    app.camera_paints.clear()
    app.cmds.clear()

    page.set_panel(page.panel)

    assert app.camera_paints == [["fill 0,0,480,268,1024"]]
    assert not _visible(app, "tView"), "and never shows a widget over it"


def test_page_without_a_camera_streams_nothing_and_writes_nothing():
    """A panel that names no camera says so in the log, not over the empty area."""
    app, _page = _show(item={})

    assert app.camera_streams == []
    assert not [cmd for cmd in app.cmds if cmd.startswith("tView.txt")]
    assert any("no camera entity" in message for message in app.logs)


def test_the_page_names_the_camera_a_card_reads():
    """A card tells whose picture the device holds by the camera the page started for."""
    _app, page = _show()

    assert page.entity_id == CAMERA

    _app, page = _show(item={})

    assert page.entity_id == "", "a panel with no camera holds nobody's picture"


def test_the_picture_area_and_quality_have_one_definition():
    """The page and a card render plan the same area at the same quality."""
    assert picture_rect(False) == PICTURE_RECT["landscape"]
    assert picture_rect(True) == PICTURE_RECT["portrait"]
    assert quality_profile("low") is QUALITY["low"]
    assert quality_profile(None) is QUALITY[DEFAULT_QUALITY], "nothing stored is the default"
    assert quality_profile("ultra") is QUALITY[DEFAULT_QUALITY], "and so is a value nobody offers"


def test_the_first_frame_writes_nothing_over_the_pass_that_follows():
    """The render already emptied the area: a write here would repaint over the fills."""
    app, page = _show()
    app.cmds.clear()

    page.picture_shown()

    assert app.cmds == []


# lifecycle


def test_leaving_the_page_stops_the_stream():
    app, page = _show()

    page.set_panel(None)

    assert app.camera_stream_stops == 1


def test_page_descriptor_claims_the_camera_page():
    assert CameraPage.DESCRIPTOR.page_name == "camera"
    assert CameraPage.DESCRIPTOR.page_id == 16
    assert CameraPage.DESCRIPTOR.type_key == "camera"
    assert CameraPage.DESCRIPTOR.can_show_popup, "a camera tile opens the picture as a popup"


def test_a_popup_streams_the_camera_that_opened_it():
    """A camera popup takes its camera from the item, not from its own config."""
    app = PageApp({CAMERA: Entity("streaming", {"friendly_name": "Front Door"})})
    panel = HAUIPanel(
        app,
        {
            "type": "camera",
            "key": "popup_camera",
            "item_id": CAMERA,
            "show_in_navigation": False,
        },
    )
    page = CameraPage(app, {"page_id": 20})
    page.set_panel(panel)

    assert app.camera_streams[0]["entity_id"] == CAMERA
    assert page.entity_id == CAMERA
    assert not [cmd for cmd in app.cmds if cmd.startswith("tView.txt")], "no text in the area"


def test_the_picture_rectangle_is_the_text_area_both_hmis_compile():
    """The picture goes where the camera page's big text area is, per display model."""
    app, page = _show()

    for orientation in ("landscape", "portrait"):
        app.device.is_portrait = orientation == "portrait"
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        camera = next(p for p in layout["pages"].values() if p["name"] == "camera")
        text = next(c["attrs"] for c in camera["components"] if c["name"] == "tView")

        assert page.picture_rect == Rect(text["x"], text["y"], text["w"], text["h"]), orientation
        assert PICTURE_RECT[orientation] == page.picture_rect

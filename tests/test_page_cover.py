"""Tests for the cover page: entity resolution and covers without a position.

The page runs its full ``set_panel`` lifecycle against a fake app that records
display commands and service calls, so assertions are on what reaches the
display and Home Assistant.
"""

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.features import CoverFeatures
from custom_components.nspanel_haui.haui.page.cover import CoverPage

OPEN_CLOSE_STOP = CoverFeatures.OPEN | CoverFeatures.CLOSE | CoverFeatures.STOP


def _cover(state="open", **attrs):
    attributes = {"friendly_name": "Garage Door", "supported_features": OPEN_CLOSE_STOP}
    attributes.update(attrs)
    return Entity(state, attributes)


def _show(entity, **panel_cfg):
    app = PageApp({"cover.garage": entity})
    cfg = {"type": "cover", "item": {"item": "cover.garage"}}
    cfg.update(panel_cfg)
    panel = HAUIPanel(app, cfg)
    page = CoverPage(app, {"page_id": 18})
    page.set_panel(panel)
    return app, page


def test_no_selected_item_hides_cover_controls_and_service_actions():
    entity = _cover()
    app = PageApp({"cover.garage": entity})
    panel = HAUIPanel(app, {"type": "cover"})
    page = CoverPage(app, {"page_id": 18})
    page.set_panel(panel)

    assert "vis bUp,0" in app.cmds
    assert "vis hPos,0" in app.cmds
    page.callback_cover_up(None, CoverPage.COMPONENTS.btn_up)
    page.process_cover_pos(50)

    assert entity.calls == []


def test_editor_panel_controls_configured_item():
    entity = _cover()
    app, page = _show(entity)

    page.callback_cover_down(None, CoverPage.COMPONENTS.btn_down)

    assert 'tTitle.txt="Garage Door"' in app.cmds
    assert entity.calls == [("close_cover", {})]


def test_popup_controls_item_passed_by_id():
    entity = _cover()
    app = PageApp({"cover.garage": entity})
    panel = HAUIPanel(app, {"type": "cover"})
    panel.apply_kwargs({"item": "cover.garage", "item_id": "cover.garage"})
    page = CoverPage(app, {"page_id": 18})
    page.set_panel(panel)

    page.callback_cover_up(None, CoverPage.COMPONENTS.btn_up)

    assert entity.calls == [("open_cover", {})]


def test_cover_without_position_shows_state_instead_of_zero_percent():
    app, _page = _show(_cover(state="open"))

    assert 'tInfo.txt="0%"' not in app.cmds
    assert 'tInfo.txt="Open"' in app.cmds


def test_open_cover_without_position_can_close_but_not_open():
    app, _page = _show(_cover(state="open"))

    assert "tsw bDown,1" in app.cmds
    assert "tsw bUp,0" in app.cmds


def test_closed_cover_without_position_can_open_but_not_close():
    app, _page = _show(_cover(state="closed"))

    assert "tsw bUp,1" in app.cmds
    assert "tsw bDown,0" in app.cmds


def test_unavailable_position_cover_leaves_slider_value_alone():
    features = OPEN_CLOSE_STOP | CoverFeatures.SET_POSITION
    app, _page = _show(_cover(state="unavailable", supported_features=features))

    assert not [cmd for cmd in app.cmds if cmd.startswith("hPos.val=")]


def test_cover_with_position_shows_percentage():
    features = OPEN_CLOSE_STOP | CoverFeatures.SET_POSITION
    app, _page = _show(_cover(state="open", supported_features=features, current_position=42))

    assert 'tInfo.txt="42%"' in app.cmds
    assert "hPos.val=42" in app.cmds
    assert "tsw bUp,1" in app.cmds
    assert "tsw bDown,1" in app.cmds


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def _last_pco(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"{name}.pco=")][-1]


def test_cover_controls_come_back_when_the_cover_is_available_again():
    features = OPEN_CLOSE_STOP | CoverFeatures.SET_POSITION
    entity = _cover(state="open", current_position=100, supported_features=features)
    app, page = _show(entity)

    for state in ("unavailable", "open"):
        entity.state = state
        page.callback_cover_entity("cover.garage", "state", None, state, {})

    for name in ("bUp", "bStop", "bDown", "hPos"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"


POSITION_AND_TILT = OPEN_CLOSE_STOP | CoverFeatures.SET_POSITION | CoverFeatures.SET_TILT_POSITION


def test_a_cover_with_a_tilt_switches_the_slider_to_it_and_back():
    entity = _cover(
        state="open",
        supported_features=POSITION_AND_TILT,
        current_position=42,
        current_tilt_position=80,
    )
    app, page = _show(entity)

    assert 'tInfo.txt="42%"' in app.cmds
    position_colour = _last_pco(app.cmds, "bFncRSec")

    page.callback_function_component(page.FNC_BTN_R_SEC, "cover_tilt")

    assert 'tInfo.txt="Tilt 80%"' in app.cmds
    assert "hPos.val=80" in app.cmds
    # the toggle is lit while the slider sets the tilt
    assert _last_pco(app.cmds, "bFncRSec") != position_colour
    page.process_cover_pos(30)
    assert entity.calls == [("set_cover_tilt_position", {"tilt_position": 30})]

    page.callback_function_component(page.FNC_BTN_R_SEC, "cover_tilt")

    assert 'tInfo.txt="42%"' in app.cmds
    assert _last_pco(app.cmds, "bFncRSec") == position_colour
    page.process_cover_pos(20)
    assert entity.calls[-1] == ("set_cover_position", {"position": 20})


def test_a_cover_without_a_tilt_sets_the_position_from_the_same_slider():
    features = OPEN_CLOSE_STOP | CoverFeatures.SET_POSITION
    entity = _cover(state="open", supported_features=features, current_position=42)
    app, page = _show(entity)

    page.callback_function_component(page.FNC_BTN_R_SEC, "cover_tilt")
    page.process_cover_pos(30)

    assert entity.calls == [("set_cover_position", {"position": 30})]
    assert not [cmd for cmd in app.cmds if "Tilt" in cmd]


def test_only_a_cover_with_a_tilt_claims_the_header_toggle():
    with_tilt = _cover(
        state="open",
        supported_features=POSITION_AND_TILT,
        current_position=42,
        current_tilt_position=80,
    )
    _app, page = _show(with_tilt)

    components = page.get_function_components()
    assert components[page.FNC_BTN_R_SEC]["fnc_name"] == "cover_tilt"
    # the navigation slot on the left stays what the header assigned it
    assert components[page.FNC_BTN_L_SEC]["fnc_name"] != "cover_tilt"

    without_tilt = _cover(state="open", supported_features=OPEN_CLOSE_STOP)
    _app, page = _show(without_tilt)

    assert page.get_function_components()[page.FNC_BTN_R_SEC]["fnc_name"] != "cover_tilt"


def test_a_cover_with_a_tilt_and_no_position_starts_on_the_tilt():
    features = OPEN_CLOSE_STOP | CoverFeatures.SET_TILT_POSITION
    entity = _cover(state="open", supported_features=features, current_tilt_position=15)
    app, _page = _show(entity)

    assert 'tInfo.txt="Tilt 15%"' in app.cmds
    assert _last_vis(app.cmds, "hPos") == "vis hPos,1"


def test_the_tilt_toggle_hides_with_an_unavailable_cover_and_comes_back():
    entity = _cover(
        state="open",
        supported_features=POSITION_AND_TILT,
        current_position=40,
        current_tilt_position=60,
    )
    app, page = _show(entity)

    assert _last_vis(app.cmds, "bFncRSec") == "vis bFncRSec,1"

    entity.state = "unavailable"
    page.callback_cover_entity("cover.garage", "state", None, "unavailable", {})

    assert _last_vis(app.cmds, "bFncRSec") == "vis bFncRSec,0"

    entity.state = "open"
    page.callback_cover_entity("cover.garage", "state", None, "open", {})

    assert _last_vis(app.cmds, "bFncRSec") == "vis bFncRSec,1"


# value buttons


def test_the_position_buttons_spread_over_the_whole_range_open_at_the_top():
    entity = _cover(supported_features=POSITION_AND_TILT, current_position=40)
    app, _page = _show(entity)

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,1"
    # the row runs down beside the slider, whose 100 % is at the top
    assert 'bAdd1.txt="100%"' in app.cmds
    assert 'bAdd5.txt="0%"' in app.cmds


def test_a_position_button_sets_the_position():
    entity = _cover(supported_features=POSITION_AND_TILT, current_position=40)
    _app, page = _show(entity)

    page.callback_preset(None, CoverPage.COMPONENTS.btn_add_2)

    assert entity.calls == [("set_cover_position", {"position": 75})]


def test_the_buttons_carry_the_panels_own_positions():
    entity = _cover(supported_features=POSITION_AND_TILT, current_position=40)
    app, _page = _show(entity, position_presets=[10, 90])

    assert 'bAdd1.txt="10%"' in app.cmds
    assert 'bAdd2.txt="90%"' in app.cmds
    # the slots the panel left empty spread over the whole range
    assert 'bAdd3.txt="50%"' in app.cmds


def test_the_panels_count_spreads_the_buttons_over_the_column():
    entity = _cover(supported_features=POSITION_AND_TILT, current_position=40)
    app, _page = _show(entity, position_presets=[10, 90], preset_count="1")

    # the one button is the column's middle, so the row still sits beside the slider
    assert 'bAdd3.txt="10%"' in app.cmds
    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"
    assert _last_vis(app.cmds, "bAdd5") == "vis bAdd5,0"


def test_the_buttons_follow_the_tilt_while_the_slider_dials_that_in():
    entity = _cover(
        supported_features=POSITION_AND_TILT,
        current_position=40,
        current_tilt_position=60,
    )
    _app, page = _show(entity)

    page.callback_function_component(page.FNC_BTN_R_SEC, "cover_tilt")
    # the last button of the row is the closed end, whichever the slider sets
    page.callback_preset(None, CoverPage.COMPONENTS.btn_add_5)

    assert entity.calls == [("set_cover_tilt_position", {"tilt_position": 0})]


def test_a_cover_without_a_position_shows_no_position_buttons():
    app, _page = _show(_cover())

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"

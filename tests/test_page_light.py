"""Tests for the light page: entity resolution, color temperature, effects.

The page runs its full ``set_panel`` lifecycle against a fake app that records
display commands, opened popups and service calls, so assertions are on what
reaches the display, the navigation and Home Assistant.
"""

import json
from pathlib import Path

from support.page_app import Controller, Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_event import HAUIEvent
from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.const import ESPResponse, PopupPanelKey
from custom_components.nspanel_haui.haui.page.light import LightPage

LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"


class _Controller(Controller):
    """Records display commands and opened popups in one ordered log."""

    page = None
    panel = None

    def __init__(self):
        super().__init__()
        self.opened = []

    def open_panel(self, key, **kwargs):
        self.opened.append((key, kwargs))
        self.cmds.append(f"<open {key}>")

    def close_panel(self):
        self.cmds.append("<close>")


class _App(PageApp):
    def __init__(self, entities):
        super().__init__(entities, controller=_Controller())
        self.controller["navigation"] = self.controller["esphome"]

    @property
    def opened(self):
        return self.controller["navigation"].opened


def _attributes(**attrs):
    attributes = {
        "friendly_name": "Desk Lamp",
        "supported_color_modes": ["color_temp"],
        "brightness": 128,
        "color_temp_kelvin": 4000,
        "min_color_temp_kelvin": 2000,
        "max_color_temp_kelvin": 6500,
        "effect_list": ["None", "Rainbow"],
    }
    attributes.update(attrs)
    return attributes


def _show(entity, **panel_cfg):
    app = _App({"light.desk": entity})
    cfg = {"type": "light", "item": {"item": "light.desk"}}
    cfg.update(panel_cfg)
    panel = HAUIPanel(app, cfg)
    page = LightPage(app, {"page_id": 13})
    page.set_panel(panel)
    return app, page


# light function buttons: brightness, color temperature, effect
BTN_COLOR = LightPage.COMPONENTS.btn_light_fnc_1
BTN_COLOR_TEMP = LightPage.COMPONENTS.btn_light_fnc_2
BTN_EFFECT = LightPage.COMPONENTS.btn_light_fnc_3


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def _drag_color_temp(page, value):
    slider = LightPage.COMPONENTS.h_color_temp
    page.request_component_value(slider)
    response = {"name": slider.name, "type": "number", "value": value}
    page.process_event(HAUIEvent(ESPResponse.READ_RESPONSE, json.dumps(response)))


# item resolution


def test_no_selected_item_hides_entity_controls_without_a_placeholder():
    app, page = _show(Entity("on", _attributes()), item=None)

    assert 'tInfo.txt=""' in app.cmds
    assert "vis tInfo,0" in app.cmds
    assert "vis bPower,0" in app.cmds
    assert "vis hBrightness,0" in app.cmds
    assert "vis btLightFnc1,0" in app.cmds
    assert "vis btLightFnc2,0" in app.cmds
    assert "vis btLightFnc3,0" in app.cmds
    assert "vis btLightFnc4,0" in app.cmds
    page.callback_power(None, LightPage.COMPONENTS.btn_power)

    assert app.entities["light.desk"].calls == []


def test_empty_item_config_keeps_the_default_title():
    app, _page = _show(Entity("on", _attributes()), item={})

    assert 'tTitle.txt="Light"' in app.cmds


def test_a_saved_title_names_the_panel_instead_of_the_entity():
    app, _page = _show(Entity("on", _attributes()), title="Desk")

    assert 'tTitle.txt="Desk"' in app.cmds


def test_unavailable_light_shows_a_note_and_hides_power():
    app, _page = _show(Entity("unavailable", {"restored": True}))

    assert 'tInfo.txt="Unavailable"' in app.cmds
    assert "vis bPower,0" in app.cmds


def test_editor_panel_controls_configured_item():
    entity = Entity("on", _attributes())
    app, page = _show(entity)

    page.callback_power(None, LightPage.COMPONENTS.btn_power)

    assert 'tTitle.txt="Desk Lamp"' in app.cmds
    assert entity.calls == [("turn_off", {})]


def test_popup_controls_item_passed_by_id():
    entity = Entity("off", _attributes())
    app = _App({"light.desk": entity})
    panel = HAUIPanel(app, {"type": "light"})
    panel.apply_kwargs({"item": "light.desk", "item_id": "light.desk"})
    page = LightPage(app, {"page_id": 13})
    page.set_panel(panel)

    page.callback_power(None, LightPage.COMPONENTS.btn_power)

    assert entity.calls == [("turn_on", {})]


def test_power_button_of_an_on_off_light_uses_the_entity_on_color():
    """On/off lights report no rgb_color; the power button must not turn black."""
    entity = Entity("on", {"friendly_name": "Hall", "supported_color_modes": ["onoff"]})
    app, page = _show(entity)

    assert f"bPower.pco={page.get_color('entity_on')}" in app.cmds
    assert "vis bPower,1" in app.cmds


# color temperature


def test_color_marker_is_cleared_when_switching_to_brightness():
    entity = Entity(
        "on",
        _attributes(supported_color_modes=["rgb"], rgb_color=[255, 128, 64]),
    )
    app, page = _show(entity)
    color_function = page.get_light_function("color")
    brightness_function = page.get_light_function("brightness")
    assert color_function is not None
    assert brightness_function is not None

    page.callback_light_function_button(None, color_function["btn"])
    assert any(command.startswith("cirs ") for command in app.cmds)

    app.cmds.clear()
    page.callback_light_function_button(None, brightness_function["btn"])

    clear_index = app.cmds.index("ref 12")
    hide_index = app.cmds.index("vis pColorWheel,0")
    assert clear_index < hide_index


def test_color_temperature_shows_kelvin_by_default():
    app, page = _show(Entity("on", _attributes()))

    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    assert 'tInfo.txt="4000K"' in app.cmds


def test_mired_display_converts_kelvin_for_display_only():
    entity = Entity("on", _attributes())
    app, page = _show(entity, show_kelvin=False)

    page.callback_light_function_button(None, BTN_COLOR_TEMP)
    _drag_color_temp(page, 50)

    assert 'tInfo.txt="250Mired"' in app.cmds
    assert "hColorTemp.val=56" in app.cmds
    assert entity.calls == [("turn_on", {"color_temp_kelvin": 4250})]


def test_mired_display_follows_kelvin_attribute_changes():
    entity = Entity("on", _attributes())
    app, page = _show(entity, show_kelvin=False)
    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    entity.attributes["color_temp_kelvin"] = 3000
    page.callback_light_item("light.desk", "color_temp_kelvin", 4000, 3000, {})

    assert 'tInfo.txt="333Mired"' in app.cmds


def test_color_temp_range_is_read_when_light_becomes_available():
    restored = {"friendly_name": "Desk Lamp", "restored": True, "supported_features": 4}
    entity = Entity("unavailable", restored)
    app, page = _show(entity)

    entity.state = "on"
    entity.attributes = _attributes()
    page.callback_light_item("light.desk", "state", "unavailable", "on", {})
    page.callback_light_function_button(None, BTN_COLOR_TEMP)
    _drag_color_temp(page, 0)

    assert "hColorTemp.val=56" in app.cmds
    assert entity.calls == [("turn_on", {"color_temp_kelvin": 6500})]


# value buttons


def test_the_buttons_show_brightness_presets_while_the_slider_sets_it():
    app, _page = _show(Entity("on", _attributes()))

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,1"
    # the row runs down beside the slider, whose 100 % is at the top
    assert 'bAdd1.txt="100%"' in app.cmds
    assert 'bAdd5.txt="25%"' in app.cmds


def test_a_brightness_button_turns_the_light_on_at_that_percentage():
    entity = Entity("on", _attributes())
    _app, page = _show(entity)

    page.callback_preset(None, LightPage.COMPONENTS.btn_add_1)

    assert entity.calls == [("turn_on", {"brightness": 255})]


def test_the_buttons_switch_to_kelvin_with_the_colour_temperature():
    app, page = _show(Entity("on", _attributes()))

    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    # the colour temperature slider's 100 % is the light's warmest end, so the row
    # climbs in kelvin on the way down, unlike the brightness row
    assert 'bAdd1.txt="2000K"' in app.cmds
    assert 'bAdd5.txt="6500K"' in app.cmds


def test_a_kelvin_button_sets_the_colour_temperature():
    entity = Entity("on", _attributes())
    _app, page = _show(entity)

    page.callback_light_function_button(None, BTN_COLOR_TEMP)
    page.callback_preset(None, LightPage.COMPONENTS.btn_add_5)

    assert entity.calls == [("turn_on", {"color_temp_kelvin": 6500})]


def test_the_kelvin_buttons_carry_the_panels_own_temperatures():
    app, page = _show(Entity("on", _attributes()), color_temp_presets=[2700, 4000])

    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    assert 'bAdd1.txt="2700K"' in app.cmds
    assert 'bAdd2.txt="4000K"' in app.cmds
    # the slots the panel left empty spread over the light's own range
    assert 'bAdd3.txt="4250K"' in app.cmds


def test_the_panels_count_spreads_the_buttons_over_the_column():
    app, _page = _show(Entity("on", _attributes()), preset_count="3")

    # three buttons are the column's top, middle and bottom, so the row spans it
    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,1"
    assert _last_vis(app.cmds, "bAdd3") == "vis bAdd3,1"
    assert _last_vis(app.cmds, "bAdd5") == "vis bAdd5,1"
    assert _last_vis(app.cmds, "bAdd2") == "vis bAdd2,0"
    assert _last_vis(app.cmds, "bAdd4") == "vis bAdd4,0"
    assert 'bAdd1.txt="100%"' in app.cmds
    assert 'bAdd3.txt="62%"' in app.cmds
    assert 'bAdd5.txt="25%"' in app.cmds


def test_a_button_the_row_left_out_applies_nothing():
    entity = Entity("on", _attributes())
    _app, page = _show(entity, preset_count="3")

    page.callback_preset(None, LightPage.COMPONENTS.btn_add_2)

    assert entity.calls == []


def test_one_button_takes_the_middle_of_the_range_and_of_the_column():
    app, _page = _show(Entity("on", _attributes()), preset_count="1")

    assert _last_vis(app.cmds, "bAdd3") == "vis bAdd3,1"
    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"
    assert _last_vis(app.cmds, "bAdd2") == "vis bAdd2,0"
    assert 'bAdd3.txt="62%"' in app.cmds


def test_the_count_applies_to_the_kelvin_buttons_too():
    app, page = _show(Entity("on", _attributes()), preset_count="1")

    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    assert _last_vis(app.cmds, "bAdd3") == "vis bAdd3,1"
    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"
    # the middle of the light's own 2000-6500 K range
    assert 'bAdd3.txt="4250K"' in app.cmds


def test_count_none_hides_the_row():
    app, _page = _show(Entity("on", _attributes()), preset_count="")

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"


def test_a_preset_outside_the_colour_temperature_range_is_dropped():
    app, page = _show(Entity("on", _attributes()), color_temp_presets=[2700, 12000])

    page.callback_light_function_button(None, BTN_COLOR_TEMP)

    assert 'bAdd1.txt="2700K"' in app.cmds
    assert 'bAdd2.txt="3125K"' in app.cmds


def test_the_buttons_hide_while_the_colour_wheel_is_shown():
    app, page = _show(Entity("on", _attributes(supported_color_modes=["rgb"])))
    page.callback_light_function_button(None, BTN_COLOR)

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"


# effects


def test_effect_button_opens_effect_selection():
    entity = Entity("on", _attributes())
    app, page = _show(entity)

    page.callback_light_function_button(None, BTN_EFFECT)

    ((key, kwargs),) = app.opened
    assert key == PopupPanelKey.POPUP_SELECT
    assert [e["value"] for e in kwargs["items"]] == ["None", "Rainbow"]
    # the popup replaces the light page, so nothing may be drawn after it opens
    assert app.cmds[-1] == f"<open {PopupPanelKey.POPUP_SELECT}>"

    kwargs["selection_callback_fnc"]("Rainbow")
    assert entity.calls == [("turn_on", {"effect": "Rainbow"})]


def test_light_without_effects_has_no_effect_button():
    app, _page = _show(Entity("on", _attributes(effect_list=[])))

    assert "vis btLightFnc3,1" not in app.cmds


# unavailable light


def test_standalone_panel_stays_open_when_light_becomes_unavailable():
    entity = Entity("on", _attributes())
    app, page = _show(entity)

    entity.state = "unavailable"
    entity.attributes = {"friendly_name": "Desk Lamp", "restored": True}
    page.callback_light_item("light.desk", "state", "on", "unavailable", {})

    assert "<close>" not in app.cmds


def test_popup_closes_when_its_light_becomes_unavailable():
    entity = Entity("on", _attributes())
    app = _App({"light.desk": entity})
    panel = HAUIPanel(app, {"type": "light"})
    panel.apply_kwargs({"item": "light.desk", "item_id": "light.desk"})
    page = LightPage(app, {"page_id": 13})
    page.set_panel(panel)

    entity.state = "unavailable"
    entity.attributes = {"friendly_name": "Desk Lamp", "restored": True}
    page.callback_light_item("light.desk", "state", "on", "unavailable", {})

    assert "<close>" in app.cmds


# display model


def test_color_wheel_origin_follows_the_display_model():
    """The colour marker is drawn relative to pColorWheel, which sits elsewhere on the portrait TFT."""  # noqa: E501
    _, page = _show(Entity("on", _attributes(supported_color_modes=["rgb"], rgb_color=[255, 0, 0])))  # noqa: E501
    for orientation in ("landscape", "portrait"):
        page.app.device.is_portrait = orientation == "portrait"
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        light = next(p for p in layout["pages"].values() if p["name"] == "light")
        wheel = next(c["attrs"] for c in light["components"] if c["name"] == "pColorWheel")
        assert page.color_rect_origin() == (wheel["x"], wheel["y"]), orientation

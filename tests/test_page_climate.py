"""Tests for the climate page: entity resolution, setpoint control, HVAC modes.

The page runs its full ``set_panel`` lifecycle against a fake app that records
display commands and service calls, so assertions are on what reaches the
display and Home Assistant.
"""

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.features import ClimateFeatures
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.page.climate import ClimatePage


def _climate(state="heat", **attrs):
    attributes = {
        "friendly_name": "Living Room",
        "supported_features": ClimateFeatures.TARGET_TEMPERATURE,
        "hvac_modes": ["off", "heat"],
        "current_temperature": 20.5,
        "temperature": 21.0,
        "min_temp": 7,
        "max_temp": 35,
    }
    attributes.update(attrs)
    return Entity(state, attributes)


def _show(entity, *, unit="°C", variant="dark", portrait=False, **panel_cfg):
    app = PageApp({"climate.living": entity}, temperature_unit=unit, portrait=portrait)
    app.theme = Theme(variant)
    cfg = {"type": "climate", "item": {"item": "climate.living"}}
    cfg.update(panel_cfg)
    panel = HAUIPanel(app, cfg)
    page = ClimatePage(app, {"page_id": 16})
    page.set_panel(panel)
    return app, page


# item resolution


def test_no_selected_item_hides_temperature_and_power():
    entity = _climate()
    app, page = _show(entity, item=None)

    assert 'tTemp.txt=""' in app.cmds
    assert "vis bFncRSec,0" in app.cmds
    page.callback_function_component("bFncRSec", "power")

    assert entity.calls == []


def test_editor_panel_controls_configured_item():
    entity = _climate()
    app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")

    assert 'tTitle.txt="Living Room"' in app.cmds
    assert entity.calls == [("set_temperature", {"temperature": 21.5})]


def test_a_saved_title_names_the_panel_instead_of_the_entity():
    """The header is the Title the panel is saved with; the entity name is its fallback."""
    app, _page = _show(_climate(), title="Hall Thermostat")

    assert 'tTitle.txt="Hall Thermostat"' in app.cmds


def test_a_popup_is_titled_after_the_item_that_opened_it():
    entity = _climate()
    app = PageApp({"climate.living": entity})
    panel = HAUIPanel(app, {"type": "climate"})
    panel.apply_kwargs(
        {"item": "climate.living", "item_id": "climate.living", "name": "Hall Thermostat"}
    )
    page = ClimatePage(app, {"page_id": 16})
    page.set_panel(panel)

    assert 'tTitle.txt="Hall Thermostat"' in app.cmds


def test_popup_controls_item_passed_by_id():
    entity = _climate()
    app = PageApp({"climate.living": entity})
    panel = HAUIPanel(app, {"type": "climate"})
    panel.apply_kwargs({"item": "climate.living", "item_id": "climate.living"})
    page = ClimatePage(app, {"page_id": 16})
    page.set_panel(panel)

    page.callback_function_component("bDown", "temp_down")

    assert entity.calls == [("set_temperature", {"temperature": 20.5})]


def test_climate_mode_icon_uses_selected_fixed_palette():
    _app, page = _show(_climate(), variant="light")

    assert page.get_icon_color("climate", "heat") == 47521


# setpoint step


def test_entity_target_temp_step_is_used():
    entity = _climate(target_temp_step=1)
    _app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")

    assert entity.calls == [("set_temperature", {"temperature": 22.0})]


def test_fahrenheit_systems_step_by_one_degree_by_default():
    entity = _climate(temperature=70.0, min_temp=45, max_temp=95)
    _app, page = _show(entity, unit="°F")

    page.callback_function_component("bUp", "temp_up")

    assert entity.calls == [("set_temperature", {"temperature": 71.0})]


# unit


def test_temperatures_show_the_home_assistant_unit():
    entity = _climate(current_temperature=68.5)
    app, _page = _show(entity, unit="°F")

    assert 'tUnit.txt="°F"' in app.cmds
    assert 'tTemp.txt="68.5°F"' in app.cmds


def test_whole_current_temperature_prints_without_a_trailing_zero():
    """21.0 and 21 print alike: the editor preview cannot tell them apart."""
    entity = _climate(current_temperature=21.0)
    app, _page = _show(entity)

    assert 'tTemp.txt="21°C"' in app.cmds


def test_an_entity_without_a_current_temperature_shows_no_reading():
    """A missing reading is left blank; a made-up 0 would read as 0 °C."""
    entity = _climate(current_temperature=None)
    app, _page = _show(entity)

    assert 'tTemp.txt=""' in app.cmds
    assert not any(cmd.startswith('tTemp.txt="0') for cmd in app.cmds)


def test_a_single_setpoint_step_without_a_declared_bound_is_not_sent():
    """A missing min/max_temp cannot clamp the step, and must not read as 0."""
    entity = _climate(temperature=21.0, min_temp=None, max_temp=None)
    _app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")
    page.callback_function_component("bDown", "temp_down")

    assert entity.calls == []


def test_step_is_clamped_to_entity_range():
    entity = _climate(temperature=34.8)
    _app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")

    assert entity.calls == [("set_temperature", {"temperature": 35})]


# setpoint layout


def test_entity_with_single_and_range_setpoints_uses_single_setpoint():
    both = ClimateFeatures.TARGET_TEMPERATURE | ClimateFeatures.TARGET_TEMPERATURE_RANGE
    entity = _climate(supported_features=both)
    app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")

    assert "vis xSet,1" in app.cmds
    assert "vis bUp,1" in app.cmds
    assert "xSet.val=210" in app.cmds
    assert "vis xSet1,1" not in app.cmds
    assert entity.calls == [("set_temperature", {"temperature": 21.5})]


def test_setpoint_buttons_do_nothing_while_entity_uses_range_targets():
    both = ClimateFeatures.TARGET_TEMPERATURE | ClimateFeatures.TARGET_TEMPERATURE_RANGE
    entity = _climate(
        state="heat_cool",
        supported_features=both,
        temperature=None,
        target_temp_low=19,
        target_temp_high=24,
    )
    _app, page = _show(entity)

    page.callback_function_component("bUp", "temp_up")
    page.callback_function_component("bDown", "temp_down")

    assert entity.calls == []


def _range_climate(**attrs):
    values = {
        "state": "heat_cool",
        "supported_features": ClimateFeatures.TARGET_TEMPERATURE_RANGE,
        "temperature": None,
        "target_temp_low": 19,
        "target_temp_high": 24,
    }
    values.update(attrs)
    return _climate(**values)


def test_range_only_entity_shows_range_controls_and_hides_single():
    app, _page = _show(_range_climate())

    for name in ("xSet1", "xSet2", "bUp1", "bDown1", "bUp2", "bDown2"):
        assert f"vis {name},1" in app.cmds
    for name in ("xSet", "bUp", "bDown", "tUnit"):
        assert f"vis {name},1" not in app.cmds
    assert "xSet1.val=190" in app.cmds
    assert "xSet2.val=240" in app.cmds
    assert 'tUnit1.txt="°C"' in app.cmds
    assert 'tUnit2.txt="°C"' in app.cmds


def test_range_buttons_step_low_and_high_setpoints():
    entity = _range_climate()
    _app, page = _show(entity)

    page.callback_function_component("bUp1", "temp_low_up")
    page.callback_function_component("bDown1", "temp_low_down")
    page.callback_function_component("bUp2", "temp_high_up")
    page.callback_function_component("bDown2", "temp_high_down")

    assert entity.calls == [
        ("set_temperature", {"target_temp_low": 19.5, "target_temp_high": 24}),
        ("set_temperature", {"target_temp_low": 18.5, "target_temp_high": 24}),
        ("set_temperature", {"target_temp_low": 19, "target_temp_high": 24.5}),
        ("set_temperature", {"target_temp_low": 19, "target_temp_high": 23.5}),
    ]


def test_range_setpoints_use_entity_step_and_stay_in_bounds():
    entity = _range_climate(
        target_temp_step=2, target_temp_low=8, target_temp_high=9, min_temp=7, max_temp=10
    )
    _app, page = _show(entity)

    page.callback_function_component("bUp1", "temp_low_up")
    page.callback_function_component("bDown1", "temp_low_down")
    page.callback_function_component("bUp2", "temp_high_up")
    page.callback_function_component("bDown2", "temp_high_down")

    assert entity.calls == [
        ("set_temperature", {"target_temp_low": 9, "target_temp_high": 9}),
        ("set_temperature", {"target_temp_low": 7, "target_temp_high": 9}),
        ("set_temperature", {"target_temp_low": 8, "target_temp_high": 10}),
        ("set_temperature", {"target_temp_low": 8, "target_temp_high": 8}),
    ]


def test_range_step_defaults_to_one_degree_on_fahrenheit():
    entity = _range_climate(target_temp_low=66, target_temp_high=74, min_temp=45, max_temp=95)
    _app, page = _show(entity, unit="°F")

    page.callback_function_component("bUp2", "temp_high_up")

    assert entity.calls == [("set_temperature", {"target_temp_low": 66, "target_temp_high": 75})]


def test_a_range_step_without_a_declared_bound_is_not_sent():
    """A missing min/max_temp cannot clamp the step, and must not read as 0."""
    entity = _range_climate(min_temp=None, max_temp=None)
    _app, page = _show(entity)

    page.callback_function_component("bDown1", "temp_low_down")
    page.callback_function_component("bUp2", "temp_high_up")

    assert entity.calls == []


def test_a_range_step_that_clamps_against_nothing_still_steps():
    """The two directions that need no bound keep working without one."""
    entity = _range_climate(min_temp=None, max_temp=None)
    _app, page = _show(entity)

    page.callback_function_component("bUp1", "temp_low_up")
    page.callback_function_component("bDown2", "temp_high_down")

    assert entity.calls == [
        ("set_temperature", {"target_temp_low": 19.5, "target_temp_high": 24}),
        ("set_temperature", {"target_temp_low": 19, "target_temp_high": 23.5}),
    ]


def test_setpoint_layout_follows_each_state_update():
    entity = _range_climate()
    app, page = _show(entity)
    app.cmds.clear()

    entity.attributes.update(temperature=21.0, target_temp_low=None, target_temp_high=None)
    page.callback_climate_item("climate.living", "temperature", None, 21.0, {})

    assert "vis xSet,1" in app.cmds
    assert "vis bUp,1" in app.cmds
    assert "xSet.val=210" in app.cmds
    for name in ("xSet1", "xSet2", "bUp1", "bDown1", "bUp2", "bDown2"):
        assert f"vis {name},0" in app.cmds


# hvac modes


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def test_hvac_modes_default_to_entity_modes():
    entity = _climate(hvac_modes=["off", "heat", "cool"])
    _app, page = _show(entity)

    page.callback_function_component("btMode3", "hvac_mode")
    page.callback_function_component("btMode4", "hvac_mode")

    assert entity.calls == [
        ("set_hvac_mode", {"hvac_mode": "heat"}),
        ("set_hvac_mode", {"hvac_mode": "cool"}),
    ]


def test_off_is_the_header_power_button_and_never_a_mode_button():
    """Two modes fill the middle two slots: the row carries no off entry."""
    entity = _climate(hvac_modes=["off", "heat", "cool"])
    app, _page = _show(entity)

    for name in ("btMode3", "btMode4"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"
    for name in ("btMode1", "btMode2", "btMode5", "btMode6"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"
    assert "vis bFncRSec,1" in app.cmds


def test_four_modes_sit_in_the_middle_of_the_landscape_row():
    entity = _climate(hvac_modes=["off", "heat", "cool", "dry", "fan_only"])
    app, _page = _show(entity)

    for name in ("btMode2", "btMode3", "btMode4", "btMode5"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"
    for name in ("btMode1", "btMode6"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"


def test_portrait_modes_fill_both_rows_from_their_own_centre():
    entity = _climate(hvac_modes=["off", "heat", "cool", "dry", "fan_only"])
    app, _page = _show(entity, portrait=True)

    for name in ("btMode1", "btMode2", "btMode3", "btMode5"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"
    for name in ("btMode4", "btMode6"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"


def test_hvac_modes_option_overrides_entity_modes():
    # a saved off entry is ignored: off belongs to the header's power button
    entity = _climate(hvac_modes=["off", "heat", "cool"])
    app, page = _show(entity, hvac_modes=["cool", "off"])

    page.callback_function_component("btMode3", "hvac_mode")

    assert entity.calls == [("set_hvac_mode", {"hvac_mode": "cool"})]
    for name in ("btMode1", "btMode2", "btMode4", "btMode5", "btMode6"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"


def test_hvac_modes_option_skips_modes_the_entity_lacks():
    entity = _climate(hvac_modes=["off", "heat"])
    _app, page = _show(entity, hvac_modes=["dry", "heat"])

    page.callback_function_component("btMode3", "hvac_mode")

    assert entity.calls == [("set_hvac_mode", {"hvac_mode": "heat"})]


def test_a_press_on_an_empty_mode_slot_sends_nothing():
    entity = _climate(hvac_modes=["off", "heat"])
    _app, page = _show(entity)

    page.callback_function_component("btMode6", "hvac_mode")

    assert entity.calls == []


# header power button


def test_header_power_button_switches_the_climate_off_and_on_again():
    entity = _climate(hvac_modes=["off", "heat", "cool"])
    _app, page = _show(entity)

    page.callback_function_component("bFncRSec", "power")
    entity.state = "off"
    page.callback_function_component("bFncRSec", "power")

    assert entity.calls == [
        ("set_hvac_mode", {"hvac_mode": "off"}),
        # without turn_on support, the first on mode the entity lists
        ("set_hvac_mode", {"hvac_mode": "heat"}),
    ]


def test_header_power_button_leaves_the_mode_to_an_entity_with_turn_on():
    entity = _climate(
        state="off",
        hvac_modes=["off", "fan_only", "cool", "heat", "dry"],
        supported_features=ClimateFeatures.TARGET_TEMPERATURE | ClimateFeatures.TURN_ON,
    )
    _app, page = _show(entity)

    page.callback_function_component("bFncRSec", "power")

    assert entity.calls == [("turn_on", {})]


def test_header_power_button_colour_follows_the_state():
    entity = _climate()
    app, page = _show(entity)
    assert f"bFncRSec.pco={page.get_color('header_accent')}" in app.cmds

    app.cmds.clear()
    entity.state = "off"
    page.callback_climate_item("climate.living", "state", None, "off", {})

    assert f"bFncRSec.pco={page.get_color('text_inactive')}" in app.cmds


def test_header_power_button_stays_hidden_without_a_mode_to_switch_to():
    entity = _climate(state="off", hvac_modes=["off"])
    app, page = _show(entity)

    assert _last_vis(app.cmds, "bFncRSec") == "vis bFncRSec,0"
    page.callback_function_component("bFncRSec", "power")

    assert entity.calls == []


def test_climate_controls_come_back_when_the_entity_is_available_again():
    entity = _climate(state="heat")
    app, page = _show(entity)

    for state in ("unavailable", "heat"):
        entity.state = state
        page.callback_climate_item("climate.living", "state", None, state, {})

    for name in ("bUp", "bDown", "btMode3", "bFan", "bPreset"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"
    # the slots without a mode stay hidden
    assert _last_vis(app.cmds, "btMode1") == "vis btMode1,0"

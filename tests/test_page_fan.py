"""Tests for the fan page: power, speed, presets and the settings menu.

The page runs its full ``set_panel`` lifecycle against a fake app that records
display commands, service calls and opened popups, so assertions are on what
reaches the display and Home Assistant.
"""

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.features import FanFeatures
from custom_components.nspanel_haui.haui.mapping.const import PopupPanelKey
from custom_components.nspanel_haui.haui.page.fan import FanPage

SPEED_AND_POWER = FanFeatures.SET_SPEED | FanFeatures.TURN_ON | FanFeatures.TURN_OFF
FULL = SPEED_AND_POWER | FanFeatures.OSCILLATE | FanFeatures.DIRECTION | FanFeatures.PRESET_MODE
PRESETS = ["low", "medium", "high"]


def _fan(state="on", features=SPEED_AND_POWER, **attrs):
    attributes = {"friendly_name": "Ceiling Fan", "supported_features": features}
    attributes.update(attrs)
    return Entity(state, attributes)


def _show(entity, **panel_cfg):
    app = PageApp({"fan.ceiling": entity})
    panel = HAUIPanel(app, {"type": "fan", "item": {"item": "fan.ceiling"}, **panel_cfg})
    page = FanPage(app, {"page_id": FanPage.DESCRIPTOR.page_id})
    page.set_panel(panel)
    return app, page


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def test_no_selected_item_hides_the_controls_and_sends_no_service():
    entity = _fan()
    app = PageApp({"fan.ceiling": entity})
    panel = HAUIPanel(app, {"type": "fan"})
    page = FanPage(app, {"page_id": FanPage.DESCRIPTOR.page_id})
    page.set_panel(panel)

    for name in ("bUp", "bStop", "bDown", "hVertPos"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"
    page.callback_power(None, FanPage.COMPONENTS.btn_power)
    page.process_speed(50)

    assert entity.calls == []


def test_the_panel_is_titled_after_the_fan():
    app, _page = _show(_fan())

    assert 'tTitle.txt="Ceiling Fan"' in app.cmds


def test_power_turns_a_running_fan_off():
    entity = _fan(state="on")
    _app, page = _show(entity)

    page.callback_power(None, FanPage.COMPONENTS.btn_power)

    assert entity.calls == [("turn_off", {})]


def test_power_turns_a_stopped_fan_on():
    entity = _fan(state="off")
    _app, page = _show(entity)

    page.callback_power(None, FanPage.COMPONENTS.btn_power)

    assert entity.calls == [("turn_on", {})]


def test_the_slider_sets_the_percentage():
    entity = _fan(percentage=66)
    app, page = _show(entity)

    page.process_speed(45)

    assert entity.calls == [("set_percentage", {"percentage": 45})]
    assert "hVertPos.val=66" in app.cmds
    assert _last_vis(app.cmds, "hVertPos") == "vis hVertPos,1"


def test_a_fan_with_three_speeds_steps_with_the_buttons_instead_of_a_slider():
    """Home Assistant's more-info shows speed buttons for three speeds or fewer."""
    entity = _fan(percentage=66, percentage_step=33.3333)
    app, _page = _show(entity)

    assert _last_vis(app.cmds, "hVertPos") == "vis hVertPos,0"
    assert _last_vis(app.cmds, "bUp") == "vis bUp,1"
    assert _last_vis(app.cmds, "bDown") == "vis bDown,1"


def test_a_finer_step_keeps_the_slider():
    entity = _fan(percentage=20, percentage_step=10)
    app, _page = _show(entity)

    assert _last_vis(app.cmds, "hVertPos") == "vis hVertPos,1"


def test_the_steppers_use_the_fan_speed_services():
    entity = _fan(percentage=66)
    _app, page = _show(entity)

    page.callback_speed_up(None, FanPage.COMPONENTS.btn_speed_up)
    page.callback_speed_down(None, FanPage.COMPONENTS.btn_speed_down)

    assert entity.calls == [("increase_speed", {}), ("decrease_speed", {})]


def test_a_fan_without_a_percentage_steps_through_its_presets():
    features = FanFeatures.PRESET_MODE | FanFeatures.TURN_ON | FanFeatures.TURN_OFF
    entity = _fan(features=features, preset_modes=PRESETS, preset_mode="low")
    app, page = _show(entity)

    page.callback_speed_up(None, FanPage.COMPONENTS.btn_speed_up)

    assert entity.calls == [("set_preset_mode", {"preset_mode": "medium"})]
    # no percentage: no slider, but the reading shows the preset
    assert _last_vis(app.cmds, "hVertPos") == "vis hVertPos,0"
    assert 'tInfo.txt="low"' in app.cmds


def test_stepping_down_stops_at_the_first_preset():
    features = FanFeatures.PRESET_MODE | FanFeatures.TURN_ON | FanFeatures.TURN_OFF
    entity = _fan(features=features, preset_modes=PRESETS, preset_mode="low")
    _app, page = _show(entity)

    page.callback_speed_down(None, FanPage.COMPONENTS.btn_speed_down)

    assert entity.calls == []


def test_a_fan_without_a_speed_control_shows_no_steppers():
    features = FanFeatures.TURN_ON | FanFeatures.TURN_OFF
    app, _page = _show(_fan(features=features))

    assert _last_vis(app.cmds, "bUp") == "vis bUp,0"
    assert _last_vis(app.cmds, "bDown") == "vis bDown,0"


def test_the_reading_shows_the_percentage():
    app, _page = _show(_fan(percentage=42))

    assert 'tInfo.txt="42%"' in app.cmds


def test_a_fan_without_settings_keeps_the_header_slot_for_navigation():
    app, page = _show(_fan())

    page.callback_function_component(page.FNC_BTN_R_SEC, "fan_settings")

    assert app.navigation.opened == []
    assert not page._settings_slot


def test_the_settings_menu_lists_presets_oscillation_and_direction():
    entity = _fan(features=FULL, preset_modes=PRESETS, preset_mode="medium", oscillating=True)
    app, page = _show(entity)

    page.callback_function_component(page.FNC_BTN_R_SEC, "fan_settings")

    (panel_id, kwargs) = app.navigation.opened[-1]
    assert panel_id == PopupPanelKey.POPUP_SELECT
    assert [item["value"] for item in kwargs["items"]] == [
        "preset:low",
        "preset:medium",
        "preset:high",
        "oscillate",
        "direction",
    ]
    assert kwargs["selected"] == "preset:medium"
    assert kwargs["items"][3]["name"].endswith("On")
    assert _last_vis(app.cmds, "bFncRSec") == "vis bFncRSec,1"


def test_a_preset_setting_sets_the_preset_mode():
    entity = _fan(features=FULL, preset_modes=PRESETS, preset_mode="medium")
    _app, page = _show(entity)

    page.callback_setting("preset:high")

    assert entity.calls == [("set_preset_mode", {"preset_mode": "high"})]


def test_the_oscillation_setting_flips_the_current_state():
    entity = _fan(features=FULL, oscillating=False)
    _app, page = _show(entity)

    page.callback_setting("oscillate")

    assert entity.calls == [("oscillate", {"oscillating": True})]


def test_the_direction_setting_reverses_the_current_direction():
    entity = _fan(features=FULL, direction="forward")
    _app, page = _show(entity)

    page.callback_setting("direction")

    assert entity.calls == [("set_direction", {"direction": "reverse"})]


def test_the_popup_controls_the_item_passed_by_id():
    entity = _fan(percentage=66)
    app = PageApp({"fan.ceiling": entity})
    panel = HAUIPanel(app, {"type": "fan"})
    panel.apply_kwargs({"item": "fan.ceiling", "item_id": "fan.ceiling"})
    page = FanPage(app, {"page_id": FanPage.DESCRIPTOR.page_id})
    page.set_panel(panel)

    page.callback_power(None, FanPage.COMPONENTS.btn_power)

    assert entity.calls == [("turn_off", {})]
    assert 'tInfo.txt="66%"' in app.cmds


def test_an_unavailable_fan_hides_every_control():
    features = FULL
    app, _page = _show(
        _fan(state="unavailable", features=features, percentage=66, preset_modes=PRESETS)
    )

    for name in ("bUp", "bStop", "bDown", "hVertPos"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"
    assert any(cmd.startswith("tInfo.txt=") for cmd in app.cmds)


def test_the_controls_come_back_when_the_fan_is_available_again():
    entity = _fan(features=SPEED_AND_POWER, percentage=66)
    app, page = _show(entity)

    for state in ("unavailable", "on"):
        entity.state = state
        page.callback_fan_entity("fan.ceiling", "state", None, state, {})

    for name in ("bUp", "bStop", "bDown", "hVertPos"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"


def test_a_percentage_change_updates_the_reading():
    entity = _fan(percentage=10)
    app, page = _show(entity)

    entity.attributes["percentage"] = 90
    page.callback_fan_entity("fan.ceiling", "percentage", 10, 90, {})

    assert 'tInfo.txt="90%"' in app.cmds

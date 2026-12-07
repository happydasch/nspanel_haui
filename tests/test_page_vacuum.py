"""Tests for the vacuum page: entity resolution, action button, listeners.

The page runs its full ``set_panel`` lifecycle against a fake app that records
display commands, state listeners and service calls, so assertions are on what
reaches the display and Home Assistant.
"""

from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_event import HAUIEvent
from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.features import VacuumFeatures
from custom_components.nspanel_haui.haui.mapping.const import NotifEvent
from custom_components.nspanel_haui.haui.page.vacuum import VacuumPage
from custom_components.nspanel_haui.haui.utils.icon import get_icon

BASE_FEATURES = VacuumFeatures.START | VacuumFeatures.RETURN_HOME | VacuumFeatures.STATE


def _vacuum(state="docked", features=BASE_FEATURES):
    return Entity(state, {"friendly_name": "Robo", "supported_features": features})


def _show(vacuum, battery=None, clean_areas=None, **panel_cfg):
    entities = {"vacuum.robo": vacuum, "switch.mop": Entity("off", {"friendly_name": "Mop"})}
    if battery is not None:
        entities["sensor.battery"] = battery
    # The device default: a header slot the page leaves unnamed is free for the
    # notification indicator.
    app = PageApp(entities, device_settings={"show_notifications_button": True})
    if clean_areas is not None:
        app.clean_areas["vacuum.robo"] = list(clean_areas)
    cfg = {"type": "vacuum", "item": {"item": "vacuum.robo"}}
    cfg.update(panel_cfg)
    panel = HAUIPanel(app, cfg)
    page = VacuumPage(app, {"page_id": 15})
    page.set_panel(panel)
    return app, page


def _press_action(page):
    page.callback_function_component(VacuumPage.COMPONENTS.btn_action.name, "action")


# item resolution


def test_no_selected_vacuum_hides_controls():
    app, page = _show(None, item=None)

    assert 'tStatus.txt=""' in app.cmds
    assert "vis bAction,0" in app.cmds
    assert "vis bHome,0" in app.cmds
    page.callback_function_component(VacuumPage.COMPONENTS.btn_action.name, "action")


def test_unavailable_vacuum_displays_note_instead_of_controls():
    app, _page = _show(_vacuum(state="unavailable"))

    assert 'tStatus.txt="Unavailable"' in app.cmds
    assert "vis bAction,0" in app.cmds


def test_editor_panel_controls_configured_item():
    vacuum = _vacuum()
    app, page = _show(vacuum)

    _press_action(page)

    assert 'tTitle.txt="Robo"' in app.cmds
    assert vacuum.calls == [("start", {})]


def test_popup_controls_item_passed_by_id():
    vacuum = _vacuum()
    app = PageApp({"vacuum.robo": vacuum})
    panel = HAUIPanel(app, {"type": "vacuum"})
    panel.apply_kwargs({"item": "vacuum.robo", "item_id": "vacuum.robo"})
    page = VacuumPage(app, {"page_id": 15})
    page.set_panel(panel)

    _press_action(page)

    assert vacuum.calls == [("start", {})]


# action button while cleaning


def test_cleaning_vacuum_with_pause_pauses():
    features = BASE_FEATURES | VacuumFeatures.PAUSE | VacuumFeatures.STOP
    vacuum = _vacuum(state="cleaning", features=features)
    _app, page = _show(vacuum)

    _press_action(page)

    assert vacuum.calls == [("pause", {})]


def test_cleaning_vacuum_without_pause_stops():
    vacuum = _vacuum(state="cleaning", features=BASE_FEATURES | VacuumFeatures.STOP)
    _app, page = _show(vacuum)

    _press_action(page)

    assert vacuum.calls == [("stop", {})]


# listeners


def test_page_listens_to_vacuum_state_only():
    vacuum = _vacuum()
    app, _page = _show(vacuum)

    assert [a for e, a in app.listeners if e == "vacuum.robo"] == [None]


# paused vacuum


def test_paused_vacuum_can_be_resumed():
    vacuum = _vacuum(state="paused", features=BASE_FEATURES | VacuumFeatures.PAUSE)
    app, page = _show(vacuum)

    _press_action(page)

    assert "tsw bAction,1" in app.cmds
    assert vacuum.calls == [("start", {})]


# battery


def _battery(level, icon=None):
    attributes = {"friendly_name": "Battery"}
    if icon:
        attributes["icon"] = icon
    return Entity(level, attributes)


def test_battery_sensor_level_picks_the_header_icon():
    vacuum = _vacuum()
    app, _page = _show(
        vacuum,
        battery=_battery("87"),
        battery_sensor={"item": "sensor.battery"},
    )

    assert "vis bFncRSec,1" in app.cmds
    assert f'bFncRSec.txt="{get_icon("mdi:battery-90")}"' in app.cmds


def test_battery_sensor_icon_attribute_wins_over_the_level():
    vacuum = _vacuum()
    app, _page = _show(
        vacuum,
        battery=_battery("87", icon="mdi:battery-charging"),
        battery_sensor={"item": "sensor.battery"},
    )

    assert f'bFncRSec.txt="{get_icon("mdi:battery-charging")}"' in app.cmds


def test_battery_sensor_accepts_a_plain_entity_id():
    vacuum = _vacuum()
    app, _page = _show(vacuum, battery=_battery("42"), battery_sensor="sensor.battery")

    assert "vis bFncRSec,1" in app.cmds
    assert f'bFncRSec.txt="{get_icon("mdi:battery-40")}"' in app.cmds


def test_page_listens_to_the_battery_sensor():
    vacuum = _vacuum()
    app, _page = _show(
        vacuum,
        battery=_battery("87"),
        battery_sensor={"item": "sensor.battery"},
    )

    assert [a for e, a in app.listeners if e == "sensor.battery"] == [None]


def test_no_battery_icon_without_a_battery_sensor():
    vacuum = _vacuum()
    app, _page = _show(vacuum)

    assert "vis bFncRSec,1" not in app.cmds


def test_a_full_battery_shows_the_full_icon():
    vacuum = _vacuum()
    app, _page = _show(vacuum, battery=_battery("100"), battery_sensor={"item": "sensor.battery"})

    assert f'bFncRSec.txt="{get_icon("mdi:battery")}"' in app.cmds


def test_an_empty_battery_shows_the_outline_icon():
    vacuum = _vacuum()
    app, _page = _show(vacuum, battery=_battery("3"), battery_sensor={"item": "sensor.battery"})

    assert f'bFncRSec.txt="{get_icon("mdi:battery-outline")}"' in app.cmds


def test_the_battery_slot_is_not_the_notification_indicator():
    vacuum = _vacuum()
    app, page = _show(
        vacuum,
        battery=_battery("87"),
        battery_sensor={"item": "sensor.battery"},
    )

    battery = [
        item for item in page.get_function_components().values() if item["fnc_name"] == "battery"
    ]
    assert [item["fnc_component"].name for item in battery] == ["bFncRSec"]
    assert "vis bFncRSec,0" not in app.cmds


def test_a_notification_event_leaves_the_battery_icon_alone():
    vacuum = _vacuum()
    app, page = _show(
        vacuum,
        battery=_battery("87"),
        battery_sensor={"item": "sensor.battery"},
    )

    page.process_event(HAUIEvent(NotifEvent.NOTIF_CLEAR, value=None))

    assert "vis bFncRSec,0" not in app.cmds
    assert f'bFncRSec.txt="{get_icon("mdi:battery-90")}"' in app.cmds


# extra buttons: rooms and a spot clean

_ROOMS = [("kitchen", "Kitchen"), ("hall", "Hall")]


def _press_extra(page, index=1):
    page.callback_function_component(f"bAdd{index}", "extra")


def test_room_and_spot_buttons_show_for_a_vacuum_that_offers_them():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA | VacuumFeatures.CLEAN_SPOT
    app, _page = _show(_vacuum(features=features), clean_areas=_ROOMS)

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,1"
    assert _last_vis(app.cmds, "bAdd2") == "vis bAdd2,1"
    assert 'bAdd1.txt="Rooms"' in app.cmds
    assert 'bAdd2.txt="Spot"' in app.cmds


def test_a_vacuum_without_those_features_keeps_the_extra_buttons_hidden():
    app, _page = _show(_vacuum(), clean_areas=_ROOMS)

    for name in ("bAdd1", "bAdd2"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"


def test_area_clean_without_a_mapped_room_offers_no_room_button():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    app, _page = _show(_vacuum(features=features))

    assert _last_vis(app.cmds, "bAdd1") == "vis bAdd1,0"
    assert any("no area is mapped" in message for message in app.logs)


def test_an_unavailable_vacuum_hides_the_extra_buttons():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA | VacuumFeatures.CLEAN_SPOT
    app, _page = _show(_vacuum(state="unavailable", features=features), clean_areas=_ROOMS)

    for name in ("bAdd1", "bAdd2"):
        assert _last_vis(app.cmds, name) == f"vis {name},0"


def test_room_button_lists_the_mapped_rooms():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    app, page = _show(_vacuum(features=features), clean_areas=_ROOMS)

    _press_extra(page, 1)

    key, kwargs = app.navigation.opened[-1]
    assert key == "popup_select"
    assert [(item["name"], item["value"]) for item in kwargs["items"]] == [
        ("Kitchen", "kitchen"),
        ("Hall", "hall"),
    ]


def test_picking_a_room_cleans_that_area():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    vacuum = _vacuum(features=features)
    _app, page = _show(vacuum, clean_areas=_ROOMS)

    page.callback_room("hall")

    assert vacuum.calls == [("clean_area", {"cleaning_area_id": ["hall"]})]


def test_spot_button_cleans_a_spot():
    vacuum = _vacuum(features=BASE_FEATURES | VacuumFeatures.CLEAN_SPOT)
    _app, page = _show(vacuum)

    _press_extra(page, 1)

    assert vacuum.calls == [("clean_spot", {})]


def test_the_room_list_stays_open_until_it_is_confirmed():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    app, page = _show(_vacuum(features=features), clean_areas=_ROOMS)

    _press_extra(page, 1)

    _key, kwargs = app.navigation.opened[-1]
    assert kwargs["multiple"] is True
    assert kwargs["confirm"] is True


def test_picking_several_rooms_cleans_them_in_one_area_clean():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    vacuum = _vacuum(features=features)
    _app, page = _show(vacuum, clean_areas=_ROOMS)

    page.callback_room(["kitchen", "hall"])

    assert vacuum.calls == [("clean_area", {"cleaning_area_id": ["kitchen", "hall"]})]


def test_confirming_an_empty_room_list_cleans_nothing():
    features = BASE_FEATURES | VacuumFeatures.CLEAN_AREA
    vacuum = _vacuum(features=features)
    app, page = _show(vacuum, clean_areas=_ROOMS)

    page.callback_room([])

    assert vacuum.calls == []
    assert any("No room was picked" in message for message in app.logs)


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def test_vacuum_controls_come_back_when_the_vacuum_is_available_again():
    vacuum = _vacuum(state="docked")
    app, page = _show(vacuum)

    for state in ("unavailable", "docked"):
        vacuum.state = state
        page.callback_vacuum_entity("vacuum.robo", "state", None, state, {})

    for name in ("bAction", "bHome"):
        assert _last_vis(app.cmds, name) == f"vis {name},1"

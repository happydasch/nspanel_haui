"""Grid page: state-keyed tile colours must be resolved and refreshed."""

from __future__ import annotations

import pytest
from support.page_app import Controller, DeviceConfig, Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_event import HAUIEvent
from custom_components.nspanel_haui.haui.abstract.haui_item import HAUIItem
from custom_components.nspanel_haui.haui.abstract.haui_page import CONFIRM_TIMEOUT
from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.color import Theme, active_tile_color
from custom_components.nspanel_haui.haui.mapping.const import NotifEvent, PopupPanelKey
from custom_components.nspanel_haui.haui.mapping.icons import ICO_NAV_MESSAGE, ICO_SLEEP
from custom_components.nspanel_haui.haui.page.grid import GridPage
from custom_components.nspanel_haui.haui.utils.color import parse_color_value


def _last_color(app: PageApp, component: str, attr: str = "bco") -> int | None:
    prefix = f"{component}.{attr}="
    for cmd in reversed(app.cmds):
        if cmd.startswith(prefix):
            return int(cmd[len(prefix) :])
    return None


def test_state_keyed_background_is_resolved_and_refreshed() -> None:
    light = Entity("off", {"friendly_name": "Lamp"})
    app = PageApp({"light.lamp": light})
    panel = HAUIPanel(
        app,
        {
            "type": "grid",
            "items": [
                {
                    "item": "light.lamp",
                    "back_color": {"on": "#ff0000", "off": "#00ff00"},
                }
            ],
        },
    )
    page = GridPage(app, {"page_id": 9})
    page.set_panel(panel)

    # Off -> green (not the black an unresolved dict would render).
    assert _last_color(app, "g1Btn") == parse_color_value("#00ff00")

    light.state = "on"
    page.callback_item_state("light.lamp", "state", None, None, {})
    page._flush_item_updates()

    assert _last_color(app, "g1Btn") == parse_color_value("#ff0000")


def test_long_entity_name_is_shortened_to_fit_tile():
    name = "Kitchen ceiling recessed light"
    app = PageApp({"light.lamp": Entity("off", {"friendly_name": name})})
    page = GridPage(app, {"page_id": 9})
    page.set_panel(HAUIPanel(app, {"type": "grid", "items": [{"item": "light.lamp"}]}))

    command = next(cmd for cmd in app.cmds if cmd.startswith("g1Name.txt="))
    assert command.endswith('.."')
    assert "Kitchen ceiling recessed light" not in command


def _draws(cmd: str, component: str) -> bool:
    return cmd.startswith(f"{component}.") or cmd in (f"ref {component}", f"vis {component},1")


def test_power_button_redrawn_after_icon_on_refresh() -> None:
    # The icon box overlaps the bottom of the power button on the display, so
    # every icon redraw has to be followed by a power button redraw.
    light = Entity("on", {"friendly_name": "Lamp", "brightness": 10})
    app = PageApp({"light.lamp": light})
    panel = HAUIPanel(
        app,
        {"type": "grid", "items": [{"item": "light.lamp", "show_power_button": True}]},
    )
    page = GridPage(app, {"page_id": 9})
    page.set_panel(panel)

    # Attribute-only update: nothing about the power button itself changes.
    app.cmds.clear()
    light.attributes["brightness"] = 200
    page.callback_item_state("light.lamp", "brightness", None, None, {})
    page._flush_item_updates()


def _draw_grid(theme_id: str, state: str, items: list[dict] | None = None) -> PageApp:
    app = PageApp({"light.lamp": Entity(state, {"friendly_name": "Lamp"})})
    app.theme = Theme(theme_id)
    page = GridPage(app, {"page_id": 9})
    page.set_panel(
        HAUIPanel(
            app,
            {"type": "grid", "items": items or [{"item": "light.lamp", "show_power_button": True}]},
        )
    )
    return app


def test_an_on_tile_takes_its_colours_from_the_selected_theme() -> None:
    # The tile lifted towards the dark theme's on colour used to be stored in the
    # panel, so on a light theme an on tile stayed dark under the light theme's
    # dark text. The hub mixes it into the theme's own page on every render.
    dark, light = Theme("dark"), Theme("light")
    dark_app = _draw_grid("dark", "on")
    light_app = _draw_grid("light", "on")

    assert _last_color(dark_app, "g1Btn") == active_tile_color(
        dark.get("background"), dark.get("entity_on")
    )
    assert _last_color(light_app, "g1Btn") == active_tile_color(
        light.get("background"), light.get("entity_on")
    )
    # The power button is the theme's own on colour, not the dark theme's yellow.
    assert _last_color(light_app, "g1Power", "pco") == light.get("entity_on")
    # An off tile stays flat on the page and keeps its power glyph dimmed.
    off_app = _draw_grid("light", "off")
    assert _last_color(off_app, "g1Btn") == light.get("background")
    assert _last_color(off_app, "g1Power", "pco") == light.get("component_pressed")


def test_item_colours_win_over_the_theme_tile() -> None:
    app = _draw_grid(
        "light",
        "on",
        [
            {
                "item": "light.lamp",
                "show_power_button": True,
                "back_color": {"on": "#ff0000"},
                "power_color": "#00ff00",
            }
        ],
    )

    assert _last_color(app, "g1Btn") == parse_color_value("#ff0000")
    assert _last_color(app, "g1Power", "pco") == parse_color_value("#00ff00")
    last_icon = max(i for i, cmd in enumerate(app.cmds) if _draws(cmd, "g1Icon"))
    assert any(_draws(cmd, "g1Power") for cmd in app.cmds[last_icon + 1 :])


@pytest.mark.parametrize(
    ("entity_id", "state", "method", "service"),
    [
        ("light.lamp", "off", "turn_on_item", "turn_on"),
        ("light.lamp", "on", "turn_off_item", "turn_off"),
        ("media_player.tv", "idle", "turn_on_item", "media_play"),
        ("media_player.tv", "playing", "turn_off_item", "media_stop"),
        ("lock.front", "unlocked", "turn_off_item", "lock"),
        ("lock.front", "locked", "turn_off_item", "unlock"),
        ("scene.morning", "2026-01-01T07:00:00+00:00", "turn_off_item", "turn_on"),
        ("climate.hall", "heat", "turn_on_item", "turn_on"),
    ],
)
def test_power_button_sends_a_service_the_domain_provides(
    entity_id: str, state: str, method: str, service: str
) -> None:
    """A tile's power button never sends turn_on/turn_off to a domain lacking them."""
    entity = Entity(state, {"friendly_name": "Item"})
    app = PageApp({entity_id: entity})
    page = GridPage(app, {"page_id": 9})

    getattr(page, method)(HAUIItem(app, {"item": entity_id}))

    assert [call[0] for call in entity.calls] == [service]


def test_a_skipped_item_leaves_its_tile_empty_and_later_items_in_place() -> None:
    """A skip entry keeps its tile, so the tile after it stays where it is."""
    app = PageApp(
        {
            "light.lamp": Entity("off", {"friendly_name": "Lamp"}),
            "switch.fan": Entity("off", {"friendly_name": "Fan"}),
        }
    )
    page = GridPage(app, {"page_id": 9})
    page.set_panel(
        HAUIPanel(
            app,
            {
                "type": "grid",
                "items": [{"item": "light.lamp"}, {"item": "skip"}, {"item": "switch.fan"}],
            },
        )
    )

    assert "vis g1Btn,1" in app.cmds
    assert "vis g2Btn,0" in app.cmds
    assert "vis g3Btn,1" in app.cmds
    assert 'g3Name.txt="Fan"' in app.cmds


class _PendingNotifications(Controller):
    """A notification controller whose queue a test fills and empties."""

    def __init__(self) -> None:
        super().__init__()
        self.pending = False

    def has_notifications(self) -> bool:
        return self.pending


def _home_grid_with_pages(
    notifications: _PendingNotifications, nav_panels: list[str] | None = None
) -> tuple[PageApp, GridPage]:
    """A home grid page whose seven tiles claim the inner-right header slot."""
    app = PageApp(
        {f"light.l{i}": Entity("off", {"friendly_name": f"Lamp {i}"}) for i in range(7)},
        controller=notifications,
        device_settings={
            "home_panel": "home",
            "show_idle_button": True,
            "show_notifications_button": True,
        },
    )
    if nav_panels is not None:
        app.device_config = DeviceConfig(nav_panels)
    page = GridPage(app, {"page_id": 9})
    page.set_panel(
        HAUIPanel(
            app,
            {
                "type": "grid",
                "key": "home",
                "items": [{"item": f"light.l{i}"} for i in range(7)],
            },
        )
    )
    return app, page


def test_paginated_home_grid_keeps_its_idle_button() -> None:
    """Seven tiles take the inner-right slot; the idle button keeps the left one."""
    app, page = _home_grid_with_pages(_PendingNotifications())

    assert f'bFncLSec.txt="{ICO_SLEEP}"' in app.cmds
    assert "vis bFncLSec,1" in app.cmds


def test_single_nav_panel_draws_the_idle_button_in_the_outer_slot() -> None:
    """One navigation panel collapses prev/next, and sleep moves out with them."""
    app, page = _home_grid_with_pages(_PendingNotifications(), nav_panels=["home"])

    assert f'bFncLPri.txt="{ICO_SLEEP}"' in app.cmds
    assert "vis bFncLPri,1" in app.cmds


def test_a_waiting_notification_borrows_the_idle_slot_and_hands_it_back() -> None:
    """The badge shows on the shared slot only while it has something to say."""
    notifications = _PendingNotifications()
    app, page = _home_grid_with_pages(notifications)

    app.cmds.clear()
    notifications.pending = True
    page.process_event(HAUIEvent(NotifEvent.NOTIF_ADD, {}))
    assert f'bFncLSec.txt="{ICO_NAV_MESSAGE}"' in app.cmds

    app.cmds.clear()
    notifications.pending = False
    page.process_event(HAUIEvent(NotifEvent.NOTIF_REMOVE, {}))
    assert f'bFncLSec.txt="{ICO_SLEEP}"' in app.cmds


def _grid_with(entry: dict, entities: dict[str, Entity] | None = None) -> tuple[PageApp, GridPage]:
    """A one-tile grid showing ``entry``."""
    app = PageApp(entities or {"switch.fan": Entity("off", {"friendly_name": "Fan"})})
    page = GridPage(app, {"page_id": 9})
    page.set_panel(HAUIPanel(app, {"type": "grid", "items": [entry]}))
    return app, page


def _tap_tile(page: GridPage) -> None:
    page.callback_grid_entries(None, GridPage.COMPONENTS.g1_ovl)


def test_a_confirming_tile_asks_before_its_action_runs() -> None:
    """``confirm_action`` turns the tile's tap into a question."""
    app, page = _grid_with({"item": "switch.fan", "confirm_action": True})
    fan = app.entities["switch.fan"]

    _tap_tile(page)

    key, kwargs = app.navigation.opened[-1]
    assert key == PopupPanelKey.POPUP_NOTIFY
    assert kwargs["title"] == "Fan"
    assert kwargs["btn_left"] == "Cancel"
    assert kwargs["btn_right"] == "Confirm"
    assert kwargs["notification"]
    # nobody answering closes the question again (it holds the idle page off)
    assert kwargs["close_timeout"] == CONFIRM_TIMEOUT
    # ... and no notification takes the popup away and swallows the answer
    assert kwargs["awaits_answer"] is True
    assert fan.calls == []

    kwargs["button_callback_fnc"](False, True)

    assert [call[0] for call in fan.calls] == ["toggle"]


def test_cancelling_the_question_runs_nothing() -> None:
    app, page = _grid_with({"item": "switch.fan", "confirm_action": True})
    fan = app.entities["switch.fan"]

    _tap_tile(page)
    _, kwargs = app.navigation.opened[-1]
    kwargs["button_callback_fnc"](True, False)

    assert fan.calls == []
    assert app.services == []


def test_a_tile_without_confirm_action_acts_at_once() -> None:
    app, page = _grid_with({"item": "switch.fan"})

    _tap_tile(page)

    assert [call[0] for call in app.entities["switch.fan"].calls] == ["toggle"]
    assert app.navigation.opened == []


def test_the_power_button_of_a_confirming_tile_asks_first_too() -> None:
    """A tile with both options asks once, then switches what the press meant."""
    app, page = _grid_with(
        {"item": "switch.fan", "show_power_button": True, "confirm_action": True}
    )
    fan = app.entities["switch.fan"]

    page.callback_power_buttons(None, GridPage.COMPONENTS.g1_power)

    key, kwargs = app.navigation.opened[-1]
    assert key == PopupPanelKey.POPUP_NOTIFY
    assert fan.calls == []

    kwargs["button_callback_fnc"](False, True)

    assert [call[0] for call in fan.calls] == ["turn_on"]


def test_an_item_action_asks_before_its_service_runs() -> None:
    app, page = _grid_with({"item": "action:light.turn_on", "confirm_action": True})

    _tap_tile(page)

    key, kwargs = app.navigation.opened[-1]
    assert key == PopupPanelKey.POPUP_NOTIFY
    assert app.services == []

    kwargs["button_callback_fnc"](False, True)

    assert [service for service, _ in app.services] == ["light/turn_on"]


@pytest.mark.parametrize(
    ("entry", "opened"),
    [
        ({"item": "light.lamp", "confirm_action": True}, PopupPanelKey.POPUP_LIGHT),
        ({"item": "navigate:home", "confirm_action": True}, "home"),
    ],
)
def test_opening_a_popup_or_panel_never_asks(entry: dict, opened: str) -> None:
    """Only a tile's own action asks; a popup or a navigation is no action."""
    app, page = _grid_with(entry, {"light.lamp": Entity("on", {"friendly_name": "Lamp"})})

    _tap_tile(page)

    assert [key for key, _ in app.navigation.opened] == [opened]

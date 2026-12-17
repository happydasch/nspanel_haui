"""Clock page: weather entity vs. bottom item buttons."""

from types import SimpleNamespace

import pytest

from custom_components.nspanel_haui.haui.abstract import haui_page
from custom_components.nspanel_haui.haui.abstract.mixins.cycle_cards_mixin import Card
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.page.clock import ClockPage
from custom_components.nspanel_haui.haui.utils.icon import parse_icon


def test_light_background_uses_light_text_colors_even_with_dark_active_theme():
    page = ClockPage.__new__(ClockPage)
    page.app = SimpleNamespace(theme=Theme("dark"))
    page.panel = None
    page._background_variant = "light"

    assert page.get_color("text") == 4226
    assert page.get_color("component_text") == 4226


def test_the_background_picture_decides_the_colors_not_the_selected_theme():
    page = ClockPage.__new__(ClockPage)
    page.app = SimpleNamespace(theme=Theme("light"))
    page.panel = None
    page._background_variant = "dark"

    assert page.get_color("text") == Theme("dark").get("text")


class _Device:
    device_info: dict = {}
    is_portrait = False

    def get(self, key, default=None):
        return {}.get(key, default)

    def get_slug(self):
        return "panel"

    def format_date(self, value=None):
        return "Tue 02 Dec"

    def format_time(self, value=None, *, without_ampm=False):
        return "12:00"

    def time_shows_ampm(self):
        return False


class _Blinker:
    def refresh(self):
        pass


class _Notification:
    blinker = _Blinker()

    def set_blinker_callback(self, callback):
        pass


class _App:
    def __init__(self):
        self.device = _Device()
        self.theme = Theme()
        self.controller = {"notification": _Notification()}
        self.listened = []

    def log(self, msg, **kwargs):
        pass

    def subscribe_tick(self, period, callback):
        pass

    def run_every(self, cb, start, interval, **kwargs):
        return "interval"

    def listen_state(self, cb, entity_id, attribute=None, **kwargs):
        self.listened.append(entity_id)
        return "listener"

    def find_entity_id(self, domain, name):
        """The firmware's own sensors, which the inside temperature card reads."""
        return "sensor.panel_temperature"

    def get_item(self, entity_id):
        raise AssertionError(f"the cards read their item, not the state store: {entity_id}")


class _Item:
    def __init__(self, config):
        self.config = config
        raw = config.get("item") or ""
        # "skip" and an unset item are the same entry: a place kept empty.
        self.item_id = "" if raw in ("", "skip") else raw

    def get_item_type(self):
        return self.item_id.split(".")[0] if self.item_id else ""

    def get_item_id(self):
        return self.item_id

    def has_item(self):
        return bool(self.item_id)

    def is_internal(self):
        return not self.item_id

    def is_skip(self):
        return not self.item_id

    def get_item_attr(self, attr, default=None):
        return {"temperature": 10}.get(attr, default)

    def get_icon(self):
        """The icon set on the entry, else the one the entity reports."""
        return self.config.get("icon") or f"icon-{self.item_id}"

    def get_name(self):
        """The name set on the entry, else the entity's own."""
        return self.config.get("name") or self.item_id

    def get_value(self):
        return self.config.get("value", "")

    def get_reading_unit(self):
        """The entries of these tests state their value, so they carry no unit."""
        return ""

    def get_color(self, *, variant=None):
        return 0


class _Panel:
    def __init__(self, config):
        self.config = config
        self.theme = Theme()

    def get(self, key, default=None):
        return self.config.get(key, default)


def _show(monkeypatch, *, render_cards=False, **panel_config):
    monkeypatch.setattr(haui_page, "HAUIItem", lambda app, config, **kwargs: _Item(config))
    page = ClockPage(_App(), {"page_id": 7})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    if not render_cards:
        page._render_cycle_card = lambda: None
    panel = _Panel(panel_config)
    page.panel = panel
    page.start_panel(panel)
    page.render_panel(panel)
    return page


def _plate(page) -> str:
    """The last word on the shortcut plate's visibility."""
    return [cmd for cmd in page.cmds if cmd.startswith("vis tBack,")][-1]


def test_the_plate_behind_the_shortcuts_appears_with_the_first_icon(monkeypatch):
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}])

    assert _plate(page) == "vis tBack,1"
    # the row and its plate are one surface on the picture, so both take its tone
    assert "tBack.bco=6339" in page.cmds


def test_the_plate_stays_away_while_the_row_is_empty(monkeypatch):
    page = _show(monkeypatch, item={"item": "weather.home"})

    assert _plate(page) == "vis tBack,0"


def test_a_skipped_shortcut_leaves_the_plate_away(monkeypatch):
    page = _show(monkeypatch, items=[{"item": "skip"}])

    assert _plate(page) == "vis tBack,0"


def test_the_plate_can_be_switched_off_for_a_row_of_icons(monkeypatch):
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}], icon_background=False)

    assert _plate(page) == "vis tBack,0"
    assert "vis bEntity1,1" in page.cmds


@pytest.mark.parametrize("weather", [None, {"item": "weather.home"}])
def test_items_fill_bottom_buttons_in_order(monkeypatch, weather):
    page = _show(
        monkeypatch,
        item=weather,
        items=[{"item": "light.kitchen"}, {"item": "switch.fan"}],
    )

    assert 'bEntity1.txt="icon-light.kitchen"' in page.cmds
    assert 'bEntity2.txt="icon-switch.fan"' in page.cmds
    assert 'tIcon.txt="icon-light.kitchen"' not in page.cmds


def test_the_top_line_draws_each_reading_as_icon_and_value(monkeypatch):
    """A reading is its icon and its value: no name on the line."""
    icon = parse_icon("mdi:thermometer")
    page = _show(
        monkeypatch,
        info_items=[
            {"item": "sensor.living", "icon": icon, "name": "Living room", "value": "21°C"}
        ],
    )

    assert f'tTop.txt="{icon}21°C"' in page.cmds
    assert "vis tTop,1" in page.cmds


def test_the_small_line_draws_its_own_entries(monkeypatch):
    """tTopSmall is a line of its own, drawn in the small font under the Top line."""
    icon = parse_icon("mdi:water-percent")
    page = _show(
        monkeypatch,
        info_items=[{"item": "sensor.living", "icon": "\ue2af", "value": "21°C"}],
        small_items=[{"item": "sensor.humidity", "icon": icon, "value": "48%"}],
    )

    assert f'tTopSmall.txt="{icon}48%"' in page.cmds
    assert "vis tTopSmall,1" in page.cmds
    assert 'tTop.txt="\ue2af21°C"' in page.cmds


def test_a_skipped_top_line_entry_leaves_the_line_empty(monkeypatch):
    """A skip place reserves its place and draws nothing; an empty line hides."""
    page = _show(monkeypatch, info_items=[{"item": "skip"}, {"item": None}])

    assert "vis tTop,0" in page.cmds
    assert not any(
        command.startswith('tTop.txt="') and command != 'tTop.txt=""' for command in page.cmds
    )


def test_the_small_line_hides_when_the_panel_gives_it_no_entry(monkeypatch):
    """Without entries of its own the small line draws nothing, whatever tTop shows."""
    page = _show(
        monkeypatch,
        info_items=[{"item": "sensor.living", "icon": "\ue2af", "value": "21°C"}],
    )

    assert "vis tTopSmall,0" in page.cmds
    assert not any(
        command.startswith('tTopSmall.txt="') and command != 'tTopSmall.txt=""'
        for command in page.cmds
    )


def test_the_date_line_draws_the_panels_entries_before_the_date(monkeypatch):
    """The date line keeps the date last and adds the entries the panel asked for."""
    page = _show(
        monkeypatch,
        render_cards=True,
        date_items=[{"item": "sensor.living", "icon": "\ue2af", "name": "L", "value": "21°C"}],
    )

    line = next(command for command in page.cmds if command.startswith("tDate.txt="))
    assert line.endswith(f'  {page.app.device.format_date().upper()}"')
    assert "21°C" in line


def test_the_date_line_is_the_date_alone_without_entries(monkeypatch):
    page = _show(monkeypatch, render_cards=True)

    assert f'tDate.txt="{page.app.device.format_date().upper()}"' in page.cmds


def test_weather_icon_is_hidden_without_a_weather_item(monkeypatch):
    page = _show(monkeypatch)

    assert "vis tIcon,0" in page.cmds


def test_a_skipped_item_leaves_its_button_empty_and_later_items_in_place(monkeypatch):
    """A skip entry keeps its place: the item after it stays on its own button."""
    page = _show(
        monkeypatch,
        items=[{"item": "light.kitchen"}, {"item": "skip"}, {"item": "switch.fan"}],
    )

    assert 'bEntity1.txt="icon-light.kitchen"' in page.cmds
    assert "vis bEntity2,0" in page.cmds
    assert 'bEntity2.txt="icon-"' not in page.cmds
    assert 'bEntity3.txt="icon-switch.fan"' in page.cmds
    assert "vis bEntity3,1" in page.cmds


def test_an_item_saved_without_an_entity_is_the_same_empty_place(monkeypatch):
    page = _show(monkeypatch, items=[{"item": None}, {"item": "light.kitchen"}])

    assert "vis bEntity1,0" in page.cmds
    assert 'bEntity2.txt="icon-light.kitchen"' in page.cmds


def test_a_shortcut_label_carries_its_items_reading(monkeypatch):
    """The label under a button is the value the item shows everywhere else."""
    page = _show(
        monkeypatch,
        items=[{"item": "light.kitchen", "value": "On"}, {"item": "sensor.hall", "value": "21°C"}],
    )

    assert 'tEntity1.txt="On"' in page.cmds
    assert 'tEntity2.txt="21°C"' in page.cmds
    assert "vis tEntity1,1" in page.cmds and "vis tEntity2,1" in page.cmds


def test_an_empty_shortcut_hides_its_label(monkeypatch):
    page = _show(
        monkeypatch,
        items=[{"item": "light.kitchen", "value": "On"}, {"item": "skip"}],
    )

    assert "vis tEntity1,1" in page.cmds
    assert "vis tEntity2,0" in page.cmds
    assert "vis tEntity3,0" in page.cmds


def test_a_skipped_item_is_not_listened_to(monkeypatch):
    page = _show(
        monkeypatch,
        items=[{"item": "skip"}, {"item": "light.kitchen"}],
        show_time_inside_temp=False,
    )

    assert page.app.listened == ["light.kitchen"]


def test_weather_icon_is_hidden_when_weather_item_has_no_entity(monkeypatch):
    page = _show(monkeypatch, item={})

    assert "vis tIcon,0" in page.cmds
    assert not any(command.startswith("tIcon.txt=") for command in page.cmds)


@pytest.mark.parametrize("weather", [{"item": "weather.home"}, "weather.home"])
def test_weather_item_drives_weather_icon(monkeypatch, weather):
    page = _show(
        monkeypatch,
        item=weather,
        items=[{"item": "light.kitchen"}],
        show_time_inside_temp=False,
    )

    assert 'tIcon.txt="icon-weather.home"' in page.cmds
    # weather header (temperature, pressure), then the item button
    assert page.app.listened == ["weather.home", "weather.home", "light.kitchen"]


def test_no_weather_listener_without_weather_item(monkeypatch):
    page = _show(monkeypatch, items=[{"item": "weather.other"}], show_time_inside_temp=False)

    # only the item button's listener; a weather entity among the items doesn't
    # drive the weather header
    assert page.app.listened == ["weather.other"]
    assert 'bEntity1.txt="icon-weather.other"' in page.cmds
    assert 'tIcon.txt="icon-weather.other"' not in page.cmds


def test_item_button_opens_the_items_popup_like_grid(monkeypatch):
    """Clock item buttons go through execute_item (popup_key / default popups)."""
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}])
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("bEntity1", "item")

    assert [item.get_item_id() for item in executed] == ["light.kitchen"]


def test_a_hotspot_over_a_shortcut_runs_the_same_item(monkeypatch):
    """The hotspot covers the button and its label: its tap runs the slot's item."""
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}, {"item": "switch.fan"}])
    executed = []
    page.execute_item = executed.append

    page.callback_function_component("oEntity2", "item")

    assert [item.get_item_id() for item in executed] == ["switch.fan"]


def test_a_hotspot_follows_its_slot_and_draws_nothing_of_its_own(monkeypatch):
    """A hotspot goes with the shortcut it covers; it has no text, icon or colour."""
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}, {"item": "skip"}])

    assert "vis oEntity1,1" in page.cmds
    assert "vis oEntity2,0" in page.cmds
    assert "vis oEntity3,0" in page.cmds
    written = [command for command in page.cmds if command.startswith("oEntity")]
    assert written == [command for command in written if command.startswith("vis ")], written


def test_item_buttons_follow_their_entities_state(monkeypatch):
    page = _show(monkeypatch, items=[{"item": "light.kitchen"}])

    assert "light.kitchen" in page.app.listened


def test_the_inside_card_shows_nothing_readable_without_a_sensor():
    """A panel whose firmware sensor the registry cannot resolve reads ``--``."""

    class _NoSensorApp(_App):
        def find_entity_id(self, domain, name):
            return None

    page = ClockPage(_NoSensorApp(), {"page_id": 7})
    page.translate = lambda key: "INSIDE"

    assert page._card_texts(Card("inside_temperature")) == (["--°C", "--°"], "INSIDE")


def test_the_inside_card_reads_the_sensor_the_panel_names(monkeypatch):
    """``inside_temp_item`` is the inside card's source; the firmware sensor is the default."""
    page = _show(monkeypatch, inside_temp_item={"item": "sensor.office_temperature"})

    assert page.app.listened == ["sensor.office_temperature"]
    assert "sensor.panel_temperature" not in page.app.listened


def test_first_card_shows_the_configured_weather_temperature(monkeypatch):
    """The first card renders after the weather item is set: never "--°C" on
    the first open, never the previous panel's weather on a later one."""
    monkeypatch.setattr(haui_page, "HAUIItem", lambda app, config, **kwargs: _Item(config))
    page = ClockPage(_App(), {"page_id": 7})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    page.translate = lambda text: text
    page.app.get_timezone = lambda: "UTC"
    panel = _Panel(
        {"item": {"item": "weather.home"}, "show_time_time": False, "show_time_outside_temp": True}
    )

    page.start_panel(panel)
    page.render_panel(panel)

    assert 'tTime.txt="10°C"' in page.cmds
    assert 'tDate.txt="OUTSIDE"' in page.cmds


def test_the_weather_icon_draws_without_a_temperature():
    """The icon is the weather entity's own; the readings are the panel's entries."""

    class _FreezingWeather(_Item):
        def get_item_attr(self, attr, default=None):
            return {"temperature": 0.0}.get(attr, default)

    page = ClockPage(_App(), {"page_id": 7})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    page._weather_item = _FreezingWeather({"item": "weather.home"})
    page._weather_icons_mode = "monochrome"
    for name in ["t_top", "t_icon"]:
        component = getattr(ClockPage.COMPONENTS, name)
        page.set_function_component(component, component.name)

    page.update_main_weather()

    assert 'tIcon.txt="icon-weather.home"' in page.cmds
    assert "vis tIcon,1" in page.cmds


def test_dark_display_keeps_the_clock_current(monkeypatch):
    """With the hub connected the Nextion stays awake at brightness 0 while the
    display is "off", and a wake touch lights the backlight before the hub could
    redraw: time and weather must keep updating so the page is current on wake.
    Only the card-cycle animation pauses."""
    page = _show(monkeypatch)
    page.app.device.device_info = {"display_state": "off"}
    updated = []
    page._render_cycle_card = lambda: updated.append("time")
    page.update_main_weather = lambda: updated.append("weather")

    page.callback_update_time({})
    page.callback_weather("weather.home", "temperature", 10, 11, {})
    page._tick()

    assert updated == ["time", "weather"]
    assert page._card_timer == 0

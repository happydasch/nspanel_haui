"""Cycle cards shared by the clock and weather pages (``CycleCardsMixin``)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import time_machine

from custom_components.nspanel_haui.haui.abstract import haui_page
from custom_components.nspanel_haui.haui.abstract.mixins.cycle_cards_mixin import (
    CARD_OPTIONS,
    CardBox,
)
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.page import weather as weather_module
from custom_components.nspanel_haui.haui.page.clock import ClockPage
from custom_components.nspanel_haui.haui.page.weather import WeatherPage
from custom_components.nspanel_haui.haui.utils.text import TextBox, fit_line

LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"

# Monday, 16 November 2026, 21:41 UTC
_NOW = datetime(2026, 11, 16, 21, 41, tzinfo=UTC)

_ENTITIES = {
    "weather.home": ("sunny", {"temperature": 21.4, "temperature_unit": "°C"}),
    "sensor.co2": ("612", {"unit_of_measurement": "ppm", "friendly_name": "CO2"}),
    "sensor.living": ("21.456", {"unit_of_measurement": "°C", "friendly_name": "Living"}),
    # the panel's own sensor, which the inside card reads when the panel names none
    "sensor.panel_temperature": ("21.4", {"unit_of_measurement": "°C", "friendly_name": "Panel"}),
}


class _Device:
    """The device as the cycle cards see it: one time pattern and one date pattern."""

    is_portrait = False
    # some locales draw a 12-hour clock's marker in lower case
    ampm_lowercase = False

    def __init__(self):
        self.device_info = {}
        self.time_format = "%H:%M"
        self.date_format = "%A, %d %B"

    def get(self, key, default=None):
        return default

    def get_slug(self):
        return "panel"

    def get_time_format(self):
        return self.time_format

    def time_shows_ampm(self):
        return "%p" in self.time_format

    def format_time(self, value=None, *, without_ampm=False):
        pattern = self.time_format.replace("%p", "").strip() if without_ampm else self.time_format
        text = (value or datetime.now(UTC)).strftime(pattern)
        return text.replace("AM", "am").replace("PM", "pm") if self.ampm_lowercase else text

    def format_date(self, value=None):
        return (value or datetime.now(UTC)).strftime(self.date_format)

    def get_locale(self):
        return "en_US"


class _Blinker:
    def refresh(self):
        pass


class _Notification:
    blinker = _Blinker()

    def set_blinker_callback(self, callback):
        pass

    def clear_blinker_callback(self):
        pass


class _State:
    def __init__(self, state):
        self.state = state

    def get_state(self):
        return self.state


class _App:
    def __init__(self, states=None):
        self.device = _Device()
        self.device_config = {}
        self.theme = Theme("dark")
        self.controller = {"notification": _Notification()}
        self.states = states or {}
        self.listened = []
        self.timers = []

    def log(self, msg, **kwargs):
        pass

    def get_timezone(self):
        return "UTC"

    def subscribe_tick(self, period, callback):
        pass

    def unsubscribe_tick(self, period, callback):
        pass

    def run_every(self, callback, start, interval, **kwargs):
        self.timers.append(callback)
        return "tick"

    def cancel_timer(self, handle):
        self.timers.clear()

    def listen_state(self, callback, entity_id, attribute=None, **kwargs):
        self.listened.append((entity_id, attribute, callback))
        return f"handle-{len(self.listened)}"

    def find_entity_id(self, domain, name):
        return "sensor.panel_temperature"

    def get_item(self, entity_id):
        return _State(self.states.get(entity_id))


class _Item:
    def __init__(self, config):
        self.config = config
        self.state, self.attrs = _ENTITIES[config["item"]]

    def get(self, key, default=None):
        return self.config.get(key, default)

    def get_item_type(self):
        return self.config["item"].split(".")[0]

    def get_item_id(self):
        return self.config["item"]

    def has_item(self):
        return True

    def is_internal(self):
        return False

    def is_skip(self):
        return False

    def get_item_attr(self, attr, default=None):
        return self.attrs.get(attr, default)

    def get_value(self):
        return self.config.get("value") or self.state

    def get_reading_unit(self):
        """The unit a reading is drawn with, as ``HAUIItem`` reports it."""
        if self.config.get("value"):
            return ""
        return str(self.attrs.get("unit_of_measurement", ""))

    def get_name(self):
        return self.config.get("name") or self.attrs.get("friendly_name", "")

    def get_icon(self):
        return "icon"

    def get_color(self, *, variant=None):
        return 0


class _Panel:
    def __init__(self, config):
        self.config = config

    def get(self, key, default=None):
        return self.config.get(key, default)


def _show(monkeypatch, cls, app=None, *, theme_colors=False, **config):
    monkeypatch.setattr(haui_page, "HAUIItem", lambda app, config, **kwargs: _Item(config))
    monkeypatch.setattr(weather_module, "HAUIItem", lambda app, config, **kwargs: _Item(config))
    page = cls(app or _App(), {"page_id": cls.DESCRIPTOR.page_id})
    page.cmds = []
    page.send_cmd = page.cmds.append
    if not theme_colors:
        page.get_color = lambda key: 0
    page.translate = lambda text: text
    page.get_locale = lambda: "en_US"
    panel = _Panel(config)
    panel.theme = page.app.theme
    page.panel = panel
    with time_machine.travel(_NOW, tick=False):
        page.start_panel(panel)
        page.render_panel(panel)
    return page


def _show_card(page, kind):
    """Moves to the first card of *kind* and returns what the widgets show."""
    page._current_card_index = [card.kind for card in page._cycle_cards].index(kind)
    with time_machine.travel(_NOW, tick=False):
        page._render_cycle_card()
    return _drawn(page)


def _drawn(page):
    """The text tTime and tDate show: the last one sent (unchanged text is not resent)."""
    texts = {}
    for cmd in page.cmds:
        for widget in ("tTime", "tDate"):
            if cmd.startswith(f'{widget}.txt="'):
                texts[widget] = cmd[len(widget) + 6 : -1]
    return texts.get("tTime"), texts.get("tDate")


_WEATHER = {"item": {"item": "weather.home"}}
# the cards a panel has to turn off to show the time alone
_NO_CARDS = {"show_time_outside_temp": False, "show_time_inside_temp": False}


# fitting


def test_cycle_cards_use_page_theme_text_color(monkeypatch):
    page = _show(monkeypatch, ClockPage, **_WEATHER)

    assert "tTime.pco=0" in page.cmds
    assert "tDate.pco=0" in page.cmds


def _text_colors(page, widget: str) -> set[int]:
    """Every text colour commanded for *widget*."""
    return {
        int(command.split("=", 1)[1])
        for command in page.cmds
        if command.startswith(f"{widget}.pco=")
    }


@pytest.mark.parametrize("cls", [ClockPage, WeatherPage])
def test_both_reading_lines_share_the_theme_text_color(monkeypatch, cls):
    """The top line and the date line draw in one colour: the theme's body text.

    The function components behind them leave the colour alone (their default is the
    header's), so a card render cannot repaint one line and not the other.
    """
    page = _show(
        monkeypatch,
        cls,
        theme_colors=True,
        item={"item": "weather.home"},
        info_items=[{"item": "sensor.co2"}],
        date_items=[{"item": "sensor.living"}],
        show_time_date=True,
    )
    text = page.get_color("text")
    assert text != page.get_color("header_text")
    # a card change redraws both widgets, and the date line's entries with them
    _show_card(page, "date")

    assert _text_colors(page, "tTop") == _text_colors(page, "tDate") == {text}


def test_fit_line_takes_the_first_candidate_that_fits():
    box = TextBox(262, 118, 2, 10)

    assert fit_line(["Mon 16", "16"], 6, box) == "16"
    assert fit_line(["21°C", "21°"], 6, box) == "21°C"


def test_fit_line_cuts_the_last_candidate_visibly():
    assert fit_line(["Living room CO2"], 6, TextBox(262, 118, 2, 10)) == "Livi.."


def test_fit_line_respects_the_stored_length():
    assert fit_line(["0123456789ab", "01"], 0, TextBox(480, 30, 0, 10)) == "01"


@pytest.mark.parametrize("cls", [ClockPage, WeatherPage])
def test_card_boxes_match_the_hmi_layouts(cls):
    """The fitting geometry must follow the HMIs (rerun gen_virtual_layout after changes)."""
    for orientation, boxes in cls.CARD_BOXES.items():
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        page = layout["pages"][str(cls.DESCRIPTOR.page_id)]
        widgets = {c["name"]: c["attrs"] for c in page["components"]}
        assert set(boxes) == {"tTime", "tDate"}
        for name, card_box in boxes.items():
            attrs = widgets[name]
            assert card_box.box == (attrs["w"], attrs["h"], attrs["borderw"], attrs["txt_maxl"])
            assert card_box.font == attrs["font"], name


@pytest.mark.parametrize("cls", [ClockPage, WeatherPage])
def test_reading_line_boxes_match_the_hmi_layouts(cls):
    """The top line is fitted to the widget the HMIs compile."""
    for orientation, box in cls.TOP_LINE.boxes.items():
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        page = layout["pages"][str(cls.DESCRIPTOR.page_id)]
        attrs = next(c["attrs"] for c in page["components"] if c["name"] == "tTop")
        assert box == (attrs["w"], attrs["h"], attrs["borderw"], attrs["txt_maxl"]), "tTop"
        assert cls.TOP_LINE.fonts[orientation] == attrs["font"], "tTop"


def test_the_clocks_second_top_line_matches_the_hmi_layouts():
    """The small line under tTop is fitted to its own widget, font 1."""
    for orientation, box in ClockPage.TOP_SMALL_LINE.boxes.items():
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        page = layout["pages"][str(ClockPage.DESCRIPTOR.page_id)]
        attrs = next(c["attrs"] for c in page["components"] if c["name"] == "tTopSmall")
        assert box == (attrs["w"], attrs["h"], attrs["borderw"], attrs["txt_maxl"]), "tTopSmall"
        assert ClockPage.TOP_SMALL_LINE.fonts[orientation] == attrs["font"], "tTopSmall"


# cards on both pages


def test_both_pages_offer_the_same_card_options():
    for cls in (ClockPage, WeatherPage):
        options = [opt for opt in cls.DESCRIPTOR.options if opt.section == "Cycle cards"]
        assert options == CARD_OPTIONS, cls.__name__


@pytest.mark.parametrize("cls", [ClockPage, WeatherPage])
def test_a_new_panel_cycles_the_time_and_both_temperatures(monkeypatch, cls):
    """A panel reads out of the box: the time, then the outside and the inside temperature."""
    page = _show(monkeypatch, cls, **_WEATHER, show_time_date=True)

    assert [card.kind for card in page._cycle_cards] == [
        "time",
        "date",
        "outside_temperature",
        "inside_temperature",
    ]
    assert page.app.timers == [page._tick]
    assert _drawn(page)[0] == "21:41"


@pytest.mark.parametrize("cls", [ClockPage, WeatherPage])
def test_a_panel_that_turns_the_temperatures_off_shows_the_time_alone(monkeypatch, cls):
    page = _show(monkeypatch, cls, **_WEATHER, **_NO_CARDS)

    assert [card.kind for card in page._cycle_cards] == ["time"]
    assert page.app.timers == []
    assert _drawn(page)[0] == "21:41"


def test_only_the_clock_time_area_takes_taps(monkeypatch):
    """The weather page's tTime sends no touch events: its cards only cycle."""
    clock = _show(monkeypatch, ClockPage, **_WEATHER)
    weather = _show(monkeypatch, WeatherPage, **_WEATHER)

    assert ClockPage.COMPONENTS.t_time.id in clock._callback_map
    assert WeatherPage.COMPONENTS.t_time.id not in weather._callback_map


def test_no_outside_card_without_a_weather_entity(monkeypatch):
    page = _show(monkeypatch, ClockPage, show_time_date=True)

    assert [card.kind for card in page._cycle_cards] == ["time", "date", "inside_temperature"]


def test_a_sensor_gives_the_outside_card_a_page_without_weather(monkeypatch):
    """The outside card reads the sensor the panel named, with or without a weather entity."""
    page = _show(monkeypatch, ClockPage, outside_temp_item={"item": "sensor.living"})

    assert [card.kind for card in page._cycle_cards] == [
        "time",
        "outside_temperature",
        "inside_temperature",
    ]
    assert _show_card(page, "outside_temperature") == ("21°C", "OUTSIDE")


# texts fitted to the widget


def _time_font(page):
    """The font last sent to tTime, or None."""
    fonts = [cmd for cmd in page.cmds if cmd.startswith("tTime.font=")]
    return int(fonts[-1].split("=")[1]) if fonts else None


@pytest.mark.parametrize(
    ("cls", "font", "line"),
    [(ClockPage, 6, "MONDAY, 16 NOVEMBER"), (WeatherPage, 5, "MONDAY, 16 NOVEMB..")],
)
def test_the_date_card_is_fitted_to_its_widget(monkeypatch, cls, font, line):
    """The weekday and day fit the clock's wide tTime; the weather page draws them smaller.

    The line is measured in the capitals it is drawn in, so the weather page's
    narrower widget cuts it with the capitals' own widths.
    """
    page = _show(monkeypatch, cls, **_WEATHER, show_time_date=True)

    assert _show_card(page, "date") == ("Mon 16", line)
    assert _time_font(page) == font


def test_next_card_restores_the_widget_font(monkeypatch):
    page = _show(monkeypatch, WeatherPage, **_WEATHER, show_time_date=True)
    _show_card(page, "date")

    _show_card(page, "time")

    assert _time_font(page) == 6


def test_unchanged_font_is_not_resent(monkeypatch):
    page = _show(monkeypatch, WeatherPage, **_WEATHER)
    assert _time_font(page) == 6
    page.cmds.clear()

    _show_card(page, "outside_temperature")

    assert _time_font(page) is None


def test_twelve_hour_time_drops_am_pm_when_too_wide(monkeypatch):
    app = _App()
    app.device.time_format = "%I:%M %p"
    page = _show(monkeypatch, WeatherPage, app=app, **_WEATHER)

    assert _show_card(page, "time")[0] == "09:41"


def test_a_lowercase_marker_is_kept_below_the_widget_font(monkeypatch):
    """A lower-case marker descends out of font 7's line, where the date line overlaps.

    The clock fits the time in font 6 instead, which holds the marker.
    """
    app = _App()
    app.device.time_format = "%I:%M %p"
    app.device.ampm_lowercase = True
    page = _show(monkeypatch, ClockPage, app=app, **_WEATHER)
    monkeypatch.setitem(page.CARD_BOXES["landscape"], "tTime", CardBox(TextBox(480, 164, 2, 10), 7))

    assert _show_card(page, "time")[0] == "09:41 pm"
    assert _time_font(page) == 6


def test_the_date_line_under_the_card_is_the_one_date_format(monkeypatch):
    """The line takes whatever pattern the device resolves, with no level of its own."""
    app = _App()
    app.device.date_format = "%Y-%m-%d"
    page = _show(monkeypatch, ClockPage, app=app, **_WEATHER)

    assert _show_card(page, "time")[1] == "2026-11-16"


def test_outside_temperature_card(monkeypatch):
    page = _show(monkeypatch, WeatherPage, **_WEATHER)

    assert _show_card(page, "outside_temperature") == ("21°C", "OUTSIDE")


def test_outside_card_reads_the_sensor_the_panel_named(monkeypatch):
    page = _show(monkeypatch, WeatherPage, outside_temp_item={"item": "sensor.living"}, **_WEATHER)

    assert _show_card(page, "outside_temperature") == ("21°C", "OUTSIDE")


def test_a_widget_too_narrow_for_the_unit_drops_it(monkeypatch):
    """A three-digit reading with its unit is drawn whole only where it fits."""
    page = _show(monkeypatch, WeatherPage, **_WEATHER)
    page._weather_item.attrs = {"temperature": 104, "temperature_unit": "°F"}
    page._temp_unit = "°F"
    monkeypatch.setitem(page.CARD_BOXES["landscape"], "tTime", CardBox(TextBox(40, 32, 2, 10), 6))

    assert _show_card(page, "outside_temperature")[0] == "104°"


@pytest.mark.parametrize(
    ("cls", "expected", "name"), [(ClockPage, "21.5°C", "LIVING"), (WeatherPage, "21°C", "LIVING")]
)
def test_entity_card_rounds_before_dropping_the_unit(monkeypatch, cls, expected, name):
    """A value too wide is rounded, then loses its unit; the clock's card shows it whole."""
    page = _show(monkeypatch, cls, card_items=[{"item": "sensor.living"}], **_WEATHER)

    assert _show_card(page, "item") == (expected, name)


def test_entity_card_drops_a_unit_that_does_not_fit(monkeypatch):
    page = _show(monkeypatch, WeatherPage, card_items=[{"item": "sensor.co2"}], **_WEATHER)

    assert _show_card(page, "item") == ("612", "CO2")


def test_entity_card_skips_fonts_without_its_characters(monkeypatch):
    """The big fonts hold Latin-1 only: the "Ę" of a Polish state needs font 4."""
    items = [{"item": "sensor.co2", "value": "zamknięta", "name": "Door"}]
    page = _show(monkeypatch, ClockPage, card_items=items)

    assert _show_card(page, "item") == ("zamknięta", "DOOR")
    assert _time_font(page) == 4


def test_entity_card_value_template_keeps_its_own_format(monkeypatch):
    items = [{"item": "sensor.co2", "value": "Good", "name": "Air"}]
    page = _show(monkeypatch, ClockPage, card_items=items, **_WEATHER)

    assert _show_card(page, "item") == ("Good", "AIR")


def test_the_card_keeps_its_case_and_the_line_under_it_takes_capitals(monkeypatch):
    """The big text is drawn as it is read; the line paired with it stays in capitals.

    The date line's box sits on the big time widget's in both HMIs, so its own text
    is fitted in the capitals it is drawn in.
    """
    items = [{"item": "sensor.co2", "value": "heating", "name": "Living room"}]
    page = _show(monkeypatch, ClockPage, card_items=items, **_WEATHER)

    assert _show_card(page, "item") == ("heating", "LIVING ROOM")


@pytest.mark.parametrize(("value", "font"), [("OPEN", 7), ("open", 6)])
def test_a_lowercase_card_stops_at_the_font_its_tail_fits(monkeypatch, value, font):
    """A lower-case letter's tail reaches out of the largest font's line into the date line.

    Both forms fit the clock's widget in font 7, so only the capitals are drawn in it.
    """
    items = [{"item": "sensor.co2", "value": value, "name": "Door"}]
    page = _show(monkeypatch, ClockPage, card_items=items, **_WEATHER)

    assert _show_card(page, "item") == (value, "DOOR")
    assert _time_font(page) == font


# timing


def test_card_timing_settings(monkeypatch):
    page = _show(
        monkeypatch,
        ClockPage,
        show_time_date=True,
        card_interval=2,
        card_pause=3,
        **_NO_CARDS,
    )
    shown = []
    page._render_cycle_card = lambda: shown.append(page._current_card_index)

    for _ in range(9):
        page._tick()

    # 2 s per card, the first card stays 3 s after a full cycle
    assert shown == [1, 0, 0, 1]


def test_unset_card_timing_uses_the_option_defaults(monkeypatch):
    """The editor unsets a cleared number field."""
    page = _show(monkeypatch, ClockPage, show_time_date=True)

    assert (page._card_interval, page._card_pause) == (5, 15)


# live updates


def test_inside_card_follows_the_panels_own_sensor(monkeypatch):
    app = _App()
    page = _show(monkeypatch, ClockPage, app=app, **_WEATHER)
    assert "sensor.panel_temperature" in [entity for entity, _a, _cb in app.listened]
    assert _show_card(page, "inside_temperature") == ("21°C", "INSIDE")
    callback = next(cb for entity, _a, cb in app.listened if entity == "sensor.panel_temperature")

    page._temp_items["inside_temperature"].state = "23.2"
    callback("sensor.panel_temperature", "state", "21.4", "23.2", {})

    assert _drawn(page) == ("23°C", "INSIDE")


def test_inside_card_reads_the_sensor_the_panel_named(monkeypatch):
    app = _App()
    page = _show(monkeypatch, ClockPage, app=app, inside_temp_item={"item": "sensor.living"})

    assert _show_card(page, "inside_temperature") == ("21°C", "INSIDE")
    # the panel's own sensor feeds nothing now
    assert "sensor.panel_temperature" not in [entity for entity, _a, _cb in app.listened]
    assert "sensor.living" in [entity for entity, _a, _cb in app.listened]


def test_no_inside_listener_when_nothing_shows_it(monkeypatch):
    app = _App()
    _show(monkeypatch, WeatherPage, app=app, show_time_inside_temp=False, **_WEATHER)

    assert "sensor.panel_temperature" not in [entity for entity, _a, _cb in app.listened]


def test_entity_card_follows_its_entity(monkeypatch):
    app = _App()
    page = _show(monkeypatch, WeatherPage, app=app, card_items=[{"item": "sensor.co2"}], **_WEATHER)
    _show_card(page, "item")
    callback = next(cb for entity, _a, cb in app.listened if entity == "sensor.co2")

    page._cycle_cards[page._current_card_index].item.state = "640"
    callback("sensor.co2", "state", "612", "640", {})

    assert _drawn(page) == ("640", "CO2")


def test_entity_change_redraws_only_its_own_card(monkeypatch):
    app = _App()
    items = [{"item": "sensor.co2"}, {"item": "sensor.living"}]
    page = _show(monkeypatch, WeatherPage, app=app, card_items=items, **_WEATHER)
    _show_card(page, "item")  # sensor.co2
    redrawn = []
    page._render_cycle_card = lambda: redrawn.append(page._current_card_index)
    living = next(cb for entity, _a, cb in app.listened if entity == "sensor.living")
    co2 = next(cb for entity, _a, cb in app.listened if entity == "sensor.co2")

    living("sensor.living", "state", "21.456", "22", {})
    co2("sensor.co2", "state", "612", "640", {})

    assert redrawn == [page._current_card_index]


def test_weather_change_redraws_only_a_visible_temperature_card(monkeypatch):
    page = _show(monkeypatch, WeatherPage, **_WEATHER)
    redrawn = []
    page._render_cycle_card = lambda: redrawn.append(page._current_card_index)

    page.callback_weather("weather.home", "temperature", 21.4, 22.0, {})
    page._current_card_index = 1  # outside temperature
    page.callback_weather("weather.home", "temperature", 22.0, 22.5, {})

    assert redrawn == [1]

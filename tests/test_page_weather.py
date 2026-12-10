"""Weather page rendering with incomplete data."""

from datetime import datetime

import pytest

from custom_components.nspanel_haui.haui.mapping.color import (
    WEATHER_COLORS,
    WEATHER_COLORS_LIGHT,
    Theme,
)
from custom_components.nspanel_haui.haui.page.weather import WeatherPage
from custom_components.nspanel_haui.haui.utils.datetime import format_date, format_time
from custom_components.nspanel_haui.haui.utils.icon import parse_icon
from custom_components.nspanel_haui.haui.utils.locale_data import date_default

_ENTITY_ID = "weather.home"


class _Device:
    """The device's formats: the locale's date, and a 24-hour clock."""

    is_portrait = False

    def get(self, key, default=None):
        return {}.get(key, default)

    def get_slug(self):
        return "panel"

    def get_locale(self):
        return "en_US"

    def format_date(self, value=None):
        return format_date(value or datetime.now(), date_default("en_US"), "en_US")

    def format_time(self, value=None, *, without_ampm=False):
        return format_time(value or datetime.now(), "%H:%M")

    def time_shows_ampm(self):
        return False


class _State:
    def __init__(self, state):
        self.state = state

    def get_state(self):
        return self.state


class _App:
    def __init__(
        self,
        forecast=None,
        inside_temp=None,
        temp_entity_id="sensor.panel_temperature",
        defer_off_worker=False,
    ):
        self.device = _Device()
        self.theme = Theme()
        self.controller = {}
        self.forecast = forecast
        self.inside_temp = inside_temp
        self.temp_entity_id = temp_entity_id
        self.defer_off_worker = defer_off_worker
        self.off_worker_jobs = []

    def log(self, msg, **kwargs):
        pass

    def get_timezone(self):
        return "UTC"

    def call_service(self, service, **kwargs):
        return {"result": {"response": {_ENTITY_ID: {"forecast": self.forecast}}}}

    def submit_off_worker(self, fn, *args, on_done=None):
        self.off_worker_jobs.append((fn, args, on_done))
        if not self.defer_off_worker:
            self.run_off_worker_job(-1)

    def run_off_worker_job(self, index):
        fn, args, on_done = self.off_worker_jobs.pop(index)
        try:
            result, error = fn(*args), None
        except Exception as exc:
            result, error = None, exc
        on_done(result, error)

    def find_entity_id(self, domain, name):
        return self.temp_entity_id

    def get_item(self, entity_id):
        assert entity_id == self.temp_entity_id
        return _State(self.inside_temp)


class _WeatherItem:
    def __init__(self, attrs):
        self.attrs = attrs
        self.last_variant = None

    def get_item_id(self):
        return _ENTITY_ID

    def get_item_attr(self, attr, default=None):
        return self.attrs.get(attr, default)

    def get_icon(self):
        return "icon"

    def get_color(self, *, variant=None):
        self.last_variant = variant
        return 0


def _weather_page(app, attrs):
    page = WeatherPage(app, {"page_id": 6})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    page.get_locale = lambda: "en_US"
    page._weather_item = _WeatherItem(attrs)
    for name in ["t_icon", "t_top", "t_time", "t_date"]:
        component = getattr(WeatherPage.COMPONENTS, name)
        page.set_function_component(component, component.name)
    return page


def _forecast(day):
    return {
        "datetime": f"2026-01-0{day}T00:00:00+00:00",
        "condition": "sunny",
        "temperature": 10 + day,
        "templow": day,
    }


def test_a_daily_forecast_labels_its_slots_with_the_weekday():
    """A daily row names its weekday: the only label the narrow widget holds."""
    page = _weather_page(_App(forecast=[_forecast(1)]), {})
    page._forecast_type = "daily"

    page.render_forecast()

    assert 'f1Name.txt="Thu"' in page.cmds


def test_an_hourly_forecast_labels_its_slots_with_the_time():
    """An hourly row is identified by its hour, not by the weekday it falls on."""
    page = _weather_page(_App(forecast=[_forecast(1)]), {})
    page._forecast_type = "hourly"

    page.render_forecast()

    assert 'f1Name.txt="00:00"' in page.cmds


def test_short_forecast_clears_unused_slots():
    page = _weather_page(_App(forecast=[_forecast(1), _forecast(2)]), {})
    page._forecast_type = "daily"

    page.render_forecast()

    assert 'f1Val.txt="11°C"' in page.cmds
    assert 'f2Val.txt="12°C"' in page.cmds
    for idx in (3, 4, 5):
        for name in ("Name", "Icon", "Val", "SubVal"):
            assert f'f{idx}{name}.txt=""' in page.cmds


def test_the_forecast_is_fetched_off_the_worker_and_drawn_when_it_arrives():
    app = _App(forecast=[_forecast(1)], defer_off_worker=True)
    page = _weather_page(app, {})
    page._forecast_type = "daily"

    page.render_forecast()

    assert not [cmd for cmd in page.cmds if cmd.startswith("f1Val")]
    app.run_off_worker_job(0)
    assert 'f1Val.txt="11°C"' in page.cmds


def test_a_forecast_that_arrives_after_a_newer_request_is_dropped():
    app = _App(defer_off_worker=True)
    page = _weather_page(app, {})
    page._forecast_type = "daily"
    page.render_forecast()
    page.render_forecast()

    app.forecast = [_forecast(2)]
    app.run_off_worker_job(1)
    app.forecast = [_forecast(1)]
    app.run_off_worker_job(0)

    assert 'f1Val.txt="12°C"' in page.cmds
    assert 'f1Val.txt="11°C"' not in page.cmds


def test_a_forecast_requested_for_the_previous_panel_is_not_drawn():
    app = _App(defer_off_worker=True)
    page = _weather_page(app, {})
    page._forecast_type = "daily"
    page.render_forecast()

    # the page starts its next panel from its defaults and asks again
    page.prepare()
    page._weather_item = _WeatherItem({})
    page._forecast_type = "daily"
    page.render_forecast()
    app.forecast = [_forecast(1)]
    app.run_off_worker_job(0)

    assert not [cmd for cmd in page.cmds if cmd.startswith("f1Val")]


@pytest.mark.parametrize("failure", ["no response", "malformed response", "service exception"])
@pytest.mark.parametrize("has_previous", [True, False])
def test_forecast_failure_reuses_last_result_or_clears_empty_slots(failure, has_previous):
    previous = [_forecast(1)] if has_previous else None
    app = _App(forecast=previous)
    if failure == "no response":
        app.call_service = lambda _service, **_kwargs: None
    elif failure == "malformed response":
        app.call_service = lambda _service, **_kwargs: {"result": {}}
    else:

        def raise_service_error(_service, **_kwargs):
            raise RuntimeError("temporary weather service failure")

        app.call_service = raise_service_error

    page = _weather_page(app, {})
    page._forecast_type = "daily"
    page._previous_forecast = previous

    page.render_forecast()

    if has_previous:
        assert 'f1Val.txt="11°C"' in page.cmds
        assert 'f1Name.txt="Thu"' in page.cmds
        assert page._previous_forecast is previous
    else:
        for idx in range(1, page.NUM_FORECAST + 1):
            for part in ("Name", "Icon", "Val", "SubVal"):
                assert f'f{idx}{part}.txt=""' in page.cmds
        assert page._previous_forecast is None


class _Panel:
    def __init__(self, config):
        self.config = config

    def get(self, key, default=None):
        return self.config.get(key, default)


class _InfoItem:
    """An info item as the extra line sees it: the icon, name and value it draws."""

    def __init__(self, icon, name, value, skip=False):
        self._icon, self._name, self._value, self._skip = icon, name, value, skip

    def get_icon(self):
        return self._icon

    def get_name(self):
        return self._name

    def get_value(self):
        return self._value

    def get_reading_unit(self):
        """The entries of these tests state their value, so they carry no unit."""
        return ""

    def is_skip(self):
        return self._skip


def test_the_top_line_draws_each_reading_as_icon_and_value():
    """A reading is its icon and its value: no name on the line."""
    icon = parse_icon("mdi:thermometer")
    page = _weather_page(_App(), {})
    page._info_items = [_InfoItem(icon, "Kitchen", "21°C")]

    page.update_main_weather()

    assert f'tTop.txt="{icon}21°C"' in page.cmds
    assert "vis tTop,1" in page.cmds


def test_the_top_line_fits_two_readings():
    """The landscape line holds 200 px: an icon-and-value pair each, two spaces apart."""
    page = _weather_page(_App(), {})
    page._info_items = [
        _InfoItem("\ue2af", "Living room", "21°C"),
        _InfoItem("\ue2b0", "Bath", "45%"),
    ]

    page.update_main_weather()

    assert 'tTop.txt="\ue2af21°C  \ue2b045%"' in page.cmds


def test_the_top_line_is_cut_by_its_width_and_not_by_its_storage():
    """A temperature and a pressure use 184 of the widget's 196 px, and 21 bytes."""
    page = _weather_page(_App(), {})
    page._info_items = [
        _InfoItem("\ue2af", "Outside", "21°C"),
        _InfoItem("\ue2b0", "Pressure", "1013 hPa"),
    ]

    page.update_main_weather()

    assert 'tTop.txt="\ue2af21°C  \ue2b01013 hPa"' in page.cmds


def test_a_top_line_wider_than_the_widget_ends_in_dots():
    """The width stays the limit: a line too long for the box is cut and marked."""
    page = _weather_page(_App(), {})
    page._info_items = [
        _InfoItem("\ue2af", "Wind", "North-west 12 km/h"),
        _InfoItem("\ue2b0", "Gusts", "48 km/h"),
    ]

    page.update_main_weather()

    line = next(command for command in page.cmds if command.startswith("tTop.txt="))
    assert line.endswith('.."')


def test_the_top_line_draws_without_a_weather_entity():
    """The entries belong to the panel, not to the weather entity."""
    page = _weather_page(_App(), {})
    page._weather_item = None
    page._info_items = [_InfoItem("icon", "Kitchen", "21°C")]

    page.update_main_weather()

    assert 'tTop.txt="icon21°C"' in page.cmds
    assert "vis tTop,1" in page.cmds


def test_a_skipped_top_line_entry_reserves_its_place_and_draws_nothing():
    page = _weather_page(_App(), {})
    page._info_items = [_InfoItem("icon", "Kitchen", "21°C", skip=True)]

    page.update_main_weather()

    assert "vis tTop,0" in page.cmds


def test_the_date_line_draws_the_panels_entries_before_the_date():
    """The date line keeps the date last and adds the entries the panel asked for."""
    page = _weather_page(_App(), {})
    page._init_cards()
    page._date_items = [_InfoItem("icon", "Kitchen", "21°C")]

    page._render_cycle_card()

    line = next(command for command in page.cmds if command.startswith("tDate.txt="))
    assert line.endswith(f'  {page.app.device.format_date().upper()}"')
    assert "21°C" in line


def test_the_date_line_is_the_date_alone_without_entries():
    page = _weather_page(_App(), {})
    page._init_cards()

    page._render_cycle_card()

    assert f'tDate.txt="{page.app.device.format_date().upper()}"' in page.cmds


def test_light_background_selects_light_weather_palette():
    page = _weather_page(_App(forecast=[_forecast(1)]), {})
    page.app.theme = Theme("light")
    page._forecast_type = "daily"
    page._weather_icons_mode = "color"
    page._light_background = True
    colors = []
    page._set_component_text_color = lambda component, color: colors.append(color)

    page.render_forecast()

    assert WEATHER_COLORS_LIGHT["sunny"] in colors


def test_light_background_selects_light_palette_for_main_weather_icon():
    page = _weather_page(_App(), {"temperature": 20})
    page._light_background = True

    page.update_main_weather()

    assert page._weather_item.last_variant == "light"
    assert page.app.theme.get_icon_color("weather", "sunny") == WEATHER_COLORS["sunny"]


class _InfoItem:
    """An info entry as the line reads it: its own icon, name and value, or a skip place."""

    def __init__(self, icon="", name="", value="", skip=False):
        self._icon, self._name, self._value, self._skip = icon, name, value, skip

    def get_icon(self):
        return self._icon

    def get_name(self):
        return self._name

    def get_value(self):
        return self._value

    def get_reading_unit(self):
        """The entries of these tests state their value, so they carry no unit."""
        return ""

    def is_skip(self):
        return self._skip


def test_dark_display_keeps_the_weather_page_current():
    """The dark display is awake; see test_dark_display_keeps_the_clock_current."""
    page = _weather_page(_App(), {})
    page.app.device.device_info = {"display_state": "off"}
    page.started = True
    updated = []
    page._render_cycle_card = lambda: updated.append("time card")
    page.update_main_weather = lambda: updated.append("weather")
    page.render_forecast = lambda: None

    page.callback_update_time({})
    page.callback_update_date({})
    page.callback_weather(_ENTITY_ID, "temperature", 10, 11, {})
    page._tick()

    assert updated == ["time card", "time card", "weather"]
    assert page._card_timer == 0

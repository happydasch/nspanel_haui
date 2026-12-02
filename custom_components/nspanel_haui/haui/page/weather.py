from __future__ import annotations

import zoneinfo
from datetime import datetime
from functools import partial
from typing import Any

import dateutil.parser as dp

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..abstract.mixins.cycle_cards_mixin import CARD_OPTIONS, Card, CardBox, CycleCardsMixin
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icon_mapping import WEATHER_MAPPING
from ..mapping.icons import ICO_MESSAGE
from ..utils.datetime import format_date
from ..utils.icon import get_icon, parse_icon
from ..utils.text import TextBox
from ..utils.value import format_number
from .clock_common import (
    background_commands,
    background_option,
    readable_foreground_color,
    release_ticks,
    set_background_mode,
    subscribe_ticks,
)


class WeatherPage(CycleCardsMixin, HAUIPage):
    USE_SYSTEM_COLORS = False
    DESCRIPTOR = PageDescriptor(
        type_key="weather",
        page_name="weather",
        page_id=7,
        label=_("Weather"),
        description=_("Weather display with time, date and forecast."),
        category="backgrounds",
        options=[
            background_option(),
            *CARD_OPTIONS,
            PageOption(
                key="item",
                kind="item",
                domain="weather",
                description=_("Weather entity to display conditions, temperature and forecast."),
                section=_("Weather"),
            ),
            PageOption(
                key="show_weather",
                kind="bool",
                default=True,
                label=_("Show weather"),
                description=_("Show the main weather icon and condition text."),
                section=_("Weather"),
            ),
            PageOption(
                key="show_temp",
                kind="bool",
                default=True,
                label=_("Show temperature"),
                description=_("Show the current temperature value."),
                section=_("Weather"),
            ),
            PageOption(
                key="show_home_temp",
                kind="bool",
                default=False,
                label=_("Show home temperature"),
                description=_("Show internal NSPanel temperature sensor alongside weather data."),
                section=_("Weather"),
            ),
            PageOption(
                key="inside_temp_item",
                kind="item",
                domain="sensor",
                label=_("Inside temperature sensor"),
                description=_("Leave empty to use the NSPanel's internal temperature sensor."),
                section=_("Temperature"),
            ),
            PageOption(
                key="forecast_type",
                kind="select",
                default="",
                label=_("Forecast type"),
                description=_("Show daily or hourly weather forecast on the bottom row."),
                section=_("Weather"),
                choices=[("", _("Off")), ("daily", _("Daily")), ("hourly", _("Hourly"))],
            ),
            PageOption(
                key="weather_icons",
                kind="select",
                default="color",
                label=_("Weather icon color"),
                description=_(
                    "Use condition-based colors or monochrome (text color) for weather icons."
                ),
                choices=[("color", _("Color")), ("monochrome", _("Monochrome"))],
                section=_("Weather"),
            ),
            PageOption(
                key="info_items",
                kind="item_list",
                label=_("Info Items"),
                description=_("Additional sensor entities to display as info panels (max 2)."),
                section=_("Items"),
                max_items=2,
            ),
            PageOption(
                key="show_notifications",
                kind="bool",
                default=True,
                label=_("Show notifications"),
                description=_("Show notification indicator icon on the weather screen."),
                section=_("Notifications"),
            ),
        ],
        icon="mdi:weather-partly-cloudy",
        has_header=False,
    )

    # no header: no function buttons
    COMPONENTS = ComponentRegistry(
        t_time=Component(2, "tTime"),
        t_date=Component(3, "tDate"),
        t_main_icon=Component(4, "tMainIcon"),
        t_main_text=Component(5, "tMainText"),
        t_sub_text=Component(6, "tSubText"),
        d1_ico=Component(7, "d1Icon"),
        d2_ico=Component(8, "d2Icon"),
        d1_val=Component(9, "d1Val"),
        d2_val=Component(10, "d2Val"),
        f1_name=Component(11, "f1Name"),
        f2_name=Component(12, "f2Name"),
        f3_name=Component(13, "f3Name"),
        f4_name=Component(14, "f4Name"),
        f5_name=Component(15, "f5Name"),
        f1_ico=Component(16, "f1Icon"),
        f2_ico=Component(17, "f2Icon"),
        f3_ico=Component(18, "f3Icon"),
        f4_ico=Component(19, "f4Icon"),
        f5_ico=Component(20, "f5Icon"),
        f1_val=Component(21, "f1Val"),
        f2_val=Component(22, "f2Val"),
        f3_val=Component(23, "f3Val"),
        f4_val=Component(24, "f4Val"),
        f5_val=Component(25, "f5Val"),
        f1_subval=Component(26, "f1SubVal"),
        f2_subval=Component(27, "f2SubVal"),
        f3_subval=Component(28, "f3SubVal"),
        f4_subval=Component(29, "f4SubVal"),
        f5_subval=Component(30, "f5SubVal"),
    )

    NUM_FORECAST = 5
    TEMP_PRECISION = 0
    FORECAST_PRECISION = 0
    # tTime and tDate per orientation (w, h, borderw, txt_maxl; font), as in the HMIs
    CARD_BOXES = {
        "landscape": {
            "tTime": CardBox(TextBox(262, 118, 2, 10), 6),
            "tDate": CardBox(TextBox(288, 32, 2, 50), 1),
        },
        "portrait": {
            "tTime": CardBox(TextBox(320, 118, 2, 10), 6),
            "tDate": CardBox(TextBox(320, 32, 2, 50), 1),
        },
    }

    # panel

    def prepare(self) -> None:

        self._show_notifications = True
        self._previous_forecast = None
        # token of the forecast request whose answer may draw
        self._forecast_request: object | None = None
        self._forecast_type = ""
        self._show_weather = True
        self._show_temp = True
        self._show_home_temp = False
        self._temp_unit = "°C"
        self._weather_icons_mode = "color"
        self._light_background = False
        self._weather_item: HAUIItem | None = None
        self._info_items: list[HAUIItem] = []
        self._init_cards()

    def _set_component_text_color(self, component: Component, color: int) -> None:
        self.set_component_text_color(
            component,
            readable_foreground_color(color, self._light_background, self.get_color("text")),
        )

    def page_load_commands(self, panel: HAUIPanel) -> list[str]:
        return [*background_commands(self, panel), *super().page_load_commands(panel)]

    def start_panel(self, panel: HAUIPanel) -> None:
        set_background_mode(self, panel)
        subscribe_ticks(self)
        for component in (self.COMPONENTS.t_time, self.COMPONENTS.t_date):
            self.set_component_text_color(component, self.get_color("text"))
        # Register notification indicator with the shared blinker
        self.app.controller["notification"].set_blinker_callback(self._refresh_notif)
        # weather entity from the panel's item option
        weather_entity_id = self._extract_entity_id(self.option(panel, "item"))
        if weather_entity_id:
            self._weather_item = self._make_item({"item": weather_entity_id})
            self._temp_unit = self._weather_item.get_item_attr("temperature_unit", "°C")
            self.add_item_listener(weather_entity_id, self.callback_weather, "temperature")
            self.add_item_listener(weather_entity_id, self.callback_weather, "pressure")
        else:
            self.app.log("WARNING: No weather entity found in config")

        # Info items (D1/D2) - explicit item_list key
        self._info_items = self._build_items_from_panel(panel, "info_items")
        self.listen_items(self._info_items, self.render_info_panels)

        # setting: show_weather
        self._show_weather = self.option(panel, "show_weather")
        self.set_function_component(
            self.COMPONENTS.t_main_icon,
            self.COMPONENTS.t_main_icon.name,
            visible=self._show_weather,
        )
        # setting: weather_icons
        self._weather_icons_mode = self.option(panel, "weather_icons")
        # setting: show_temp
        self._show_temp = self.option(panel, "show_temp")
        self.set_function_component(
            self.COMPONENTS.t_main_text, self.COMPONENTS.t_main_text.name, visible=self._show_temp
        )
        self.set_function_component(
            self.COMPONENTS.t_sub_text, self.COMPONENTS.t_sub_text.name, visible=self._show_temp
        )
        # setting: show_home_temp
        self._show_home_temp = self.option(panel, "show_home_temp")
        # setting: forecast
        self._forecast_type = self.option(panel, "forecast_type")
        if self._forecast_type:
            self._render_forecast()
        # cycle cards in the time area; tTime sends no touch events
        self._start_cards(panel, has_weather=bool(weather_entity_id))
        # notification shares t_main_icon
        self._show_notifications = self.option(panel, "show_notifications")

    def render_panel(self, panel: HAUIPanel) -> None:
        # main weather entity first: the temperature cards read its unit
        self.render_main_weather()
        self._render_cards()
        # info panels (D1/D2)
        self.render_info_panels()
        # forecast
        self.render_forecast()
        # notifications
        self.app.controller["notification"].blinker.refresh()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # drop a forecast still on its way
        self._forecast_request = None
        self._stop_cards()
        release_ticks(self)
        # Unregister the blinker so a closed page is not refreshed.
        self.app.controller["notification"].clear_blinker_callback()

    # misc

    def _render_forecast(self) -> None:
        for i in range(self.NUM_FORECAST):
            idx = i + 1
            name = getattr(self.COMPONENTS, f"f{idx}_name")
            ico = getattr(self.COMPONENTS, f"f{idx}_ico")
            val = getattr(self.COMPONENTS, f"f{idx}_val")
            subval = getattr(self.COMPONENTS, f"f{idx}_subval")
            self.show_component(name)
            self.show_component(ico)
            self.show_component(val)
            self.show_component(subval)

    def render_main_weather(self) -> None:
        if self._weather_item is not None:
            self._temp_unit = self._weather_item.get_item_attr("temperature_unit", "°C")
        self.update_main_weather()

    def entity_map_components(self) -> list[tuple[Component, HAUIItem]]:
        return [
            (getattr(self.COMPONENTS, f"d{idx}_{part}"), item)
            for idx, item in enumerate(self._info_items, start=1)
            for part in ("ico", "val")
        ]

    def render_info_panels(self) -> None:
        for i, item in enumerate(self._info_items, start=1):
            self.update_info(i, item)

    def render_forecast(self) -> None:
        if not self._forecast_type or self._weather_item is None:
            return
        weather_id = self._weather_item.get_item_id()
        if not weather_id:
            self.log("Weather forecast skipped: no entity ID", level="DEBUG")
            return
        # A weather integration may answer get_forecasts from the network, so
        # the call runs off the worker; only the newest answer is drawn.
        self._forecast_request = request = object()
        self.app.submit_off_worker(
            partial(
                self.app.call_service,
                "weather/get_forecasts",
                return_response=True,
                target={"entity_id": weather_id},
                service_data={"type": self._forecast_type},
            ),
            on_done=partial(self._apply_forecast, request, weather_id, self._forecast_type),
        )

    def _apply_forecast(
        self,
        request: object,
        weather_id: str,
        forecast_type: str,
        result: Any,
        error: BaseException | None,
    ) -> None:
        if request is not self._forecast_request:
            return
        forecast = self._previous_forecast
        if error is not None:
            self.log(
                f"Weather forecast service call failed for '{forecast_type}'",
                level="WARNING",
                exc_info=error,
            )
        elif result is None:
            self.log(
                f"Weather forecast service returned no result for '{forecast_type}'",
                level="WARNING",
            )
        else:
            try:
                forecast = result["result"]["response"][weather_id]["forecast"]
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                self.log(
                    f"Weather forecast extract failed for '{forecast_type}': {exc}",
                    level="WARNING",
                )
        with self.rec_cmd:
            for i in range(self.NUM_FORECAST):
                if forecast is not None and i < len(forecast):
                    self.update_forecast(i, forecast[i])
                else:
                    self.clear_forecast(i)
        if forecast is not None:
            self._previous_forecast = forecast

    def update_main_weather(self) -> None:
        if self._weather_item is None:
            return

        # set up main weather details
        icon = self._weather_item.get_icon()
        color = readable_foreground_color(
            self._weather_item.get_color(variant="light" if self._light_background else "dark"),
            self._light_background,
            self.get_color("text"),
        )
        try:
            temp_outside_str = self._weather_item.get_item_attr("temperature", "")
            # compare against empty values: 0 °C is falsy but a real temperature
            temp_outside = (
                None
                if temp_outside_str in (None, "")
                else round(float(temp_outside_str), self.TEMP_PRECISION)
            )
        except ValueError, TypeError:
            temp_outside = None
        msg = ""
        if self._show_home_temp:
            inside_temp_id = self.get_inside_temp_entity_id(self.panel)
            temp_inside_state = (
                self.app.get_item(inside_temp_id).get_state()
                if inside_temp_id is not None
                else None
            )
            if temp_inside_state not in (None, "", "unavailable", "unknown"):
                try:
                    temp_inside: float | int | None = round(
                        float(temp_inside_state), self.TEMP_PRECISION
                    )
                except ValueError, TypeError:
                    temp_inside = None
                if temp_inside is not None:
                    if not self.TEMP_PRECISION:
                        temp_inside = int(temp_inside)
                    msg = f"{parse_icon('mdi:home-thermometer')}{temp_inside}{self._temp_unit}  "
        if temp_outside is not None:
            if not self.TEMP_PRECISION:
                temp_outside = int(temp_outside)
            msg = f"{msg}{parse_icon('mdi:thermometer')}{temp_outside}{self._temp_unit}"
        msg_sub = ""
        if temp_outside is not None:
            msg_sub = self._weather_item.get_item_attr("pressure", "")
            if msg_sub:
                pressure_unit = self._weather_item.get_item_attr("pressure_unit")
                msg_sub = f"{format_number(msg_sub)}{pressure_unit}"
        # Hide the text only when empty; the weather icon stays visible.
        has_text = bool(msg or msg_sub)
        self.update_function_component(
            self.COMPONENTS.t_main_icon.name,
            icon=icon,
            color=None if self._weather_icons_mode == "monochrome" else color,
            visible=self._show_weather,
        )
        self.update_function_component(
            self.COMPONENTS.t_main_text.name, text=msg, visible=self._show_temp and has_text
        )
        self.update_function_component(
            self.COMPONENTS.t_sub_text.name, text=msg_sub, visible=self._show_temp and has_text
        )

    def update_forecast(self, idx: int, data: dict) -> None:
        if idx < 0 or idx > self.NUM_FORECAST:
            self.log("Weather Forecast index outside bounds")
            return
        if data is None:
            self.log(f"No weather forecast for index {idx}")
            return
        forecast_idx = idx + 1
        forecast_temp = round(float(data.get("temperature", 20)), self.FORECAST_PRECISION)
        forecast_mintemp = round(float(data.get("templow", 0)), self.FORECAST_PRECISION)
        if not self.FORECAST_PRECISION:
            forecast_temp = int(forecast_temp)
            forecast_mintemp = int(forecast_mintemp)

        forecast_name = getattr(self.COMPONENTS, f"f{forecast_idx}_name")
        forecast_icon = getattr(self.COMPONENTS, f"f{forecast_idx}_ico")
        forecast_val = getattr(self.COMPONENTS, f"f{forecast_idx}_val")
        forecast_subval = getattr(self.COMPONENTS, f"f{forecast_idx}_subval")
        fdate = dp.parse(data["datetime"])
        if fdate.tzinfo is not None:
            # A stored forecast time is shown in Home Assistant's time zone, like
            # every other timestamp the panels draw.
            fdate = fdate.astimezone(zoneinfo.ZoneInfo(self.app.get_timezone()))
        # An hourly row is labelled with its time; a daily row with its weekday,
        # the only form that fits the narrow label widget.
        if self._forecast_type == "hourly":
            name = self.app.device.format_time(fdate)
        else:
            name = format_date(fdate, "%a", self.get_locale())
        condition = data.get("condition", "")
        icon = WEATHER_MAPPING.get(condition, "")
        icon = get_icon(icon) or ""

        variant = "light" if self._light_background else "dark"
        color = self.get_icon_color("weather", condition.replace("-", "_"), variant)
        if color is None:
            color = self.get_icon_color("weather", "default", variant)
        if color is None:
            raise KeyError("weather icon palette has no default color")
        if self._weather_icons_mode == "monochrome":
            color = self.get_color("component_text")
        self._set_component_text_color(forecast_icon, color)
        for component in (forecast_name, forecast_val, forecast_subval):
            self._set_component_text_color(component, self.get_color("component_text"))
        self.set_component_text(forecast_name, name)
        self.set_component_text(forecast_icon, icon)
        self.set_component_text(forecast_val, f"{forecast_temp}{self._temp_unit}")
        self.set_component_text(forecast_subval, f"{forecast_mintemp}{self._temp_unit}")

    def clear_forecast(self, idx: int) -> None:
        """Blank a forecast slot the weather entity has no entry for."""
        forecast_idx = idx + 1
        for part in ("name", "ico", "val", "subval"):
            self.set_component_text(getattr(self.COMPONENTS, f"f{forecast_idx}_{part}"), "")

    def update_info(self, idx: int, haui_item: HAUIItem) -> None:
        if idx < 1 or idx > 2:
            self.log(f"Weather Info uses index 1-2, got {idx}")
            return
        info_icon = getattr(self.COMPONENTS, f"d{idx}_ico")
        info_val = getattr(self.COMPONENTS, f"d{idx}_val")
        self._set_component_text_color(
            info_icon,
            haui_item.get_color(variant="light" if self._light_background else "dark"),
        )
        self._set_component_text_color(info_val, self.get_color("component_text"))
        self.set_component_text(info_icon, haui_item.get_icon())
        self.set_component_text(info_val, haui_item.get_value())

    def _refresh_notif(self) -> None:
        if not self._show_notifications:
            return
        notification = self.app.controller["notification"]
        notif_blinker = notification.blinker
        if notif_blinker.new_notifications:
            # Blink the bell for new notifications
            show_bell = datetime.now().second % 2 == 0
            color = self.get_color("component_accent")
        else:
            # Static bell if there are queued notifications
            show_bell = notification.has_notifications()
            color = self.get_color("component_text")

        if show_bell:
            self.update_function_component(
                self.COMPONENTS.t_main_icon.name,
                icon=ICO_MESSAGE,
                color=color,
                visible=True,
            )
        else:
            # Restore the weather icon
            self.update_main_weather()

    # callback

    def callback_update_time(self, cb_args: Any) -> None:
        if not self.started:
            return
        with self.rec_cmd:
            self._refresh_card(Card("time"))

    def callback_update_date(self, cb_args: Any) -> None:
        if not self.started:
            return
        # the time card shows the date below the time
        with self.rec_cmd:
            self._refresh_card(Card("time"), Card("date"))

    def callback_weather(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: dict[str, Any]
    ) -> None:
        with self.rec_cmd:
            self.update_main_weather()
            self._refresh_card(Card("outside_temperature"))
            self.render_info_panels()
            self.render_forecast()

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        notification = self.app.controller["notification"]
        if fnc_id == self.COMPONENTS.t_main_icon.name and notification.has_notifications():
            notification.open_notifications()

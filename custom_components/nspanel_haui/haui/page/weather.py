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
from ..abstract.mixins.cycle_cards_mixin import (
    CARD_OPTIONS,
    Card,
    CardBox,
    CycleCardsMixin,
)
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icon_mapping import WEATHER_MAPPING
from ..mapping.icons import ICO_MESSAGE
from ..utils.datetime import format_date
from ..utils.icon import get_icon
from ..utils.text import TextBox
from .clock_common import (
    LineBox,
    background_commands,
    background_day_night_option,
    background_option,
    background_season_option,
    date_line,
    entry_line,
    entry_option,
    readable_foreground_color,
    release_ticks,
    set_background_mode,
    subscribe_ticks,
)


class WeatherPage(CycleCardsMixin, HAUIPage):
    USE_SYSTEM_COLORS = False
    ICON_COMPONENT = "t_icon"
    DESCRIPTOR = PageDescriptor(
        type_key="weather",
        page_name="weather",
        page_id=7,
        label=_("Weather"),
        description=_("Weather display with time, date and forecast."),
        category="backgrounds",
        options=[
            background_option(),
            background_season_option(),
            background_day_night_option(),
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
            entry_option(
                "info_items",
                _("Top line"),
                _("Up to 2 entries on the line beside the weather icon, each an icon and a value."),
            ),
            entry_option(
                "date_items",
                _("Date line"),
                _("Up to 2 entries before the date, each an icon and a value."),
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
        has_nav_buttons=False,
    )

    # no header: no function buttons
    COMPONENTS = ComponentRegistry(
        t_time=Component(2, "tTime"),
        t_date=Component(3, "tDate"),
        t_icon=Component(4, "tIcon"),
        t_top=Component(5, "tTop"),
        f1_name=Component(6, "f1Name"),
        f2_name=Component(7, "f2Name"),
        f3_name=Component(8, "f3Name"),
        f4_name=Component(9, "f4Name"),
        f5_name=Component(10, "f5Name"),
        f1_ico=Component(11, "f1Icon"),
        f2_ico=Component(12, "f2Icon"),
        f3_ico=Component(13, "f3Icon"),
        f4_ico=Component(14, "f4Icon"),
        f5_ico=Component(15, "f5Icon"),
        f1_val=Component(16, "f1Val"),
        f2_val=Component(17, "f2Val"),
        f3_val=Component(18, "f3Val"),
        f4_val=Component(19, "f4Val"),
        f5_val=Component(20, "f5Val"),
        f1_subval=Component(21, "f1SubVal"),
        f2_subval=Component(22, "f2SubVal"),
        f3_subval=Component(23, "f3SubVal"),
        f4_subval=Component(24, "f4SubVal"),
        f5_subval=Component(25, "f5SubVal"),
    )

    NUM_FORECAST = 5
    TEMP_PRECISION = 0
    FORECAST_PRECISION = 0
    # tTime and tDate per orientation (w, h, borderw, txt_maxl; font), as in the HMIs
    CARD_BOXES = {
        "landscape": {
            "tTime": CardBox(TextBox(300, 128, 2, 10), 6),
            "tDate": CardBox(TextBox(220, 32, 2, 50), 1),
        },
        "portrait": {
            "tTime": CardBox(TextBox(320, 118, 2, 10), 6),
            "tDate": CardBox(TextBox(320, 32, 2, 50), 1),
        },
    }

    # tTop holds the panel's own entries beside the weather icon: font 1 in the landscape
    # project over 196 px, the larger font 2 in the portrait one over 206 px, as the HMIs
    # define it. Both boxes store 40 bytes, so a line is cut by the width it shows in, never
    # by its storage: the landscape box draws a temperature and a pressure
    # (``\ue2af21°C  \ue2b01013 hPa``) in 184 px and 21 bytes.
    TOP_LINE = LineBox(
        {"landscape": 1, "portrait": 2},
        {
            "landscape": TextBox(200, 32, 2, 40),
            "portrait": TextBox(210, 48, 2, 40),
        },
    )

    # panel

    def prepare(self) -> None:

        self._show_notifications = True
        self._previous_forecast = None
        # token of the forecast request whose answer may draw
        self._forecast_request: object | None = None
        self._forecast_type = ""
        self._show_weather = True
        self._temp_unit = "°C"
        self._weather_icons_mode = "color"
        self._light_background = False
        self._weather_item: HAUIItem | None = None
        self._info_items: list[HAUIItem] = []
        self._date_items: list[HAUIItem] = []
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
        # Every reading on the page shares one colour: the theme's body text, painted
        # before any of their text so their first frame is already in it.
        for component in (self.COMPONENTS.t_time, self.COMPONENTS.t_date, self.COMPONENTS.t_top):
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

        # setting: show_weather
        self._show_weather = self.option(panel, "show_weather")
        self.set_function_component(
            self.COMPONENTS.t_icon,
            self.COMPONENTS.t_icon.name,
            visible=self._show_weather,
        )
        # setting: weather_icons
        self._weather_icons_mode = self.option(panel, "weather_icons")
        # The two reading lines: the entries beside the weather icon, and the ones after
        # the date. Both are painted in the theme's body text colour above, which the
        # function component must not overwrite with its own default colour.
        self.set_function_component(
            self.COMPONENTS.t_top,
            self.COMPONENTS.t_top.name,
            visible=False,
            no_color=True,
        )
        self._info_items = self._build_items_from_panel(panel, "info_items")
        self.listen_items(self._info_items, self.render_top_line)
        self._date_items = self._build_items_from_panel(panel, "date_items")
        self.listen_items(self._date_items, self._render_cycle_card)
        # setting: forecast
        self._forecast_type = self.option(panel, "forecast_type")
        if self._forecast_type:
            self._render_forecast()
        # cycle cards in the time area; tTime sends no touch events
        self._start_cards(panel, has_weather=bool(weather_entity_id))
        # notification shares t_icon
        self._show_notifications = self.option(panel, "show_notifications")

    def render_panel(self, panel: HAUIPanel) -> None:
        # main weather entity first: the temperature cards read its unit
        self.render_main_weather()
        self._render_cards()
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
        # The top line belongs to the panel, not to the weather entity: its entries draw
        # with or without one.
        self.render_top_line()
        if self._weather_item is None:
            self.update_function_component(self.COMPONENTS.t_icon.name, visible=False)
            return

        # set up main weather details
        icon = self._weather_item.get_icon()
        color = readable_foreground_color(
            self._weather_item.get_color(variant="light" if self._light_background else "dark"),
            self._light_background,
            self.get_color("text"),
        )
        # The weather icon stays visible; the entries beside it draw their own line.
        self.update_function_component(
            self.COMPONENTS.t_icon.name,
            icon=icon,
            color=None if self._weather_icons_mode == "monochrome" else color,
            visible=self._show_weather,
        )

    def render_top_line(self) -> None:
        """Draw the panel's entries on the line beside the weather icon."""
        text = entry_line(self, self.TOP_LINE, self._info_items)
        self.update_function_component(self.COMPONENTS.t_top.name, text=text, visible=bool(text))

    def _sub_line(self, text: str, card_box: CardBox) -> str:
        """The date line: the panel's date entries, then the card's own text."""
        return date_line(self, text, card_box, self._date_items)

    def entity_map_components(self) -> list[tuple[Component, HAUIItem]]:
        """The entries of both reading lines and the widgets that show them."""
        return [
            *((self.COMPONENTS.t_top, item) for item in self._info_items),
            *((self.COMPONENTS.t_date, item) for item in self._date_items),
        ]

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
                self.COMPONENTS.t_icon.name,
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
            self.render_forecast()

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        notification = self.app.controller["notification"]
        if fnc_id == self.COMPONENTS.t_icon.name and notification.has_notifications():
            notification.open_notifications()

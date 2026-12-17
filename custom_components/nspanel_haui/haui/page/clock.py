from __future__ import annotations

from datetime import datetime
from typing import Any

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
from ..abstract.mixins.entity_bar_mixin import draw_entity_label
from ..mapping.background import background_fill
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_MESSAGE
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


class ClockPage(CycleCardsMixin, HAUIPage):
    USE_SYSTEM_COLORS = False
    DESCRIPTOR = PageDescriptor(
        type_key="clock",
        page_name="clock",
        page_id=8,
        label=_("Clock"),
        description=_("Digital clock with date and notification indicator."),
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
                description=_("Weather entity to display its icon and temperature."),
                section=_("Weather"),
            ),
            PageOption(
                key="show_weather",
                kind="bool",
                default=True,
                label=_("Show weather"),
                description=_("Show the weather icon on the clock screen."),
                section=_("Weather"),
            ),
            PageOption(
                key="weather_icons",
                kind="select",
                default="color",
                label=_("Weather icon color"),
                description=_("Use condition-based colors or monochrome for the weather icon."),
                choices=[("color", _("Color")), ("monochrome", _("Monochrome"))],
                section=_("Weather"),
            ),
            PageOption(
                key="items",
                kind="item_list",
                max_items=6,
                label=_("Items"),
                description=_("Items to display at the bottom (6 max)."),
                section=_("Items"),
            ),
            PageOption(
                key="icon_background",
                kind="bool",
                default=True,
                label=_("Icon background"),
                description=_("Draw a plate behind the shortcut icons, so they stand out."),
                section=_("Items"),
            ),
            entry_option(
                "info_items",
                _("Top line"),
                _("Up to 2 entries on the line above the date, each an icon and a value."),
            ),
            entry_option(
                "small_items",
                _("Small line"),
                _("Up to 2 entries on the small line under it, each an icon and a value."),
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
                description=_("Show notification indicator when there are pending notifications."),
                section=_("Notifications"),
            ),
        ],
        icon="mdi:clock-outline",
        has_nav_buttons=False,
    )

    # no header: no function buttons
    COMPONENTS = ComponentRegistry(
        t_time=Component(2, "tTime"),
        t_date=Component(3, "tDate"),
        t_icon=Component(4, "tIcon"),
        t_top=Component(5, "tTop"),
        # the second reading line, in font 1 under tTop
        t_top_small=Component(6, "tTopSmall"),
        # the plate behind the shortcut row, a plain fill the page shows with its icons
        t_back=Component(7, "tBack"),
        btn_entity_1=Component(8, "bEntity1"),
        btn_entity_2=Component(9, "bEntity2"),
        btn_entity_3=Component(10, "bEntity3"),
        btn_entity_4=Component(11, "bEntity4"),
        btn_entity_5=Component(12, "bEntity5"),
        btn_entity_6=Component(13, "bEntity6"),
        # the reading under each button, in the same order
        t_entity_1=Component(14, "tEntity1"),
        t_entity_2=Component(15, "tEntity2"),
        t_entity_3=Component(16, "tEntity3"),
        t_entity_4=Component(17, "tEntity4"),
        t_entity_5=Component(18, "tEntity5"),
        t_entity_6=Component(19, "tEntity6"),
        # the hotspot over each button and its label: the display reports it as the tap
        ovl_entity_1=Component(20, "oEntity1"),
        ovl_entity_2=Component(21, "oEntity2"),
        ovl_entity_3=Component(22, "oEntity3"),
        ovl_entity_4=Component(23, "oEntity4"),
        ovl_entity_5=Component(24, "oEntity5"),
        ovl_entity_6=Component(25, "oEntity6"),
    )

    # The weather icon the cycle cards refresh once their text is drawn.
    ICON_COMPONENT = "t_icon"
    # The clock's two reading lines sit at the page's left edge, one under the other:
    # tTop holds the panel's entries in font 2 and tTopSmall its own in font 1, as both
    # HMIs define them.
    TOP_LINE = LineBox(
        {"landscape": 2, "portrait": 2},
        {
            "landscape": TextBox(340, 48, 2, 40),
            "portrait": TextBox(210, 48, 2, 40),
        },
    )
    TOP_SMALL_LINE = LineBox(
        {"landscape": 1, "portrait": 1},
        {
            "landscape": TextBox(340, 32, 2, 40),
            "portrait": TextBox(210, 32, 2, 40),
        },
    )

    NUM_ENTITIES = 6
    TEMP_PRECISION = 0
    # tTime and tDate per orientation (w, h, borderw, txt_maxl; font), as in the HMIs
    CARD_BOXES = {
        "landscape": {
            "tTime": CardBox(TextBox(430, 140, 2, 10), 7),
            "tDate": CardBox(TextBox(430, 32, 2, 40), 1),
        },
        "portrait": {
            "tTime": CardBox(TextBox(320, 118, 2, 10), 6),
            "tDate": CardBox(TextBox(320, 32, 2, 40), 1),
        },
    }

    # panel
    def prepare(self) -> None:
        self._show_notifications = True
        self._show_weather = True
        self._show_icon_background = True
        self._temp_unit = "°C"
        self._weather_icons_mode = "color"
        self._light_background = False
        self._weather_item: HAUIItem | None = None
        self._items: list[HAUIItem] = []
        self._info_items: list[HAUIItem] = []
        self._small_items: list[HAUIItem] = []
        self._date_items: list[HAUIItem] = []
        self._init_cards()

    def page_load_commands(self, panel: HAUIPanel) -> list[str]:
        return [*background_commands(self, panel), *super().page_load_commands(panel)]

    def start_panel(self, panel: HAUIPanel) -> None:
        set_background_mode(self, panel)
        subscribe_ticks(self)
        # Every reading on the page shares one colour: the theme's body text, painted
        # before any of their text so their first frame is already in it.
        for component in (
            self.COMPONENTS.t_time,
            self.COMPONENTS.t_date,
            self.COMPONENTS.t_top,
            self.COMPONENTS.t_top_small,
        ):
            self.set_component_text_color(component, self.get_color("text"))
        # weather item listeners
        weather_item = self._get_weather_item(panel)
        if weather_item is not None:
            self.add_item_listener(weather_item.get_item_id(), self.callback_weather, "temperature")
            self.add_item_listener(weather_item.get_item_id(), self.callback_weather, "pressure")
        # item buttons follow their entities' state
        self.listen_items(
            self._build_items_from_panel(panel, "items"), lambda: self.update_items(self._items)
        )
        # Register notification indicator with the shared blinker
        self.app.controller["notification"].set_blinker_callback(self._refresh_notif)
        # setting: show_weather
        self._show_weather = self.option(panel, "show_weather")
        self.set_function_component(
            self.COMPONENTS.t_icon,
            self.COMPONENTS.t_icon.name,
            visible=self._show_weather,
        )
        # setting: weather_icons
        self._weather_icons_mode = self.option(panel, "weather_icons")
        self._start_cards(panel, has_weather=weather_item is not None)
        # Tap-to-advance on the big time area
        self.on_release(
            {self.COMPONENTS.t_time: self._advance_card},
        )
        # The reading lines: tTop's entries, tTopSmall's own under them, and the entries
        # after the date. All are painted in the theme's body text colour above, which the
        # function component must not overwrite with its own default colour.
        for component in (self.COMPONENTS.t_top, self.COMPONENTS.t_top_small):
            self.set_function_component(
                component,
                component.name,
                visible=False,
                no_color=True,
            )
        self._info_items = self._build_items_from_panel(panel, "info_items")
        self.listen_items(self._info_items, self.render_top_line)
        self._small_items = self._build_items_from_panel(panel, "small_items")
        self.listen_items(self._small_items, self.render_small_line)
        self._date_items = self._build_items_from_panel(panel, "date_items")
        self.listen_items(self._date_items, self._render_cycle_card)
        # notification (shares t_icon with the weather icon)
        self._show_notifications = self.option(panel, "show_notifications")
        # setting: icon_background. The plate sits under the shortcut row, so it takes the
        # picture's tone like the buttons and starts hidden: it appears with the first
        # shortcut, not on a panel that shows none.
        self._show_icon_background = self.option(panel, "icon_background")
        self.set_component_back_color(
            self.COMPONENTS.t_back, background_fill(self._background_variant)
        )
        self.hide_component(self.COMPONENTS.t_back)
        # Pre-register the item buttons so config_panel wires their callbacks;
        # update_items() sets their state. The page's ground is a picture, so the
        # buttons take that picture's own tone instead of a card's: a card would
        # read as a switch, and a picture has no transparent fill to fall back on.
        # The labels under them cover part of a button, so they take the same tone.
        for i in range(self.NUM_ENTITIES):
            component = getattr(self.COMPONENTS, f"btn_entity_{i + 1}")
            self.set_component_back_color(component, background_fill(self._background_variant))
            self.set_component_back_color_pressed(component, self.get_color("component_pressed"))
            self.set_function_component(component, component.name, "item", visible=False)
            label = getattr(self.COMPONENTS, f"t_entity_{i + 1}")
            self.set_component_back_color(label, background_fill(self._background_variant))
            # The hotspot over the button and its label is the tap the display reports:
            # it has no look of its own, so it carries the item and nothing else.
            overlay = getattr(self.COMPONENTS, f"ovl_entity_{i + 1}")
            self.set_function_component(overlay, overlay.name, "item", visible=False, no_color=True)

    def render_panel(self, panel: HAUIPanel) -> None:
        # weather header first: the temperature cards read its item
        self.set_weather_item(self._get_weather_item(panel))
        self._render_cards()
        # item buttons
        self.update_items(self._build_items_from_panel(panel, "items"))
        # notifications
        self.app.controller["notification"].blinker.refresh()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        self._stop_cards()
        release_ticks(self)

    # misc

    def update_main_weather(self) -> None:
        # The reading lines belong to the panel, not to the weather entity: their entries
        # draw with or without one.
        self.render_top_line()
        self.render_small_line()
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
        self.update_function_component(
            self.COMPONENTS.t_icon.name,
            icon=icon,
            color=None if self._weather_icons_mode == "monochrome" else color,
            visible=self._show_weather,
        )

    def render_top_line(self) -> None:
        """Draw the panel's entries on the line above the date."""
        text = entry_line(self, self.TOP_LINE, self._info_items)
        self.update_function_component(self.COMPONENTS.t_top.name, text=text, visible=bool(text))

    def render_small_line(self) -> None:
        """Draw the panel's entries of the small line under it."""
        text = entry_line(self, self.TOP_SMALL_LINE, self._small_items)
        self.update_function_component(
            self.COMPONENTS.t_top_small.name, text=text, visible=bool(text)
        )

    def _sub_line(self, text: str, card_box: CardBox) -> str:
        """The date line: the panel's date entries, then the card's own text."""
        return date_line(self, text, card_box, self._date_items)

    def entity_map_components(self) -> list[tuple[Component, HAUIItem]]:
        """The entries of every reading line and the widgets that show them."""
        return [
            *((self.COMPONENTS.t_top, item) for item in self._info_items),
            *((self.COMPONENTS.t_top_small, item) for item in self._small_items),
            *((self.COMPONENTS.t_date, item) for item in self._date_items),
        ]

    def _get_weather_item(self, panel: HAUIPanel) -> HAUIItem | None:
        return next(
            (
                item
                for item in self._build_items_from_panel(panel, "item")
                if item.get_item_type() == "weather" and item.has_item()
            ),
            None,
        )

    def set_weather_item(self, item: HAUIItem | None) -> None:
        self._weather_item = item
        if item is not None:
            self._temp_unit = item.get_item_attr("temperature_unit", "°C")
        self.update_main_weather()

    def update_items(self, items: list[HAUIItem]) -> None:
        self._items = items
        # item buttons
        total_items = len(self._items)
        shown = False
        for i in range(self.NUM_ENTITIES):
            visible = False
            icon = ""
            color = self.get_color("text")
            item: HAUIItem | None = None
            if i < total_items:
                item = self._items[i]
                icon = item.get_icon()
                color = readable_foreground_color(
                    item.get_color(variant="light" if self._light_background else "dark"),
                    self._light_background,
                    self.get_color("text"),
                )
                # A skip entry reserves its button and draws nothing.
                visible = not item.is_skip()
            component = getattr(self.COMPONENTS, f"btn_entity_{i + 1}")
            self.set_function_component(
                component,
                component.name,
                "item",
                item=item if visible else None,
                icon=icon,
                color=color,
                visible=visible,
            )
            self.update_function_component(component.name)
            # The label under the icon carries the item's own reading, in the icon's
            # colour: the page is a picture, so nothing else paints these.
            label = getattr(self.COMPONENTS, f"t_entity_{i + 1}")
            draw_entity_label(self, label, item if visible else None, color)
            # The hotspot goes with its slot and holds the same item, so a tap on the
            # label under the button runs it too.
            overlay = getattr(self.COMPONENTS, f"ovl_entity_{i + 1}")
            self.set_function_component(
                overlay,
                overlay.name,
                "item",
                item=item if visible else None,
                visible=visible,
                no_color=True,
            )
            self.update_function_component(overlay.name)
            shown = shown or visible
        # The plate is shown as soon as one shortcut icon is, and goes with the last one:
        # a panel with nothing on the row keeps the picture bare.
        if self._show_icon_background and shown:
            self.show_component(self.COMPONENTS.t_back)
        else:
            self.hide_component(self.COMPONENTS.t_back)

    def _refresh_notif(self) -> None:
        """Show the notification bell on t_icon, or fall back to the weather icon."""
        if not self._show_notifications:
            return
        notification = self.app.controller["notification"]
        notif_blinker = notification.blinker
        if notif_blinker.new_notifications:
            show_bell = datetime.now().second % 2 == 0
            color = self.get_color("component_accent")
        else:
            show_bell = notification.has_notifications()
            color = self.get_color("component_text")
        # Batch so the icon update doesn't interleave with a panel render.
        with self.rec_cmd:
            if show_bell:
                self.update_function_component(
                    self.COMPONENTS.t_icon.name,
                    icon=ICO_MESSAGE,
                    visible=True,
                    color=color,
                )
            else:
                self.update_main_weather()

    # callback

    def callback_update_time(self, cb_args: dict[str, Any]) -> None:
        with self.rec_cmd:
            self._refresh_card(Card("time"))

    def callback_update_date(self, cb_args: dict[str, Any]) -> None:
        # the time card shows the date below the time
        with self.rec_cmd:
            self._refresh_card(Card("time"), Card("date"))

    def callback_weather(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: dict[str, Any]
    ) -> None:
        with self.rec_cmd:
            self.update_main_weather()
            self._refresh_card(Card("outside_temperature"))

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        notification = self.app.controller["notification"]
        if fnc_id == self.COMPONENTS.t_icon.name and notification.has_notifications():
            notification.open_notifications()
        elif fnc_name == "item":
            item = self._fnc_items[fnc_id]["fnc_args"].get("item")
            if item is not None:
                self.execute_item(item)

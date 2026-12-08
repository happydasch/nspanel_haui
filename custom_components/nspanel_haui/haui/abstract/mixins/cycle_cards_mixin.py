"""Cycle cards shared by the clock and weather pages.

Both pages show a big text widget (``tTime``) with a line below it (``tDate``).
The pair rotates through the panel's cards: the time, a date card, the outside
and inside temperature and any entities the panel lists.  The time and the two
temperatures are on by default, so a new panel reads out of the box; a card the
panel turns off is dropped from the rotation, and a single remaining card never
cycles.  Each temperature card reads a sensor of its own when the panel names
one, else the page's default source, and prints the unit that source reports.

Every card is fitted to its widget with the display font's glyph widths, so a
card that would be clipped switches to a shorter form ("21°C" -> "21°") or, with
no shorter form left, to a smaller font.  The date card carries the weekday and
the day (``Thu 16``): the line below it already holds the whole date.  The card
on screen redraws as soon as its source changes.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any, ClassVar, NamedTuple

from ...mapping.descriptor import PageOption, _
from ...utils.datetime import format_date, now
from ...utils.text import TextBox, fit_line, fits_line, has_glyphs
from ...utils.value import format_number, format_reading

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from ....hub.app import NSPanelHAUI
    from ..component import Component, ComponentRegistry
    from ..haui_event import HAUIEvent
    from ..haui_item import HAUIItem
    from ..haui_panel import HAUIPanel

_SECTION = _("Cycle cards")

CARD_OPTIONS: list[PageOption] = [
    PageOption(
        key="show_time_time",
        kind="bool",
        default=True,
        label=_("Show time"),
        description=_("Show current time as a cycle card."),
        section=_SECTION,
    ),
    PageOption(
        key="show_time_date",
        kind="bool",
        default=False,
        label=_("Show date"),
        description=_("Show current date as a cycle card."),
        section=_SECTION,
    ),
    PageOption(
        key="show_time_outside_temp",
        kind="bool",
        default=True,
        label=_("Show outside temperature"),
        description=_("Show the outside temperature as a cycle card."),
        section=_SECTION,
    ),
    PageOption(
        key="outside_temp_item",
        kind="item",
        domain="sensor",
        label=_("Outside temperature sensor"),
        description=_("Sensor the outside temperature reads; empty reads the weather entity."),
        section=_SECTION,
    ),
    PageOption(
        key="show_time_inside_temp",
        kind="bool",
        default=True,
        label=_("Show inside temperature"),
        description=_("Show the inside temperature as a cycle card."),
        section=_SECTION,
    ),
    PageOption(
        key="inside_temp_item",
        kind="item",
        domain="sensor",
        label=_("Inside temperature sensor"),
        description=_("Sensor the inside temperature reads; empty reads the panel's own sensor."),
        section=_SECTION,
    ),
    PageOption(
        key="card_items",
        kind="item_list",
        max_items=4,
        label=_("Card entities"),
        description=_("Entities shown as extra cycle cards: value large, name below (4 max)."),
        section=_SECTION,
    ),
    PageOption(
        key="card_interval",
        kind="int",
        min=1,
        default=5,
        label=_("Seconds per card"),
        description=_("How long each cycle card is shown."),
        section=_SECTION,
    ),
    PageOption(
        key="card_pause",
        kind="int",
        min=0,
        default=15,
        label=_("First card pause"),
        description=_("Seconds the first card stays after a full cycle."),
        section=_SECTION,
    ),
]
_DEFAULTS: dict[str, Any] = {opt.key: opt.default for opt in CARD_OPTIONS}


def _option(panel: HAUIPanel, key: str) -> Any:
    """The panel's value for a card option, or the option's default."""
    return panel.get(key, _DEFAULTS[key])


class CardBox(NamedTuple):
    """A cycle card widget: its drawing area and font, from the HMI."""

    box: TextBox
    font: int


class Card(NamedTuple):
    """One cycle card; ``item`` is set for an entity card."""

    kind: str  # time, date, outside_temperature, inside_temperature or item
    item: HAUIItem | None = None


#: The largest font a card whose text holds a lower-case letter is drawn in: a display
#: font as tall as its widget leaves the letter's tail outside the box, where the date
#: line's box overlaps it.  Font 6 keeps that tail inside.
LOWERCASE_FONT = 6


def _has_lowercase(text: str) -> bool:
    """Whether *text* holds a letter in lower case, which may reach below its line."""
    return text != text.upper()


class CycleCardsMixin:
    """Rotate ``tTime``/``tDate`` through the panel's cycle cards.

    Hosts declare the time and date widgets, the reading lines they fit into and
    ``CARD_BOXES`` (a test checks them against the HMI layouts).
    """

    CARD_BOXES: ClassVar[dict[str, dict[str, CardBox]]]
    TEMP_PRECISION: ClassVar[int]
    # The status icon the card refreshes once its text is drawn: ``tIcon`` on both the
    # clock and the weather page.
    ICON_COMPONENT: ClassVar[str] = "t_icon"

    if TYPE_CHECKING:
        app: NSPanelHAUI
        panel: HAUIPanel | None
        COMPONENTS: ClassVar[ComponentRegistry]
        _weather_item: HAUIItem | None
        _temp_unit: str

        @property
        def rec_cmd(self) -> AbstractContextManager[None]: ...
        def translate(self, text: str) -> str: ...
        def get_locale(self) -> str: ...
        def get_color(self, key: str) -> int: ...
        def set_component_text_color(
            self, component: Component, color: int | str | list | tuple
        ) -> None: ...
        def send_cmd(self, cmd: str) -> None: ...
        def set_function_component(
            self, component: Any, fnc_id: str, fnc_name: str | None = None, **fnc_args: Any
        ) -> None: ...
        def update_function_component(
            self, fnc_id: str, update_fnc_name: str | None = None, **kwargs: Any
        ) -> None: ...
        def find_esphome_entity_id(self, domain: str, original_name: str) -> str | None: ...
        def option(self, panel: HAUIPanel, key: str) -> Any: ...
        def _make_item(self, config: dict | None) -> HAUIItem: ...
        @staticmethod
        def _extract_entity_id(value: Any) -> str | None: ...
        def _build_items_from_panel(self, panel: HAUIPanel, *keys: str) -> list[HAUIItem]: ...
        def listen_items(self, items: list[HAUIItem], render: Callable[[], None]) -> None: ...

    def _init_cards(self) -> None:
        """Sets the card defaults; call from ``prepare()``."""
        self._cycle_cards: list[Card] = [Card("time")]
        self._current_card_index = 0
        self._card_timer = 0
        self._cycle_state = "cycling"  # "cycling" or "paused" on the first card
        self._card_interval: int = _DEFAULTS["card_interval"]
        self._card_pause: int = _DEFAULTS["card_pause"]
        self._tick_handle: Any = None
        self._time_font: int | None = None  # font last sent to tTime
        self._temp_items: dict[str, HAUIItem | None] = {
            "outside_temperature": None,
            "inside_temperature": None,
        }

    def _start_cards(self, panel: HAUIPanel, has_weather: bool) -> None:
        """Builds the panel's cards and starts the cycle; call from ``start_panel()``.

        Args:
            panel: The panel being started.
            has_weather: Whether the page has a weather entity; without one the
                outside card needs a sensor of its own.
        """
        self._card_interval = int(_option(panel, "card_interval"))
        self._card_pause = int(_option(panel, "card_pause"))
        self._read_temp_items(panel)
        cards = []
        if _option(panel, "show_time_time"):
            cards.append(Card("time"))
        if _option(panel, "show_time_date"):
            cards.append(Card("date"))
        if _option(panel, "show_time_outside_temp") and (
            has_weather or self._temp_items["outside_temperature"] is not None
        ):
            cards.append(Card("outside_temperature"))
        if _option(panel, "show_time_inside_temp"):
            cards.append(Card("inside_temperature"))
        cards += [
            Card("item", item)
            for item in self._build_items_from_panel(panel, "card_items")
            if not item.is_skip()
        ]

        self._cycle_cards = cards or [Card("time")]
        self._current_card_index = 0
        self._card_timer = 0
        self._cycle_state = "cycling"
        if self._tick_handle is None and len(self._cycle_cards) > 1:
            self._tick_handle = self.app.run_every(self._tick, 0, 1.0)
        # The readings take the theme's body text colour, painted by the page before the
        # first text lands (_render_cycle_card), so the function component leaves it alone:
        # its default is the header's text colour.
        for component in (self.COMPONENTS.t_time, self.COMPONENTS.t_date):
            self.set_function_component(component, component.name, visible=True, no_color=True)
        # live updates: a temperature card follows its source, entity cards their entity
        for card in self._cycle_cards:
            item = card.item or self._temp_items.get(card.kind)
            if item is not None:
                self.listen_items([item], partial(self._refresh_card, card))

    def _read_temp_items(self, panel: HAUIPanel) -> None:
        """Resolve the two temperature cards' sources; call from ``start_panel()``.

        A panel names a sensor of its own for either card. What it leaves empty
        comes from the page: the outside temperature from the weather entity,
        the inside one from the panel's built-in sensor.
        """
        self._temp_items = {
            "outside_temperature": self._option_item(panel, "outside_temp_item"),
            "inside_temperature": self._option_item(panel, "inside_temp_item")
            or self._firmware_temp_item(),
        }

    def _option_item(self, panel: HAUIPanel, key: str) -> HAUIItem | None:
        """The item a panel's entity option holds, or None when it is left empty."""
        entity_id = self._extract_entity_id(self.option(panel, key))
        return self._make_item({"item": entity_id}) if entity_id else None

    def _firmware_temp_item(self) -> HAUIItem | None:
        """The panel's own temperature sensor, as the firmware exposes it."""
        entity_id = self.find_esphome_entity_id("sensor", "Temperature")
        return self._make_item({"item": entity_id}) if entity_id else None

    def _stop_cards(self) -> None:
        """Cancels the cycle timer; call from ``_stop_panel()``."""
        if self._tick_handle is not None:
            self.app.cancel_timer(self._tick_handle)
            self._tick_handle = None

    def _render_cards(self) -> None:
        """Shows the first card; call from ``render_panel()``."""
        self._current_card_index = 0
        self._card_timer = 0
        self._cycle_state = "cycling"
        # the widget may hold the HMI's font (page reload) or another panel's
        self._time_font = None
        self._render_cycle_card()

    def _refresh_card(self, *cards: Card) -> None:
        """Redraws the card on screen if it is one of *cards*."""
        if self._cycle_cards[self._current_card_index] in cards:
            self._render_cycle_card()

    # texts

    def _render_cycle_card(self) -> None:
        """Draws the current card into ``tTime`` and the line paired with it.

        The card's text keeps the case it is read in, and a lower-case letter caps the
        font it is drawn in (``_fit_card``): the date line's box overlaps the big text's
        in both HMIs, so a descender has to stay inside the widget.
        """
        main_texts, sub_text = self._card_texts(self._cycle_cards[self._current_card_index])
        boxes = self.CARD_BOXES["portrait" if self.app.device.is_portrait else "landscape"]
        t_time, t_date = self.COMPONENTS.t_time, self.COMPONENTS.t_date
        time_box, date_box = boxes[t_time.name], boxes[t_date.name]
        self.set_component_text_color(t_time, self.get_color("text"))
        self.set_component_text_color(t_date, self.get_color("text"))
        main_text, font = self._fit_card(main_texts, time_box)
        if font != self._time_font:
            self.send_cmd(f"{t_time.name}.font={font}")
            self._time_font = font
        self.update_function_component(t_time.name, text=main_text)
        self.update_function_component(t_date.name, text=self._sub_line(sub_text, date_box))
        self.send_cmd(f"ref {getattr(self.COMPONENTS, self.ICON_COMPONENT).name}")

    def _sub_line(self, text: str, card_box: CardBox) -> str:
        """The line under the card's big text, in the capitals it is drawn in.

        A page that shows entries beside the card's own text (the clock and weather pages
        put their date entries there) overrides this.
        """
        return fit_line([text.upper()], card_box.font, card_box.box)

    @staticmethod
    def _fit_card(texts: list[str], card_box: CardBox) -> tuple[str, int]:
        """The first of *texts* that fits the widget, and the font to draw it in.

        Every form is tried in the largest font its text allows, then in each smaller
        font (display fonts grow with their id), so a card is drawn smaller rather
        than cut.  A lower-case letter reaches below its line, out of a box the font
        fills, so a text holding one stops at ``LOWERCASE_FONT``: the clock's font 7
        fills its big time widget whole, and the date line's box sits on it.  A font
        without a glyph for one of the characters is skipped: the big fonts hold
        Latin-1 only ("zamknięta" needs a smaller one).  Only when even font 0 is too
        large is the last form cut, in the font it is drawn in.
        """
        top = card_box.font
        if any(_has_lowercase(text) for text in texts):
            top = min(top, LOWERCASE_FONT)
        for font in range(top, -1, -1):
            for text in texts:
                if has_glyphs(text, font) and fits_line(text, font, card_box.box):
                    return text, font
        return fit_line(texts, top, card_box.box), top

    def _card_texts(self, card: Card) -> tuple[list[str], str]:
        """The card's big text, preferred form first, and the line below it."""
        if card.kind == "time":
            device = self.app.device
            times = [device.format_time()]
            if device.time_shows_ampm():
                times.append(device.format_time(without_ampm=True))
            return times, self._date_text()
        if card.kind == "date":
            # The weekday and the day: the line below the card has the whole date.
            when = now(self.app.get_timezone())
            return (
                [f"{format_date(when, '%a', self.get_locale())} {when.day}"],
                self.app.device.format_date(when),
            )
        if card.kind in ("outside_temperature", "inside_temperature"):
            value, unit = self._temperature_reading(card.kind)
            texts = self._temperature_texts(value, unit)
            if card.kind == "outside_temperature":
                return texts, self.translate("OUTSIDE")
            return texts, self.translate("INSIDE")
        if card.kind == "item" and card.item is not None:
            return self._item_texts(card.item), card.item.get_name()
        raise ValueError(f"Unknown cycle card: {card}")

    def _temperature_reading(self, kind: str) -> tuple[Any, str]:
        """A temperature card's reading and the unit its source reports.

        The card shows the sensor the panel named for it. Left empty, the
        page's own source answers: the weather entity for the outside card, the
        panel's built-in sensor for the inside one (``_read_temp_items``), and
        both fall back to ``--<unit>`` while that source has no value.
        """
        item = self._temp_items.get(kind)
        if item is None:
            if kind == "inside_temperature":
                return None, self._temp_unit
            weather = self._weather_item
            if weather is None:
                return None, self._temp_unit
            return (
                weather.get_item_attr("temperature", ""),
                weather.get_item_attr("temperature_unit", self._temp_unit),
            )
        return item.get_value(), str(item.get_reading_unit() or self._temp_unit)

    def _date_text(self) -> str:
        """The line below the card: the date in the device's pattern."""
        return self.app.device.format_date()

    def _temperature_texts(self, value: Any, unit: str) -> list[str]:
        """``21°C``, then ``21°`` for a widget too narrow for the unit; ``--`` when unknown."""
        temp = "--"
        if value not in (None, "", "unavailable", "unknown"):
            try:
                rounded = round(float(value), self.TEMP_PRECISION)
            except ValueError, TypeError:
                pass
            else:
                temp = format_number(rounded if self.TEMP_PRECISION else int(rounded))
        texts = [f"{temp}{unit}"]
        if unit.startswith("°") and unit != "°":
            texts.append(f"{temp}°")
        return texts

    @staticmethod
    def _item_texts(item: HAUIItem) -> list[str]:
        """An entity's value with its unit, then rounder numbers, then without the unit."""
        value = item.get_value()
        unit = item.get_reading_unit()
        numbers = [value]
        try:
            number = float(value)
            numbers += [format_number(round(number, 1)), str(round(number))]
        except ValueError, OverflowError:
            pass
        texts = [format_reading(n, unit) for n in numbers] if unit else []
        return list(dict.fromkeys([*texts, *numbers]))

    # cycle

    def _tick(self, _data: dict | None = None) -> None:
        """Called every second. Advance cycle card when interval elapses."""
        # Only the card animation pauses while dark; content callbacks keep
        # drawing since a wake touch lights the backlight first.
        if self.app.device.device_info.get("display_state") == "off":
            return
        self._card_timer += 1
        threshold = self._card_pause if self._cycle_state == "paused" else self._card_interval
        if self._card_timer >= threshold:
            with self.rec_cmd:
                self._advance_card()

    def _advance_card(
        self, _event: HAUIEvent | None = None, _component: Component | None = None
    ) -> None:
        """Advance to the next cycle card or enter/exit pause state."""
        if self._cycle_state == "paused":
            # Pause period over — start a new cycle from the beginning
            self._cycle_state = "cycling"
            self._current_card_index = 0
            self._card_timer = 0
            self._render_cycle_card()
            return

        next_index = self._current_card_index + 1
        if next_index >= len(self._cycle_cards):
            # Last card shown — enter pause on the first card
            self._cycle_state = "paused"
            self._current_card_index = 0
            self._card_timer = 0
            self._render_cycle_card()
            return

        self._current_card_index = next_index
        self._card_timer = 0
        self._render_cycle_card()

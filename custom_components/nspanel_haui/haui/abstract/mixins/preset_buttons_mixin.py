"""The value buttons beside a page's control: one preset per button.

The cover, fan and light pages each carry five buttons down their right edge,
``bAdd1`` … ``bAdd5``. A release on one applies a single value: a cover's
position, a fan's speed, a light's brightness or its colour temperature — the
step a slider needs two hands for, at one touch.

Both what a button applies and how many of them there are belong to the panel: a
``select`` option says how many buttons show (one, three, five or none) and a
``list_ints`` option sets their values, one entry per button from the top. A
slot a panel leaves out takes the even spread over the control's range, which is
also what a panel that sets no values at all shows. A button's text is the value
it applies, so the page explains itself.

A page lists its buttons in ``PRESET_BUTTONS``, in slot order top to bottom, and
answers ``preset_values()`` with ``(value, label)`` pairs — or ``None`` when the
entity cannot take this control at all, which hides the row.

A row of fewer buttons keeps its place on the column instead of collecting at its
top: three of them take the first, middle and last widget and a single one the
middle (``slots_in_use()``), so a shorter row still spans the slider it belongs to.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, ClassVar

from ...mapping.descriptor import PageOption, PresetValues, _
from ...utils.value import scale

if TYPE_CHECKING:
    from ....hub.app import NSPanelHAUI
    from ..component import Component
    from ..haui_event import HAUIEvent
    from ..haui_panel import HAUIPanel

#: How many value buttons a page offers.
PRESET_COUNT = 5

#: Key of the ``select`` option that says how many of them a panel wants.
PRESET_COUNT_KEY = "preset_count"

SECTION = _("Presets")


def preset_option(
    key: str,
    label: str,
    description: str,
    *,
    unit: str,
    spread_range: tuple[int, int] | None,
    minimum: int,
    maximum: int,
    kelvin_key: str | None = None,
) -> PageOption:
    """The ``list_ints`` option of a page's value buttons.

    Args:
        key: Option key the page reads its values from.
        label: Label the panel editor shows.
        description: One line under the label.
        unit: The suffix a value carries in the editor and on the button.
        spread_range: The range an empty slot spreads over, in slot order — the first
            entry is the top button, so the range may run downward (a cover's row
            follows its slider, 100 % at the top); ``None`` when only the entity
            knows it (the light's own colour temperature range).
        minimum: Smallest value one button may carry.
        maximum: Largest value one button may carry.
        kelvin_key: The ``bool`` option showing colour temperature in kelvin; with
            it off the editor types this list in mireds.
    """
    return PageOption(
        key=key,
        kind="list_ints",
        default=[],
        label=label,
        description=description,
        section=SECTION,
        max_items=PRESET_COUNT,
        min=minimum,
        max=maximum,
        presets=PresetValues(
            unit=unit,
            spread=spread_range,
            count_key=PRESET_COUNT_KEY,
            kelvin_key=kelvin_key,
        ),
    )


def preset_count_option() -> PageOption:
    """The ``select`` option of how many value buttons a panel shows."""
    return PageOption(
        key=PRESET_COUNT_KEY,
        kind="select",
        default=str(PRESET_COUNT),
        label=_("Value buttons"),
        description=_(
            "How many buttons sit beside the slider, each applying a fixed value. "
            "None hides the row."
        ),
        section=SECTION,
        choices=[("", _("None")), ("1", "1"), ("3", "3"), ("5", "5")],
    )


def spread(low: int, high: int, count: int = PRESET_COUNT) -> list[int]:
    """``count`` values from ``low`` to ``high``, both ends included.

    The stand-in for a slot no panel value fills: buttons that reach the whole
    range in equal steps. A single button takes the middle of the range rather
    than its lower end — one step is a step the slider cannot make, not a reset
    to the bottom of the scale.

    The range is read in slot order, so ``low`` may sit above ``high``: the
    cover's row starts at 100 % and comes down to 0 %, the way its slider runs.
    """
    if count <= 0:
        return []
    if count == 1:
        return [round((low + high) / 2)]
    return [round(scale(index, (0, count - 1), (low, high))) for index in range(count)]


def fill(
    overrides: Sequence[int | None],
    count: int,
    *,
    low: int | None = None,
    high: int | None = None,
) -> list[int]:
    """The ``count`` values of a row, top to bottom.

    A slot the panel set keeps its value where it is — a hole does not shift the
    slots below it — and a slot it left empty takes the value the spread gives
    that slot, so a partly configured row still reaches the whole range. Without
    a range (the light's colour temperature, which only the entity knows) an
    empty slot carries no button at all.
    """
    if count <= 0:
        return []
    spread_values = spread(low, high, count) if low is not None and high is not None else None
    entries = list(overrides)[:count]
    values: list[int] = []
    for index in range(count):
        entry = entries[index] if index < len(entries) else None
        if entry is not None:
            values.append(int(entry))
        elif spread_values is not None:
            values.append(spread_values[index])
    return values


def parse_presets(
    values: Any, *, low: int, high: int, page: str, key: str, log: Any = None
) -> list[int | None]:
    """The values of one ``list_ints`` option, in slot order.

    ``None`` marks a slot the panel left empty, which keeps its place. An entry
    outside ``low``..``high`` is dropped with a warning rather than clamped: a
    panel that asks for 120 % of a cover meant something else, and a silently
    clamped button would hide that.
    """
    if not isinstance(values, list):
        return []
    usable: list[int | None] = []
    for entry in values:
        if entry is None:
            usable.append(None)
            continue
        try:
            value = int(entry)
        except TypeError, ValueError:
            if log is not None:
                log(f"{page}: preset value {entry!r} of option {key!r} is not a number")
            continue
        if not low <= value <= high:
            if log is not None:
                log(f"{page}: preset value {value} of option {key!r} is outside {low}..{high}")
            continue
        usable.append(value)
    return usable


def parse_preset_count(raw: Any, *, page: str, log: Any = None) -> int:
    """How many buttons a panel asked for: 0 for none, else up to ``PRESET_COUNT``."""
    if raw is None or raw == "":
        return 0
    try:
        count = int(raw)
    except TypeError, ValueError:
        count = -1
    if 0 <= count <= PRESET_COUNT:
        return count
    if log is not None:
        log(f"{page}: value button count {raw!r} is not one of 0..{PRESET_COUNT}")
    return PRESET_COUNT


def slots_in_use(count: int) -> list[int]:
    """Which of the five widgets a row of ``count`` buttons draws, in slot order.

    A three-button row is the column's top, middle and bottom rather than its top
    three, and a single button is the middle one: the same even spread a value row
    takes over its range, so the buttons stay spread beside the control they
    follow instead of leaving the lower half of the display empty.
    """
    return spread(0, PRESET_COUNT - 1, count)


class PresetButtonsMixin:
    """A page's value buttons, named by ``PRESET_BUTTONS`` in slot order."""

    #: Registry attribute names of the buttons this page offers, in slot order.
    PRESET_BUTTONS: ClassVar[tuple[str, ...]] = ()

    if TYPE_CHECKING:
        app: NSPanelHAUI
        COMPONENTS: ClassVar[Any]
        DESCRIPTOR: ClassVar[Any]

        def get_color(self, key: str) -> int: ...
        def set_component_text(self, component: Component, text: str) -> None: ...
        def set_component_touch(self, component: Component, state: bool) -> None: ...
        def set_component_text_color(
            self, component: Component, color: int | str | list | tuple
        ) -> None: ...
        def set_component_back_color(
            self, component: Component, color: int | str | list | tuple
        ) -> None: ...
        def set_component_back_color_pressed(
            self, component: Component, color: int | str | list | tuple
        ) -> None: ...
        def show_component(self, component: Component) -> None: ...
        def hide_component(self, component: Component) -> None: ...
        def on_release(
            self, component: Any, callback: Any = None, /, *, drag: bool = False
        ) -> None: ...
        def option(self, panel: HAUIPanel, key: str) -> Any: ...
        def log(self, msg: str, **kwargs: Any) -> None: ...

    def _init_presets(self) -> None:
        """Reset the buttons' state; call from ``prepare()``."""
        self._preset_values: list[tuple[int, str]] = []
        self._preset_count: int = PRESET_COUNT

    def preset_components(self) -> list[Component]:
        """Every value button's widget, in slot order — the whole column."""
        return [getattr(self.COMPONENTS, name) for name in self.PRESET_BUTTONS]

    def setup_preset_buttons(self) -> None:
        """Register the buttons; call from ``start_panel()``.

        They are flat on the page like every other value button — only a press
        lifts them — so their ground never reads as a switch.
        """
        for component in self.preset_components():
            self.on_release(component, self.callback_preset)
            self.set_component_back_color(component, self.get_color("background"))
            self.set_component_back_color_pressed(component, self.get_color("component_pressed"))
            self.set_component_text_color(component, self.get_color("component_active"))
            self.hide_component(component)

    def update_presets(self, entries: Sequence[tuple[int, str]] | None) -> None:
        """Draw the buttons; call from ``render_panel()``.

        Args:
            entries: ``(value, label)`` per slot, or ``None`` when the entity
                cannot take this control — the whole row then disappears rather
                than offering a button that does nothing.
        """
        components = self.preset_components()
        used = slots_in_use(self._preset_count)
        self._preset_values = list(entries or [])[: len(used)]
        for slot, component in enumerate(components):
            if slot not in used:
                self.hide_component(component)
        for position, slot in enumerate(used):
            component = components[slot]
            if position >= len(self._preset_values):
                self.hide_component(component)
                continue
            value, label = self._preset_values[position]
            self.set_component_text(component, label)
            self.set_component_touch(component, True)
            self.show_component(component)

    def preset_value(self, component: Component) -> int | None:
        """The value the button at ``component`` carries, or None for an empty slot."""
        components = self.preset_components()
        for position, slot in enumerate(slots_in_use(self._preset_count)):
            if components[slot] == component and position < len(self._preset_values):
                return self._preset_values[position][0]
        return None

    def callback_preset(self, event: HAUIEvent, component: Component) -> None:
        """Apply the value of the button released."""
        value = self.preset_value(component)
        if value is None:
            return
        self.apply_preset(value)

    # the panel's configuration

    def preset_option_for(self, key: str) -> PageOption:
        """This page's value option ``key``.

        Raises:
            KeyError: The page declares no value option under that key.
        """
        for option in self.DESCRIPTOR.options:
            if option.key == key and option.presets is not None:
                return option
        raise KeyError(f"{self.DESCRIPTOR.page_name}: no value button option {key!r}")

    def read_presets(self, panel: HAUIPanel, key: str) -> list[int | None]:
        """The panel's values for ``key``, within the bounds its option declares.

        Raises:
            ValueError: The option declares no bounds to check the values against.
        """
        option = self.preset_option_for(key)
        if option.min is None or option.max is None:
            raise ValueError(f"{self.DESCRIPTOR.page_name}: value option {key!r} needs min and max")
        return parse_presets(
            self.option(panel, key),
            low=int(option.min),
            high=int(option.max),
            page=self.DESCRIPTOR.page_name,
            key=key,
            log=self.log,
        )

    def read_preset_count(self, panel: HAUIPanel, key: str) -> int:
        """How many buttons the panel wants, from the count option ``key`` names."""
        presets = self.preset_option_for(key).presets
        count_key = presets.count_key if presets is not None else PRESET_COUNT_KEY
        return parse_preset_count(
            self.option(panel, count_key),
            page=self.DESCRIPTOR.page_name,
            log=self.log,
        )

    def preset_slots(
        self,
        overrides: Sequence[int | None],
        key: str,
        *,
        entity_range: tuple[int, int] | None = None,
    ) -> list[int]:
        """The values of ``key``'s buttons, top to bottom: ``_preset_count`` of them.

        Args:
            overrides: The values the panel set, in slot order.
            key: Option key they came from.
            entity_range: The range of the entity controlled, when it replaces the
                option's own spread (a light's colour temperature).
        """
        presets = self.preset_option_for(key).presets
        spread_range = entity_range or (presets.spread if presets is not None else None)
        low, high = spread_range if spread_range is not None else (None, None)
        return fill(overrides, self._preset_count, low=low, high=high)

    # the page supplies these

    def preset_values(self) -> list[tuple[int, str]] | None:
        """``(value, label)`` per button, or None to hide the row."""
        raise NotImplementedError

    def apply_preset(self, value: int) -> None:
        """Apply one button's value to the page's entity."""
        raise NotImplementedError

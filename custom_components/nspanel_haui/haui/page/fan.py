from __future__ import annotations

from typing import Any

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_event import HAUIEvent
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..abstract.mixins.preset_buttons_mixin import (
    PresetButtonsMixin,
    preset_count_option,
    preset_option,
)
from ..features import FanFeatures
from ..mapping.const import PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_POWER, ICO_PRESET
from ..utils.text import TextBox, fit_line

# The number of speeds at and below which a fan is stepped rather than slid:
# Home Assistant's own more-info dialog offers discrete speed buttons (Off / Low /
# Medium / High) for such a fan. This page draws the same line: the up and down
# buttons are its step buttons, the slider its continuous control.
MAX_COARSE_SPEEDS = 3

# The tInfo widget as both HMIs define it: one short line of 10 characters.
_INFO_FONT = 2
_INFO_BOXES = {
    "landscape": TextBox(160, 32, 2, 10),
    "portrait": TextBox(296, 36, 2, 10),
}

# The function of the settings menu: a fan's preset, oscillation and direction are
# lists of choices, not controls of their own.
_SETTINGS_FNC = "fan_settings"

# Menu values: a preset carries its mode, the two toggles their own name.
_PRESET_VALUE = "preset:"
_OSCILLATE_VALUE = "oscillate"
_DIRECTION_VALUE = "direction"


class FanPage(PresetButtonsMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="fan",
        page_name="fan",
        page_id=21,
        label=_("Fan"),
        description=_(
            "Fan item with power, speed and its preset, oscillation and direction settings."
        ),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="fan",
                required=True,
                description=_("Fan entity to switch on and off and to set its speed."),
                section=_("Fan"),
            ),
            preset_count_option(),
            preset_option(
                "speed_presets",
                _("Speed presets"),
                _(
                    "Speeds the value buttons apply, in percent, top to bottom: full "
                    "speed at the top, as the slider runs. A slot left empty spreads over "
                    "25-100 %."
                ),
                unit="%",
                # The row stands beside a vertical slider whose 100 % is at the top, so
                # the top button is full speed and the spread comes down from it.
                spread_range=(100, 25),
                minimum=1,
                maximum=100,
            ),
        ],
        can_show_popup=True,
        icon="mdi:fan",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        btn_speed_up=Component(8, "bUp"),
        # the middle button of the stepper column: the settings menu
        btn_settings=Component(9, "bSet"),
        btn_speed_down=Component(10, "bDown"),
        h_speed=Component(11, "hSpeed"),
        t_info=Component(12, "tInfo"),
        # the big tile in the middle: the body's power control
        btn_power=Component(13, "bPower"),
        btn_add_1=Component(14, "bAdd1"),
        btn_add_2=Component(15, "bAdd2"),
        btn_add_3=Component(16, "bAdd3"),
        btn_add_4=Component(17, "bAdd4"),
        btn_add_5=Component(18, "bAdd5"),
    )

    #: the five speeds beside the slider, top to bottom
    PRESET_BUTTONS = ("btn_add_1", "btn_add_2", "btn_add_3", "btn_add_4", "btn_add_5")

    # The body controls, in the order the page draws them: the two steppers around
    # the settings button, the speed slider beside them and the power tile.
    BODY_CONTROLS = (
        COMPONENTS.btn_speed_up,
        COMPONENTS.btn_settings,
        COMPONENTS.btn_speed_down,
        COMPONENTS.h_speed,
        COMPONENTS.btn_power,
    )

    # the header's power button, as the light and climate pages carry it
    POWER_FNC = "power"

    _title = ""
    _fan_item: HAUIItem | None = None

    # panel

    def prepare(self) -> None:
        self._init_presets()
        self._speed_presets: list[int | None] = []

    def start_panel(self, panel: HAUIPanel) -> None:
        # set component callbacks
        self.bind_slider(self.COMPONENTS.h_speed, self.process_speed)
        self.on_release(
            {
                self.COMPONENTS.btn_speed_up: self.callback_speed_up,
                self.COMPONENTS.btn_power: self.callback_power,
                self.COMPONENTS.btn_speed_down: self.callback_speed_down,
            }
        )
        item = self._resolve_panel_item(panel)
        self.set_fan_item(item)
        self.setup_preset_buttons()
        self._preset_count = self.read_preset_count(panel, "speed_presets")
        self._speed_presets = self.read_presets(panel, "speed_presets")
        # The header's secondary right slot carries power, as the light page's does.
        # The settings menu sits between the steppers instead, so a fan with presets
        # keeps it on every orientation and in the popup.
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            {
                "fnc_component": self.COMPONENTS.fnc_right_sec,
                "fnc_name": self.POWER_FNC,
                "fnc_args": {
                    "icon": ICO_POWER,
                    "color": self.get_color("header_accent"),
                    "visible": False,
                },
            },
        )
        # set title
        self._title = self._panel_title(panel, item, self.translate("Fan"))

    def render_panel(self, panel: HAUIPanel) -> None:
        self.set_title(self._title)
        self.update_fan()

    # misc

    def set_fan_item(self, item: HAUIItem | None) -> None:
        self._fan_item = item
        # The controls are registered for every panel, hidden: update_fan() shows
        # the ones the entity supports and hides the rest again. Touch stays the
        # widgets' own, so a control that is shown responds.
        for component in self.BODY_CONTROLS:
            self.set_function_component(component, component.name, visible=False)
        # the middle button of the column opens the settings menu, so it carries
        # that function rather than a press of its own
        self.set_function_component(
            self.COMPONENTS.btn_settings,
            self.COMPONENTS.btn_settings.name,
            _SETTINGS_FNC,
            icon=ICO_PRESET,
            visible=False,
        )
        if not item or not item.has_item_id():
            return
        for attribute in ("state", "percentage", "preset_mode", "oscillating", "direction"):
            self.add_item_listener(
                item.get_item_id(), self.callback_fan_entity, attribute=attribute
            )

    def get_preset_modes(self) -> list[str]:
        """The preset modes the fan offers, empty for a fan without presets.

        Read on every use: an unavailable fan reports none.
        """
        if not self.item_is_available(self._fan_item):
            return []
        modes = self._fan_item.get_item_attr("preset_modes", []) or []
        return [mode for mode in modes if isinstance(mode, str)]

    def get_speed_feature(self) -> int:
        """The feature that gives the page a speed control, 0 for none.

        A fan with a percentage gets the slider and the stepping services; a fan
        with only preset modes is stepped through them, so either fills the up
        and down buttons.
        """
        if not self.item_is_available(self._fan_item):
            return 0
        if self._fan_item.supports(FanFeatures.SET_SPEED):
            return FanFeatures.SET_SPEED
        if self.get_preset_modes():
            return FanFeatures.PRESET_MODE
        return 0

    def has_speed_slider(self) -> bool:
        """Whether the speed slider is the page's speed control.

        Home Assistant's more-info dialog gives a fan with three speeds or fewer
        discrete speed buttons and a finer one a slider; this page draws that
        line too, with the up and down buttons as its step buttons.
        """
        if not self.item_is_available(self._fan_item):
            return False
        if not self._fan_item.supports(FanFeatures.SET_SPEED):
            return False
        step = self._fan_item.get_item_attr("percentage_step")
        if step is None:
            # no step reported: as far as the page can tell, the speed is continuous
            return True
        try:
            step = float(step)
        except TypeError, ValueError:
            return True
        if step <= 0:
            return True
        return round(100 / step) > MAX_COARSE_SPEEDS

    def has_settings(self) -> bool:
        """Whether the settings menu lists anything for this fan."""
        if not self.item_is_available(self._fan_item):
            return False
        return bool(
            self.get_preset_modes()
            or self._fan_item.supports(FanFeatures.OSCILLATE)
            or self._fan_item.supports(FanFeatures.DIRECTION)
        )

    def update_fan(self) -> None:
        item = self._fan_item
        if not self.item_is_available(item):
            for component in self.BODY_CONTROLS:
                self.update_function_component(component.name, visible=False)
            self.update_function_component(self.FNC_BTN_R_SEC, visible=False)
            self.set_info_text(self.info_text())
            return
        is_on = item.get_item_state() == "on"
        speed = self.get_speed_feature()
        for component in (self.COMPONENTS.btn_speed_up, self.COMPONENTS.btn_speed_down):
            self.update_supported_component(
                component.name, bool(speed), touch=True, **self.button_color_args(is_on)
            )
        self.update_function_component(
            self.COMPONENTS.btn_settings.name,
            visible=self.has_settings(),
            touch=True,
        )
        # A fan always has turn_on and turn_off, so the page always carries a power
        # control: the header button works in both states and stays muted while the
        # fan is off. The big tile is the body's power button in the slot the speed
        # slider takes once the fan runs, so a fan with a slider is switched off from
        # the header while one stepped through its speeds keeps the tile.
        has_slider = self.has_speed_slider()
        self.update_function_component(
            self.COMPONENTS.btn_power.name,
            visible=not (is_on and has_slider),
            touch=True,
            icon=ICO_POWER,
            **self.button_color_args(True),
        )
        self.update_function_component(
            self.FNC_BTN_R_SEC,
            visible=True,
            color=self.get_color("header_accent" if is_on else "text_inactive"),
        )
        if is_on and has_slider:
            self.set_slider_color(self.COMPONENTS.h_speed, show_toggle=False)
            percentage = item.get_item_attr("percentage")
            if percentage is not None:
                self.set_component_value(self.COMPONENTS.h_speed, value=int(percentage))
            self.update_function_component(self.COMPONENTS.h_speed.name, visible=True, touch=True)
        else:
            self.update_function_component(self.COMPONENTS.h_speed.name, visible=False)
        self.set_info_text(self.info_text())
        self.update_presets(self.preset_values())

    def preset_values(self) -> list[tuple[int, str]] | None:
        """The speeds on the buttons, top to bottom — full speed at the top.

        ``None`` without a speed to set, which hides the row.
        """
        if not self.has_speed_slider() or not self.item_is_available(self._fan_item):
            return None
        slots = self.preset_slots(self._speed_presets, "speed_presets")
        return [(value, f"{value}%") for value in slots]

    def apply_preset(self, value: int) -> None:
        """Set the speed a button carries."""
        self.log(f"Preset fan speed value {value}")
        if self.item_is_available(self._fan_item):
            self._fan_item.call_item_service("set_percentage", percentage=int(value))

    def info_text(self) -> str:
        """The status line: the speed, else the preset mode, else the state.

        tInfo stores 10 characters, so the line is fitted rather than left to
        the display to cut.
        """
        item = self._fan_item
        if item is None or not item.has_item_id():
            return ""
        if not self.item_is_available(item):
            return self.fitted_info(self.translate("Unavailable"))
        percentage = item.get_item_attr("percentage")
        if percentage is not None:
            return f"{int(percentage)}%"
        preset = item.get_item_attr("preset_mode", None)
        if preset:
            return self.fitted_info(self.translate_state("fan", preset, attr="preset_mode"))
        return self.fitted_info(item.translate_item_state())

    def fitted_info(self, text: str) -> str:
        """``text`` cut to what the status line shows on this orientation."""
        if not text:
            return text
        orientation = "portrait" if self.app.device.is_portrait else "landscape"
        return fit_line([text], _INFO_FONT, _INFO_BOXES[orientation])

    def set_info_text(self, text: str) -> None:
        self.set_component_text(self.COMPONENTS.t_info, text)

    # callback

    def callback_fan_entity(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: Any
    ) -> None:
        if attribute in ("state", "percentage", "preset_mode", "oscillating", "direction"):
            with self.rec_cmd:
                self.update_fan()
        else:
            self.log(f"Unknown fan item attribute: {attribute}")

    def callback_power(self, event: HAUIEvent, component: Component) -> None:
        self.toggle_power()

    def toggle_power(self) -> None:
        """Switch the fan off, or on again.

        The header button and the body's power tile both land here, so the two
        read the same state.
        """
        if not self.item_is_available(self._fan_item):
            return
        if self._fan_item.get_item_state() == "on":
            self.turn_off_item(self._fan_item)
        else:
            self.turn_on_item(self._fan_item)

    def callback_speed_up(self, event: HAUIEvent, component: Component) -> None:
        self.step_speed(1)

    def callback_speed_down(self, event: HAUIEvent, component: Component) -> None:
        self.step_speed(-1)

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if not self.item_is_available(self._fan_item):
            return
        if fnc_name == self.POWER_FNC:
            self.toggle_power()
            return
        if fnc_name != _SETTINGS_FNC:
            return
        items = self.settings_items()
        if not items:
            return
        preset = self._fan_item.get_item_attr("preset_mode", "")
        selected = f"{_PRESET_VALUE}{preset}" if preset in self.get_preset_modes() else ""
        self.app.controller["navigation"].open_panel(
            PopupPanelKey.POPUP_SELECT,
            title=self.translate("Fan settings"),
            items=items,
            selected=selected,
            selection_callback_fnc=self.callback_setting,
            close_on_select=True,
        )

    def callback_setting(self, selection: Any) -> None:
        """Run the setting picked in the menu."""
        if not self.item_is_available(self._fan_item):
            return
        item = self._fan_item
        value = str(selection)
        if value.startswith(_PRESET_VALUE):
            preset = value.removeprefix(_PRESET_VALUE)
            self.log(f"Got fan preset mode: {preset}")
            item.call_item_service("set_preset_mode", preset_mode=preset)
        elif value == _OSCILLATE_VALUE:
            oscillating = bool(item.get_item_attr("oscillating", False))
            self.log(f"Got fan oscillation: {not oscillating}")
            item.call_item_service("oscillate", oscillating=not oscillating)
        elif value == _DIRECTION_VALUE:
            forward = item.get_item_attr("direction", "forward") == "forward"
            direction = "reverse" if forward else "forward"
            self.log(f"Got fan direction: {direction}")
            item.call_item_service("set_direction", direction=direction)
        else:
            self.log(f"Unknown fan setting: {value}")

    # event

    def process_speed(self, value: int) -> None:
        self.log(f"Slider fan speed value {value}")
        if self.item_is_available(self._fan_item):
            self._fan_item.call_item_service("set_percentage", percentage=int(value))

    # misc

    def step_speed(self, direction: int) -> None:
        """One step up or down: the percentage, or the preset list without one."""
        if not self.item_is_available(self._fan_item):
            return
        item = self._fan_item
        if item.supports(FanFeatures.SET_SPEED):
            item.call_item_service("increase_speed" if direction > 0 else "decrease_speed")
            return
        presets = self.get_preset_modes()
        if not presets:
            return
        current = item.get_item_attr("preset_mode", "")
        # an unknown current preset steps in from the near end of the list
        index = presets.index(current) if current in presets else (-1 if direction > 0 else 0)
        index = max(0, min(len(presets) - 1, index + direction))
        if presets[index] != current:
            item.call_item_service("set_preset_mode", preset_mode=presets[index])

    def settings_items(self) -> list[dict[str, str]]:
        """The menu: the preset modes, then oscillation and direction."""
        item = self._fan_item
        if item is None:
            return []
        items = [
            {
                "name": self.translate_state("fan", preset, attr="preset_mode"),
                "value": f"{_PRESET_VALUE}{preset}",
            }
            for preset in self.get_preset_modes()
        ]
        if item.supports(FanFeatures.OSCILLATE):
            state = "On" if item.get_item_attr("oscillating", False) else "Off"
            items.append(
                {
                    "name": f"{self.translate('Oscillate')}: {self.translate(state)}",
                    "value": _OSCILLATE_VALUE,
                }
            )
        if item.supports(FanFeatures.DIRECTION):
            reverse = item.get_item_attr("direction", "forward") != "forward"
            state = self.translate("Reverse") if reverse else self.translate("Forward")
            items.append(
                {
                    "name": f"{self.translate('Direction')}: {state}",
                    "value": _DIRECTION_VALUE,
                }
            )
        return items

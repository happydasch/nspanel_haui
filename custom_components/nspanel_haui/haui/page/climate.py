from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..features import ClimateFeatures
from ..mapping.const import PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icon_mapping import CLIMATE_MAPPING
from ..mapping.icons import ICO_DOWN, ICO_FAN, ICO_NAV_UP, ICO_POWER, ICO_PRESET, ICO_SWING
from ..utils.icon import get_icon
from ..utils.value import format_number


class ClimatePage(HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="climate",
        page_name="climate",
        page_id=18,
        label=_("Climate"),
        description=_("Climate item with temperature and mode controls."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="climate",
                required=True,
                description=_("Climate/HVAC entity for temperature control and mode switching."),
                section=_("Climate"),
            ),
            PageOption(
                key="hvac_modes",
                kind="list_items",
                default=[],
                choices=[
                    ("heat", _("Heat")),
                    ("cool", _("Cool")),
                    ("heat_cool", _("Heat/Cool")),
                    ("auto", _("Auto")),
                    ("dry", _("Dry")),
                    ("fan_only", _("Fan Only")),
                ],
                label=_("HVAC modes override"),
                description=_("Override the modes shown; off is the header's power button."),
                section=_("Climate"),
            ),
        ],
        can_show_popup=True,
        icon="mdi:thermostat",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        t_temp=Component(8, "tTemp"),
        btn_up=Component(9, "bUp"),
        btn_down=Component(10, "bDown"),
        x_set=Component(11, "xSet"),
        t_unit=Component(12, "tUnit"),
        btn_up_1=Component(13, "bUp1"),
        btn_down_1=Component(14, "bDown1"),
        x_set_1=Component(15, "xSet1"),
        t_unit_1=Component(16, "tUnit1"),
        btn_up_2=Component(17, "bUp2"),
        btn_down_2=Component(18, "bDown2"),
        x_set_2=Component(19, "xSet2"),
        t_unit_2=Component(20, "tUnit2"),
        bt_mode_1=Component(21, "btMode1"),
        bt_mode_2=Component(22, "btMode2"),
        bt_mode_3=Component(23, "btMode3"),
        bt_mode_4=Component(24, "btMode4"),
        bt_mode_5=Component(25, "btMode5"),
        bt_mode_6=Component(26, "btMode6"),
        btn_fan=Component(27, "bFan"),
        btn_preset=Component(28, "bPreset"),
        btn_swing=Component(29, "bSwing"),
    )

    NUM_MODES = 6
    OFF_MODE = "off"
    # btMode slots per row, in reading order: one row of six along the
    # landscape page's bottom edge, two rows of three on the portrait one
    MODE_ROWS = {"landscape": (6,), "portrait": (3, 3)}

    # (component, fnc_name, icon, feature flag) of the fan/preset/swing buttons
    _MODE_BUTTONS = (
        (COMPONENTS.btn_fan, "fan_mode", ICO_FAN, ClimateFeatures.FAN_MODE),
        (COMPONENTS.btn_preset, "preset_mode", ICO_PRESET, ClimateFeatures.PRESET_MODE),
        (COMPONENTS.btn_swing, "swing_mode", ICO_SWING, ClimateFeatures.SWING_MODE),
    )

    _title = ""
    _climate_item: HAUIItem | None = None
    # btMode component name of each mode shown, and the mode it carries
    _mode_by_component: dict[str, str] = {}

    # panel

    def start_panel(self, panel: HAUIPanel) -> None:
        # set function buttons
        # the header power button is the page's off/on control, so no mode
        # button carries off
        power_btn = {
            "fnc_component": self.COMPONENTS.fnc_right_sec,
            "fnc_name": "power",
            "fnc_args": {
                "icon": ICO_POWER,
                "color": self.get_color("header_accent"),
                "visible": False,
            },
        }
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            power_btn,
        )
        item = self._resolve_panel_item(panel)
        self.set_climate_item(item, self.option(panel, "hvac_modes"))
        # set title
        self._title = self._panel_title(panel, item, self.translate("Climate"))

    def render_panel(self, panel: HAUIPanel) -> None:
        self.set_title(self._title)
        self.update_climate_item()

    # misc

    def set_climate_item(self, item: HAUIItem | None, hvac_modes: list[str]) -> None:
        self._climate_item = item
        self._mode_by_component = {}
        if not item or not item.has_item_id():
            return
        # add listener
        self.add_item_listener(item.get_item_id(), self.callback_climate_item)
        self.add_item_listener(
            item.get_item_id(),
            self.callback_climate_item,
            attribute="current_temperature",
        )
        self.add_item_listener(
            item.get_item_id(),
            self.callback_climate_item,
            attribute="temperature",
        )
        for attribute in ("target_temp_low", "target_temp_high"):
            self.add_item_listener(
                item.get_item_id(), self.callback_climate_item, attribute=attribute
            )
        # setpoint buttons start hidden; update_climate_control shows the
        # single setpoint or the range
        for component, fnc_name, icon in (
            (self.COMPONENTS.btn_up, "temp_up", ICO_NAV_UP),
            (self.COMPONENTS.btn_down, "temp_down", ICO_DOWN),
            (self.COMPONENTS.btn_up_1, "temp_low_up", ICO_NAV_UP),
            (self.COMPONENTS.btn_down_1, "temp_low_down", ICO_DOWN),
            (self.COMPONENTS.btn_up_2, "temp_high_up", ICO_NAV_UP),
            (self.COMPONENTS.btn_down_2, "temp_high_down", ICO_DOWN),
        ):
            self.set_function_component(
                component,
                component.name,
                fnc_name,
                color=self.get_color("component_active"),
                back_color_pressed=self.get_color("component_pressed"),
                icon=icon,
                visible=False,
            )
        # hvac mode buttons; off is the header's power button, never a mode
        entity_modes = [
            mode for mode in item.get_item_attr("hvac_modes", []) if mode != self.OFF_MODE
        ]
        if hvac_modes:
            # modes the entity lacks would only fail in set_hvac_mode
            modes = [mode for mode in hvac_modes if mode in entity_modes]
        else:
            modes = entity_modes
        modes = modes[: self.NUM_MODES]
        # the row is filled from its centre, so spare buttons stay outside
        by_slot = dict(zip(self.get_mode_slots(len(modes)), modes, strict=False))
        for slot in range(self.NUM_MODES):
            component = getattr(self.COMPONENTS, f"bt_mode_{slot + 1}")
            hvac_mode = by_slot.get(slot)
            if hvac_mode is None:
                self.set_function_component(
                    component, component.name, "hvac_mode", item=item, visible=False
                )
                continue
            self._mode_by_component[component.name] = hvac_mode
            # the mode's own palette colour while it is the active one
            color_pressed = self.get_icon_color("climate", hvac_mode)
            if color_pressed is None:
                color_pressed = self.get_color("component_active")
            self.set_function_component(
                component,
                component.name,
                "hvac_mode",
                item=item,
                icon=get_icon(CLIMATE_MAPPING.get(hvac_mode, "")),
                color_pressed=color_pressed,
                visible=True,
            )
        # fan, preset and swing buttons
        for component, fnc_name, icon, flag in self._MODE_BUTTONS:
            supported = item.supports(flag)
            self.set_function_component(
                component,
                component.name,
                fnc_name,
                icon=icon,
                visible=True,
                color=self.get_color("component_active" if supported else "text_inactive"),
                touch=supported,
            )

    def update_climate_item(self) -> None:
        if not self.item_is_available(self._climate_item):
            self.set_component_text(self.COMPONENTS.t_temp, "")
            for component in (
                self.COMPONENTS.btn_up,
                self.COMPONENTS.btn_down,
                self.COMPONENTS.x_set,
                self.COMPONENTS.t_unit,
                self.COMPONENTS.btn_up_1,
                self.COMPONENTS.btn_down_1,
                self.COMPONENTS.x_set_1,
                self.COMPONENTS.t_unit_1,
                self.COMPONENTS.btn_up_2,
                self.COMPONENTS.btn_down_2,
                self.COMPONENTS.x_set_2,
                self.COMPONENTS.t_unit_2,
                self.COMPONENTS.bt_mode_1,
                self.COMPONENTS.bt_mode_2,
                self.COMPONENTS.bt_mode_3,
                self.COMPONENTS.bt_mode_4,
                self.COMPONENTS.bt_mode_5,
                self.COMPONENTS.bt_mode_6,
                self.COMPONENTS.btn_fan,
                self.COMPONENTS.btn_preset,
                self.COMPONENTS.btn_swing,
            ):
                self.hide_component(component)
            self.update_function_component(self.FNC_BTN_R_SEC, visible=False)
            return
        item = self._climate_item
        assert item is not None
        self.update_climate_control(item)
        self.update_climate_info(item)
        self.update_hvac_modes(item)

    def get_mode_slots(self, count: int) -> list[int]:
        """The btMode slot of each of ``count`` modes, filled from the row's centre.

        The spare buttons stay at the outside edges, so four modes sit in the
        middle of the landscape row instead of starting at its left edge, and
        the portrait page's two rows are filled the same way, row by row.

        Args:
            count (int): how many mode buttons are shown

        Returns:
            list[int]: the slot of each mode, in the order the modes are given
        """
        rows = self.MODE_ROWS["portrait" if self.app.device.is_portrait else "landscape"]
        slots: list[int] = []
        first = 0
        for width in rows:
            filled = min(width, count - len(slots))
            if filled <= 0:
                break
            offset = (width - filled) // 2
            slots += [first + offset + i for i in range(filled)]
            first += width
        return slots

    def update_power_button(self, item: HAUIItem) -> None:
        """Shows the header power button, muted while the entity is off.

        It is the page's only off/on control, so it is never a mode button; a
        climate that offers no mode to switch back on to keeps it hidden.
        """
        active = item.get_item_state() != self.OFF_MODE
        self.update_function_component(
            self.FNC_BTN_R_SEC,
            visible=active or self.power_on_mode(item) is not None,
            color=self.get_color("header_accent" if active else "text_inactive"),
        )

    def power_on_mode(self, item: HAUIItem) -> str | None:
        """The mode the header power button sends to an entity without turn_on.

        The mode row lists the entity's modes in order, so the first mode the
        entity offers is the one the button sends.
        """
        modes = [mode for mode in item.get_item_attr("hvac_modes", []) if mode != self.OFF_MODE]
        return modes[0] if modes else None

    def toggle_power(self, item: HAUIItem) -> None:
        """Switches the climate off, or back on.

        Which mode a climate comes back on in is its integration's decision, so
        an entity that supports turn_on gets that action instead of a mode.
        """
        if item.get_item_state() != self.OFF_MODE:
            self.log("power off")
            item.call_item_service("set_hvac_mode", hvac_mode=self.OFF_MODE)
            return
        if item.supports(ClimateFeatures.TURN_ON):
            self.log("power on")
            item.call_item_service("turn_on")
            return
        mode = self.power_on_mode(item)
        if mode is None:
            self.log(
                "power ignored: the entity offers no mode to switch back on to",
                level="WARNING",
            )
            return
        self.log(f"power on: {mode}")
        item.call_item_service("set_hvac_mode", hvac_mode=mode)

    def update_climate_control(self, item: HAUIItem) -> None:
        self.update_setpoints(item)
        for component, _fnc_name, _icon, flag in self._MODE_BUTTONS:
            supported = item.supports(flag)
            self.update_function_component(
                component.name, touch=supported, **self.button_color_args(supported)
            )
        self.update_power_button(item)

    def update_setpoints(self, item: HAUIItem) -> None:
        # HA's frontend picks the layout by which attributes are present.
        target = item.get_item_attr("temperature")
        low = item.get_item_attr("target_temp_low")
        high = item.get_item_attr("target_temp_high")
        single = target is not None
        ranged = low is not None and high is not None
        for component, shown in (
            (self.COMPONENTS.x_set, single),
            (self.COMPONENTS.t_unit, single),
            (self.COMPONENTS.x_set_1, ranged),
            (self.COMPONENTS.t_unit_1, ranged),
            (self.COMPONENTS.x_set_2, ranged),
            (self.COMPONENTS.t_unit_2, ranged),
        ):
            if shown:
                self.show_component(component)
            else:
                self.hide_component(component)
        for component, shown in (
            (self.COMPONENTS.btn_up, single),
            (self.COMPONENTS.btn_down, single),
            (self.COMPONENTS.btn_up_1, ranged),
            (self.COMPONENTS.btn_down_1, ranged),
            (self.COMPONENTS.btn_up_2, ranged),
            (self.COMPONENTS.btn_down_2, ranged),
        ):
            self.update_function_component(component.name, visible=shown)
        if single:
            self.set_component_value(self.COMPONENTS.x_set, int(target * 10))
        if ranged:
            self.set_component_value(self.COMPONENTS.x_set_1, int(low * 10))
            self.set_component_value(self.COMPONENTS.x_set_2, int(high * 10))

    def _step_range(self, item: HAUIItem, fnc_name: str) -> None:
        low = item.get_item_attr("target_temp_low")
        high = item.get_item_attr("target_temp_high")
        if low is None or high is None:
            self.log(f"{fnc_name} ignored: entity has no target range", level="WARNING")
            return
        min_temp = item.get_item_attr("min_temp")
        max_temp = item.get_item_attr("max_temp")
        step = item.get_item_attr("target_temp_step", self._default_temp_step())
        # The bound a step is clamped against has to come from the entity: a
        # made-up 0 would send the setpoint to 0 degrees instead.
        if fnc_name == "temp_low_down" and min_temp is None:
            self.log(f"{fnc_name} ignored: entity reports no min_temp", level="WARNING")
            return
        if fnc_name == "temp_high_up" and max_temp is None:
            self.log(f"{fnc_name} ignored: entity reports no max_temp", level="WARNING")
            return
        if fnc_name == "temp_low_up":
            low = min(high, low + step)
        elif fnc_name == "temp_low_down":
            low = max(min_temp, low - step)
        elif fnc_name == "temp_high_up":
            high = min(max_temp, high + step)
        else:
            high = max(low, high - step)
        self.log(f"{fnc_name} {low}-{high}")
        item.call_item_service("set_temperature", target_temp_low=low, target_temp_high=high)

    def _default_temp_step(self) -> float:
        # target_temp_step is optional; HA's frontend steps by 1 on Fahrenheit
        # and 0.5 otherwise
        return 1.0 if self.app.get_temperature_unit() == "°F" else 0.5

    def update_climate_info(self, item: HAUIItem) -> None:
        current_temp = item.get_item_attr("current_temperature")
        unit = self.app.get_temperature_unit()
        for component in (
            self.COMPONENTS.t_unit,
            self.COMPONENTS.t_unit_1,
            self.COMPONENTS.t_unit_2,
        ):
            self.set_component_text(component, unit)
        # an entity that reports no current temperature shows none of it, the way
        # the unavailable branch above leaves the field empty
        self.set_component_text(
            self.COMPONENTS.t_temp,
            "" if current_temp is None else f"{format_number(current_temp)}{unit}",
        )

    def update_hvac_modes(self, item: HAUIItem) -> None:
        hvac_mode = item.get_item_state()
        color_active = self.get_color("component_active")
        color_inactive = self.get_color("component_text")
        color = self.get_icon_color("climate", hvac_mode) if hvac_mode is not None else None
        if color is not None:
            color_active = color
        for i in range(self.NUM_MODES):
            component = getattr(self.COMPONENTS, f"bt_mode_{i + 1}")
            mode = self._mode_by_component.get(component.name)
            if mode is None:
                continue
            active = mode == hvac_mode
            self.update_function_component(
                component.name, color=color_active if active else color_inactive
            )
            self.set_component_value(component, 1 if active else 0)

    # callback

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if not self.item_is_available(self._climate_item):
            return
        haui_item = self._climate_item
        assert haui_item is not None
        self.log(f"callback_function_component: {fnc_id}, {fnc_name}")
        if fnc_name in ("temp_up", "temp_down") and haui_item.get_item_attr("temperature") is None:
            # range modes report no single target; stepping from nothing would
            # send a bogus setpoint
            self.log(
                f"{fnc_name} ignored: entity has no single target temperature",
                level="WARNING",
            )
        elif fnc_name == "temp_up":
            temp = haui_item.get_item_attr("temperature")
            max_temp = haui_item.get_item_attr("max_temp")
            if max_temp is None:
                # the step is clamped to the entity's maximum; a made-up 0
                # would send the setpoint to 0 degrees instead
                self.log(f"{fnc_name} ignored: entity reports no max_temp", level="WARNING")
                return
            target_temp_step = haui_item.get_item_attr(
                "target_temp_step", self._default_temp_step()
            )
            temp = min(max_temp, temp + target_temp_step)
            self.log(f"temp_up {temp}")
            haui_item.call_item_service("set_temperature", temperature=temp)
        elif fnc_name == "temp_down":
            temp = haui_item.get_item_attr("temperature")
            min_temp = haui_item.get_item_attr("min_temp")
            if min_temp is None:
                self.log(f"{fnc_name} ignored: entity reports no min_temp", level="WARNING")
                return
            target_temp_step = haui_item.get_item_attr(
                "target_temp_step", self._default_temp_step()
            )
            temp = max(min_temp, temp - target_temp_step)
            self.log(f"temp_down {temp}")
            haui_item.call_item_service("set_temperature", temperature=temp)

        elif fnc_name in ("temp_low_up", "temp_low_down", "temp_high_up", "temp_high_down"):
            self._step_range(haui_item, fnc_name)
        elif fnc_name == "hvac_mode":
            hvac_mode = self._mode_by_component.get(fnc_id)
            if hvac_mode is None:
                # a slot without a mode is hidden, so this press is stale
                self.log(f"hvac_mode ignored: {fnc_id} carries no mode", level="WARNING")
                return
            haui_item.call_item_service("set_hvac_mode", hvac_mode=hvac_mode)
        elif fnc_name == "fan_mode":
            self._open_mode_select(
                haui_item, "fan_mode", self.translate("Fan"), self.callback_fan_mode
            )
        elif fnc_name == "preset_mode":
            self._open_mode_select(
                haui_item,
                "preset_mode",
                self.translate("Preset"),
                self.callback_preset_mode,
            )
        elif fnc_name == "swing_mode":
            self._open_mode_select(
                haui_item,
                "swing_mode",
                self.translate("Swing"),
                self.callback_swing_mode,
            )
        elif fnc_name == "power":
            self.toggle_power(haui_item)

    def _open_mode_select(
        self, item: HAUIItem, mode: str, title: str, callback: Callable[[str], None]
    ) -> None:
        """Open the selection popup for a fan, preset or swing mode."""
        self.log(mode)
        modes = [
            {"value": value, "name": self.translate_state("climate", value, attr=mode)}
            for value in item.get_item_attr(f"{mode}s", [])
        ]
        if len(modes) > 0:
            self.app.controller["navigation"].open_panel(
                PopupPanelKey.POPUP_SELECT,
                title=title,
                items=modes,
                selected=item.get_item_attr(mode, ""),
                selection_callback_fnc=callback,
                close_on_select=True,
            )

    def _select_mode(self, mode: str, selection: str) -> None:
        self.log(f"Got {mode.replace('_', ' ')} selection: {selection}")
        if self.item_is_available(self._climate_item):
            self._climate_item.call_item_service(f"set_{mode}", **{mode: selection})

    def callback_fan_mode(self, selection: str) -> None:
        self._select_mode("fan_mode", selection)

    def callback_preset_mode(self, selection: str) -> None:
        self._select_mode("preset_mode", selection)

    def callback_swing_mode(self, selection: str) -> None:
        self._select_mode("swing_mode", selection)

    def callback_climate_item(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: dict[str, Any]
    ) -> None:
        with self.rec_cmd:
            self.update_climate_item()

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
from ..mapping.const import ESPEvent, PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_BRIGHTNESS, ICO_COLOR, ICO_COLOR_TEMP, ICO_EFFECT, ICO_POWER
from ..utils.color import color_to_rect_pos, rect_pos_to_color
from ..utils.value import scale


class LightPage(PresetButtonsMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="light",
        page_name="light",
        page_id=14,
        label=_("Light"),
        description=_("Single light with brightness, color temperature and effects."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="light",
                required=True,
                description=_("Light entity to control brightness, color and temperature."),
                section=_("Light"),
            ),
            PageOption(
                key="show_kelvin",
                kind="bool",
                default=True,
                label=_("Show color temperature in Kelvin"),
                description=_("Show Kelvin instead of mireds. Home Assistant uses Kelvin."),
                section=_("Light"),
            ),
            preset_count_option(),
            preset_option(
                "brightness_presets",
                _("Brightness presets"),
                _(
                    "Brightness the value buttons apply while the slider sets it, in "
                    "percent, top to bottom: full at the top, as the slider runs. A slot "
                    "left empty spreads over 25-100 %."
                ),
                unit="%",
                # The row stands beside a vertical slider whose 100 % is at the top, so
                # the top button is full brightness and the spread comes down from it.
                spread_range=(100, 25),
                minimum=1,
                maximum=100,
            ),
            preset_option(
                "color_temp_presets",
                _("Color temperature presets"),
                _(
                    "Colour temperatures the value buttons apply while the slider sets "
                    "them, top to bottom: the warmest at the top, as the slider runs. A "
                    "slot left empty spreads over the light's own range."
                ),
                unit="K",
                # The slider's 100 % is the light's warmest end, which is the low kelvin,
                # so the row already runs with it and the entity's range is used as is.
                spread_range=None,
                kelvin_key="show_kelvin",
                minimum=1500,
                maximum=9000,
            ),
        ],
        can_show_popup=True,
        icon="mdi:lightbulb-outline",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        btn_light_fnc_1=Component(8, "btLightFnc1"),
        btn_light_fnc_2=Component(9, "btLightFnc2"),
        btn_light_fnc_3=Component(10, "btLightFnc3"),
        btn_light_fnc_4=Component(11, "btLightFnc4"),
        pic_color_rect=Component(12, "pColorWheel"),
        h_brightness=Component(13, "hBrightness"),
        h_color_temp=Component(14, "hColorTemp"),
        btn_power=Component(15, "bPower"),
        t_info=Component(16, "tInfo"),
        btn_add_1=Component(17, "bAdd1"),
        btn_add_2=Component(18, "bAdd2"),
        btn_add_3=Component(19, "bAdd3"),
        btn_add_4=Component(20, "bAdd4"),
        btn_add_5=Component(21, "bAdd5"),
    )

    #: the five values beside the slider, top to bottom: brightness or kelvin,
    #: whichever function the light is showing
    PRESET_BUTTONS = ("btn_add_1", "btn_add_2", "btn_add_3", "btn_add_4", "btn_add_5")

    # pColorWheel size, fixed to avoid repeated display reads
    PIC_COLOR_RECT_W = 200
    PIC_COLOR_RECT_H = 200
    # pColorWheel origin per orientation; tests/test_page_light.py checks it
    PIC_COLOR_RECT_POS = {"landscape": (125, 70), "portrait": (60, 124)}

    DEFAULT_FUNCTION = "brightness"

    # panel

    def prepare(self) -> None:

        self._title = ""
        self._light_item: HAUIItem | None = None
        self._show_kelvin = True
        self._light_functions: list[dict[str, Any]] = []
        self._current_light_function: str | None = None
        self._displayed_light_function: str | None = None
        self._touch_track = False
        self._touch_color: tuple[int, int, int] | None = None
        self._init_presets()
        self._brightness_presets: list[int | None] = []
        self._color_temp_presets: list[int | None] = []

    def start_panel(self, panel: HAUIPanel) -> None:
        # set component callbacks
        self.add_component_callback(self.COMPONENTS.pic_color_rect, self.callback_color_rect)
        self.bind_slider(self.COMPONENTS.h_brightness, self.process_brightness)
        self.bind_slider(self.COMPONENTS.h_color_temp, self.process_color_temp)
        self.on_release(self.COMPONENTS.btn_power, self.callback_power)
        # set function buttons
        power_off_btn = {
            "fnc_component": self.COMPONENTS.fnc_right_sec,
            "fnc_name": "power_off",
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
            power_off_btn,
        )
        # set light function button callbacks
        self.on_release(
            {
                self.COMPONENTS.btn_light_fnc_1: self.callback_light_function_button,
                self.COMPONENTS.btn_light_fnc_2: self.callback_light_function_button,
                self.COMPONENTS.btn_light_fnc_3: self.callback_light_function_button,
                self.COMPONENTS.btn_light_fnc_4: self.callback_light_function_button,
            }
        )
        # if kelvin should be used instead of mired
        self._show_kelvin = self.option(panel, "show_kelvin")
        item = self._resolve_panel_item(panel)
        self.set_light_item(item)
        self.setup_preset_buttons()
        self._preset_count = self.read_preset_count(panel, "brightness_presets")
        self._brightness_presets = self.read_presets(panel, "brightness_presets")
        self._color_temp_presets = self.read_presets(panel, "color_temp_presets")
        # set title
        title = panel.get_title(self.translate("Light"))
        if item is not None:
            title = item.get_name() or title
        self._title = title

    def render_panel(self, panel: HAUIPanel) -> None:
        # set basic panel info
        self.set_title(self._title)
        # only a popup opened for this light closes when it becomes unavailable
        if not self.update_functions(self.DEFAULT_FUNCTION) and panel.get("item_id", None):
            self.stop_rec_cmd(send_commands=False)
            navigation = self.app.controller["navigation"]
            navigation.close_panel()

    # misc

    def set_light_item(self, item: HAUIItem | None) -> None:
        self._light_item = item
        if not item or not item.has_item_id():
            return
        attr_names = ["state", "effect", "brightness", "rgb_color", "color_temp_kelvin"]
        for attr_name in attr_names:
            self.add_item_listener(
                item.get_item_id(), self.callback_light_item, attribute=attr_name
            )

    def get_color_temp_range(self) -> tuple[int, int] | None:
        """The light's color temperature range in kelvin, or None.

        Read on every use: an unavailable light reports no range.
        """
        if self._light_item is None:
            return None
        min_kelvin = self._light_item.get_item_attr("min_color_temp_kelvin")
        max_kelvin = self._light_item.get_item_attr("max_color_temp_kelvin")
        if min_kelvin is None or max_kelvin is None or min_kelvin >= max_kelvin:
            return None
        return min_kelvin, max_kelvin

    def get_light_function(self, fnc_name: str) -> dict | None:
        for fnc in self._light_functions:
            if fnc["name"] == fnc_name:
                return fnc
        return None

    def get_item_power(self) -> bool | None:
        if self._light_item is None:
            return None
        state = self._light_item.get_item_state()
        if state == "on":
            return True
        elif state == "off":
            return False
        return None

    def get_available_light_functions(self) -> list[dict]:
        if self._light_item is None or not self._light_item.has_item():
            return []
        entity = self._light_item.get_item()

        # check what is supported
        power = self.get_item_power()
        attr = entity.attributes
        color_modes = attr.get("supported_color_modes", [])

        # get currently available functions
        functions = []

        # brightness
        brightness = None
        if "brightness" in attr:
            brightness = bool(power)
        brightness_val = self._light_item.get_item_attr("brightness", 0)

        # color
        color = None
        color_val = 0
        list_color_modes = ["hs", "rgb", "rgbw", "rgbww", "xy"]
        if any(item in list_color_modes for item in color_modes):
            color = bool(power)

        # color temp
        color_temp = None
        color_temp_val = self._light_item.get_item_attr("color_temp_kelvin")
        if "color_temp" in color_modes and self.get_color_temp_range() is not None:
            color_temp = bool(power)

        # effects
        effect = None
        if attr.get("effect_list"):
            effect = bool(power)
        effect_val = self._light_item.get_item_attr("effect", None)

        # update light functions
        idx = 1
        for ico, name, val, status, show_info in [
            (ICO_BRIGHTNESS, "brightness", brightness_val, brightness, True),
            (ICO_COLOR, "color", color_val, color, False),
            (ICO_COLOR_TEMP, "color_temp", color_temp_val, color_temp, True),
            (ICO_EFFECT, "effect", effect_val, effect, False),
        ]:
            if status:
                function = {
                    "idx": idx,
                    "ico": ico,
                    "name": name,
                    "val": val,
                    "status": status,
                    "show_info": show_info,
                }
                functions.append(function)
                idx += 1
        return functions

    def set_light_function_details(
        self,
        idx: int,
        ico: str,
        name: str,
        val: str,
        status: bool,
        show_info: bool,
        **kwargs: Any,
    ) -> Component:
        btn = getattr(self.COMPONENTS, f"btn_light_fnc_{idx}")
        self.set_component_text(btn, ico)
        if status is True:
            if self._current_light_function is not None:
                color = self.get_color("component_text")
            else:
                color = self.get_color("component_active")
            self.set_component_touch(btn, True)
            self.set_component_text_color(btn, color)
        else:
            self.set_component_touch(btn, False)
            self.set_component_text_color(btn, self.get_color("text_inactive"))
        self.show_component(btn)
        return btn

    def set_brightness_info(self, value: int) -> None:
        fnc = self.get_light_function("brightness")
        if fnc is None:
            return
        # expected value: 0-255 -> 0-100
        if value is not None:
            conv_value = round(scale(value, (0, 255), (0, 100)))
        else:
            conv_value = 0
        if value is not None:
            txt_value = f"{conv_value}%"
        else:
            txt_value = self.translate("Off")
        self.set_component_value(self.COMPONENTS.h_brightness, conv_value)
        if self._current_light_function == "brightness":
            self.set_component_text(self.COMPONENTS.t_info, txt_value)

    def set_color_info(self, value: int) -> None:
        fnc = self.get_light_function("color")
        if fnc is None:
            return
        self.set_component_text_color(self.COMPONENTS.btn_power, value)
        self.update_color_rect()

    def set_color_temp_info(self, value: int) -> None:
        fnc = self.get_light_function("color_temp")
        color_temp_range = self.get_color_temp_range()
        if fnc is None or color_temp_range is None:
            return
        min_kelvin, max_kelvin = color_temp_range
        # expected value: kelvin max-min -> 0-100
        if value is not None:
            conv_value = round(scale(value, (max_kelvin, min_kelvin), (0, 100)))
        else:
            value = 0
            conv_value = 0
        # show only info text if value is valid
        if value > 0:
            if self._show_kelvin:
                txt_value = f"{value}K"
            else:
                # mireds are a display preference only, HA reports kelvin
                txt_value = f"{round(1_000_000 / value)}Mired"
        else:
            txt_value = ""
        self.set_component_value(self.COMPONENTS.h_color_temp, conv_value)
        if self._current_light_function == "color_temp":
            self.set_component_text(self.COMPONENTS.t_info, txt_value)

    def set_current_light_function(self, fnc: dict | None) -> None:
        names = [f["name"] for f in self.get_available_light_functions()]
        if fnc is None or fnc["name"] not in names:
            self.log(f"Unsetting function {fnc}, current: {self._current_light_function}")
            self._current_light_function = None
        else:
            self._current_light_function = fnc["name"]

    def open_effect_selection(self) -> None:
        if self._light_item is None:
            return
        navigation = self.app.controller["navigation"]
        selection = self._light_item.get_item_attr("effect_list", [])
        no_effect = self.translate("No effect")
        effects = []
        for name in selection:
            value = name
            if name == "None":
                name = no_effect
            effects.append({"value": value, "name": name})
        navigation.open_panel(
            PopupPanelKey.POPUP_SELECT,
            title=self.translate("Effect"),
            items=effects,
            selection_callback_fnc=self.callback_effect,
            close_on_select=True,
        )

    def update_functions(self, default_function: str | None = None) -> bool:
        functions = self.get_available_light_functions()
        if self._current_light_function is None and default_function is not None:
            self._current_light_function = default_function
        # check current function if it is still available
        names = [fnc["name"] for fnc in functions]
        if self._current_light_function is not None and self._current_light_function not in names:
            self._current_light_function = None

        # set functions before slider values: the set_*_info helpers look them up
        self._light_functions = functions
        for fnc in functions:
            if fnc["status"] is False or fnc["val"] is None:
                continue
            # scale raw entity values to the 0-100 sliders
            if fnc["name"] == "brightness":
                self.set_brightness_info(fnc["val"])
            elif fnc["name"] == "color_temp":
                self.set_color_temp_info(fnc["val"])
            elif fnc["name"] == "color":
                self.update_color_rect()

        # find current light function
        light_function = None
        for fnc in self._light_functions:
            if fnc["name"] == self._current_light_function:
                light_function = fnc
                break
        if self.get_item_power() is not None:
            self.update_power_button()
            self.update_light_functions(light_function)
            return True
        else:
            self.update_not_available()
        return False

    def update_light_functions(self, fnc: dict | None) -> None:
        # show function components
        to_show = None
        if fnc is not None:
            if fnc["name"] == "brightness":
                to_show = self.COMPONENTS.h_brightness
            elif fnc["name"] == "color":
                to_show = self.COMPONENTS.pic_color_rect
            elif fnc["name"] == "color_temp":
                to_show = self.COMPONENTS.h_color_temp
            # function info
            if not fnc["show_info"]:
                self.hide_component(self.COMPONENTS.t_info)
        else:
            self.hide_component(self.COMPONENTS.t_info)
        # function buttons
        for i in range(4):
            if i < len(self._light_functions):
                function = self._light_functions[i]
                btn = self.set_light_function_details(**function)
                function["btn"] = btn
                if function["name"] == self._current_light_function:
                    self.set_component_value(btn, 1)
                else:
                    self.set_component_value(btn, 0)
            else:
                idx = i + 1
                btn = getattr(self.COMPONENTS, f"btn_light_fnc_{idx}")
                self.hide_component(btn)
        # function components
        if self._displayed_light_function == "color" and to_show != self.COMPONENTS.pic_color_rect:
            self.send_cmd(f"ref {self.COMPONENTS.pic_color_rect[0]}")
        for x in [
            self.COMPONENTS.h_brightness,
            self.COMPONENTS.pic_color_rect,
            self.COMPONENTS.h_color_temp,
        ]:
            if x == to_show:
                self.show_component(x)
            else:
                self.hide_component(x)
        self._displayed_light_function = (
            fnc["name"] if fnc is not None and to_show is not None else None
        )
        if to_show in (self.COMPONENTS.h_brightness, self.COMPONENTS.h_color_temp):
            self.set_slider_color(slider=to_show, show_toggle=False)
        if fnc is not None:
            if fnc["show_info"]:
                self.show_component(self.COMPONENTS.t_info)
            self.update_light_function_info(fnc)
        self.update_presets(self.preset_values())

    def update_light_function_info(self, fnc: dict) -> None:
        name = fnc["name"]
        val = fnc["val"]
        # set value
        if name == "brightness":
            self.set_brightness_info(val)
        elif name == "color":
            self.set_color_info(val)
        elif name == "color_temp":
            self.set_color_temp_info(val)

    # presets

    def preset_values(self) -> list[tuple[int, str]] | None:
        """The values on the buttons, for the function the page is showing.

        A light shows one control at a time, so the row follows it: percentages
        while the slider sets the brightness, kelvin while it sets the colour
        temperature — and nothing for the colour wheel or an effect list, which
        take no single value.

        Both rows run the way their slider runs, top to bottom: full brightness
        down to a quarter, and the warmest colour temperature (the slider's 100 %)
        down to the coolest.
        """
        if not self.item_is_available(self._light_item):
            return None
        if self._current_light_function == "brightness":
            slots = self.preset_slots(self._brightness_presets, "brightness_presets")
            return [(value, f"{value}%") for value in slots]
        if self._current_light_function == "color_temp":
            slots = self.preset_slots(
                self._color_temp_presets,
                "color_temp_presets",
                entity_range=self.get_color_temp_range(),
            )
            return [(value, self.kelvin_label(value)) for value in slots]
        return None

    def kelvin_label(self, kelvin: int) -> str:
        """A colour temperature as the panel shows it: kelvin, or mireds."""
        if self._show_kelvin:
            return f"{kelvin}K"
        return f"{round(1_000_000 / kelvin)}Mired"

    def apply_preset(self, value: int) -> None:
        """Apply one button's value to the function the page is showing."""
        if self._light_item is None or not self.item_is_available(self._light_item):
            return
        if self._current_light_function == "brightness":
            self.process_brightness(value)
        elif self._current_light_function == "color_temp":
            self.log(f"Preset color temperature value {value}")
            if self._light_item.get_item_attr("color_temp_kelvin") != value:
                self._light_item.call_item_service("turn_on", color_temp_kelvin=value)

    def color_rect_origin(self) -> tuple[int, int]:
        """Top-left corner of ``pColorWheel`` in the TFT layout this device runs."""
        return self.PIC_COLOR_RECT_POS["portrait" if self.app.device.is_portrait else "landscape"]

    def update_color_rect(self) -> None:
        if self._current_light_function != "color":
            return
        if self._light_item is None:
            return
        rgb_color = self._light_item.get_item_attr("rgb_color")
        if rgb_color is None:
            return
        # Map RGB to (x, y) position in the rectangle
        pos_x, pos_y = color_to_rect_pos(rgb_color, self.PIC_COLOR_RECT_W, self.PIC_COLOR_RECT_H)
        # refresh picture widget to clear marker
        self.send_cmd(f"ref {self.COMPONENTS.pic_color_rect[0]}")
        if pos_x is not None and pos_y is not None and pos_x > 0 and pos_y > 0:
            self.log(f"Set color rect: {pos_x},{pos_y}")
            rect_x, rect_y = self.color_rect_origin()
            pos_x += rect_x
            pos_y += rect_y
            self.send_cmd("doevents")
            # draw circle
            color = self.get_color("component_pressed")
            self.send_cmd(f"cirs {pos_x},{pos_y},{6},{color}")

    def update_power_button(self) -> None:
        if self._light_item is None:
            return
        # update function button
        if self._light_item.get_item_state() == "on" and self._current_light_function is not None:
            color = self.get_color("component_accent")
            self.update_function_component(self.FNC_BTN_R_SEC, visible=True, color=color)
        else:
            self.update_function_component(self.FNC_BTN_R_SEC, visible=False)

        # show on / off button only if there is nothing active
        if self._light_item.get_item_state() == "on":
            rgb_color = self._light_item.get_item_attr("rgb_color")
            # on/off and brightness-only lights report no rgb_color
            color = self.parse_color(rgb_color) if rgb_color else self.get_color("entity_on")
        else:
            color = self.get_color("entity_unavailable")
        if self._current_light_function is None:
            self.set_component_text_color(self.COMPONENTS.btn_power, color)
            self.show_component(self.COMPONENTS.btn_power)
            self.set_component_touch(
                self.COMPONENTS.btn_power, self.item_is_available(self._light_item)
            )
        else:
            self.hide_component(self.COMPONENTS.btn_power)

    def update_not_available(self) -> None:
        self.log("update_not_available")
        has_entity = self._light_item is not None and self._light_item.has_item_id()
        if has_entity:
            self.set_component_text(self.COMPONENTS.t_info, self.translate("Unavailable"))
            self.set_component_text_color(
                self.COMPONENTS.t_info, self.get_color("entity_unavailable")
            )
            self.show_component(self.COMPONENTS.t_info)
        else:
            self.set_component_text(self.COMPONENTS.t_info, "")
            self.hide_component(self.COMPONENTS.t_info)
        for component in (
            self.COMPONENTS.btn_light_fnc_1,
            self.COMPONENTS.btn_light_fnc_2,
            self.COMPONENTS.btn_light_fnc_3,
            self.COMPONENTS.btn_light_fnc_4,
            self.COMPONENTS.h_brightness,
            self.COMPONENTS.pic_color_rect,
            self.COMPONENTS.h_color_temp,
            self.COMPONENTS.btn_power,
        ):
            self.hide_component(component)
        self.update_function_component(self.FNC_BTN_R_SEC, visible=False)

    # callback

    def callback_light_item(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: Any
    ) -> None:
        self.log(f"Got light item callback: {item}.{attribute}:{new}")
        with self.rec_cmd:
            if attribute == "state":
                if (
                    not self.update_functions(self.DEFAULT_FUNCTION)
                    and self.panel is not None
                    and self.panel.get("item_id", None)
                ):
                    navigation = self.app.controller["navigation"]
                    navigation.close_panel()
                    return
            elif attribute == "rgb_color":
                fnc = self.get_light_function("color")
                if fnc is None or fnc["val"] == new:
                    return
                fnc["val"] = new
                self.set_color_info(new)
            elif attribute == "brightness":
                fnc = self.get_light_function("brightness")
                if fnc is None or fnc["val"] == new:
                    return
                fnc["val"] = new
                self.set_brightness_info(new)
            elif attribute == "color_temp_kelvin":
                fnc = self.get_light_function("color_temp")
                if fnc is None or fnc["val"] == new:
                    return
                fnc["val"] = new
                self.set_color_temp_info(new)

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if fnc_id != self.FNC_BTN_R_SEC:
            return
        # right-secondary is the power-off icon, shown only while the light is
        # on; always turn off
        if self._light_item is not None:
            self._light_item.call_item_service("turn_off")

    def callback_light_function_button(self, event: HAUIEvent, component: Component) -> None:
        self.log(f"Got light function press: {component}")
        # check for current function
        matches = [f for f in self._light_functions if f["btn"] == component]
        fnc: dict | None = matches[0] if matches else None
        # the effect popup replaces this page, so draw nothing after opening it
        if fnc is not None and fnc["name"] == "effect":
            self.open_effect_selection()
            return
        # toggle current function
        if fnc is not None and fnc["name"] == self._current_light_function:
            fnc = None
        self.set_current_light_function(fnc)
        # update components
        with self.rec_cmd:
            for btn in [
                self.COMPONENTS.btn_light_fnc_1,
                self.COMPONENTS.btn_light_fnc_2,
                self.COMPONENTS.btn_light_fnc_3,
                self.COMPONENTS.btn_light_fnc_4,
            ]:
                if btn != component:
                    self.set_component_value(btn, 0)
            # make sure power button is visible if needed
            self.update_power_button()
            self.update_light_functions(fnc)
            # make sure color indicator is shown
            if fnc and fnc["name"] == "color":
                self.update_color_rect()

    def callback_color_rect(self, event: HAUIEvent, component: tuple, button_state: int) -> None:
        self.log(f"Got color rect press: {component}-{button_state}")
        if button_state:
            self._touch_track = True
            # cleared on touch end

    def callback_power(self, event: HAUIEvent, component: Component) -> None:
        self.log(f"Got power press: {component}")
        # Toggle from the entity state: the Nextion button .val is unused, and a
        # read request raced with brightness reads.
        self.process_power(0)

    def callback_effect(self, selection: list) -> None:
        self.log(f"Got effect selection: {selection}")
        if self._light_item is None:
            return
        self._light_item.call_item_service("turn_on", effect=selection)

    # event

    def process_event(self, event: HAUIEvent) -> None:
        super().process_event(event)
        # touch end on color rect
        if event.name == ESPEvent.TOUCH_END:
            if self._touch_track:
                self._touch_track = False
                # TOUCH_END carries "page_id,comp_id,pos_x,pos_y"; validate
                # before parsing.
                raw = event.as_str()
                pos_x = pos_y = 0
                if raw:
                    parts = raw.split(",")
                    if len(parts) >= 4:
                        try:
                            pos_x = int(parts[-2])
                            pos_y = int(parts[-1])
                        except ValueError, TypeError:
                            pass
                if pos_x > 0 and pos_y > 0:
                    rect_x, rect_y = self.color_rect_origin()
                    pos_x -= rect_x
                    pos_y -= rect_y
                    color = rect_pos_to_color(
                        pos_x, pos_y, self.PIC_COLOR_RECT_W, self.PIC_COLOR_RECT_H
                    )
                    self.process_color(color)

    def process_color(self, color: tuple[int, int, int]) -> None:
        if self._light_item is None:
            return
        current_color = self._light_item.get_item_attr("rgb_color", None)
        if color is not None and self._touch_color != color and current_color != color:
            self.log(f"Processing color value {color}")
            self._touch_color = color
            # Coalesce rapid color-drag events into one service call.
            item = self._light_item
            self.debouncer.call(
                "light_color", lambda: item.call_item_service("turn_on", rgb_color=color)
            )

    def process_brightness(self, brightness: int) -> None:
        self.log(
            f"Slider brightness value {brightness}"
            f" from component {self.COMPONENTS.h_brightness.name}"
        )
        if self._light_item is None:
            return
        # scale 0-100 to ha brightness range, min 1 to avoid turning off
        brightness_ha = round(scale(brightness, (0, 100), (1, 255)))
        current_brightness = self._light_item.get_item_attr("brightness")
        if current_brightness != brightness_ha:
            self._light_item.call_item_service("turn_on", brightness=brightness_ha)

    def process_color_temp(self, color_temp: int) -> None:
        self.log(
            f"Slider color_temp value {color_temp}"
            f" from component {self.COMPONENTS.h_color_temp.name}"
        )
        color_temp_range = self.get_color_temp_range()
        if self._light_item is None or color_temp_range is None:
            return
        min_kelvin, max_kelvin = color_temp_range
        # scale 0-100 from slider to color range of lamp
        color_temp_kelvin = int(scale(color_temp, (0, 100), (max_kelvin, min_kelvin)))
        if self._light_item.get_item_attr("color_temp_kelvin") != color_temp_kelvin:
            self._light_item.call_item_service("turn_on", color_temp_kelvin=color_temp_kelvin)

    def process_power(self, power: int) -> None:
        self.log(f"Processing power value {power}")
        if not self.item_is_available(self._light_item):
            return
        # Read the actual state from the entity; the Nextion .val is always 0.
        if self._light_item.get_item_state() == "on":
            self._light_item.call_item_service("turn_off")
        else:
            self._light_item.call_item_service("turn_on")

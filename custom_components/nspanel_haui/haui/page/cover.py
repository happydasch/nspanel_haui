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
from ..features import CoverFeatures
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_TILT
from ..utils.text import TextBox, fit_line

# The tInfo widget as both HMIs define it: one short line of ten characters.
_INFO_FONT = 2
_INFO_BOXES = {
    "landscape": TextBox(160, 32, 2, 10),
    "portrait": TextBox(296, 36, 2, 10),
}

# The function of the header's secondary left button: it switches the slider
# between the position and the tilt. A cover without a tilt keeps the slot for
# the navigation button the header assigns.
_TILT_FNC = "cover_tilt"


class CoverPage(PresetButtonsMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="cover",
        page_name="cover",
        page_id=20,
        label=_("Cover"),
        description=_("Cover item with open, close and position controls."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="cover",
                required=True,
                description=_(
                    "Cover entity for opening, closing and positioning window coverings."
                ),
                section=_("Cover"),
            ),
            preset_count_option(),
            preset_option(
                "position_presets",
                _("Position presets"),
                _(
                    "Positions the value buttons apply, in percent, top to bottom: open at "
                    "the top, as the slider runs. A slot left empty spreads over the whole range."
                ),
                unit="%",
                # The row stands beside a vertical slider whose 100 % is at the top, so
                # the top button is the open end and the spread comes down from it.
                spread_range=(100, 0),
                minimum=0,
                maximum=100,
            ),
        ],
        can_show_popup=True,
        icon="mdi:blinds",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        btn_up=Component(8, "bUp"),
        btn_stop=Component(9, "bStop"),
        btn_down=Component(10, "bDown"),
        h_vert_pos=Component(11, "hPos"),
        t_info=Component(12, "tInfo"),
        btn_add_1=Component(13, "bAdd1"),
        btn_add_2=Component(14, "bAdd2"),
        btn_add_3=Component(15, "bAdd3"),
        btn_add_4=Component(16, "bAdd4"),
        btn_add_5=Component(17, "bAdd5"),
    )

    #: the five positions beside the slider, top to bottom
    PRESET_BUTTONS = ("btn_add_1", "btn_add_2", "btn_add_3", "btn_add_4", "btn_add_5")

    _title = ""
    _cover_entity: HAUIItem | None = None

    # panel

    def prepare(self) -> None:
        self._init_presets()
        self._position_presets: list[int | None] = []
        self._title = ""
        self._cover_entity = None
        # whether this panel gave the header's secondary right slot to the tilt
        self._tilt_slot = False
        # whether the slider sets the tilt rather than the position
        self._tilt_mode = False

    def start_panel(self, panel: HAUIPanel) -> None:
        # set component callbacks
        self.bind_slider(self.COMPONENTS.h_vert_pos, self.process_cover_pos)
        item = self._resolve_panel_item(panel)
        # A cover with a tilt gives the header's secondary right button to the
        # switch: the page has one slider, and it sets whichever the cover is in.
        # The left slot keeps its navigation button — home, or idle on the home
        # panel — which also takes the notification indicator over from the right
        # one (`_assign_notification_fallback`).
        self._tilt_slot = self.supports_tilt(item)
        right_sec: Component | dict[str, Any] = self.COMPONENTS.fnc_right_sec
        if self._tilt_slot:
            right_sec = {
                "fnc_component": self.COMPONENTS.fnc_right_sec,
                "fnc_name": _TILT_FNC,
                "fnc_args": {"icon": ICO_TILT},
            }
        # set function buttons
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            right_sec,
        )
        # set cover button callbacks
        self.on_release(
            {
                self.COMPONENTS.btn_up: self.callback_cover_up,
                self.COMPONENTS.btn_stop: self.callback_cover_stop,
                self.COMPONENTS.btn_down: self.callback_cover_down,
            }
        )
        self.set_cover_item(item)
        self.setup_preset_buttons()
        self._preset_count = self.read_preset_count(panel, "position_presets")
        self._position_presets = self.read_presets(panel, "position_presets")
        # a cover with no position to set starts on its tilt, its only slider
        self._tilt_mode = self._tilt_slot and not self.supports_position(item)

        # set title
        self._title = self._panel_title(panel, item, self.translate("Cover"))

    def render_panel(self, panel: HAUIPanel) -> None:
        self.set_title(self._title)
        self.update_cover_entity()

    # misc

    def set_cover_item(self, item: HAUIItem | None) -> None:
        self._cover_entity = item
        if not item or not item.has_item_id():
            return
        # add listener
        self.add_item_listener(item.get_item_id(), self.callback_cover_entity)

        # the attributes the slider shows, whichever it sets
        for attribute in ("current_position", "current_tilt_position"):
            self.add_item_listener(
                item.get_item_id(), self.callback_cover_entity, attribute=attribute
            )
        for component, flag in (
            (self.COMPONENTS.btn_up, CoverFeatures.OPEN),
            (self.COMPONENTS.btn_stop, CoverFeatures.STOP),
            (self.COMPONENTS.btn_down, CoverFeatures.CLOSE),
        ):
            self.set_function_component(
                component,
                component.name,
                visible=item.supports(flag),
                color=self.get_color("component_active"),
            )
        # slider
        self.set_function_component(
            self.COMPONENTS.h_vert_pos,
            self.COMPONENTS.h_vert_pos.name,
            visible=self.supports_position(item) or self.supports_tilt(item),
        )

    def supports_position(self, item: HAUIItem | None) -> bool:
        """Whether the cover can be set to a position."""
        return bool(item and item.supports(CoverFeatures.SET_POSITION))

    def supports_tilt(self, item: HAUIItem | None) -> bool:
        """Whether the cover can be set to a tilt, the one the page dials in."""
        return bool(item and item.supports(CoverFeatures.SET_TILT_POSITION))

    def tilt_mode(self) -> bool:
        """Whether the slider sets the tilt rather than the position."""
        return self._tilt_mode and self.supports_tilt(self._cover_entity)

    def slider_attribute(self) -> str | None:
        """The attribute the slider sets, ``None`` for a cover it sets nothing on."""
        has_tilt = self.supports_tilt(self._cover_entity)
        if has_tilt and (self.tilt_mode() or not self.supports_position(self._cover_entity)):
            return "current_tilt_position"
        if self.supports_position(self._cover_entity):
            return "current_position"
        return None

    def update_cover_entity(self) -> None:
        self.set_title(self._title)
        self.update_cover_controls()
        self.update_cover_info()
        self.update_presets(self.preset_values())

    def update_cover_info(self) -> None:
        if not self.item_is_available(self._cover_entity):
            return
        item = self._cover_entity
        assert item is not None
        self.set_component_text(self.COMPONENTS.t_info, self.info_text(item))

    def info_text(self, item: HAUIItem) -> str:
        """The status line: the value the slider sets, else the cover's state.

        A tilt is named in front, so the line says what the slider does; a
        translation too long for the widget leaves the value to speak for itself.
        """
        if self.slider_attribute() == "current_tilt_position":
            tilt = item.get_item_attr("current_tilt_position")
            label = self.translate("Tilt")
            if tilt is None:
                return self.fitted_info(label)
            return self.fitted_info(f"{label} {tilt}%", f"{tilt}%")
        current_position = item.get_item_attr("current_position")
        if current_position is None:
            # covers without position support only report open/closed
            return item.translate_item_state()
        return f"{current_position}%"

    def fitted_info(self, text: str, *shorter: str) -> str:
        """The first of the candidates the status line shows whole here.

        The widget stores ten characters, so a longer text is cut rather than
        left to the display.
        """
        orientation = "portrait" if self.app.device.is_portrait else "landscape"
        return fit_line([text, *shorter], _INFO_FONT, _INFO_BOXES[orientation])

    def update_cover_controls(self) -> None:
        if not self.item_is_available(self._cover_entity):
            for component in (
                self.COMPONENTS.btn_up,
                self.COMPONENTS.btn_stop,
                self.COMPONENTS.btn_down,
                self.COMPONENTS.h_vert_pos,
            ):
                self.hide_component(component)
            self.set_component_text(self.COMPONENTS.t_info, "")
            self.update_tilt_button(False)
            return
        item = self._cover_entity
        assert item is not None
        state = item.get_item_state()
        current_position = item.get_item_attr("current_position")
        # covers without position support only report open/closed
        if current_position is None:
            fully_open = state == "open"
            fully_closed = state == "closed"
        else:
            fully_open = current_position >= 100
            fully_closed = current_position <= 0

        for component, flag, touch_enabled in (
            (self.COMPONENTS.btn_up, CoverFeatures.OPEN, not fully_open),
            (self.COMPONENTS.btn_stop, CoverFeatures.STOP, state in ["opening", "closing"]),
            (self.COMPONENTS.btn_down, CoverFeatures.CLOSE, not fully_closed),
        ):
            self.update_supported_component(
                component.name,
                item.supports(flag),
                touch=touch_enabled,
                **self.button_color_args(touch_enabled),
            )
        self.update_tilt_button(True)
        # slider, on the position or on the tilt
        attribute = self.slider_attribute()
        if attribute is None:
            self.update_function_component(self.COMPONENTS.h_vert_pos.name, visible=False)
            return
        self.set_slider_color(self.COMPONENTS.h_vert_pos, show_toggle=False)
        value = item.get_item_attr(attribute)
        # an unavailable cover reports no value
        if value is not None:
            self.set_component_value(self.COMPONENTS.h_vert_pos, value=value)
        self.update_function_component(self.COMPONENTS.h_vert_pos.name, visible=True)

    def update_tilt_button(self, visible: bool) -> None:
        """Show the header's tilt switch, lit while the slider sets the tilt."""
        if not self._tilt_slot:
            return
        self.update_function_component(
            self.FNC_BTN_R_SEC,
            visible=visible and self.supports_tilt(self._cover_entity),
            touch=True,
            color=self.get_color("header_accent" if self.tilt_mode() else "header_text"),
        )

    # presets

    def preset_values(self) -> list[tuple[int, str]] | None:
        """The positions on the buttons, top to bottom — open at the top.

        ``None`` while the slider sets no value, which hides the row.
        """
        if self.slider_attribute() is None or not self.item_is_available(self._cover_entity):
            return None
        slots = self.preset_slots(self._position_presets, "position_presets")
        return [(value, f"{value}%") for value in slots]

    def apply_preset(self, value: int) -> None:
        """Set the position — or the tilt, while the slider dials that in."""
        self.process_cover_pos(value)

    # callback

    def callback_cover_entity(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: Any
    ) -> None:
        if attribute in ["state", "current_position", "current_tilt_position"]:
            with self.rec_cmd:
                self.update_cover_entity()
        else:
            self.log(f"Unknown cover item attribute: {attribute}")

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Switch the slider between the position and the tilt."""
        if fnc_id != self.FNC_BTN_R_SEC or fnc_name != _TILT_FNC:
            return
        if not self.supports_tilt(self._cover_entity):
            return
        self._tilt_mode = not self._tilt_mode
        self.log(f"Slider sets the cover {'tilt' if self._tilt_mode else 'position'}")
        with self.rec_cmd:
            self.update_cover_entity()

    def callback_cover_up(self, event: HAUIEvent, component: Component) -> None:
        if self.item_is_available(self._cover_entity):
            self._cover_entity.call_item_service("open_cover")

    def callback_cover_stop(self, event: HAUIEvent, component: Component) -> None:
        if self.item_is_available(self._cover_entity):
            self._cover_entity.call_item_service("stop_cover")

    def callback_cover_down(self, event: HAUIEvent, component: Component) -> None:
        if self.item_is_available(self._cover_entity):
            self._cover_entity.call_item_service("close_cover")

    # event

    def process_cover_pos(self, pos: int) -> None:
        attribute = self.slider_attribute()
        tilt = attribute == "current_tilt_position"
        self.log(f"Slider cover {'tilt' if tilt else 'position'} value {pos}")
        if attribute is None or not self.item_is_available(self._cover_entity):
            return
        item = self._cover_entity
        assert item is not None
        if tilt:
            item.call_item_service("set_cover_tilt_position", tilt_position=pos)
        else:
            item.call_item_service("set_cover_position", position=pos)

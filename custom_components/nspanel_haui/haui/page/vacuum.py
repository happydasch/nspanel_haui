from __future__ import annotations

from typing import Any

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..features import VacuumFeatures
from ..mapping.const import PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import (
    ICO_BATTERY,
    ICO_FAN,
    ICO_HOME,
    ICO_LOCATE,
    ICO_PAUSE,
    ICO_PLAY,
    ICO_STOP,
)
from ..utils.icon import get_icon

BATTERY_ICON_STEP = 10
# MDI has no ``battery-0`` and no ``battery-100``: the ends of the scale are the
# outline and the full battery, the same pair Home Assistant's own icon uses.
BATTERY_ICON_EMPTY = "mdi:battery-outline"
BATTERY_ICON_FULL = "mdi:battery"

# The extra buttons under the controls, in slot order: one per feature the
# vacuum offers beyond the page's four fixed actions.
EXTRA_BUTTONS = ("btn_add_1", "btn_add_2")

#: The vacuum's rooms: ``vacuum.clean_area`` over the areas Home Assistant maps
#: to the entity.
EXTRA_ROOMS = "rooms"
#: A spot clean: ``vacuum.clean_spot``.
EXTRA_SPOT = "spot"


def _battery_icon_name(level: Any) -> str:
    """MDI battery icon name for a level in percent.

    Home Assistant computes the icon at display time, so map the level onto
    the MDI 10 % steps, whose ends are the outline and the full icon.

    Args:
        level (Any): Battery level in percent (number or numeric string)

    Returns:
        str: Icon name, e.g. ``mdi:battery-90``
    """
    try:
        pct = max(0.0, min(100.0, float(level)))
    except TypeError, ValueError:
        return BATTERY_ICON_FULL
    step = int(round(pct / BATTERY_ICON_STEP)) * BATTERY_ICON_STEP
    if step <= 0:
        return BATTERY_ICON_EMPTY
    if step >= 100:
        return BATTERY_ICON_FULL
    return f"mdi:battery-{step}"


class VacuumPage(HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="vacuum",
        page_name="vacuum",
        page_id=17,
        label=_("Vacuum"),
        description=_("Vacuum robot controls and status."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="vacuum",
                required=True,
                description=_("Vacuum robot entity for starting, stopping and returning to dock."),
                section=_("Vacuum"),
            ),
            PageOption(
                key="battery_sensor",
                kind="item",
                domain="sensor",
                description=_(
                    "Optional sensor entity reporting the battery level. "
                    "Replaces the vacuum entity's deprecated battery attributes."
                ),
                section=_("Vacuum"),
            ),
        ],
        can_show_popup=True,
        icon="mdi:robot-vacuum",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        btn_fan=Component(8, "bFan"),
        btn_action=Component(9, "bAction"),
        btn_home=Component(10, "bHome"),
        btn_locate=Component(11, "bLocate"),
        t_status=Component(12, "tStatus"),
        btn_add_1=Component(13, "bAdd1"),
        btn_add_2=Component(14, "bAdd2"),
    )

    _SIMPLE_SERVICES = {"locate": "locate", "return_home": "return_to_base"}

    _title = ""
    _vacuum_item: HAUIItem | None = None
    _battery_item: HAUIItem | None = None

    # panel

    def prepare(self) -> None:
        self._rooms: list[tuple[str, str]] = []

    def start_panel(self, panel: HAUIPanel) -> None:
        # set function buttons
        vacuum_battery = {
            "fnc_component": self.COMPONENTS.fnc_right_sec,
            # A slot with no function of its own is a free slot to the
            # auto-assignment, which hands it to the notification badge: that
            # then hides the battery on every notification event.
            "fnc_name": "battery",
            "fnc_args": {
                "icon": ICO_BATTERY,
                "visible": False,
            },
        }
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            vacuum_battery,
        )
        item = self._resolve_panel_item(panel)
        # the rooms are a mapping in Home Assistant, not a state of the entity
        self._rooms = self._read_rooms(item)
        # optional battery sensor: the vacuum's battery attributes are deprecated
        battery_sensor = self.option(panel, "battery_sensor")
        if isinstance(battery_sensor, list):
            battery_sensor = battery_sensor[0] if battery_sensor else None
        self._battery_item = self._item_from_ref(battery_sensor)
        self.set_vacuum_item(item)
        # set title
        self._title = self._panel_title(panel, item, self.translate("Vacuum"))

    def render_panel(self, panel: HAUIPanel) -> None:
        self.update_vacuum_item()

    # misc

    def set_vacuum_item(self, item: HAUIItem | None) -> None:
        self._vacuum_item = item
        # the battery sensor is independent of the vacuum entity
        if self._battery_item is not None and self._battery_item.has_item_id():
            self.add_item_listener(self._battery_item.get_item_id(), self.callback_battery_entity)
        if item is None or not item.has_item_id():
            self._render_empty_vacuum()
            return
        # add listener (vacuum entities report their activity as the state)
        self.add_item_listener(item.get_item_id(), self.callback_vacuum_entity)
        if not self.item_is_available(item):
            self._render_empty_vacuum()
            return
        # fan button
        self.set_function_component(
            self.COMPONENTS.btn_fan,
            self.COMPONENTS.btn_fan.name,
            "fan",
            color=self.get_color("component_active"),
            icon=ICO_FAN,
            visible=item.supports(VacuumFeatures.FAN_SPEED),
        )
        for component, fnc_name, icon, flag in (
            (self.COMPONENTS.btn_action, "action", ICO_PLAY, VacuumFeatures.START),
            (self.COMPONENTS.btn_home, "return_home", ICO_HOME, VacuumFeatures.RETURN_HOME),
            (self.COMPONENTS.btn_locate, "locate", ICO_LOCATE, VacuumFeatures.LOCATE),
        ):
            self.set_function_component(
                component, component.name, fnc_name, icon=icon, visible=item.supports(flag)
            )
        self.update_extra_buttons()

    def _render_empty_vacuum(self) -> None:
        """Hide vacuum controls and clear its status when no vacuum is configured."""
        has_entity = self._vacuum_item is not None and self._vacuum_item.has_item_id()
        status = self.translate("Unavailable") if has_entity else ""
        for component, fnc_name, icon in (
            (self.COMPONENTS.btn_fan, "fan", ICO_FAN),
            (self.COMPONENTS.btn_action, "action", ICO_PLAY),
            (self.COMPONENTS.btn_home, "return_home", ICO_HOME),
            (self.COMPONENTS.btn_locate, "locate", ICO_LOCATE),
        ):
            self.set_function_component(
                component,
                component.name,
                fnc_name,
                icon=icon,
                visible=False,
                touch=False,
            )
            self.update_function_component(component.name, visible=False, touch=False)
        self.set_component_text(self.COMPONENTS.t_status, status)
        self.update_extra_buttons()

    def entity_map_components(self) -> list[tuple[Component, HAUIItem]]:
        if self._battery_item is None:
            return []
        return [(self.COMPONENTS.fnc_right_sec, self._battery_item)]

    def extra_components(self) -> list[Component]:
        """The extra buttons' widgets, in slot order."""
        return [getattr(self.COMPONENTS, name) for name in EXTRA_BUTTONS]

    def _extra_actions(self) -> list[str]:
        """The extras this vacuum offers, in the order the buttons show them.

        Rooms need both the feature and a mapping to clean: an area clean with
        no area mapped to the vacuum has nothing to offer.
        """
        item = self._vacuum_item
        if not self.item_is_available(item):
            return []
        actions: list[str] = []
        if self._rooms and item.supports(VacuumFeatures.CLEAN_AREA):
            actions.append(EXTRA_ROOMS)
        if item.supports(VacuumFeatures.CLEAN_SPOT):
            actions.append(EXTRA_SPOT)
        return actions

    def _extra_label(self, action: str | None) -> str:
        """The text a button carries for ``action``."""
        if action == EXTRA_ROOMS:
            return self.translate("Rooms")
        if action == EXTRA_SPOT:
            return self.translate("Spot")
        return ""

    def update_extra_buttons(self) -> None:
        """Draw the extra buttons: one per feature the vacuum offers.

        They fill from the first slot, so a vacuum with one extra leaves the
        other hidden instead of showing a hole in the row.
        """
        actions = self._extra_actions()
        for index, component in enumerate(self.extra_components()):
            action = actions[index] if index < len(actions) else None
            self.set_function_component(
                component,
                component.name,
                "extra",
                action=action,
                text=self._extra_label(action),
                color=self.get_color("component_active"),
                back_color_pressed=self.get_color("component_pressed"),
                visible=action is not None,
            )

    def _read_rooms(self, item: HAUIItem | None) -> list[tuple[str, str]]:
        """The rooms Home Assistant maps to the vacuum for ``vacuum.clean_area``."""
        if item is None or not item.has_item_id():
            return []
        rooms = self.app.get_clean_areas(item.get_item_id())
        if not rooms and item.supports(VacuumFeatures.CLEAN_AREA):
            self.log(
                f"{item.get_item_id()} cleans by room, but no area is mapped to it: "
                "map its rooms in Home Assistant to get the room list"
            )
        return rooms

    def update_vacuum_item(self) -> None:
        self.set_title(self._title)
        self.update_battery()
        if not self.item_is_available(self._vacuum_item):
            self._render_empty_vacuum()
            return
        item = self._vacuum_item
        assert item is not None
        state = item.get_item_state()
        for component, flag in (
            (self.COMPONENTS.btn_fan, VacuumFeatures.FAN_SPEED),
            (self.COMPONENTS.btn_action, VacuumFeatures.START),
            (self.COMPONENTS.btn_home, VacuumFeatures.RETURN_HOME),
            (self.COMPONENTS.btn_locate, VacuumFeatures.LOCATE),
        ):
            function = self.get_function_components().get(component.name)
            if function is not None and function.get("current_visible") is False:
                supported = item.supports(flag)
                self.update_function_component(component.name, visible=supported, touch=supported)
        # status text
        status_text = item.translate_item_state()
        self.set_component_text(self.COMPONENTS.t_status, status_text)
        # pause/start/stop button
        pause, start, stop = False, False, False
        if state in ["cleaning", "returning"]:
            pause = item.supports(VacuumFeatures.PAUSE)
            stop = item.supports(VacuumFeatures.STOP)
        # vacuum.start resumes a paused vacuum
        elif state in ["docked", "idle", "paused"]:
            start = item.supports(VacuumFeatures.START)
        active = True
        if start:
            icon = ICO_PLAY
        elif pause:
            icon = ICO_PAUSE
        elif stop:
            icon = ICO_STOP
        else:
            icon = ICO_PLAY
            active = False
        self.update_function_component(
            self.COMPONENTS.btn_action.name,
            touch=active,
            icon=icon,
            **self.button_color_args(active),
        )
        # home button
        active = state != "docked"
        self.update_function_component(
            self.COMPONENTS.btn_home.name, touch=active, **self.button_color_args(active)
        )
        # locate button
        active = item.supports(VacuumFeatures.LOCATE)
        self.update_function_component(
            self.COMPONENTS.btn_locate.name,
            touch=active,
            **{**self.button_color_args(active), "color": self.get_color("component_accent")},
        )
        self.update_extra_buttons()

    def update_battery(self) -> None:
        """Header battery icon from the configured sensor.

        The vacuum's deprecated battery attributes are never read.
        """
        if self._battery_item is None or not self._battery_item.has_item_id():
            return
        icon = self._battery_item.get_item_attr("icon", None)
        if not icon:
            icon = _battery_icon_name(self._battery_item.get_item_state())
        if icon is None:
            return
        self.update_function_component(self.FNC_BTN_R_SEC, icon=get_icon(icon), visible=True)

    # callback

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if not self.item_is_available(self._vacuum_item):
            return
        # header
        item = self._vacuum_item
        state = self._vacuum_item.get_item_state()
        if fnc_name == "fan":
            speeds = [
                {"name": self.translate_state("vacuum", value, attr="fan_speed"), "value": value}
                for value in item.get_item_attr("fan_speed_list", [])
            ]
            if len(speeds) > 0:
                self.app.controller["navigation"].open_panel(
                    PopupPanelKey.POPUP_SELECT,
                    title=self.translate("Fan"),
                    items=speeds,
                    selected=item.get_item_attr("fan_speed", ""),
                    selection_callback_fnc=self.callback_fan_speed,
                    close_on_select=True,
                )
        elif fnc_name == "action":
            if state in ["cleaning", "returning"]:
                # same preference as the icon: pause if supported, else stop
                item.call_item_service("pause" if item.supports(VacuumFeatures.PAUSE) else "stop")
            else:
                item.call_item_service("start")
        elif fnc_name in self._SIMPLE_SERVICES:
            item.call_item_service(self._SIMPLE_SERVICES[fnc_name])
        elif fnc_name == "extra":
            self.callback_extra(self._fnc_items[fnc_id]["fnc_args"].get("action"))
        else:
            self.log(f"{fnc_id}, {fnc_name}")

    def callback_vacuum_entity(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: dict[str, Any]
    ) -> None:
        if attribute == "state":
            with self.rec_cmd:
                self.update_vacuum_item()
        else:
            self.log(f"Unknown vacuum item attribute: {attribute}")

    def callback_battery_entity(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: dict[str, Any]
    ) -> None:
        if attribute == "state":
            with self.rec_cmd:
                self.update_battery()
        else:
            self.log(f"Unknown battery sensor attribute: {attribute}")

    def callback_fan_speed(self, selection: Any) -> None:
        if not self.item_is_available(self._vacuum_item):
            return
        self.log(f"Got fan speed selection: {selection}")
        self._vacuum_item.call_item_service("set_fan_speed", fan_speed=selection)

    def callback_extra(self, action: Any) -> None:
        """Run the extra button holding ``action``."""
        if not self.item_is_available(self._vacuum_item):
            return
        if action == EXTRA_ROOMS:
            self.open_room_list()
        elif action == EXTRA_SPOT:
            self._vacuum_item.call_item_service("clean_spot")
        else:
            self.log(f"Unknown vacuum extra action: {action}")

    def open_room_list(self) -> None:
        """Offer the mapped rooms; every one picked is cleaned in one area clean.

        The list stays open while the rooms are picked — each tap marks its row
        and the title counts them — and the header's check button starts the
        clean for all of them.
        """
        items = [{"name": name, "value": area_id} for area_id, name in self._rooms]
        if not items:
            self.log("No area is mapped to the vacuum, so there is no room to clean")
            return
        self.app.controller["navigation"].open_panel(
            PopupPanelKey.POPUP_SELECT,
            title=self.translate("Rooms"),
            items=items,
            multiple=True,
            confirm=True,
            selection_callback_fnc=self.callback_room,
        )

    def callback_room(self, selection: Any) -> None:
        """Clean the rooms picked in the room list, in one area clean."""
        if not self.item_is_available(self._vacuum_item):
            return
        areas = list(selection) if isinstance(selection, list) else [selection]
        if not areas:
            self.log("No room was picked, so nothing is cleaned")
            return
        self.log(f"Cleaning {len(areas)} room(s): {areas}")
        self._vacuum_item.call_item_service("clean_area", cleaning_area_id=areas)

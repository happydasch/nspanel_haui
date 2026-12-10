"""The display's row of shortcut buttons, shared by the pages that show items.

The ``bEntity`` buttons along the bottom of the info and camera pages (and
the clock page's own row) show one item each: the item's icon in the
item's colour, and a release opens it — a toggle, a panel, a script — exactly as a
grid tile or a list row does. The button itself is not a switch: it sits flat on
the page in the page's own colour, and only a press lifts it.

A page that compiles a label under each button (the info, camera and clock pages'
``tEntity`` widgets) lists them in ``ENTITY_LABELS``, in the same slot order, and each one
carries its item's own reading — the value the item shows everywhere else, with the unit
it is measured in — fitted to the small label widget.

A page lists the buttons it offers in ``ENTITY_BAR``, in slot order; the ``items``
option of its descriptor offers one entry per slot.

A page whose HMI covers each shortcut with a hotspot lists it in ``ENTITY_OVERLAYS``,
in the same slot order. The hotspot spans the button and the label under it and takes
the whole shortcut's tap — the display reports the hotspot, and its own event code
forwards the press look to the button beneath, so a tap anywhere on a shortcut runs
its item once.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, ClassVar

from ...mapping.descriptor import PageOption, _
from ...utils.text import TextBox, fit_line
from ...utils.value import format_reading

if TYPE_CHECKING:
    from ....hub.app import NSPanelHAUI
    from ..component import Component, ComponentRegistry
    from ..haui_item import HAUIItem
    from ..haui_panel import HAUIPanel

#: The function name the bar's buttons carry; a press executes their item.
FNC_ITEM = "item"

SECTION = _("Shortcuts")

#: A shortcut's label widget, as both HMIs compile it (w, h, borderw, txt_maxl);
#: ``tests/test_page_info.py`` checks it against both layouts.
LABEL_BOXES: dict[str, TextBox] = {
    "landscape": TextBox(50, 24, 2, 10),
    "portrait": TextBox(50, 24, 2, 10),
}
#: The font the labels are compiled in.
LABEL_FONT = 0


def label_text(item: HAUIItem | None, portrait: bool) -> str:
    """A shortcut's label: its item's reading, fitted to the label widget.

    The reading is the one the item shows everywhere else (``get_value()`` and the unit
    it is measured in, the way a card draws it), so a sensor reads the same here as on a
    row. A reading too wide for the 50 px label loses its unit before it is cut: a
    temperature is more use without its ``°C`` than as ``21.5°..``. An empty slot, a
    ``skip`` entry and an item with no reading (a ``navigate`` entry) have no label.
    """
    if item is None or item.is_skip():
        return ""
    value = str(item.get_value() or "")
    reading = format_reading(value, item.get_reading_unit())
    if not reading.strip():
        return ""
    candidates = [reading] if value in ("", reading) else [reading, value]
    return fit_line(candidates, LABEL_FONT, LABEL_BOXES["portrait" if portrait else "landscape"])


def draw_entity_label(page: Any, label: Component, item: HAUIItem | None, color: int) -> None:
    """Draw one shortcut's label in the item's colour, or hide it for an empty slot."""
    text = label_text(item, page.app.device.is_portrait)
    if not text:
        page.hide_component(label)
        return
    page.set_component_text_color(label, color)
    page.set_component_text(label, text)
    page.show_component(label)


def item_bar_option(slots: int) -> PageOption:
    """The ``items`` option of a page whose bar has ``slots`` buttons."""
    return PageOption(
        key="items",
        kind="item_list",
        section=SECTION,
        description=_("Additional items to display in this panel's button row."),
        max_items=slots,
    )


class EntityBarMixin:
    """A page's item buttons: ids from ``ENTITY_BAR``, slot order left to right."""

    #: Registry attribute names of the buttons this page offers for items.
    ENTITY_BAR: ClassVar[tuple[str, ...]] = ()
    #: Registry attribute names of the labels under those buttons, in the same order.
    ENTITY_LABELS: ClassVar[tuple[str, ...]] = ()
    #: Registry attribute names of the tap hotspots over those shortcuts, same order.
    ENTITY_OVERLAYS: ClassVar[tuple[str, ...]] = ()

    if TYPE_CHECKING:
        app: NSPanelHAUI
        COMPONENTS: ClassVar[ComponentRegistry]
        _entity_bar_items: list[HAUIItem]
        _fnc_items: dict[str, dict[str, Any]]

        def get_color(self, key: str) -> int: ...
        def set_component_text(self, component: Component, text: str) -> None: ...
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
        def set_function_component(
            self, component: Any, fnc_id: str, fnc_name: str | None = None, **fnc_args: Any
        ) -> None: ...
        def update_function_component(
            self, fnc_id: str, update_fnc_name: str | None = None, **kwargs: Any
        ) -> None: ...
        def _build_items_from_panel(self, panel: HAUIPanel, *keys: str) -> list[HAUIItem]: ...
        def listen_items(self, items: list[HAUIItem], render: Callable[[], None]) -> None: ...
        def execute_item(self, item: HAUIItem) -> None: ...

    def _init_entity_bar(self) -> None:
        """Reset the bar's state; call from ``prepare()``."""
        self._entity_bar_items: list[HAUIItem] = []

    def entity_bar_components(self) -> list[Component]:
        """The bar's widgets in slot order."""
        return [getattr(self.COMPONENTS, name) for name in self.ENTITY_BAR]

    def entity_label_components(self) -> list[Component]:
        """The labels under the bar's widgets, in the same slot order."""
        return [getattr(self.COMPONENTS, name) for name in self.ENTITY_LABELS]

    def entity_overlay_components(self) -> list[Component]:
        """The hotspots over the bar's shortcuts, in the same slot order."""
        return [getattr(self.COMPONENTS, name) for name in self.ENTITY_OVERLAYS]

    def setup_entity_bar(self, panel: HAUIPanel) -> None:
        """Register the bar's buttons and follow their items; call from ``start_panel()``.

        Registering them up front means ``config_panel`` wires their callbacks even
        for a panel without items, and ``update_entity_bar`` then only sets icons
        and colours.
        """
        for component in self.entity_bar_components():
            # Flat on the page, like every other icon button: only a press lifts. A
            # ground of its own reads as a switch, and this button is not one — its
            # item's state is the icon's colour, never the button's background.
            self.set_component_back_color(component, self.get_color("background"))
            self.set_component_back_color_pressed(component, self.get_color("component_pressed"))
            self.set_function_component(component, component.name, FNC_ITEM, visible=False)
        for component in self.entity_overlay_components():
            # A hotspot has no text, icon or colour of its own: it only carries the
            # slot's item, so a tap anywhere on the shortcut runs it.
            self.set_function_component(
                component, component.name, FNC_ITEM, visible=False, no_color=True
            )
        self._entity_bar_items = self._build_items_from_panel(panel, "items")[
            : len(self.ENTITY_BAR)
        ]
        if self._entity_bar_items:
            self.listen_items(self._entity_bar_items, self.update_entity_bar)

    def update_entity_bar(self) -> None:
        """Draw each slot's item; call from ``render_panel()``.

        A slot holding a ``skip`` item stays empty: the entry only reserves the
        place, so the buttons after it do not move up.
        """
        total = len(self._entity_bar_items)
        labels = self.entity_label_components()
        overlays = self.entity_overlay_components()
        for slot, component in enumerate(self.entity_bar_components()):
            item = self._entity_bar_items[slot] if slot < total else None
            if item is not None and item.is_skip():
                item = None
            color = item.get_color() if item is not None else self.get_color("text")
            self.set_function_component(
                component,
                component.name,
                FNC_ITEM,
                item=item,
                icon=item.get_icon() if item is not None else "",
                color=color,
                back_color_pressed=self.get_color("component_pressed"),
                visible=item is not None,
            )
            self.update_function_component(component.name)
            if slot < len(labels):
                draw_entity_label(self, labels[slot], item, color)
            if slot < len(overlays):
                # The hotspot covers the button and its label: it goes with the slot the
                # button shows, and holds the same item, so its tap runs that item.
                overlay = overlays[slot]
                self.set_function_component(
                    overlay,
                    overlay.name,
                    FNC_ITEM,
                    item=item,
                    visible=item is not None,
                    no_color=True,
                )
                self.update_function_component(overlay.name)

    def callback_entity_bar(self, fnc_id: str, fnc_name: str) -> bool:
        """Execute the item of a bar button; False when ``fnc_name`` is not the bar's."""
        if fnc_name != FNC_ITEM:
            return False
        item: Any = self._fnc_items.get(fnc_id, {}).get("fnc_args", {}).get("item")
        if item is not None:
            self.execute_item(item)
        return True

"""Represents a page on the Nextion display."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from functools import partial
from typing import TYPE_CHECKING, Any, ClassVar, TypeGuard

if TYPE_CHECKING:
    from ...hub.app import NSPanelHAUI
    from ..mapping.color import Theme
    from ..mapping.descriptor import PageDescriptor

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_base import HAUIBase
from ..abstract.haui_event import HAUIEvent
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_panel import HAUIPanel
from ..mapping.color import tft_supports_foreground_globals
from ..mapping.const import InternalItemType, NotifEvent, PopupPanelKey
from ..utils.item import power_service
from ..utils.text import TextBox, fit_line, text_width
from .mixins.component_mixin import ComponentMixin
from .mixins.function_btn_mixin import FunctionButtonMixin
from .mixins.touch_input_mixin import TouchInputMixin

# entity_map() key of the panel's main entity; Nextion widget names cannot hold "#".
PAGE_ENTITY_KEY = "#page"

# How long a confirmation question waits for an answer before it closes itself.
# The notify popup holds the idle page off while it is shown, so a question
# nobody answers would otherwise leave the display on it.
CONFIRM_TIMEOUT = 15


class HAUIPage(TouchInputMixin, FunctionButtonMixin, ComponentMixin, HAUIBase):
    """Represents a page on the nextion display.

    Every page on the display needs a page defined here to
    be able to interact with the components.

    - Process events on page
    - Render panel on page
    - Main logic for panels
    """

    COMPONENTS: ClassVar[ComponentRegistry] = ComponentRegistry(
        fnc_left_pri=Component(3, "bFncLPri"),
        fnc_left_sec=Component(4, "bFncLSec"),
        fnc_right_pri=Component(5, "bFncRPri"),
        fnc_right_sec=Component(6, "bFncRSec"),
    )
    DESCRIPTOR: ClassVar[PageDescriptor]

    # Pages with non-standard color palettes (about, clock, clocktwo, weather)
    # should set this to ``False`` so the page's built-in palette is used instead.
    USE_SYSTEM_COLORS: ClassVar[bool] = True

    # "dark" until the page calls ``set_background_mode()`` with its panel.
    _background_variant: str = "dark"

    # The background picture the page was drawn on, as ``set_background_mode()``
    # resolved it (a picture name, not the option), the minute tick that follows a
    # seasonal one, and the day's sunrise and sunset as that resolution cached them;
    # ``release_ticks()`` drops the tick again.
    _background_picture: str = ""
    _background_tick: Any = None
    _sun_times: Any = None

    # The header title widget (``tTitle``) as the HMIs define it, per
    # orientation.  A page whose title widget differs overrides these.
    TITLE_BOX: ClassVar[dict[str, TextBox]] = {
        "landscape": TextBox(250, 50, 2, 40),
        "portrait": TextBox(320, 50, 2, 40),
    }
    TITLE_FONT: ClassVar[int] = 1

    # Popup opened by execute_item() for a domain without ``popup_key``;
    # mapping/panel.py derives the popup aliases from it.
    DEFAULT_POPUPS: ClassVar[dict[str, str]] = {
        "light": PopupPanelKey.POPUP_LIGHT,
        "media_player": PopupPanelKey.POPUP_MEDIA_PLAYER,
        "vacuum": PopupPanelKey.POPUP_VACUUM,
        "cover": PopupPanelKey.POPUP_COVER,
        "fan": PopupPanelKey.POPUP_FAN,
        "climate": PopupPanelKey.POPUP_CLIMATE,
        "alarm_control_panel": PopupPanelKey.POPUP_ALARM,
        "camera": PopupPanelKey.POPUP_CAMERA,
    }

    # item options a popup keeps from the item that opened it
    _POPUP_ITEM_OVERRIDES = ("name", "icon", "color", "value", "state")

    def __init__(self, app: NSPanelHAUI, config: dict[str, Any] | None = None) -> None:
        super().__init__(app, config)
        self.page_id = int(self.get("page_id"))
        # current panel
        self.panel: HAUIPanel | None = None
        # what prepare_page_load() sent ahead of the page switch
        self._load_commands: list[str] | None = None
        # function items, components
        self._fnc_items: dict = {}
        # function button inverse lookup: comp_id -> fnc_id
        self._fnc_id_by_component: dict[int, str] = {}
        # item state listener handles, with their metadata for debugging
        self._handles: list[str] = []
        self._listener_meta: dict[str, dict] = {}
        self._init_touch_input()
        # subclass init hook
        self.prepare()

    def prepare(self) -> None:
        """Set the page's per-panel defaults; override instead of ``__init__``.

        Called again before every ``start_panel``, so nothing carries over to
        the next panel.
        """

    # part

    def stop_part(self) -> None:
        """Stop the page part."""
        self._reset_touch_input()
        self.set_panel(None)

    # panel lifecycle

    def set_panel(self, panel: HAUIPanel | None) -> None:
        """Show ``panel`` on this page (or close it with None)."""
        from ..mapping.panel import PAGE_MAPPING

        # prepare panel
        if self.panel is not None:
            self.stop_panel(self.panel)
        self.panel = panel
        if panel is None:
            self.log(f"Page {PAGE_MAPPING.get(self.page_id)} | closed")
            return
        panel_key = panel.get("key", "")
        panel_type = panel.get_type()
        self.log(f"Page {PAGE_MAPPING.get(self.page_id)} | Panel: {panel_key} ({panel_type})")
        self.prepare()

        # Batch all lifecycle writes so rapid service calls cannot overrun
        # Nextion's serial buffer. The batch also coalesces hide/show writes.
        rendered = False
        self._fnc_items = {}
        with self.rec_cmd:
            self._apply_theme_foregrounds()
            self.start_panel(panel)

            self.config_panel(panel)
            if self.before_render_panel(panel):
                self.log(
                    f"Rendering panel {panel.id}",
                    level="DEBUG",
                )
                self._render_function_components()
                self.render_panel(panel)
                rendered = True

        self.after_render_panel(panel, rendered)

    def refresh_panel(self) -> None:
        """Refreshes the current panel.

        This gives the possibility to update the panel.
        """
        if self.panel is None:
            return
        self.log(
            f"Refreshing panel {self.panel.id}",
            level="DEBUG",
        )
        with self.rec_cmd:
            self.render_panel(self.panel)

    def _render_function_components(self) -> None:
        """Send the current state of all registered function components.

        All components are rendered (including hidden ones) so that same-page
        panel transitions correctly hide components that were visible in the
        previous panel. Batch dedup collapses hide-then-show sequences to show.
        """
        for fnc_id in self._fnc_items:
            self.update_function_component(fnc_id)

    def _supports_theme_foreground_globals(self) -> bool:
        """Whether the installed TFT declares the body foreground globals."""
        return tft_supports_foreground_globals(self.app.device.device_info.get("tft_version"))

    def _apply_theme_foregrounds(self) -> None:
        """Send body foregrounds only when the installed TFT cannot paint them itself."""
        if self._supports_theme_foreground_globals():
            return
        from ..mapping.panel import PAGE_MAPPING
        from ..mapping.theme_foregrounds import THEME_FOREGROUNDS

        for name, key in THEME_FOREGROUNDS.get(PAGE_MAPPING.get(self.page_id, ""), ()):
            self.send_cmd(f"{name}.pco={self.get_color(key)}")

    def page_load_commands(self, panel: HAUIPanel) -> list[str]:
        """The commands the display reads while it loads this page.

        Solid pages paint themselves from the theme globals there; a picture
        background extends this.
        """
        # The panel's theme, not get_color(): own-palette pages read none of
        # it, and the globals outlive this page on the display.
        return panel.theme.display_commands(
            foreground_globals=self._supports_theme_foreground_globals()
        )

    def prepare_page_load(self, panel: HAUIPanel) -> None:
        """Send ``page_load_commands()``; call right before goto_page."""
        self._load_commands = self.page_load_commands(panel)
        with self.rec_cmd:
            for cmd in self._load_commands:
                self.send_cmd(cmd)

    @property
    def load_commands(self) -> list[str]:
        """The commands ``prepare_page_load`` sent ahead of loading this page.

        Raises:
            RuntimeError: If the page was never prepared for loading.
        """
        if self._load_commands is None:
            raise RuntimeError("The page was not prepared for loading")
        return list(self._load_commands)

    def option(self, panel: HAUIPanel, key: str) -> Any:
        """The panel's value for one of this page's options, or its descriptor default."""
        defaults: dict[str, Any] = {}
        for klass in reversed(type(self).__mro__):
            descriptor = klass.__dict__.get("DESCRIPTOR")
            if descriptor is not None:
                defaults.update({o.key: o.default for o in descriptor.options or []})
        return panel.get(key, deepcopy(defaults[key]))

    def is_loaded_for(self, panel: HAUIPanel) -> bool:
        """Whether the display loaded this page with what ``panel`` reads."""
        return self._load_commands == self.page_load_commands(panel)

    def start_panel(self, panel: HAUIPanel) -> None:
        """Called when a panel is started.

        This method should be overwritten in the page. No need to call super.

        Args:
            panel (HAUIPanel): Current panel
        """

    def config_panel(self, panel: HAUIPanel) -> None:
        """Sets up the header buttons and registers the function components.

        Header slots ``start_panel`` registered without a function get the
        default one for ``header_panel(panel)`` (``_auto_assign_fncs``).

        Args:
            panel (HAUIPanel): Current panel
        """
        header = (self.FNC_BTN_L_PRI, self.FNC_BTN_L_SEC, self.FNC_BTN_R_PRI, self.FNC_BTN_R_SEC)
        if any(fnc_id in self._fnc_items for fnc_id in header):
            self._auto_assign_fncs(self.header_panel(panel))

        # special case, single nav panel
        # swap secondary buttons with primary buttons, since nav is not used
        nav_panels = self.app.device_config.get_panels(True)
        if len(nav_panels) <= 1:
            self._swap_slots_if_single_nav(self.FNC_BTN_L_PRI, self.FNC_BTN_L_SEC)
            self._swap_slots_if_single_nav(self.FNC_BTN_R_PRI, self.FNC_BTN_R_SEC)

        # register function items (rendering deferred to render batch)
        self._fnc_id_by_component.clear()
        for fnc_id, fnc_item in self._fnc_items.items():
            comp = fnc_item["fnc_component"]
            # Function buttons act on release; skip components the page bound
            # itself (e.g. a slider).
            if comp.id not in self._callback_map:
                self.on_release(
                    comp,
                    lambda event, component: self.callback_function_components(event, component, 0),
                )
            self._fnc_id_by_component[comp.id] = fnc_id

    def header_panel(self, panel: HAUIPanel) -> HAUIPanel:
        """The panel whose navigation state picks the default header buttons.

        Args:
            panel (HAUIPanel): Current panel
        """
        return panel

    def before_render_panel(self, panel: HAUIPanel) -> bool:
        """Called before the panel is rendered.

        This method should be overwritten in the page.

        Args:
            panel (HAUIPanel): Current panel

        Returns:
            bool, if False then panel will not be rendered
        """
        return True

    def render_panel(self, panel: HAUIPanel) -> None:
        """Called when the panel is rendered.

        This method should be overwritten in the page.

        Args:
            panel (HAUIPanel): Current panel
        """

    def after_render_panel(self, panel: HAUIPanel, rendered: bool) -> None:
        """Called after the panel is rendered.

        This gives the possibility to execute some checks after showing panel.

        Args:
            panel (HAUIPanel): Current panel
            rendered (bool): Was the panel rendered
        """

    def stop_panel(self, panel: HAUIPanel) -> None:
        """Called when a panel is stopped.

        Clears all item state listeners, then calls ``_stop_panel()``
        so subclasses can do their own cleanup without calling super.

        Args:
            panel (HAUIPanel): Current panel
        """
        for handle in list(self._handles):
            self.app.cancel_listen_state(handle)
        self._handles.clear()
        self._listener_meta.clear()
        self._clear_component_callbacks()
        self._stop_panel(panel)

    def _stop_panel(self, panel: HAUIPanel) -> None:
        """Subclass hook for panel cleanup.

        Override this instead of ``stop_panel``.  No need to call super.
        """

    # display

    @property
    def theme(self) -> Theme:
        """Return the current panel theme, or the device theme before a panel is set."""
        return self.panel.theme if self.panel is not None else self.app.theme

    def get_color(self, key: str) -> int:
        """Return the selected theme's color, or the palette of the page's background."""
        if not self.USE_SYSTEM_COLORS:
            return self.theme.get_background_color(key, self._background_variant)
        return super().get_color(key)

    def set_title(
        self, title: str, component: Component | None = None, *, reserve: str = ""
    ) -> None:
        """Set a header title, checked against the title widget.

        Every title shown on the display goes through this method, so a title
        that is wider than the widget (or longer than its text storage) is cut
        to fit and ends in ".." instead of being clipped by the Nextion.

        Args:
            title: Title text, already translated.
            component: Title widget; defaults to this page's ``title``.
            reserve: Text that must stay visible after the title, such as a
                notification's page counter.  It is never cut; the title is
                shortened to leave room for it.
        """
        component = component or self.COMPONENTS.title
        fitted = self._fit_title(title, reserve)
        if fitted != f"{title} {reserve}".strip():
            self.log(
                f"Title {title!r} is longer than the title widget; showing {fitted!r}",
                level="DEBUG",
            )
        self.set_component_text(component, fitted)

    def _fit_title(self, title: str, reserve: str = "") -> str:
        """Fit *title* into the title widget, leaving *reserve* visible."""
        box = self._title_box()
        if not reserve:
            return fit_line([title], self.TITLE_FONT, box)
        gap = f" {reserve}"
        room = TextBox(
            box.width - text_width(gap, self.TITLE_FONT),
            box.height,
            box.border,
            box.max_len - len(gap.encode()),
        )
        base = fit_line([title], self.TITLE_FONT, room)
        return f"{base}{gap}" if base else reserve

    def _title_box(self) -> TextBox:
        """The title widget geometry for this device's orientation."""
        return self.TITLE_BOX["portrait" if self.app.device.is_portrait else "landscape"]

    def set_slider_color(self, slider: Component, show_toggle: bool = True) -> None:
        """Set the slider handle colour; the page's theme paints the track."""
        if show_toggle:
            self.set_component_text_color(slider, self.get_color("component_active_dark"))
        else:
            self.set_component_text_color(slider, self.get_color("component_pressed"))

    def suspends_auto_page(self) -> bool:
        """Whether this page prevents automatic navigation to the idle page."""
        return False

    def suspends_auto_dimming(self) -> bool:
        """Whether this page keeps the display lit instead of dimming out.

        Dimming and display-off are the firmware's, driven by its single
        interaction clock, so a page that suspends them has that clock rewound
        on every inactivity tick: the panel stays at full brightness until the
        page stops holding it.
        """
        return False

    # items

    def _make_item(self, config: dict | None) -> HAUIItem:
        """Create a page item using the current panel's theme."""
        return HAUIItem(self.app, config, theme=self.theme)

    def _build_items_from_panel(self, panel: HAUIPanel, *keys: str) -> list[HAUIItem]:
        """Build HAUIItem list from a panel's item config keys.

        Reads each key in order. For each key, a list adds each entry
        as a separate item; a dict or entity-ID string adds one item. Strings
        are normalized to the ``{"item": ...}`` config expected by HAUIItem.
        A ``skip`` entry is built too: it keeps its place in the list so the
        entries after it stay where they are, and the page leaves that place
        empty (``HAUIItem.is_skip()``).

        Args:
            panel: The panel whose item config to read.
            *keys: Config key(s) to read item entries from.

        Returns:
            List of HAUIItem objects.
        """
        items: list[HAUIItem] = []
        for key in keys:
            val = panel.get(key, None)
            entries = val if isinstance(val, list) else [val] if val is not None else []
            for entry in entries:
                config = {"item": entry} if isinstance(entry, str) else entry
                items.append(self._make_item(config))
        return items

    @staticmethod
    def _extract_entity_id(value: Any) -> str | None:
        """Extract an entity ID from a config value that is a plain string or ``{item: ...}``.

        The frontend serializes ``kind="item"`` fields through ``serializeItem()``,
        which stores them as ``{item: "entity_id"}`` dicts.
        """
        if isinstance(value, dict):
            return value.get("item")
        return value

    def entity_map_components(self) -> list[tuple[Component, HAUIItem]]:
        """Return page-specific widget/entity links outside the panel's main item."""
        return []

    def entity_map(self) -> dict[str, str]:
        """Widget name -> entity id of the entities this page shows.

        Used by the editor's live preview to name the entity under the mouse.
        Covers the panel's main entity (keyed ``PAGE_ENTITY_KEY``: it applies
        anywhere on the page), page-specific widget/entity links, function
        components with an item (header buttons, clock entity buttons) and the
        grid/row tiles (keyed by each tile's overlay). An entity Home Assistant
        does not have is named too: its widget shows it as unavailable.
        """
        result: dict[str, str] = {}

        def add(component: Any, item: HAUIItem | None) -> None:
            entity_id = item.get_item_id() if item is not None else ""
            if not entity_id:
                return
            name = getattr(component, "name", None)
            if name is None and isinstance(component, tuple | list):
                name = component[1]
            if name:
                result[name] = entity_id

        if self.panel is not None:
            main = self._extract_entity_id(
                self.panel.get("item_id", None) or self.panel.get("item", None)
            )
            if main:
                result[PAGE_ENTITY_KEY] = main
        for component, item in self.entity_map_components():
            add(component, item)
        for fnc in self._fnc_items.values():
            add(fnc.get("fnc_component"), fnc.get("fnc_args", {}).get("item"))
        for component, item in getattr(self, "_active_items", {}).items():
            add(component, item)
        return result

    def _item_from_ref(self, value: Any) -> HAUIItem | None:
        """Build an item for a string-or-dict entity reference, or None if it has no ID."""
        entity_id = self._extract_entity_id(value)
        return self._make_item({"item": entity_id}) if entity_id else None

    def _panel_title(self, panel: HAUIPanel, item: HAUIItem | None, default: str) -> str:
        """Returns the panel title, the entity's name standing in for an empty one.

        The panel's own title wins: it is the header text the user set, and a
        panel that controls one entity is still named by it. Without a title, such
        a panel is titled after its item - the name set on the item that opened a
        popup - and the page type's name is the last fallback.

        Args:
            panel: The panel to title.
            item: The item the panel controls, if any.
            default: Translated default title; callers pass a literal translate() call
                so translation extraction finds the string.

        Returns:
            str: Title
        """
        item_name = item.get_name() if item is not None else ""
        return panel.get_title(item_name or default)

    def _resolve_panel_item(self, panel: HAUIPanel) -> HAUIItem | None:
        """Resolve the single entity item a panel controls.

        Popups get the entity id from the opening item (``item_id``); panels
        built in the editor store an item config under the ``item`` option.

        Args:
            panel: The panel to resolve the item for.

        Returns:
            The item, or None if the panel configures none.
        """
        entity_id = panel.get("item_id", None)
        if entity_id:
            # execute_item passes the opening item's config; keep its overrides
            config = {
                key: panel.get(key)
                for key in self._POPUP_ITEM_OVERRIDES
                if panel.get(key, None) is not None
            }
            return self._make_item({**config, "item": entity_id})
        items = self._build_items_from_panel(panel, "item")
        return items[0] if items else None

    @staticmethod
    def item_is_available(item: HAUIItem | None) -> TypeGuard[HAUIItem]:
        """Whether an entity-backed item refers to an entity with a usable state.

        Internal items (navigate/action/text) have no entity and are always
        executable; ``get_item_state()`` returns None for them, so they must
        not be gated by the entity state here.
        """
        if item is None:
            return False
        if item.is_internal():
            return True
        return item.get_item_state() not in (None, "unknown", "unavailable")

    def execute_item(self, item: HAUIItem) -> None:
        """Executes the given item.

        Args:
            item (HAUIItem): item
        """
        item_type = item.get_item_type()
        navigation = self.app.controller["navigation"]
        available = self.item_is_available(item)

        # item is not available
        if not available:
            msg = self.translate("The item {} is currently unavailable.")
            msg = msg.format(item.get_name())
            msg += "\r\n\r\n"
            msg += self.translate("Entity:")
            msg += "\r\n"
            msg += item.get_item_id()
            # open notification
            navigation.open_panel(
                PopupPanelKey.POPUP_NOTIFY,
                title=self.translate("Unavailable"),
                btn_right=self.translate("Close"),
                icon=item.get_icon(),
                notification=msg,
            )

        # execute popup ("" is what the editor stores after the field is cleared)
        elif popup_name := item.get("popup_key", None) or self.DEFAULT_POPUPS.get(item_type):
            kwargs = item.get_config()
            kwargs["item_id"] = item.get_item_id()
            # open popup
            navigation.open_panel(popup_name, **kwargs)
        # execute default
        else:
            self.run_item_action(item, partial(self._run_item, item))

    def _run_item(self, item: HAUIItem) -> None:
        """Executes the item itself: a toggle, a press or a service.

        Args:
            item (HAUIItem): item
        """
        self.log(f"Executing item {item.get_name()} - {item.get_item_type()}")
        item.execute()

    def run_item_action(self, item: HAUIItem, action: Callable[[], None]) -> None:
        """Runs ``action`` now, or after the confirmation question when ``item`` asks.

        The question is the notification popup's two-button form: Confirm runs
        ``action``, Cancel closes and runs nothing. Nobody answering closes it
        after ``CONFIRM_TIMEOUT`` seconds, and runs nothing either: the popup
        holds the idle page off while it is shown. ``awaits_answer`` keeps a
        notification from taking the popup away and swallowing the answer.

        Args:
            item (HAUIItem): item the action belongs to
            action (Callable[[], None]): what the press runs
        """
        if not self._asks_confirmation(item):
            action()
            return

        def _on_answer(btn_left: bool, btn_right: bool) -> None:
            if btn_right:
                action()

        navigation = self.app.controller["navigation"]
        navigation.open_panel(
            PopupPanelKey.POPUP_NOTIFY,
            close_timeout=CONFIRM_TIMEOUT,
            awaits_answer=True,
            icon=item.get_icon(),
            title=item.get_name(),
            notification=self.translate("Are you sure?"),
            btn_left=self.translate("Cancel"),
            btn_right=self.translate("Confirm"),
            button_callback_fnc=_on_answer,
        )

    @staticmethod
    def _asks_confirmation(item: HAUIItem) -> bool:
        """Whether ``item`` asks before its action runs (``confirm_action``).

        Args:
            item (HAUIItem): item
        """
        if not item.get("confirm_action", False):
            return False
        if item.is_internal():
            return item.get_internal_type() == InternalItemType.ACTION
        return True

    def turn_on_item(self, item: HAUIItem) -> None:
        """Turns on the given item: turn_on, or its own action without one.

        Args:
            item (HAUIItem): item
        """
        self.log(f"Switching item on: {item.get_name()} ({item.get_item_id()})")
        item.call_item_service(power_service(item.get_item_type(), item.get_item_state(), on=True))

    def turn_off_item(self, item: HAUIItem) -> None:
        """Turns off the given item: turn_off, or its own action without one.

        Args:
            item (HAUIItem): item
        """
        self.log(f"Switching item off: {item.get_name()} ({item.get_item_id()})")
        item.call_item_service(power_service(item.get_item_type(), item.get_item_state(), on=False))

    # item state listeners

    def listen_items(self, items: list[HAUIItem], render: Callable[[], None]) -> None:
        """Re-render with ``render`` whenever one of ``items`` changes state.

        Internal items have no entity and are skipped. The listeners end with
        the panel (``stop_panel`` clears them).

        Args:
            items: Items shown on the page.
            render: Redraws the slots that show these items.
        """

        def _on_change(*_args: Any) -> None:
            with self.rec_cmd:
                render()

        item_ids = {item.get_item_id() for item in items if not item.is_internal()}
        for item_id in sorted(i for i in item_ids if i):
            self.add_item_listener(item_id, _on_change, attribute="all")

    def add_item_listener(
        self, item_id: str, callback: Callable, attribute: str | None = None
    ) -> str:
        """Adds a item state listener.

        The registered callback logs every entity/attribute change at DEBUG
        (``entity attribute: old -> new``) before forwarding the unchanged
        ``(entity_id, attribute, old, new, kwargs)`` arguments to ``callback``.

        Args:
            item_id (str): Item ID
            callback (function): Callback
            attribute (str): Attribute

        Returns:
            handle (str): Handle
        """

        def _log_change(event_item: str, event_attr: str, old: Any, new: Any, kwargs: Any) -> None:
            self.log(
                f"Item change: {event_item} {event_attr}: {old!r} -> {new!r}",
                level="DEBUG",
            )
            callback(event_item, event_attr, old, new, kwargs)

        handle = self.app.listen_state(_log_change, item_id, attribute=attribute)
        self.log(
            f"Adding listener for {item_id},"
            f" attribute={attribute},"
            f" callback={getattr(callback, '__name__', str(callback))},"
            f" handle={handle}",
            level="DEBUG",
        )
        self._handles.append(handle)
        self._listener_meta[handle] = {
            "item_id": item_id,
            "attribute": attribute,
            "callback_name": getattr(callback, "__name__", str(callback)),
        }
        return handle

    def remove_item_listener(self, handle: str) -> None:
        """Removes a item state listener.

        Args:
            handle (str): Handle
        """
        if handle not in self._handles:
            return
        self.app.cancel_listen_state(handle)
        self.log(
            f"Removing listener,"
            f" handle={handle},"
            f" item={self._listener_meta.get(handle, {}).get('item_id', '?')}",
            level="DEBUG",
        )
        self._handles.remove(handle)
        self._listener_meta.pop(handle, None)

    # events

    def process_event(self, event: HAUIEvent) -> None:
        """Processes app events.

        Args:
            event (HAUIEvent): Event
        """
        self.log(
            f"Page process_event: {event.name} value={str(event.value)[:100]}",
            level="DEBUG",
        )
        self._process_touch_event(event)
        if event.name in (NotifEvent.NOTIF_ADD, NotifEvent.NOTIF_REMOVE, NotifEvent.NOTIF_CLEAR):
            self._update_notif_badge()

    def _update_notif_badge(self) -> None:
        """Shows the notification badge on the header slot that holds it.

        The badge can live on any header slot whose fnc_name is NAV_NOTIF (set
        by _auto_assign_fncs; normally a right slot, or the idle button's
        left-secondary slot as a fallback when pagination claims both right
        slots). A fallback slot is shared: the badge takes it while a
        notification is waiting and hands it back to the idle button when the
        queue empties.
        """
        has_notifications = self.app.controller["notification"].has_notifications()
        for slot in (
            self.FNC_BTN_R_SEC,
            self.FNC_BTN_R_PRI,
            self.FNC_BTN_L_SEC,
            self.FNC_BTN_L_PRI,
        ):
            item = self._fnc_items.get(slot)
            if item is None:
                continue
            if item.get("notif_fallback"):
                self.update_function_component(
                    slot,
                    self.FNC_TYPE_NAV_NOTIF if has_notifications else self.FNC_TYPE_NAV_IDLE,
                )
                return
            if item["fnc_name"] == self.FNC_TYPE_NAV_NOTIF:
                self.update_function_component(
                    slot,
                    color=self.get_color("header_accent"),
                    visible=has_notifications,
                )
                return

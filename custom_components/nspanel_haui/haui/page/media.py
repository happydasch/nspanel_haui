from __future__ import annotations

import datetime
from functools import partial
from typing import Any

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_entity import HAUIEntity
from ..abstract.haui_event import HAUIEvent
from ..abstract.haui_item import HAUIItem
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..features import MediaPlayerFeatures as F
from ..mapping.const import PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import (
    ICO_NEXT,
    ICO_PAUSE,
    ICO_PLAY,
    ICO_POWER,
    ICO_PREV,
    ICO_REPEAT,
    ICO_REPEAT_OFF,
    ICO_REPEAT_ONE,
    ICO_SELECT_GROUP,
    ICO_SELECT_MEDIA,
    ICO_SELECT_SOURCE,
    ICO_SHUFFLE,
    ICO_SHUFFLE_DISABLED,
    ICO_STOP,
    ICO_VOLUME_DOWN,
    ICO_VOLUME_UP,
)
from ..utils.icon import get_icon
from ..utils.image_program import Rect
from ..utils.text import TextBox, fit_line, text_width
from ..version import MediaLayout, firmware_supports_draw_runs

_MEDIA_NAME_BOXES = {
    "landscape": TextBox(90, 50, 2, 20),
    "portrait": TextBox(234, 50, 2, 20),
}

# Cover programs use absolute pixels: these must match the installed tIcon,
# not just the browser's latest HMI.
ICON_RECT = {"landscape": Rect(12, 60, 250, 250), "portrait": Rect(35, 55, 250, 250)}
_LEGACY_ICON_RECT = {"landscape": Rect(18, 56, 120, 120), "portrait": Rect(12, 58, 50, 50)}


class MediaPage(HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="media",
        page_name="media",
        page_id=15,
        label=_("Media"),
        description=_("Media player controls with track info and volume."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="media_player",
                required=True,
                description=_("Media player entity to control playback and volume."),
                section=_("Media Player"),
            ),
            PageOption(
                key="sonos_favorites",
                kind="item",
                domain="sensor",
                description=_("Sensor entity containing Sonos favorites data."),
                section=_("Media Player"),
            ),
            PageOption(
                key="group_items",
                kind="list_entities",
                domain="media_player",
                default=[],
                label=_("Group media player entities"),
                description=(
                    "Additional media player entity IDs to group as a multi-room speaker set."
                ),
                section=_("Groups"),
            ),
            PageOption(
                key="media_favorites",
                kind="list_items",
                default=[],
                label=_("Media favorites"),
                description=_("Media content IDs shown in the media selector."),
                section=_("Favorites"),
            ),
            PageOption(
                key="sonos_favorites_in_source",
                kind="bool",
                default=False,
                label=_("Sonos favorites in source list"),
                description=("Iterpret favorites as sonos favorites."),
                section=_("Favorites"),
            ),
        ],
        can_show_popup=True,
        icon="mdi:music",
    )

    # The sleeve (TFT 1.1.4) rebuilt the page: shuffle, repeat, the power button and
    # the shortcut name labels are gone, the favorites shortcut moved to the first
    # pair, and the volume is one wide slider across the bottom.
    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        t_icon=Component(8, "tIcon"),
        t_m_title=Component(9, "tMTitle"),
        t_m_interpret=Component(10, "tMInterpret"),
        btn_prev=Component(11, "bPrev"),
        btn_play=Component(12, "bPlay"),
        btn_next=Component(13, "bNext"),
        h_volume=Component(14, "hVolume"),
        j_progress=Component(15, "jProgress"),
        m1_btn=Component(16, "m1Btn"),
        m1_icon=Component(17, "m1Icon"),
        m1_overlay=Component(18, "m1Overlay"),
        m2_btn=Component(19, "m2Btn"),
        m2_icon=Component(20, "m2Icon"),
        m2_overlay=Component(21, "m2Overlay"),
    )

    # The layout before the sleeve drives a TFT of its own, which still has the
    # shuffle, repeat and power buttons, the −/+ pair, the shortcut name labels and
    # the three shortcuts (source, group, media).
    LEGACY_COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        t_icon=Component(8, "tIcon"),
        t_m_title=Component(9, "tMTitle"),
        t_m_interpret=Component(10, "tMInterpret"),
        btn_shuffle=Component(11, "bShuffle"),
        btn_prev=Component(12, "bPrev"),
        btn_play=Component(13, "bPlay"),
        btn_next=Component(14, "bNext"),
        btn_repeat=Component(15, "bRepeat"),
        btn_vol_down=Component(16, "bVolDown"),
        btn_vol_up=Component(17, "bVolUp"),
        h_volume=Component(18, "hVolume"),
        m1_btn=Component(19, "m1Btn"),
        m1_icon=Component(20, "m1Icon"),
        m1_name=Component(21, "m1Name"),
        m1_overlay=Component(22, "m1Overlay"),
        m2_btn=Component(23, "m2Btn"),
        m2_icon=Component(24, "m2Icon"),
        m2_name=Component(25, "m2Name"),
        m2_overlay=Component(26, "m2Overlay"),
        m3_btn=Component(27, "m3Btn"),
        m3_icon=Component(28, "m3Icon"),
        m3_name=Component(29, "m3Name"),
        m3_overlay=Component(30, "m3Overlay"),
        btn_power=Component(31, "bPower"),
        j_progress=Component(32, "jProgress"),
    )

    _REPEAT_ICONS = {"all": ICO_REPEAT, "one": ICO_REPEAT_ONE, "off": ICO_REPEAT_OFF}

    _SIMPLE_SERVICES = {
        "media_prev": "media_previous_track",
        "media_play": "media_play_pause",
        "media_next": "media_next_track",
        "volume_down": "volume_down",
        "volume_up": "volume_up",
    }

    SCROLLING_INTERVAL = 0.5
    PROGRESS_INTERVAL = 0.5

    # panel

    @staticmethod
    def _looks_like_entity_id(value: str) -> bool:
        return value.startswith("media_player.") and "." in value

    def prepare(self) -> None:
        self._title = ""
        self._media_item: HAUIItem | None = None
        self._group_items: list[str] = []
        self._sonos_favorites: HAUIItem | None = None
        self._sonos_favorites_in_source = False
        self._media_favorites: list[str] = []
        self._scrolling: dict[Component, str] = {}
        self._layout: MediaLayout | None = None
        self._metadata: dict[Component, str] = {}
        self._shortcuts: tuple[bool, bool, bool] | None = None
        self._handle_scrolling: str | None = None
        self._handle_progress: str | None = None
        # cover art: where it goes, the picture the page is showing in the icon's
        # place, whether that picture is on the display right now, and a token that
        # drops an answer which arrives after a newer picture took its place
        self._cover_url = ""
        self._cover_shown = False
        self._cover_token = object()
        self._cover_draw: object | None = None
        self._cover_supported = False

    def start_panel(self, panel: HAUIPanel) -> None:
        # debug: panel config for media/override troubleshooting
        self.log(
            f"MediaPage.start_panel: key={panel.get('key', None)!r} type={panel.get_type()!r} "
            f"sonos_favorites={self.option(panel, 'sonos_favorites')!r} "
            f"media_favorites={self.option(panel, 'media_favorites')!r} "
            f"sonos_favorites_in_source={self.option(panel, 'sonos_favorites_in_source')!r} "
            f"item_id={panel.get('item_id', None)!r} item={self.option(panel, 'item')!r}",
            level="DEBUG",
        )
        # set function buttons
        media_state_btn = {
            "fnc_component": self.comp.fnc_right_sec,
            "fnc_name": "media_state",
            "fnc_args": {
                "icon": ICO_STOP,
                "color": self.get_color("header_accent"),
                "visible": False,
            },
        }
        self.set_function_buttons(
            self.comp.fnc_left_pri,
            self.comp.fnc_left_sec,
            self.comp.fnc_right_pri,
            media_state_btn,
        )
        self._layout = self.app.device.media_layout
        # both layouts set the volume with the slider; only the legacy page adds −/+
        self.bind_slider(self.comp.h_volume, self.process_volume)
        self._sonos_favorites = self._item_from_ref(self.option(panel, "sonos_favorites"))
        # sonos favorites in source popup
        self._sonos_favorites_in_source = self.option(panel, "sonos_favorites_in_source")
        # media favorites and group items — plain entity ID strings from config
        self._media_favorites = self._entity_ids(self.option(panel, "media_favorites"))
        self._group_items = self._entity_ids(self.option(panel, "group_items"))
        # set item
        item = self._item_from_ref(panel.get("item_id", None) or self.option(panel, "item"))
        self.set_media_item(item)
        # set title
        self._title = self._panel_title(panel, item, self.translate("Media"))
        # a panel whose firmware has no draw action cannot paint a cover; it gets
        # the icon instead, and says once why
        self._cover_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if not self._cover_supported:
            self.log(
                "media cover: this panel's firmware cannot draw an image, so the icon "
                "stays in place of the player's cover art. Update the firmware to show it.",
                level="WARNING",
            )

    def render_panel(self, panel: HAUIPanel) -> None:
        self.update_media_item()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # a cover still on its way belongs to a page that is gone
        self._cover_token = object()
        self._cover_draw = None
        if self._handle_progress is not None:
            self.app.cancel_timer(self._handle_progress)
            self._handle_progress = None
        if self._handle_scrolling is not None:
            self.app.cancel_timer(self._handle_scrolling)
            self._handle_scrolling = None

    # misc

    def _scrolling_text(self, _data: dict | None = None) -> None:
        with self.rec_cmd:
            for component, text in self._scrolling.items():
                rotated = self._scrolling[component] = text[1:] + text[0]
                self.set_component_text(component, self._metadata_window(component, rotated))

    def _metadata_window(self, component: Component, text: str) -> str:
        """One readable line, never a string the narrow sleeve widget will wrap or reject."""
        if not self._sleeve:
            return text
        font = 1 if component == self.comp.t_m_title else 0
        width = (180 if self.app.device.is_portrait else 170) - 4  # two-pixel inset
        used = size = 0
        for i, char in enumerate(text):
            used += text_width(char, font)
            size += len(char.encode("utf-8"))
            if used > width or size > 30:  # both HMI metadata widgets store 30 bytes
                return text[:i]
        return text

    def _set_metadata(self, component: Component, text: str, legacy_limit: int) -> None:
        # Progress/volume changes must not restart a scrolling title mid-line.
        if self._metadata.get(component) == text:
            return
        self._metadata[component] = text
        window = self._metadata_window(component, text)
        scrolling = window != text if self._sleeve else len(text) > legacy_limit
        if scrolling:
            self._scrolling[component] = f"{text} {get_icon('minus')} "
        else:
            self._scrolling.pop(component, None)
        self.set_component_text(component, window)

    # cover art

    @property
    def _sleeve(self) -> bool:
        return self._layout is MediaLayout.SLEEVE

    @property
    def comp(self) -> ComponentRegistry:
        """The page's widgets on the display that is running.

        A widget id is what a touch event carries, so the sleeve's page, which
        renumbered the widgets after the header, must not be driven with the
        pre-sleeve ids.
        """
        return self.COMPONENTS if self._sleeve else self.LEGACY_COMPONENTS

    @property
    def icon_rect(self) -> Rect | None:
        """The rectangle of the icon widget on this device's display."""
        if self._layout is None:
            return None
        if self._layout is MediaLayout.SMALL_ICON and not self.app.device.is_portrait:
            return Rect(12, 68, 50, 50)
        rects = ICON_RECT if self._sleeve else _LEGACY_ICON_RECT
        return rects["portrait" if self.app.device.is_portrait else "landscape"]

    def _apply_cover(self, url: str) -> None:
        """Show the player's cover art in the icon's place, or keep the icon.

        The picture that is already up stays while the next one is on its way, so
        a track change does not flash the icon in between; a player that publishes
        nothing drops it and gets its icon back.
        """
        if url == self._cover_url:
            # the same picture: a re-render or another attribute changed, and the
            # cover that is up is the one this track has
            return
        self._cover_url = url
        self._cover_token = object()
        rect = self.icon_rect
        if not url or not self._cover_supported or rect is None:
            # the icon stands in - the render this runs in puts it back, and the
            # firmware's own log line was said once when the panel started
            self._cover_shown = False
            return
        self.app.request_picture(url, rect, partial(self._cover_ready, self._cover_token))

    def _cover_ready(
        self, token: object, runs: list[str] | None, error: BaseException | None
    ) -> None:
        """Paint the cover the hub fetched, once it is still this page's picture."""
        if token is not self._cover_token:
            # another track, another panel or a closed page took its place
            return
        if error is not None or not runs:
            self.log(
                f"media cover: {self._cover_url} was not drawn"
                f" ({error or 'no picture in it'}); the icon stays",
                level="WARNING",
            )
            self._paint_icon()
            return
        self._cover_shown = True
        self._cover_draw = token
        self.draw_runs(runs, rect=self.icon_rect, on_done=partial(self._cover_drawn, token))

    def _cover_drawn(self, token: object, ok: bool) -> None:
        if token is not self._cover_draw:
            return
        self._cover_draw = None
        # A fallback painted during a multi-slice draw may have been overwritten
        # by its tail. Repaint after the last fill so Live also ends on the icon.
        if not ok:
            # A new page can cancel a draw before its acknowledgement: do not send
            # a widget command to a display that may already have switched pages.
            self._cover_shown = False
        elif not self._cover_shown:
            self.send_cmd(f"ref {self.comp.t_icon.name}")

    def _paint_icon(self) -> None:
        """Put the player's icon back where a cover is not shown."""
        self._cover_shown = False
        if self._media_item is None:
            return
        with self.rec_cmd:
            self.set_component_text(self.comp.t_icon, self._media_item.get_icon())
            self.set_component_text_color(self.comp.t_icon, self._media_item.get_color())

    def set_media_item(self, item: HAUIItem | None) -> None:
        self._media_item = item
        if not item or not item.has_item_id():
            return
        # One listener for all attributes: metadata changes arrive with an
        # unchanged state, so per-attribute listeners miss song changes.
        self.add_item_listener(item.get_item_id(), self.callback_media_entity, attribute="all")
        # media icon
        if self._sleeve or item.supports(F.SELECT_SOURCE):
            self.on_release(self.comp.t_icon, self.callback_select_source)
        # play button; the sleeve has no −/+ pair, its slider drags the volume
        self._register_feature_buttons(
            item,
            ((self.comp.btn_play, "media_play", ICO_PLAY, F.PAUSE | F.PLAY),),
        )
        if not self._sleeve:
            self._register_feature_buttons(
                item,
                (
                    (self.comp.btn_vol_down, "volume_down", ICO_VOLUME_DOWN, F.VOLUME_SET),
                    (self.comp.btn_vol_up, "volume_up", ICO_VOLUME_UP, F.VOLUME_SET),
                ),
            )
        self.set_function_component(
            self.comp.h_volume,
            self.comp.h_volume.name,
            "set_volume",
            visible=item.supports(F.VOLUME_SET),
        )
        # track, shuffle and repeat buttons
        self._register_feature_buttons(
            item,
            (
                (self.comp.btn_prev, "media_prev", ICO_PREV, F.PREVIOUS_TRACK),
                (self.comp.btn_next, "media_next", ICO_NEXT, F.NEXT_TRACK),
            ),
        )
        if not self._sleeve:
            self._register_feature_buttons(
                item,
                (
                    (
                        self.LEGACY_COMPONENTS.btn_shuffle,
                        "media_shuffle",
                        ICO_SHUFFLE_DISABLED,
                        F.SHUFFLE_SET,
                    ),
                    (
                        self.LEGACY_COMPONENTS.btn_repeat,
                        "media_repeat",
                        ICO_REPEAT_OFF,
                        F.REPEAT_SET,
                    ),
                ),
            )
        # visibility is set by the progress timer while playing
        self.set_function_component(
            self.comp.j_progress,
            self.comp.j_progress.name,
            "progress",
            color=self.get_color("text_inactive"),
            back_color=self.get_color("component_background"),
            value=0,
        )
        if self._sleeve:
            # Join/unjoin targets are the other speakers, not the player being controlled.
            self._group_items = [e for e in self._group_items if e != item.get_item_id()]
            self.on_release(self.comp.m1_overlay, self.callback_select_media)
            self.on_release(self.comp.m2_overlay, self.callback_select_group)
            if self._sonos_favorites and self._sonos_favorites.has_item_id():
                self.add_item_listener(
                    self._sonos_favorites.get_item_id(), self.callback_media_entity, attribute="all"
                )
            return
        # source button
        source_list = item.get_item_attr("source_list", [])
        source = bool(
            item.supports(F.SELECT_SOURCE)
            and len(source_list) > 0
            or (self._sonos_favorites is not None and self._sonos_favorites_in_source is True)
        )
        self.set_media_button(1, ICO_SELECT_SOURCE, self.translate("Source"), source)
        self.on_release(self.LEGACY_COMPONENTS.m1_overlay, self.callback_select_source)
        # group button
        group = bool(item.supports(F.GROUPING) and (self._get_group_members() or self._group_items))
        self.set_media_button(2, ICO_SELECT_GROUP, self.translate("Group"), group)
        self.on_release(self.comp.m2_overlay, self.callback_select_group)
        # media button
        media = False
        if len(self._media_favorites) > 0 or (
            self._sonos_favorites is not None and self._sonos_favorites_in_source is False
        ):
            media = True
        self.set_media_button(3, ICO_SELECT_MEDIA, self.translate("Media"), media)
        self.on_release(self.comp.m3_overlay, self.callback_select_media)

    def _register_feature_buttons(self, item: HAUIItem, buttons: tuple) -> None:
        """Registers (component, fnc_name, icon, feature flags) buttons, visible when supported."""
        color = self.get_color("component_active")
        for component, fnc_name, icon, flags in buttons:
            self.set_function_component(
                component,
                component.name,
                fnc_name,
                icon=icon,
                color=color,
                visible=item.supports(flags),
            )

    def _get_group_members(self) -> list[str]:
        """The player's current group members (``None`` means not grouped)."""
        if not self.item_is_available(self._media_item):
            return []
        members = self._media_item.get_item_attr("group_members") or []
        if self._sleeve:
            return [e for e in members if e != self._media_item.get_item_id()]
        return members

    def set_media_button(self, idx: int, icon: str, name: str, visible: bool = True) -> None:
        m_btn = getattr(self.LEGACY_COMPONENTS, f"m{idx}_btn")
        m_ico = getattr(self.LEGACY_COMPONENTS, f"m{idx}_icon")
        m_name = getattr(self.LEGACY_COMPONENTS, f"m{idx}_name")
        m_ovl = getattr(self.LEGACY_COMPONENTS, f"m{idx}_overlay")
        for x in [m_btn, m_ico, m_name, m_ovl]:
            if visible:
                self.show_component(x)
        self.set_component_text(m_ico, icon)
        orientation = "portrait" if self.app.device.is_portrait else "landscape"
        self.set_component_text(m_name, fit_line([name], 1, _MEDIA_NAME_BOXES[orientation]))

    def _update_shortcuts(self) -> None:
        item = self._media_item
        source = group = favorite = False
        if self.item_is_available(item):
            sonos = self._sonos_favorites and self._sonos_favorites.get_item_attr("items")
            source = bool(
                (item.supports(F.SELECT_SOURCE) and item.get_item_attr("source_list"))
                or (sonos and self._sonos_favorites_in_source)
            )
            group = bool(
                item.supports(F.GROUPING) and (self._group_items or self._get_group_members())
            )
            favorite = bool(
                self._media_favorites or (sonos and not self._sonos_favorites_in_source)
            )
        if self._shortcuts == (source, group, favorite):
            return
        self._shortcuts = (source, group, favorite)
        self.set_component_touch(self.comp.t_icon, source)
        for icon, overlay, glyph, visible in (
            (self.comp.m1_icon, self.comp.m1_overlay, get_icon("mdi:star"), favorite),
            (
                self.comp.m2_icon,
                self.comp.m2_overlay,
                get_icon("mdi:speaker-multiple"),
                group,
            ),
        ):
            if visible:
                self.set_component_text(icon, glyph)
                self.show_component(icon)
                self.show_component(overlay)
            else:
                self.hide_component(icon)
                self.hide_component(overlay)

    def update_media_title(self) -> None:
        title = self._title
        if self._media_item:
            item = self._media_item
            # media channel
            media_channel = item.get_item_attr("media_channel")
            if media_channel:
                title = media_channel
        self.set_title(title)

    def update_media_item(self) -> None:
        self.update_media_title()
        if not self.item_is_available(self._media_item):
            has_entity = self._media_item is not None and self._media_item.has_item_id()
            message = self.translate("Unavailable") if has_entity else ""
            # the icon repaint below clears whatever cover was in its place
            self._cover_url = ""
            self._cover_shown = False
            self._cover_token = object()
            self.set_component_text(self.comp.t_icon, "")
            self._scrolling.clear()
            self._metadata.clear()
            if self._handle_scrolling is not None:
                self.app.cancel_timer(self._handle_scrolling)
                self._handle_scrolling = None
            if self._handle_progress is not None:
                self.app.cancel_timer(self._handle_progress)
                self._handle_progress = None
            self.set_component_text(self.comp.t_m_title, message)
            self.set_component_text(self.comp.t_m_interpret, "")
            if not has_entity and not self._sleeve:
                for component in (
                    self.LEGACY_COMPONENTS.m1_btn,
                    self.LEGACY_COMPONENTS.m1_icon,
                    self.LEGACY_COMPONENTS.m1_name,
                    self.LEGACY_COMPONENTS.m1_overlay,
                    self.LEGACY_COMPONENTS.m2_btn,
                    self.LEGACY_COMPONENTS.m2_icon,
                    self.LEGACY_COMPONENTS.m2_name,
                    self.LEGACY_COMPONENTS.m2_overlay,
                    self.LEGACY_COMPONENTS.m3_btn,
                    self.LEGACY_COMPONENTS.m3_icon,
                    self.LEGACY_COMPONENTS.m3_name,
                    self.LEGACY_COMPONENTS.m3_overlay,
                ):
                    self.hide_component(component)
        else:
            self.update_media_info()
        if self._sleeve:
            self._update_shortcuts()
        self.update_media_controls()
        self.update_volume()
        self.update_progress()
        self.update_power_button()

    def update_media_info(self) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        state = item.get_item_state()
        media_title = item.get_item_attr("media_title", "")
        media_interpret = item.get_item_attr("media_artist", "")
        media_channel = item.get_item_attr("media_channel", "")
        if state == "playing":
            if not media_title:
                media_title = self.translate("Unknown Title")
            if not media_interpret:
                if media_channel:
                    media_interpret = media_channel
                else:
                    media_interpret = self.translate("Unknown Interpret")
        # the player's cover art takes the icon's place; while it is up, repainting
        # the icon would paint over it, so the icon is only set when it is missing
        self._apply_cover(str(item.get_item_attr("entity_picture", "") or ""))
        if not self._cover_shown:
            self._paint_icon()
        self._set_metadata(self.comp.t_m_title, media_title, 20)
        self._set_metadata(self.comp.t_m_interpret, media_interpret, 30)
        if self._scrolling and self._handle_scrolling is None:
            self._handle_scrolling = self.app.run_every(
                self._scrolling_text, 0, self.SCROLLING_INTERVAL
            )
        elif not self._scrolling:
            self._cancel_timer("_handle_scrolling")

    def update_media_controls(self) -> None:
        if not self.item_is_available(self._media_item):
            hidden = [
                self.comp.btn_prev,
                self.comp.btn_play,
                self.comp.btn_next,
                self.comp.h_volume,
                self.comp.j_progress,
            ]
            if not self._sleeve:
                hidden += [
                    self.comp.btn_vol_down,
                    self.comp.btn_vol_up,
                    self.LEGACY_COMPONENTS.btn_shuffle,
                    self.LEGACY_COMPONENTS.btn_repeat,
                ]
            for component in hidden:
                self.hide_component(component)
            return
        item = self._media_item
        state = item.get_item_state()
        # enable by supported_features: queue info is Sonos-only
        colors = self.button_color_args(True)
        if not self._sleeve:
            # shuffle
            shuffle = item.get_item_attr("shuffle")
            shuffle_icon = None
            if shuffle is False:
                shuffle_icon = ICO_SHUFFLE_DISABLED
            elif shuffle is True:
                shuffle_icon = ICO_SHUFFLE
            self.update_supported_component(
                self.LEGACY_COMPONENTS.btn_shuffle.name,
                item.supports(F.SHUFFLE_SET),
                icon=shuffle_icon,
                **colors,
            )
            # repeat
            self.update_supported_component(
                self.LEGACY_COMPONENTS.btn_repeat.name,
                item.supports(F.REPEAT_SET),
                icon=self._REPEAT_ICONS.get(item.get_item_attr("repeat")),
                **colors,
            )
        play_icon = ICO_PAUSE if state == "playing" else ICO_PLAY
        self.update_supported_component(
            self.comp.btn_play.name,
            item.supports(F.PLAY | F.PAUSE),
            icon=play_icon,
        )
        # prev, next
        self.update_supported_component(
            self.comp.btn_prev.name, item.supports(F.PREVIOUS_TRACK), **colors
        )
        self.update_supported_component(
            self.comp.btn_next.name, item.supports(F.NEXT_TRACK), **colors
        )

    def update_volume(self) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        volume = int((item.get_item_attr("volume_level") or 0) * 100)
        volume_visible = item.supports(F.VOLUME_SET)
        self.set_slider_color(self.comp.h_volume)
        self.update_function_component(
            self.comp.h_volume.name, value=volume, visible=volume_visible
        )
        if not self._sleeve:
            # the −/+ pair steps what the slider drags
            self.update_function_component(self.comp.btn_vol_down.name, visible=volume_visible)
            self.update_function_component(self.comp.btn_vol_up.name, visible=volume_visible)

    def update_progress(self, _data: dict | None = None) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        state = item.get_item_state()
        media_duration = item.get_item_attr("media_duration", 0)
        media_position = item.get_item_attr("media_position", 0)
        media_position_updated_at = item.get_item_attr("media_position_updated_at", "")
        if isinstance(media_position_updated_at, datetime.datetime):
            media_position_updated_at = media_position_updated_at.timestamp()
            now = datetime.datetime.now().timestamp()
            media_position += now - media_position_updated_at
        elif media_position_updated_at:
            media_position_updated_at = datetime.datetime.fromisoformat(
                media_position_updated_at
            ).timestamp()
            now = datetime.datetime.now().timestamp()
            media_position += now - media_position_updated_at
        if media_duration > 0 and media_position > 0 and state == "playing":
            progress = int(media_position / (media_duration / 100))
            self.update_function_component(self.comp.j_progress.name, visible=True, value=progress)
        else:
            self.update_function_component(self.comp.j_progress.name, visible=False)
        # start the progress timer lazily, only while a media panel is active
        if self.is_started() and self._handle_progress is None:
            self._handle_progress = self.app.run_every(
                self.update_progress, 0, self.PROGRESS_INTERVAL
            )

    def update_power_button(self) -> None:
        if not self.item_is_available(self._media_item):
            if not self._sleeve:  # the sleeve TFT has no body power button
                self.hide_component(self.LEGACY_COMPONENTS.btn_power)
            self.update_function_component(self.FNC_BTN_R_SEC, visible=False)
            return
        item = self._media_item
        assert item is not None
        state = item.get_item_state()
        # power switch supported
        if item.supports(F.TURN_ON):
            icon = ICO_POWER
            self.update_function_component(self.FNC_BTN_R_SEC, visible=True, icon=icon)
        elif state == "playing":
            icon = ICO_STOP
            self.update_function_component(self.FNC_BTN_R_SEC, visible=True, icon=icon)
        else:
            self.update_function_component(self.FNC_BTN_R_SEC, visible=False)

    # callback

    def callback_media_entity(
        self, item: str, attribute: str, old: Any, new: Any, kwargs: Any
    ) -> None:
        with self.rec_cmd:
            self.update_media_item()

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        state = item.get_item_state()
        if fnc_name == "media_state":
            if state == "playing":
                item.call_item_service("media_stop")
            else:
                item.call_item_service("toggle")
        elif fnc_name == "media_shuffle":
            suffle = not item.get_item_attr("shuffle", False)
            item.call_item_service("shuffle_set", shuffle=suffle)
        elif fnc_name == "media_repeat":
            repeat = item.get_item_attr("repeat")
            if repeat == "off":
                repeat = "all"
            elif repeat == "all":
                repeat = "one"
            else:
                repeat = "off"
            item.call_item_service("repeat_set", repeat=repeat)
        elif fnc_name in self._SIMPLE_SERVICES:
            item.call_item_service(self._SIMPLE_SERVICES[fnc_name])

    def callback_select_source(self, event: HAUIEvent, component: Component) -> None:
        if not self.item_is_available(self._media_item):
            return
        navigation = self.app.controller["navigation"]
        source_list = self._media_item.get_item_attr("source_list", [])
        source = self._media_item.get_item_attr("source", "")
        selection = []
        # add source list
        if self._sleeve and not self._media_item.supports(F.SELECT_SOURCE):
            source_list = []
        for name in source_list or []:
            selection.append({"value": name, "name": name})
        # add sonos favorites
        if self._sonos_favorites is not None and self._sonos_favorites_in_source is True:
            items = self._sonos_favorites.get_item_attr("items", {})
            for name in items.values():
                selection.append({"value": name, "name": name})
        # show popup
        if len(selection) > 0:
            navigation.open_panel(
                PopupPanelKey.POPUP_SELECT,
                title=self.translate("Source"),
                selected=source,
                items=selection,
                select_mode="default",
                selection_callback_fnc=self.callback_source,
                close_on_select=True,
            )
        else:
            self.log("Skipping popup, no source items found")

    def callback_select_media(self, event: HAUIEvent, component: Component) -> None:
        if not self.item_is_available(self._media_item):
            return
        navigation = self.app.controller["navigation"]
        selection = []
        # add sonos favorites
        if self._sonos_favorites is not None and self._sonos_favorites_in_source is False:
            items = self._sonos_favorites.get_item_attr("items", {})
            for name in items.values():
                value = f"sonos_favorites:{name}"
                selection.append({"value": value, "name": name})
        # entity IDs resolve their metadata; other strings are content IDs
        for favorite in self._media_favorites:
            content_id = favorite
            content_type = "music"
            name = favorite.rsplit("/", maxsplit=1)[-1]
            if self._looks_like_entity_id(favorite):
                entity = HAUIEntity(self.app, favorite)
                content_id = entity.get_entity_attr("media_content_id", favorite)
                content_type = entity.get_entity_attr("media_content_type", "music")
                name = entity.get_entity_attr("friendly_name", favorite)
            if content_id:
                value = f"media_favorites:{content_type}:{content_id}"
                selection.append({"value": value, "name": name})
            else:
                self.log(f"Skipping media favorite {favorite}: no media_content_id")
        # show popup
        if len(selection) > 0:
            navigation.open_panel(
                PopupPanelKey.POPUP_SELECT,
                title=self.translate("Favorites") if self._sleeve else self.translate("Media"),
                items=selection,
                select_mode="default",
                selection_callback_fnc=self.callback_media,
                close_on_select=True,
            )
        else:
            self.log("Skipping popup, no media items found")
            self.log(
                f"No media items found page_config={self.config},"
                f" panel_type={self.panel.get_type() if self.panel is not None else 'unknown'}"
            )

    def callback_select_group(self, event: HAUIEvent, component: Component) -> None:
        self.log(f"Got group callback: {component}")
        if not self.item_is_available(self._media_item):
            return
        if self._sleeve and not self._media_item.supports(F.GROUPING):
            return
        group_members = self._get_group_members()
        navigation = self.app.controller["navigation"]
        item_map = {}
        items = []
        # collect all items for group
        for value in group_members:
            item_map[value] = HAUIEntity(self.app, value)
        # collect all items defined by group items — plain entity ID strings
        for entity_id in self._group_items:
            if entity_id not in item_map:
                item_map[entity_id] = HAUIEntity(self.app, entity_id)
        # generate selection items
        for entity_id, entity in item_map.items():
            name = entity.get_entity_attr("friendly_name", entity_id)
            self.log(f"{entity_id} - {name}")
            items.append({"value": entity_id, "name": name})
        # show popup
        if len(items) > 0:
            navigation.open_panel(
                PopupPanelKey.POPUP_SELECT,
                title=self.translate("Group"),
                items=items,
                selected=group_members,
                multiple=True,
                select_mode="default",
                selection_callback_fnc=self.callback_group,
                close_on_select=True,
            )
        else:
            self.log("Skipping popup, no media items found")
            self.log(
                f"No media items found page_config={self.config},"
                f" panel_type={self.panel.get_type() if self.panel is not None else 'unknown'}"
            )

    def callback_source(self, selection: str) -> None:
        self.log(f"Got source selection: {selection}")
        if not self.item_is_available(self._media_item):
            return
        self._media_item.call_item_service("select_source", source=selection)

    def callback_media(self, selection: str) -> None:
        self.log(f"Got media selection: {selection}")
        if not self.item_is_available(self._media_item):
            return
        if selection.startswith("sonos_favorites:"):
            source = selection.split(":", maxsplit=1)[-1]
            self._media_item.call_item_service("select_source", source=source)
        elif selection.startswith("media_favorites:"):
            media_info = selection.split(":", maxsplit=2)
            content_type = media_info[1]
            content_id = media_info[2]
            self._media_item.call_item_service(
                "play_media",
                media_content_type=content_type,
                media_content_id=content_id,
            )

    def callback_group(self, selection: list) -> None:
        self.log(f"Got group selection: {selection}")
        if not self.item_is_available(self._media_item):
            return
        group_members = self._get_group_members()
        # look for new group members
        new_group_members = []
        for value in selection:
            if value not in group_members:
                new_group_members.append(value)
        # look for removed group members
        removed_group_members = []
        for value in group_members:
            if value not in selection:
                removed_group_members.append(value)
        self.log(
            f"Group members: {group_members}"
            f" to join: {new_group_members}"
            f" to unjoin: {removed_group_members}"
        )
        # update group members
        if len(new_group_members) > 0:
            self._media_item.call_item_service("join", group_members=list(selection))
        if len(removed_group_members) > 0:
            for entity_id in removed_group_members:
                entity = HAUIEntity(self.app, entity_id)
                entity.call_entity_service("unjoin")

    # event

    def process_volume(self, volume: int) -> None:
        self.log(f"Slider volume value {volume}")
        if not self.item_is_available(self._media_item):
            return
        # value between 0 and 1 as float
        volume_level = volume / 100
        self._media_item.call_item_service("volume_set", volume_level=volume_level)

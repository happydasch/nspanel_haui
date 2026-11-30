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
    ICO_FAVORITE,
    ICO_NEXT,
    ICO_PAUSE,
    ICO_PLAY,
    ICO_PREV,
    ICO_VOLUME_DOWN,
    ICO_VOLUME_UP,
)
from ..utils.icon import get_icon
from ..utils.image_program import Rect
from ..utils.text import TextBox, fit_line
from ..version import firmware_supports_draw_runs

# The sleeve's rectangle: what the current HMIs compile for ``tIcon``. Cover programs
# use absolute pixels, so these must match the installed TFT.
ICON_RECT = {"landscape": Rect(12, 76, 170, 170), "portrait": Rect(76, 155, 166, 166)}

# The two metadata widgets beside the sleeve (``tMTitle``, ``tMInterpret``) as the HMIs
# compile them: their one-line area per display model, border kept clear on both sides,
# and the 30 bytes each stores. A text wider than its widget scrolls, so this is only the
# window it is shown through; ``tests/test_page_media.py`` checks it against both layouts.
_METADATA_BOXES: dict[str, dict[str, TextBox]] = {
    "landscape": {
        "tMTitle": TextBox(242, 30, 2, 30),
        "tMInterpret": TextBox(242, 24, 2, 30),
    },
    "portrait": {
        "tMTitle": TextBox(296, 28, 2, 30),
        "tMInterpret": TextBox(296, 22, 2, 30),
    },
}
#: The font each metadata widget is compiled in.
_METADATA_FONTS: dict[str, int] = {"tMTitle": 1, "tMInterpret": 0}

# What the favorites popup offers: a Sonos favorite's name selects a source, a media
# favorite's content type and id go to ``play_media``. The markers are prefixes of the
# selection values, so they must not be something a content id could start with.
_SONOS_FAVORITE = "sonos_favorites:"
_MEDIA_FAVORITE = "media_favorites:"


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
                section=_("Favorites"),
            ),
            PageOption(
                key="media_favorites",
                kind="list_items",
                default=[],
                label=_("Media favorites"),
                # one literal on one line: the extractor matches the marker, not a join
                description=_("Media content ids or player entity ids the star offers."),
                section=_("Favorites"),
            ),
            PageOption(
                key="sonos_favorites_in_source",
                kind="bool",
                default=False,
                label=_("Sonos favorites in source list"),
                description=_("Offer the Sonos favorites in the source list instead."),
                section=_("Favorites"),
            ),
        ],
        can_show_popup=True,
        icon="mdi:music",
    )

    # The page the current TFT compiles: a 170 px sleeve at the left under the header and
    # the track rail beside it - title and artist across the rail's top, the progress bar
    # under them, the transport trio below - over the volume slider between its -/+ pair.
    # The cover art is painted straight into the sleeve's rectangle, and the sleeve itself
    # is compiled in the card colour. The page carries no favorite widget of its own: the
    # star is the header's second right button, and the page has no power button.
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
        btn_vol_down=Component(16, "bVolDown"),
        btn_vol_up=Component(17, "bVolUp"),
    )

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
        """Whether a favorite names a media player rather than a content id."""
        return value.startswith("media_player.")

    @staticmethod
    def _favorite_list(value: Any) -> list[str]:
        """The panel's media favorites, in the order the editor lists them."""
        if not isinstance(value, list):
            return []
        return [str(entry).strip() for entry in value if str(entry).strip()]

    def prepare(self) -> None:
        self._title = ""
        self._media_item: HAUIItem | None = None
        self._sonos_favorites: HAUIItem | None = None
        self._sonos_favorites_in_source = False
        self._media_favorites: list[str] = []
        # whether the favorites the panel configures take the header's second right slot
        self._header_favorites = False
        self._scrolling: dict[Component, str] = {}
        self._metadata: dict[Component, str] = {}
        self._source_touch: bool | None = None
        self._handle_scrolling: str | None = None
        self._handle_progress: str | None = None
        # cover art: the picture the page wants in the icon's place, whether that
        # picture (or the pass still carrying it) owns the sleeve's widget right now,
        # a token that drops an answer which arrives after a newer picture took its
        # place, the token of the pass in flight, and what the sleeve's widget was
        # last written with - writing it repaints its whole rectangle, so a player
        # update that changes nothing else must not write it again
        self._cover_url = ""
        self._cover_shown = False
        self._cover_token = object()
        self._cover_draw: object | None = None
        self._cover_supported = False
        self._sleeve_state: tuple[int, str | None, int | None] | None = None

    def start_panel(self, panel: HAUIPanel) -> None:
        self.bind_slider(self.COMPONENTS.h_volume, self.process_volume)
        self._sonos_favorites = self._item_from_ref(self.option(panel, "sonos_favorites"))
        # sonos favorites in source popup
        self._sonos_favorites_in_source = self.option(panel, "sonos_favorites_in_source")
        self._media_favorites = self._favorite_list(self.option(panel, "media_favorites"))
        # whether the panel has favorites decides what the header's second right button is
        self._header_favorites = bool(self._favorite_selection())
        # the page compiles no favorites widget, so the star is the header's second right
        # button: a render offers it while the panel has a favorite to play, and the slot
        # stays empty on a panel without one, because the media page has no power button
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            {
                "fnc_component": self.COMPONENTS.fnc_right_sec,
                "fnc_name": "favorites",
                "fnc_args": {
                    "icon": ICO_FAVORITE,
                    "color": self.get_color("header_accent"),
                    "visible": False,
                },
            },
        )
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
        # a cover still on its way belongs to a page that is gone: its slices are
        # seconds of bands that would paint the old track over whatever comes next,
        # so the pass is cut here, and the sleeve's widget is the page's again
        self._cover_token = object()
        if self._cover_draw is not None:
            self._cover_draw = None
            self.cancel_draw()
        self._cover_shown = False
        self.release_widget(self.COMPONENTS.t_icon)
        self._cancel_timers()

    # misc

    def _cancel_timers(self) -> None:
        """Stop the scrolling and the progress timer, whichever of them runs."""
        self._cancel_timer("_handle_scrolling")
        self._cancel_timer("_handle_progress")

    def _scrolling_text(self, _data: dict | None = None) -> None:
        with self.rec_cmd:
            for component, text in self._scrolling.items():
                rotated = self._scrolling[component] = text[1:] + text[0]
                self.set_component_text(component, self._metadata_window(component, rotated))

    def _metadata_window(self, component: Component, text: str) -> str:
        """What the narrow metadata widget shows of ``text``: one line, cut where it stops.

        A text wider than its widget scrolls (``_set_metadata``), so the cut needs no
        ellipsis - it is only the window the text is seen through.
        """
        orientation = "portrait" if self.app.device.is_portrait else "landscape"
        box = _METADATA_BOXES[orientation][component.name]
        return fit_line([text], _METADATA_FONTS[component.name], box, suffix="")

    def _set_metadata(self, component: Component, text: str) -> None:
        # Progress/volume changes must not restart a scrolling title mid-line.
        if self._metadata.get(component) == text:
            return
        self._metadata[component] = text
        window = self._metadata_window(component, text)
        scrolling = window != text
        if scrolling:
            self._scrolling[component] = f"{text} {get_icon('minus')} "
        else:
            self._scrolling.pop(component, None)
        self.set_component_text(component, window)

    # cover art

    @property
    def icon_rect(self) -> Rect:
        """The rectangle of the icon widget on this device's display."""
        return ICON_RECT["portrait" if self.app.device.is_portrait else "landscape"]

    def _cover_wanted(self) -> bool:
        """Whether the page wants a picture in the sleeve rather than the icon."""
        return bool(self._cover_url) and self._cover_supported

    def _apply_cover(self, url: str) -> None:
        """Show the player's cover art in the icon's place, or keep the icon.

        The picture that is already up stays while the next one is on its way, so
        a track change does not flash the icon in between; a player that publishes
        nothing gets its icon back, which the render this runs in writes
        (``_paint_icon``) as soon as no picture owns the sleeve.
        """
        if url == self._cover_url:
            # the same picture: a re-render or another attribute changed, and the
            # cover that is up is the one this track has
            return
        self._cover_url = url
        self._cover_token = object()
        if not self._cover_wanted():
            # the icon stands in - the firmware's own log line was said once when
            # the panel started
            return
        self.app.request_picture(url, self.icon_rect, partial(self._cover_ready, self._cover_token))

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
            # the picture this track wanted is not coming: the one still up is the
            # previous track's, so it is replaced rather than left looking current
            self._paint_icon(replace_cover=True)
            return
        # From here the sleeve's widget belongs to the picture: a write would repaint
        # its whole rectangle and erase what the pass has painted so far
        # (``hold_widget``), so the page writes it again only when the pass is over
        # and no picture belongs there (``_cover_drawn``).
        self._cover_shown = True
        self._sleeve_state = None
        self._cover_draw = token
        self.hold_widget(self.COMPONENTS.t_icon)
        # the picture the pass is for, not whatever the player publishes by the time
        # it ends: a card may only replay a program under the URL it was painted for
        self.draw_runs(
            runs,
            rect=self.icon_rect,
            on_done=partial(self._cover_drawn, token, self._cover_url, runs),
        )

    def _cover_drawn(self, token: object, url: str, runs: list[str], ok: bool) -> None:
        """Settle the sleeve once the pass that painted it is over."""
        if token is not self._cover_draw:
            # another track, another panel or a closed page owns the sleeve now
            return
        self._cover_draw = None
        if not ok:
            self.log(
                f"media cover: {url or 'the picture'} did not land whole; the icon stays",
                level="WARNING",
            )
        elif url:
            # the pass is on the display whole: a card of this picture replays it
            self.app.remember_cover(url, self.icon_rect, runs)
            if url == self._cover_url:
                # the picture this page wants is up: the widget stays the picture's
                return
        # The sleeve holds a picture this page does not want - the player publishes
        # none, another track's is on its way, or the pass did not arrive - so the
        # page's own state goes back in, and the widget with it (``_paint_icon``).
        self._cover_shown = False
        self.update_media_item()

    def _sleeve_content(self) -> tuple[str | None, int | None]:
        """What the sleeve shows when it shows no picture: the player's icon, or nothing."""
        item = self._media_item
        if item is not None and self.item_is_available(item):
            return item.get_icon(), item.get_color()
        return "", None

    def _write_sleeve(self, text: str | None, color: int | None) -> None:
        """Write the sleeve: the theme's card colour, and the player's icon in it.

        The HMI compiles ``tIcon`` in a fixed card colour, so the sleeve is a
        rectangle before the page is rendered; painting its background in the
        theme's own card colour is what makes it follow a light or coloured theme
        the way the rest of the page does.

        Every write here repaints the widget's whole rectangle, and this runs on
        every player update, so only a state the display does not hold is written:
        the title, the artist or the volume ticking must not repaint the sleeve.

        Args:
            text: The player's icon, ``""`` for an empty sleeve, or ``None`` to keep
                whatever text the widget has.
            color: The icon's colour, when it has one of its own.
        """
        back = self.get_color("component_background")
        state = (back, text, color)
        if self._sleeve_state == state:
            return
        self._sleeve_state = state
        self.set_component_back_color(self.COMPONENTS.t_icon, back)
        if text is None:
            return
        self.set_component_text(self.COMPONENTS.t_icon, text)
        if color is not None:
            self.set_component_text_color(self.COMPONENTS.t_icon, color)

    def _paint_icon(self, *, replace_cover: bool = False) -> None:
        """Put the player's icon back where a cover is not shown.

        A widget write repaints the widget's whole rectangle, so writing ``tIcon``
        erases a cover that is drawn in it. The icon therefore only goes in where
        there is no picture, or where ``replace_cover`` says the picture that is up
        is not the one this page wants any more - and never while a pass is still
        painting the sleeve, because that pass owns the widget until it is over.
        """
        if self._cover_draw is not None:
            # a pass is painting the sleeve right now: it ends in ``_cover_drawn``,
            # which writes what the page wants there
            return
        if self._cover_shown and not replace_cover and self._cover_wanted():
            return
        self._cover_shown = False
        self.release_widget(self.COMPONENTS.t_icon)
        with self.rec_cmd:
            self._write_sleeve(*self._sleeve_content())

    def set_media_item(self, item: HAUIItem | None) -> None:
        self._media_item = item
        if not item or not item.has_item_id():
            return
        # One listener for all attributes: metadata changes arrive with an
        # unchanged state, so per-attribute listeners miss song changes.
        self.add_item_listener(item.get_item_id(), self.callback_media_entity, attribute="all")
        # the cover is the page's source touch
        self.on_release(self.COMPONENTS.t_icon, self.callback_select_source)
        self._register_feature_buttons(
            item,
            ((self.COMPONENTS.btn_play, "media_play", ICO_PLAY, F.PAUSE | F.PLAY),),
        )
        self._register_feature_buttons(
            item,
            (
                (self.COMPONENTS.btn_vol_down, "volume_down", ICO_VOLUME_DOWN, F.VOLUME_SET),
                (self.COMPONENTS.btn_vol_up, "volume_up", ICO_VOLUME_UP, F.VOLUME_SET),
            ),
        )
        self.set_function_component(
            self.COMPONENTS.h_volume,
            self.COMPONENTS.h_volume.name,
            "set_volume",
            visible=item.supports(F.VOLUME_SET),
        )
        self._register_feature_buttons(
            item,
            (
                (self.COMPONENTS.btn_prev, "media_prev", ICO_PREV, F.PREVIOUS_TRACK),
                (self.COMPONENTS.btn_next, "media_next", ICO_NEXT, F.NEXT_TRACK),
            ),
        )
        # visibility is set by the progress timer while playing
        self.set_function_component(
            self.COMPONENTS.j_progress,
            self.COMPONENTS.j_progress.name,
            "progress",
            color=self.get_color("text_inactive"),
            back_color=self.get_color("component_background"),
            value=0,
        )
        if self._sonos_favorites and self._sonos_favorites.has_item_id():
            # the source popup lists its favorites, so the page follows them
            self.add_item_listener(
                self._sonos_favorites.get_item_id(), self.callback_media_entity, attribute="all"
            )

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

    def _update_source_touch(self) -> None:
        """Offer the source popup on the cover only while the player has sources."""
        item = self._media_item
        source = False
        if self.item_is_available(item):
            sonos = self._sonos_favorites and self._sonos_favorites.get_item_attr("items")
            source = bool(
                (item.supports(F.SELECT_SOURCE) and item.get_item_attr("source_list"))
                or (sonos and self._sonos_favorites_in_source)
            )
        if self._source_touch == source:
            return
        self._source_touch = source
        self.set_component_touch(self.COMPONENTS.t_icon, source)

    def _favorite_selection(self) -> list[dict[str, str]]:
        """What the favorites button offers: the Sonos favorites and the media favorites.

        A media favorite is a content id (played as music, its last path segment as its
        name) or a media player's entity id, whose current ``media_content_id`` and
        ``media_content_type`` are what the player can start.
        """
        selection: list[dict[str, str]] = []
        # the Sonos favorites are either favorites or part of the source list
        if self._sonos_favorites is not None and not self._sonos_favorites_in_source:
            items = self._sonos_favorites.get_item_attr("items", {}) or {}
            for name in items.values():
                selection.append({"value": f"{_SONOS_FAVORITE}{name}", "name": name})
        for favorite in self._media_favorites:
            content_id = favorite
            content_type = "music"
            name = favorite.rsplit("/", maxsplit=1)[-1]
            if self._looks_like_entity_id(favorite):
                entity = HAUIEntity(self.app, favorite)
                content_id = entity.get_entity_attr("media_content_id", "") or ""
                content_type = entity.get_entity_attr("media_content_type", "") or "music"
                name = entity.get_entity_attr("friendly_name", "") or favorite
            if not content_id:
                self.log(
                    f"media favorites: {favorite} has nothing to play "
                    "(no media_content_id); it is left out",
                    level="WARNING",
                )
                continue
            selection.append(
                {"value": f"{_MEDIA_FAVORITE}{content_type}:{content_id}", "name": name}
            )
        return selection

    def update_favorites(self) -> None:
        """Offer the favorites star in the header while there is a favorite to play."""
        if not self._header_favorites:
            return
        visible = self.item_is_available(self._media_item) and bool(self._favorite_selection())
        self.update_function_component(self.FNC_BTN_R_SEC, visible=visible)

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
            # an answer for the player that just went away is stale either way
            self._cover_token = object()
            if not self._cover_shown:
                # nothing is drawn in the sleeve: the icon is what stands there,
                # and an empty one says the player has nothing to show - over the
                # sleeve's own rectangle. A pass that is still painting keeps the
                # widget until it ends, and the player's state goes in afterwards.
                self._cover_url = ""
                self._paint_icon()
            self._scrolling.clear()
            self._metadata.clear()
            self._cancel_timers()
            self.set_component_text(self.COMPONENTS.t_m_title, message)
            self.set_component_text(self.COMPONENTS.t_m_interpret, "")
        else:
            self.update_media_info()
        self._update_source_touch()
        self.update_media_controls()
        self.update_favorites()
        self.update_volume()
        self.update_progress()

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
        else:
            # a player that publishes no track still says what it is, so the rail
            # never sits blank between tracks
            if not media_title:
                media_title = self.translate("Nothing playing")
            if not media_interpret:
                media_interpret = (
                    item.get_item_attr("source", "")
                    or media_channel
                    or item.get_item_attr("friendly_name", "")
                    or ""
                )
        # the player's cover art takes the icon's place; the icon only goes back
        # where no picture is on the display, which ``_paint_icon`` decides
        self._apply_cover(str(item.get_item_attr("entity_picture", "") or ""))
        self._paint_icon()
        self._set_metadata(self.COMPONENTS.t_m_title, media_title)
        self._set_metadata(self.COMPONENTS.t_m_interpret, media_interpret)
        if self._scrolling and self._handle_scrolling is None:
            self._handle_scrolling = self.app.run_every(
                self._scrolling_text, 0, self.SCROLLING_INTERVAL
            )
        elif not self._scrolling:
            self._cancel_timer("_handle_scrolling")

    def update_media_controls(self) -> None:
        if not self.item_is_available(self._media_item):
            hidden = [
                self.COMPONENTS.btn_prev,
                self.COMPONENTS.btn_play,
                self.COMPONENTS.btn_next,
                self.COMPONENTS.h_volume,
                self.COMPONENTS.j_progress,
                self.COMPONENTS.btn_vol_down,
                self.COMPONENTS.btn_vol_up,
            ]
            for component in hidden:
                self.hide_component(component)
            return
        item = self._media_item
        state = item.get_item_state()
        # enable by supported_features: queue info is Sonos-only
        colors = self.button_color_args(True)
        play_icon = ICO_PAUSE if state == "playing" else ICO_PLAY
        self.update_supported_component(
            self.COMPONENTS.btn_play.name,
            item.supports(F.PLAY | F.PAUSE),
            icon=play_icon,
        )
        # prev, next
        self.update_supported_component(
            self.COMPONENTS.btn_prev.name, item.supports(F.PREVIOUS_TRACK), **colors
        )
        self.update_supported_component(
            self.COMPONENTS.btn_next.name, item.supports(F.NEXT_TRACK), **colors
        )

    def update_volume(self) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        volume = int((item.get_item_attr("volume_level") or 0) * 100)
        volume_visible = item.supports(F.VOLUME_SET)
        self.set_slider_color(self.COMPONENTS.h_volume)
        self.update_function_component(
            self.COMPONENTS.h_volume.name, value=volume, visible=volume_visible
        )
        # the −/+ pair steps what the slider drags
        self.update_function_component(self.COMPONENTS.btn_vol_down.name, visible=volume_visible)
        self.update_function_component(self.COMPONENTS.btn_vol_up.name, visible=volume_visible)

    def update_progress(self, _data: dict | None = None) -> None:
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        state = item.get_item_state()
        media_duration = item.get_item_attr("media_duration", 0)
        media_position = item.get_item_attr("media_position", 0)
        # the position is where it was when the player published it: a stream that
        # does not tick it (Sonos) is followed from that stamp instead
        published = item.get_item_attr("media_position_updated_at", "")
        if isinstance(published, str) and published:
            published = datetime.datetime.fromisoformat(published)
        if isinstance(published, datetime.datetime):
            media_position += datetime.datetime.now().timestamp() - published.timestamp()
        if media_duration > 0 and media_position > 0 and state == "playing":
            progress = int(media_position / (media_duration / 100))
            self.update_function_component(
                self.COMPONENTS.j_progress.name, visible=True, value=progress
            )
        else:
            self.update_function_component(self.COMPONENTS.j_progress.name, visible=False)
        # start the progress timer lazily, only while a media panel is active
        if self.is_started() and self._handle_progress is None:
            self._handle_progress = self.app.run_every(
                self.update_progress, 0, self.PROGRESS_INTERVAL
            )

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
        if fnc_name == "favorites":
            self.callback_select_favorites()
        elif fnc_name in self._SIMPLE_SERVICES:
            item.call_item_service(self._SIMPLE_SERVICES[fnc_name])

    def callback_select_favorites(self) -> None:
        """Offer the panel's favorites: the source list's are picked on the cover."""
        selection = self._favorite_selection()
        if not selection:
            self.log("Skipping favorites popup, no favorites configured")
            return
        self.app.controller["navigation"].open_panel(
            PopupPanelKey.POPUP_SELECT,
            title=self.translate("Favorites"),
            items=selection,
            select_mode="default",
            selection_callback_fnc=self.callback_media,
            close_on_select=True,
        )

    def callback_select_source(self, event: HAUIEvent, component: Component) -> None:
        if not self.item_is_available(self._media_item):
            return
        navigation = self.app.controller["navigation"]
        source_list = self._media_item.get_item_attr("source_list", [])
        source = self._media_item.get_item_attr("source", "")
        selection = []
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

    def callback_source(self, selection: str) -> None:
        self.log(f"Got source selection: {selection}")
        if not self.item_is_available(self._media_item):
            return
        self._media_item.call_item_service("select_source", source=selection)

    def callback_media(self, selection: str) -> None:
        """Start what the favorites popup offered: a Sonos favorite or a media favorite."""
        self.log(f"Got favorite selection: {selection}")
        if not self.item_is_available(self._media_item):
            return
        if selection.startswith(_SONOS_FAVORITE):
            # a Sonos favorite is one of the player's sources
            source = selection[len(_SONOS_FAVORITE) :]
            self._media_item.call_item_service("select_source", source=source)
        elif selection.startswith(_MEDIA_FAVORITE):
            content_type, _, content_id = selection[len(_MEDIA_FAVORITE) :].partition(":")
            self._media_item.call_item_service(
                "play_media", media_content_type=content_type, media_content_id=content_id
            )

    # event

    def process_volume(self, volume: int) -> None:
        self.log(f"Slider volume value {volume}")
        if not self.item_is_available(self._media_item):
            return
        # value between 0 and 1 as float
        volume_level = volume / 100
        self._media_item.call_item_service("volume_set", volume_level=volume_level)

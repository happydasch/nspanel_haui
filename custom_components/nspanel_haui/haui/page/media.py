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
from ..picture.image_program import Rect
from ..utils.icon import get_icon
from ..utils.text import TextBox, fit_line
from ..version import firmware_supports_draw_runs

# The sleeve's rectangle: what the current HMIs compile for ``tIcon``. Cover programs
# use absolute pixels, so these must match the installed TFT.
ICON_RECT = {"landscape": Rect(10, 65, 170, 170), "portrait": Rect(75, 150, 170, 170)}

# How often the sleeve's picture is painted again after a pass that did not land whole,
# or a write that reached the widget while it was painted. A pass the display took is
# not repaired, and a picture that keeps failing is the icon's: two more tries cover a
# lost band or a stray write without leaving a sleeve repainting for ever.
COVER_REPAINT_LIMIT = 2

# How long a playing player has to stay on the picture it published before the sleeve
# takes it. A player announces the next track's art a moment *before* it says the track
# changed, so a swap on the announcement draws the next cover over a song that is still
# playing (the sequence a user reported: the cover changes, then the song stops). Waiting
# this long lets the stop that follows an announcement win, while a player that moves from
# one track to the next without ever stopping - which announces nothing else - still hands
# its sleeve over, a few seconds after the song started.
COVER_SETTLE_SECONDS = 4.0

# The volume pair's step in percent when the panel sets none: 0.1 of the range, which is
# the step Home Assistant's own ``volume_up``/``volume_down`` services use for a player
# that declares none. A player's own step is not in its state attributes, so the page
# cannot read it - the panel's option is the only way to say how far a press moves.
VOLUME_STEP_DEFAULT = 10

# The states a player is playing a track in: a picture it publishes here is the one the
# sleeve holds, and never a reason to change it - a player publishes the next track's art
# a moment before it says the track changed.
_PLAYING_STATES = frozenset({"playing", "buffering"})

# The state of a player that still holds the song the sleeve's picture belongs to: a pause
# does not end a claim, so its cover stays - only another track's picture takes it.
_PAUSED_STATE = "paused"

# The two metadata widgets beside the sleeve (``tMTitle``, ``tMInterpret``) as the HMIs
# compile them: their one-line area per display model, border kept clear on both sides,
# and the 30 bytes each stores. A text wider than its widget scrolls, so this is only the
# window it is shown through; ``tests/test_page_media.py`` checks it against both layouts.
_METADATA_BOXES: dict[str, dict[str, TextBox]] = {
    "landscape": {
        "tMTitle": TextBox(245, 40, 2, 30),
        "tMInterpret": TextBox(245, 32, 2, 30),
    },
    "portrait": {
        "tMTitle": TextBox(300, 40, 2, 30),
        "tMInterpret": TextBox(300, 32, 2, 30),
    },
}
#: The font each metadata widget is compiled in.
_METADATA_FONTS: dict[str, int] = {"tMTitle": 1, "tMInterpret": 0}

# What the favorites popup offers: a favorite of the panel's sensor (a Sonos favorite, by
# name) and a media favorite's content type and id. The markers are prefixes of the
# selection values, so they must not be something a content id could start with.
_SONOS_FAVORITE = "sonos_favorites:"
_MEDIA_FAVORITE = "media_favorites:"

# A player that keeps a library instead of one source per favorite is asked for the
# favorite itself. The search is Music Assistant's: it is the one that answers with
# the library item a name stands for, and these are the kinds a favorite can be.
_FAVORITE_SEARCH = "music_assistant.search"
_FAVORITE_TYPES = ("radio", "playlist")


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
                key="show_cover_art",
                kind="bool",
                default=True,
                label=_("Show cover art"),
                description=_("Paint the player's cover art in the sleeve instead of its icon."),
                section=_("Media Player"),
            ),
            PageOption(
                key="volume_step",
                kind="int",
                default=VOLUME_STEP_DEFAULT,
                min=1,
                max=50,
                label=_("Volume step"),
                description=_("How far the volume buttons step the volume, in percent."),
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
    # the track rail beside it - title and artist across the rail's top and the transport
    # trio below it - over the volume slider between its -/+ pair, with the progress bar
    # across the full visible width in the strip right under the header. The cover art is
    # painted straight into the sleeve's rectangle, and the sleeve itself is compiled in
    # the card colour. The page carries no favorite widget of its own: the star is the
    # header's second right button, and the page has no power button.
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
    }

    # The volume pair's functions and the direction each steps in: the page moves the
    # level itself, because only its own option says how far a press goes.
    _VOLUME_STEPS = {"volume_up": 1, "volume_down": -1}

    SCROLLING_INTERVAL = 0.5
    PROGRESS_INTERVAL = 0.5

    # panel

    @staticmethod
    def _looks_like_entity_id(value: str) -> bool:
        """Whether a favorite names a media player rather than a content id."""
        return value.startswith("media_player.")

    @staticmethod
    def _is_music_assistant(item: HAUIItem) -> bool:
        """Whether the player is a Music Assistant player.

        A Sonos favorite is one of a Sonos player's sources. Music Assistant keeps
        its favorites in its own library instead, so one of them has to be found
        there before it can be played. Either marker the integration puts on its
        players is enough to know it is one of them.
        """
        return item.get_item_attr("app_id", "") == "music_assistant" or (
            item.get_item_attr("mass_player_type", None) is not None
        )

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
        # the library item each sensor favorite was resolved to, by name (empty for
        # one the library does not hold), so a second tap asks no second search
        self._favorite_media: dict[str, dict[str, str]] = {}
        # whether the favorites the panel configures take the header's second right slot
        self._header_favorites = False
        self._scrolling: dict[Component, str] = {}
        self._metadata: dict[Component, str] = {}
        self._source_touch: bool | None = None
        self._handle_scrolling: str | None = None
        self._handle_progress: str | None = None
        # cover art: the picture the sleeve shows or waits for - "" when it holds none,
        # which is also where a stop leaves it, so the next track's picture is asked for
        # when that one plays - the request it is waiting on, a token, so an answer that
        # arrives after a newer picture took its place is dropped - the pass that is
        # painting that picture
        # right now, and the program it paints, which is what a pass that did not
        # land whole is painted again with. Whether the sleeve belongs to a picture at
        # all is the widget hold (``hold_widget``) and nothing else: from the request
        # until the icon is back, no write reaches it. ``_sleeve_state`` is what the
        # icon was last written with, because writing it repaints its whole rectangle.
        self._cover_url = ""
        self._cover_token = object()
        self._cover_draw: object | None = None
        self._cover_runs: list[str] = []
        self._cover_repaints = 0
        self._cover_supported = False
        # the picture the hub could not draw, so the sleeve keeps its icon instead of
        # asking for the same URL on every update of a player that sits there paused
        self._cover_failed = ""
        # the track the claim in `_cover_url` was made for, so a player that sits paused
        # and drops its picture (or republishes it with another token) does not lose the
        # cover, while the next track it moves to while still paused takes it
        self._cover_track: tuple[str, ...] = ()
        # whether the song that claimed the sleeve has stopped playing, which is what
        # lets the next playback's picture take it even before the player says so
        self._cover_ended = False
        # the picture a playing player published for a track it moved to, and the timer
        # that gives it `COVER_SETTLE_SECONDS` to prove the track really changed
        self._cover_switch = ""
        self._cover_settle: str | None = None
        self._sleeve_state: tuple[int, str | None, int | None] | None = None

    def start_panel(self, panel: HAUIPanel) -> None:
        self.bind_slider(self.COMPONENTS.h_volume, self.process_volume)
        self._sonos_favorites = self._item_from_ref(self.option(panel, "sonos_favorites"))
        # sonos favorites in source popup
        self._sonos_favorites_in_source = self.option(panel, "sonos_favorites_in_source")
        self._media_favorites = self._favorite_list(self.option(panel, "media_favorites"))
        # how far the −/+ pair moves the volume, in percent
        self._volume_step = int(self.option(panel, "volume_step"))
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
        # a panel can turn the cover art off, and a panel whose firmware has no draw
        # action cannot paint one: both keep the icon in the sleeve, and only the
        # firmware says why - the panel that turned it off asked for this
        show_cover = bool(self.option(panel, "show_cover_art"))
        self._cover_supported = show_cover and firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if show_cover and not self._cover_supported:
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
        # so the pass is cut and its answer dropped, and the sleeve's widget is the
        # page's again
        self._cover_url = ""
        self._cover_token = object()
        self._cover_track = ()
        self._cancel_cover_pass()
        self._cover_runs = []
        self._cover_repaints = 0
        # a visit to the page tries its picture again, whatever failed before
        self._cover_failed = ""
        self._cover_ended = False
        self._cancel_cover_switch()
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

    def _update_sleeve(self) -> None:
        """Show the player's picture in the sleeve, and its icon when it has none to show.

        The playback status decides *when* the sleeve may change; the picture the player
        publishes decides *what* is in it. While a song plays the sleeve holds the
        picture that playback started with, because a player publishes the next track's
        art a moment before it says the track changed - following the attribute there
        draws the next cover over a song that is still playing. A stop, an idle or an off
        player is the moment the sleeve may change: the next track's cover takes it, and
        the player icon takes it when the player publishes no picture.

        A pause changes nothing at all. The player still holds its song, so its cover
        stays - whatever it publishes while it sits there, a picture URL that went away
        or came back with another token included, because asking for that one again would
        repaint a cover that is already up. Only the next track it moves to while paused
        takes the sleeve, told apart by ``_track_key``: a paused player that is nexted
        shows the new track's art (or its icon), and a paused player that is resumed
        keeps the cover it had. A player that is paused when the page is shown gets its
        cover too, like any other.

        That is also what keeps a cover whole, because a cover is a pass of thousands
        of fills - seconds of bands on the display - and one write to the widget
        repaints over it: a title, an artist, a volume tick or a dropped
        ``entity_picture`` leaves the picture alone.

        The one picture a playing player may still take over is the next track's, in
        either of the two shapes a player announces it: it stopped for a moment and then
        started the new track with the new art in the same update (``_cover_ended``, so
        the claim belongs to a song that is over), or the track moved on without the
        player ever leaving ``playing`` - an album running from one track to the next -
        where only the metadata changed, ``_track_key`` included. The second shape is
        indistinguishable from a pre-announcement in the update that carries it, so it
        waits: ``_announce_cover`` gives the player ``COVER_SETTLE_SECONDS`` to say the
        track changed, and a stop, a pause or the same art published again cancels the
        wait. A player that announces nothing else keeps the new picture published and
        still playing, and takes the sleeve when the wait ends. Art published for the
        track the sleeve already holds - the same cover under another URL, which is what
        a pause and a resume can look like - is never swapped.

        The sleeve belongs to the picture from the moment it is asked for: the widget
        is taken (``hold_widget``) right here, because a program is *streamed* to the
        display while the page's own writes wait in the ``rec_cmd`` batch - a write
        issued in the same render would land under the pass. ``_cover_ready`` starts
        that pass and ``_cover_drawn`` settles it; nothing else writes the sleeve, and
        the icon only comes back through ``_show_icon``, which cuts the pass first.

        A panel that turns the cover art off (``show_cover_art``) never claims the
        sleeve: ``_cover_supported`` is false for it, so the icon is what gets written
        here and no picture is fetched at all.
        """
        item = self._media_item
        if item is None:
            return
        if not self.item_is_available(item):
            # the player is not reporting: whatever the sleeve shows is still the last
            # thing it said, and a blip is not the end of a track
            return
        url = self._picture_url(item)
        if url and url == self._cover_failed:
            # this picture could not be fetched: the icon stays, and the same URL is not
            # asked for again on every update of a player that sits there paused
            self._show_icon()
            return
        state = item.get_item_state()
        playing = state in _PLAYING_STATES
        paused = state == _PAUSED_STATE
        track = self._track_key()
        if not playing and not paused:
            # the song that claimed the sleeve is over: the player is idle, off or
            # stopped, which is what lets the next picture take the sleeve even when the
            # player publishes it in the very update that starts the next song
            self._cover_ended = True
        if self._cover_url:
            if playing:
                if self._cover_ended and url != self._cover_url:
                    # the song that claimed the sleeve stopped, and the player already
                    # plays the next one: its picture is the sleeve's now
                    self._cover_url = ""
                    self._cover_token = object()
                elif url != self._cover_url and self._track_moved(track):
                    # the player moved to another track without ever leaving
                    # ``playing``: an album running on, where only the metadata changed.
                    # The update that carries it looks just like a pre-announcement, so
                    # it waits until the player has settled on it (``_announce_cover``)
                    self._cover_ended = False
                    self._announce_cover(url)
                    return
                else:
                    # the picture that is up, published again (or the same song's art
                    # under another token): nothing to change, and an announcement from
                    # an earlier update is withdrawn
                    self._cancel_cover_switch()
                    self._cover_ended = False
                    return
            elif paused and (not track or not self._cover_track or track == self._cover_track):
                # the song is only paused: its cover stays, whatever the player publishes
                # while it sits there - a picture that went away and comes back is the
                # same track's, and asking for it again would repaint a cover that is up
                return
            elif not paused and url == self._cover_url:
                # the player still publishes the picture that is up: nothing changed
                return
            else:
                # the player moved on - to another track while it is paused, or to no
                # playback at all - so the claim goes with the song that made it
                self._cover_url = ""
                self._cover_token = object()
        if url and self._cover_supported:
            self._show_cover(url)
            return
        # nothing to draw, or a firmware that cannot draw it: the icon
        self._show_icon()

    def _track_key(self) -> tuple[str, ...]:
        """What identifies the track the player is on, for a picture that may lag it.

        A player publishes the next track's art before it says the track changed, so the
        URL alone cannot tell "the next track" from "the same track's picture blinking".
        These four arrive in one update, so they are stable for one song and change with
        the next.

        Returns:
            The track the player holds, or nothing when it publishes no track at all.
        """
        item = self._media_item
        if item is None or not self.item_is_available(item):
            return ()
        return tuple(
            str(item.get_item_attr(key, "") or "")
            for key in ("media_content_id", "media_title", "media_artist", "media_album_name")
        )

    def _track_moved(self, track: tuple[str, ...]) -> bool:
        """Whether the player is on another track than the one the sleeve claimed.

        A player that publishes no track at all says nothing about it, so it is never
        taken to have moved: its cover stays.

        Args:
            track: The track the player holds, from ``_track_key``.
        """
        return bool(track and self._cover_track and track != self._cover_track)

    def _announce_cover(self, url: str) -> None:
        """Wait for a playing player to settle before the picture it published takes over.

        A player publishes the next track's art a moment before it says the track changed,
        so the update that carries it looks exactly like a track that moved on without the
        player ever leaving ``playing``. Only time tells them apart: the pre-announcement
        is followed by a stop (or by the same art published again), and a track that really
        changed is followed by nothing. The wait is cancelled by whichever arrives first,
        and otherwise hands the sleeve the picture ``COVER_SETTLE_SECONDS`` later.

        Args:
            url: The picture the player published while it was playing.
        """
        if not url or url == self._cover_url or url == self._cover_switch:
            return
        self._cancel_cover_switch()
        self._cover_switch = url
        self._cover_settle = self.app.run_in(partial(self._settle_cover, url), COVER_SETTLE_SECONDS)

    def _settle_cover(self, url: str, _data: dict | None = None) -> None:
        """Take the picture a playing player announced, once it still plays it.

        Args:
            url: The picture the player published for the track it moved to.
            _data: The timer's own payload, unused.
        """
        self._cover_settle = None
        if self._cover_switch != url:
            # a later announcement replaced this wait, or a state ended it
            return
        self._cover_switch = ""
        item = self._media_item
        if item is None or not self.item_is_available(item):
            return
        if item.get_item_state() not in _PLAYING_STATES:
            # the state moved while this waited: it decides the sleeve, not the picture
            return
        if url == self._cover_url or self._picture_url(item) != url:
            return
        self.log(f"media cover: the player settled on {url}; the sleeve takes it")
        self._show_cover(url)

    def _cancel_cover_switch(self) -> None:
        """Stop waiting for a playing player to settle on the picture it published."""
        self._cover_switch = ""
        self._cancel_timer("_cover_settle")

    def _picture_url(self, item: HAUIItem) -> str:
        """The picture the player publishes right now, or nothing when it publishes none."""
        return str(item.get_item_attr("entity_picture", "") or "")

    def _show_cover(self, url: str) -> None:
        """Give the sleeve to the player's picture and ask the hub for its program.

        The widget is taken before the request, not when the answer arrives: the page's
        own writes wait in a ``rec_cmd`` batch while a program is streamed to the
        display at once, so a write issued between the two would land under the pass.

        Args:
            url: The picture the player publishes.
        """
        self._cover_url = url
        self._cover_token = object()
        # the claim belongs to the track the player is on now, which is what a pause is
        # read against, and it is a fresh claim rather than a stopped song's
        self._cover_track = self._track_key()
        self._cover_ended = False
        # whatever a playing player announced before this is either this picture or stale
        self._cancel_cover_switch()
        self.hold_widget(self.COMPONENTS.t_icon)
        self.app.request_picture(url, self.icon_rect, partial(self._cover_ready, self._cover_token))

    def _cover_ready(
        self, token: object, runs: list[str] | None, error: BaseException | None
    ) -> None:
        """Paint the picture the hub fetched, if the sleeve is still waiting for it."""
        if token is not self._cover_token:
            # another picture, another panel or a closed page took its place
            return
        if error is not None:
            self.log(
                f"media cover: {self._cover_url} was not drawn ({error}); the icon stays",
                level="WARNING",
            )
            # the picture this track wanted is not coming: the one still up is the
            # previous track's, so it is replaced rather than left looking current -
            # and this URL is not asked for again, or a paused player would ask on
            # every one of its updates
            self._cover_failed = self._cover_url
            self._show_icon()
            return
        if not runs:
            # there is no picture to draw - a card has no program for this one, and an
            # image with nothing in it plans none either: the sleeve keeps its icon,
            # and the URL is not asked for again
            self.log(f"media cover: {self._cover_url} has no picture to draw", level="DEBUG")
            self._cover_failed = self._cover_url
            self._show_icon()
            return
        # a pass still painting the picture this one replaces is cut first: two
        # programs never paint the same rectangle, so no band of the old track lands
        # over the new picture
        self._cancel_cover_pass()
        self._cover_draw = token
        self._cover_runs = list(runs)
        self._cover_repaints = 0
        # a write that was turned away before this pass is not this pass's business
        self.take_held_write_attempts()
        # Said at INFO because it is the one thing a sleeve that looks broken has to be
        # read against: this line, and the one `_cover_drawn` writes when the pass ends
        # any other way than whole.
        self.log(f"media cover: painting {len(runs)} fill(s) for {self._cover_url}")
        # the picture repaints the rectangle the icon was, so the icon is written again
        # when it comes back, whatever it was before
        self._sleeve_state = None
        # the picture the pass is for, not whatever the player publishes by the time
        # it ends: a card may only replay a program under the URL it was painted for
        self.draw_runs(
            runs,
            rect=self.icon_rect,
            on_done=partial(self._cover_drawn, token, self._cover_url, runs),
        )

    def _cover_drawn(self, token: object, url: str, runs: list[str], ok: bool) -> None:
        """Settle the sleeve: paint the picture again when anything got in its way.

        A pass the display did not take whole leaves a picture with holes in it, and a
        write that reached the widget - or tried to - repaints the rectangle the pass
        was filling. Neither is repaired by writing the icon: it stands the player's
        icon over a half-drawn cover, which is exactly what a sleeve must never look
        like. The program is still here, and its first fill covers the whole rectangle,
        so the answer to both is the same: paint the picture again. Only a picture that
        cannot be painted at all - no program, or a sleeve that failed repeatedly -
        falls back to the icon.
        """
        if token is not self._cover_draw:
            # another picture, another panel or a closed page owns the sleeve now
            return
        self._cover_draw = None
        attempts = self.take_held_write_attempts()
        if token is not self._cover_token:
            # the sleeve belongs to another picture now: this pass is the one it
            # replaced, so there is nothing here to repair and nothing to remember
            return
        if not ok:
            self.log(
                f"media cover: {url or 'the picture'} did not land whole; painting it again",
                level="WARNING",
            )
            if self._repaint_cover(token):
                return
        elif attempts:
            # something wrote the widget the picture is drawn in while it was painted
            self.log(
                f"media cover: {attempts} write(s) tried to reach the painted sleeve; "
                "painting it again",
                level="WARNING",
            )
            if self._repaint_cover(token):
                return
        else:
            # the pass is on the display whole: a card of this picture replays it
            self.app.remember_cover(url, self.icon_rect, runs)
            return
        self._show_icon()

    def _repaint_cover(self, token: object) -> bool:
        """Paint the picture the sleeve holds again, whole, if that may still help.

        Args:
            token: The request the picture belongs to.

        Returns:
            Whether a pass was started again.
        """
        if not self._cover_runs or self._cover_repaints >= COVER_REPAINT_LIMIT:
            return False
        if token is not self._cover_token:
            return False
        self._cover_repaints += 1
        self._cover_draw = token
        self.take_held_write_attempts()
        self.draw_runs(
            self._cover_runs,
            rect=self.icon_rect,
            on_done=partial(self._cover_drawn, token, self._cover_url, self._cover_runs),
        )
        return True

    def _cancel_cover_pass(self) -> None:
        """Cut the pass that is painting the sleeve, and forget it.

        A pass is seconds of bands the display paints one after another, and a new
        program does not wait for the one in flight to end: the bands still to come
        would land over the new picture, or over the icon. So the pass is cut before
        the sleeve is painted or written again, and the terminal callback it still
        owes is dropped with it.
        """
        if self._cover_draw is None:
            return
        self._cover_draw = None
        self.cancel_draw()

    def _show_icon(self) -> None:
        """Put the player's icon in the sleeve: the player is not playing a picture.

        This is the one way out of the picture state, so it takes the transition with
        it: a pass that is still painting is cut *before* the icon is written (the
        bands it still owes would otherwise land over the icon, or the icon over
        them), a picture still on its way is dropped with its token, and the widget is
        given back - a write to a widget a picture owns is kept away, and this one has
        to land.
        """
        self._cancel_cover_pass()
        self._cover_url = ""
        self._cover_token = object()
        self._cover_track = ()
        self._cover_runs = []
        self._cover_repaints = 0
        # no claim left to be stale: the next playback asks for its picture afresh
        self._cover_ended = False
        self._cancel_cover_switch()
        self.release_widget(self.COMPONENTS.t_icon)
        with self.rec_cmd:
            self._write_sleeve(*self._sleeve_content())

    def _sleeve_content(self) -> tuple[str | None, int | None]:
        """What the sleeve shows when it shows no picture: the player's icon, or nothing.

        The colour is always one: the page paints the icon in the theme's body colour
        when the player has none of its own, which is also the colour the theme's
        foregrounds would give the widget - the sleeve writes it itself because a
        foreground written into a held widget is kept away (``hold_widget``).
        """
        item = self._media_item
        if item is not None and self.item_is_available(item):
            color = item.get_color()
            return item.get_icon(), self.get_color("component_text") if color is None else color
        return "", self.get_color("component_text")

    def _write_sleeve(self, text: str | None, color: int | None) -> None:
        """Write the sleeve: the theme's card colour, and the player's icon in it.

        The HMI compiles ``tIcon`` in a fixed card colour, so the sleeve is a
        rectangle before the page is rendered; painting its background in the
        theme's own card colour is what makes it follow a light or coloured theme
        the way the rest of the page does.

        Every write here repaints the widget's whole rectangle, so only a state the
        display does not hold is written: the title, the artist or the volume ticking
        must not repaint the sleeve.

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
            # a player that blips away says nothing about the sleeve: a picture it
            # holds, is painting or is waiting for is still that track's. Only a
            # sleeve with no picture is written, as the empty icon that says the
            # player has nothing to show.
            if not self.holds_widget(self.COMPONENTS.t_icon):
                self._cover_url = ""
                self._show_icon()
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
        # the player's cover art takes the icon's place; the sleeve is only written
        # when it holds no picture, which ``_update_sleeve`` decides
        self._update_sleeve()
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
        elif fnc_name in self._VOLUME_STEPS:
            self.step_volume(self._VOLUME_STEPS[fnc_name])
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

    def _start_favorite(self, item: HAUIItem, name: str) -> None:
        """Start one of the panel's favorites on ``item``.

        A Sonos player takes the favorite as a source, which is what one of its
        favorites is. A player with a library (Music Assistant) has no such source:
        the favorite is looked up there and the exact item is played.
        """
        if not self._is_music_assistant(item):
            item.call_item_service("select_source", source=name)
            return
        media = self._library_item(name)
        if media:
            item.call_item_service("play_media", **media)

    def _library_item(self, name: str) -> dict[str, str]:
        """Look a favorite up in the player's library, once per name.

        Handing the name to the player instead would leave the match to its own
        search, which plays whatever it finds closest - a favorite the library does
        not hold is reported here instead, so nothing unexpected starts.
        """
        if name in self._favorite_media:
            return self._favorite_media[name]
        item: dict[str, str] = {}
        entries = self.app.config_entry_ids("music_assistant")
        if entries:
            response = self.app.call_service(
                _FAVORITE_SEARCH,
                return_response=True,
                service_data={
                    "config_entry_id": entries[0],
                    "name": name,
                    "media_type": list(_FAVORITE_TYPES),
                    "library_only": True,
                },
            )
            item = self._named_library_item(response, name)
            if not item:
                self.log(
                    f"media favorites: '{name}' is not in the Music Assistant library, "
                    "so it cannot be started",
                    level="WARNING",
                )
        else:
            self.log(
                "media favorites: no Music Assistant instance is set up, so its "
                "library cannot be searched",
                level="WARNING",
            )
        self._favorite_media[name] = item
        return item

    @staticmethod
    def _named_library_item(response: Any, name: str) -> dict[str, str]:
        """The library item of a Music Assistant search that carries exactly ``name``."""
        data = ((response or {}).get("result") or {}).get("response") or {}
        wanted = name.casefold()
        for media_type in _FAVORITE_TYPES:
            for found in data.get(media_type) or []:
                if not isinstance(found, dict):
                    continue
                if str(found.get("name", "")).casefold() != wanted:
                    continue
                uri = found.get("uri")
                if uri:
                    return {"media_content_type": media_type, "media_content_id": uri}
        return {}

    def callback_source(self, selection: str) -> None:
        self.log(f"Got source selection: {selection}")
        item = self._media_item
        if not self.item_is_available(item):
            return
        if selection in (item.get_item_attr("source_list", []) or []):
            item.call_item_service("select_source", source=selection)
            return
        # the source list carries the Sonos favorites too, and those are no source
        # of a player that keeps them elsewhere (Music Assistant)
        self._start_favorite(item, selection)

    def callback_media(self, selection: str) -> None:
        """Start what the favorites popup offered: a Sonos favorite or a media favorite."""
        self.log(f"Got favorite selection: {selection}")
        item = self._media_item
        if not self.item_is_available(item):
            return
        if selection.startswith(_SONOS_FAVORITE):
            # a Sonos favorite is a source on a Sonos player, a name on any other
            self._start_favorite(item, selection[len(_SONOS_FAVORITE) :])
        elif selection.startswith(_MEDIA_FAVORITE):
            content_type, _, content_id = selection[len(_MEDIA_FAVORITE) :].partition(":")
            item.call_item_service(
                "play_media", media_content_type=content_type, media_content_id=content_id
            )

    # event

    def step_volume(self, direction: int) -> None:
        """Move the volume one step of the panel's ``volume_step``, up or down.

        The page sets the level it arrives at instead of asking the player to step,
        because a player's own step is not something its state publishes: without
        an option, one player moves 1 % a press and another 10 %. A player that
        publishes no level has nothing to step from, so it steps itself.

        Args:
            direction: ``1`` for a step up, ``-1`` for one down.
        """
        if not self.item_is_available(self._media_item):
            return
        item = self._media_item
        level = item.get_item_attr("volume_level")
        if level is None:
            item.call_item_service("volume_up" if direction > 0 else "volume_down")
            return
        current = round(float(level) * 100)
        target = max(0, min(100, current + direction * self._volume_step))
        if target == current:
            # already at the end the press would move to
            return
        self.log(f"Volume step {direction * self._volume_step}: {current}% -> {target}%")
        item.call_item_service("volume_set", volume_level=target / 100)

    def process_volume(self, volume: int) -> None:
        self.log(f"Slider volume value {volume}")
        if not self.item_is_available(self._media_item):
            return
        # value between 0 and 1 as float
        volume_level = volume / 100
        self._media_item.call_item_service("volume_set", volume_level=volume_level)

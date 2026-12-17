"""Media page: controls, favorites and volume slider.

The page is constructed for real (so ``prepare()`` runs) and shown through
``set_panel()``; the display, HA entity and timers are fakes.  Assertions are
on the Nextion commands sent and the media_player services called.
"""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract import haui_page as haui_page_module
from custom_components.nspanel_haui.haui.abstract.haui_event import HAUIEvent
from custom_components.nspanel_haui.haui.abstract.haui_item import HAUIItem
from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.features import MediaPlayerFeatures as F
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.mapping.const import ESPEvent, ESPResponse, PopupPanelKey
from custom_components.nspanel_haui.haui.mapping.icons import (
    ICO_FAVORITE,
    ICO_PAUSE,
    ICO_PLAY,
    ICO_POWER,
)
from custom_components.nspanel_haui.haui.page.media import (
    _METADATA_BOXES,
    _METADATA_FONTS,
    COVER_REPAINT_LIMIT,
    ICON_RECT,
    MediaPage,
)
from custom_components.nspanel_haui.haui.picture.image_program import Rect
from custom_components.nspanel_haui.haui.version import DRAW_RUNS_FIRMWARE_VERSION

_COLORS = {"component_active": 1, "text_disabled": 2}
_PAGE_ID = MediaPage.DESCRIPTOR.page_id
_ENTITY_ID = "media_player.kitchen"
LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"
#: The device info a panel reports once it is connected; a firmware without the
#: ``draw_runs`` action cannot paint a cover.
_DEVICE_INFO = {"yaml_version": DRAW_RUNS_FIRMWARE_VERSION, "tft_version": "1.1.4"}
_PICTURE = "/api/media_player_proxy/media_player.kitchen?token=abc"


class _Device:
    is_portrait = False
    device_info = {}

    def get(self, key, default=None):
        return {}.get(key, default)


class _DeviceConfig:
    def get_panels(self, show_in_navigation):
        return ["panel_a", "panel_b"]


class _App:
    def __init__(self):
        self.device = _Device()
        self.device_config = _DeviceConfig()
        self.theme = Theme("dark")
        self.controller = {}

    def log(self, msg, **kwargs):
        pass

    def run_in(self, cb, delay, **kwargs):
        return "timer"

    def run_every(self, cb, start, interval, **kwargs):
        return "interval"

    def cancel_timer(self, handle):
        pass

    def listen_state(self, cb, entity_id, attribute=None, **kwargs):
        return "listener"

    def cancel_listen_state(self, handle):
        pass


class _MediaItem:
    def __init__(self, state, attrs):
        self.state = state
        self.attrs = attrs
        self.calls = []

    supports = HAUIItem.supports

    def is_internal(self):
        return False

    def has_item_id(self):
        return True

    def get_item_id(self):
        return _ENTITY_ID

    def get_item_state(self):
        return self.state

    def get_item_attr(self, attr, default=None):
        return self.attrs.get(attr, default)

    def get_name(self):
        return self.attrs.get("friendly_name", "")

    def get_icon(self):
        return "icon"

    def get_color(self):
        return 0

    def call_item_service(self, service, **kwargs):
        self.calls.append((service, kwargs))


class _Panel:
    id = "panel-id"

    def __init__(self, config):
        self.config = config

    def get(self, key, default=None):
        return self.config.get(key, default)

    def get_type(self):
        return "media"

    def get_title(self, default=""):
        return self.config.get("title") or default


def _media_page():
    page = MediaPage(_App(), {"page_id": _PAGE_ID})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.esphome = []
    page.send_esphome = lambda *args, **kwargs: page.esphome.append(args)
    page.get_color = lambda key: _COLORS.get(key, 0)
    page.translate = lambda text: text
    page._auto_assign_fncs = lambda panel: None
    return page


def _show(monkeypatch, item, **panel_config):
    monkeypatch.setattr(haui_page_module, "HAUIItem", lambda app, config, **kwargs: item)
    page = _media_page()
    panel = _Panel({"item_id": _ENTITY_ID, **panel_config})
    panel.theme = page.app.theme
    page.set_panel(panel)
    return page


def _last_color(page, name):
    colors = [c for c in page.cmds if c.startswith(f"{name}.pco=")]
    return int(colors[-1].split("=")[1])


def test_new_page_renders_without_panel_state():
    page = _media_page()

    page.render_panel(_Panel({}))

    assert 'tTitle.txt=""' in page.cmds
    assert 'tMTitle.txt=""' in page.cmds
    assert 'tMInterpret.txt=""' in page.cmds
    assert "vis bVolDown,0" in page.cmds
    assert "vis bVolUp,0" in page.cmds


def test_unknown_media_entity_shows_a_note_and_hides_power(monkeypatch):
    item = _MediaItem("unknown", {})
    page = _show(monkeypatch, item)

    assert 'tMTitle.txt="Unavailable"' in page.cmds
    assert "vis bPrev,0" in page.cmds


def test_a_player_without_a_track_says_nothing_playing(monkeypatch):
    """A player between tracks names the player instead of leaving the rail blank."""
    item = _MediaItem("off", {"friendly_name": "Kitchen"})

    page = _show(monkeypatch, item)

    assert 'tMTitle.txt="Nothing playing"' in page.cmds
    assert 'tMInterpret.txt="Kitchen"' in page.cmds


def test_a_player_without_a_track_names_its_source(monkeypatch):
    item = _MediaItem("idle", {"source": "Spotify", "friendly_name": "Kitchen"})

    page = _show(monkeypatch, item)

    assert 'tMTitle.txt="Nothing playing"' in page.cmds
    assert 'tMInterpret.txt="Spotify"' in page.cmds


def test_the_channel_beats_the_player_name_when_nothing_plays(monkeypatch):
    item = _MediaItem("standby", {"media_channel": "Radio 1", "friendly_name": "Kitchen"})

    page = _show(monkeypatch, item)

    assert 'tMInterpret.txt="Radio 1"' in page.cmds


def test_the_header_keeps_the_panel_title_instead_of_the_channel(monkeypatch):
    """The channel names the source in the rail; the header is the panel's Title."""
    item = _MediaItem("standby", {"media_channel": "Radio 1", "friendly_name": "Kitchen"})

    page = _show(monkeypatch, item, title="Sauna")

    assert 'tTitle.txt="Sauna"' in page.cmds
    assert 'tMInterpret.txt="Radio 1"' in page.cmds


def test_a_paused_player_keeps_the_track_it_holds(monkeypatch):
    """A player that still publishes its track shows it, not the idle text."""
    item = _MediaItem("paused", {"media_title": "Morning Coffee", "media_artist": "Lo-Fi Beats"})

    page = _show(monkeypatch, item)

    assert 'tMTitle.txt="Morning Coffee"' in page.cmds
    assert 'tMInterpret.txt="Lo-Fi Beats"' in page.cmds
    assert not any("Nothing playing" in cmd for cmd in page.cmds)


def test_track_controls_enabled_without_queue_attributes(monkeypatch):
    """Players other than Sonos expose no queue_position/queue_size."""
    features = F.PLAY | F.PAUSE | F.PREVIOUS_TRACK | F.NEXT_TRACK
    item = _MediaItem("playing", {"supported_features": features})

    page = _show(monkeypatch, item)

    for name in ["bPrev", "bNext"]:
        assert _last_color(page, name) == _COLORS["component_active"]
        assert f"tsw {name},0" not in page.cmds


def test_volume_slider_is_a_drag_control(monkeypatch):
    item = _MediaItem("playing", {"supported_features": F.VOLUME_SET, "volume_level": 0.2})
    page = _show(monkeypatch, item)
    volume = page.COMPONENTS.h_volume

    # releasing the slider must not navigate (swipe) and must not read yet:
    # the Nextion only finalizes the slider value once the touch ends
    page.process_event(HAUIEvent(ESPEvent.COMPONENT, f"{_PAGE_ID},{volume.id},0"))
    assert page.is_gesture_suppressed() is True
    assert page.esphome == []

    page.process_event(HAUIEvent(ESPEvent.TOUCH_END, "10,20,10,200"))
    assert len(page.esphome) == 1

    page.process_event(
        HAUIEvent(ESPResponse.READ_RESPONSE, '{"name":"hVolume","type":"number","value":"42"}')
    )
    assert item.calls == [("volume_set", {"volume_level": 0.42})]


def _last_vis(cmds, name):
    return [cmd for cmd in cmds if cmd.startswith(f"vis {name},")][-1]


def test_the_volume_pair_steps_by_the_panels_step(monkeypatch):
    """A press moves the level by the percent the panel sets, not the player's own."""
    item = _MediaItem("playing", {"supported_features": F.VOLUME_SET, "volume_level": 0.42})
    page = _show(monkeypatch, item, volume_step=5)

    page.callback_function_component("fnc", "volume_up")
    page.callback_function_component("fnc", "volume_down")

    assert item.calls == [
        ("volume_set", {"volume_level": 0.47}),
        ("volume_set", {"volume_level": 0.37}),
    ]


def test_the_volume_pair_steps_ten_percent_without_a_panel_step(monkeypatch):
    item = _MediaItem("playing", {"supported_features": F.VOLUME_SET, "volume_level": 0.5})
    page = _show(monkeypatch, item)

    page.callback_function_component("fnc", "volume_up")

    assert item.calls == [("volume_set", {"volume_level": 0.6})]


def test_the_volume_pair_stops_at_the_ends(monkeypatch):
    """A press where the step would leave the range sends nothing."""
    item = _MediaItem("playing", {"supported_features": F.VOLUME_SET, "volume_level": 0.96})
    page = _show(monkeypatch, item, volume_step=10)

    page.callback_function_component("fnc", "volume_up")
    assert item.calls == [("volume_set", {"volume_level": 1.0})]

    item.attrs["volume_level"] = 1.0
    page.callback_function_component("fnc", "volume_up")
    assert len(item.calls) == 1


def test_a_player_without_a_level_steps_itself(monkeypatch):
    """There is no level to step from, so the player's own service moves it."""
    item = _MediaItem("playing", {"supported_features": F.VOLUME_SET})
    page = _show(monkeypatch, item, volume_step=5)

    page.callback_function_component("fnc", "volume_down")

    assert item.calls == [("volume_down", {})]


def test_media_controls_come_back_when_the_player_is_available_again(monkeypatch):
    features = F.PLAY | F.PAUSE | F.PREVIOUS_TRACK | F.NEXT_TRACK | F.VOLUME_SET
    item = _MediaItem("playing", {"supported_features": features, "volume_level": 0.5})
    page = _show(monkeypatch, item)

    for state in ("unavailable", "playing"):
        item.state = state
        page.callback_media_entity(_ENTITY_ID, "state", None, state, {})

    for name in ("bPlay", "bPrev", "bNext", "hVolume"):
        assert _last_vis(page.cmds, name) == f"vis {name},1"


def test_a_light_theme_repaints_the_white_body_text():
    """The TFT compiles the media title white; a light page needs it dark.

    The page's Preinitialize theme code paints the page, header and button
    backgrounds only, so the hub sends the theme's body text colour with the
    panel's first render.
    """
    light = Theme("light")
    app = PageApp({_ENTITY_ID: Entity("playing", {"media_title": "Morning Coffee"})})
    app.theme = light
    page = MediaPage(app, {"page_id": _PAGE_ID})

    page.set_panel(HAUIPanel(app, {"type": "media", "item": _ENTITY_ID}))

    assert f"tMTitle.pco={light.get('component_text')}" in app.cmds
    # the body widgets follow the table generated from the current HMI; the sleeve's
    # own icon colour comes from the player, not from the table
    assert f"bPrev.pco={light.get('component_active')}" in app.cmds
    assert f"bVolUp.pco={light.get('component_active')}" in app.cmds


# favorites


def _favorites_app(player_attrs=None, **options):
    """A player with sources and volume, plus whatever favorites the panel configures."""
    app = PageApp(
        {
            _ENTITY_ID: Entity(
                "playing",
                {
                    "media_title": "Morning Coffee",
                    "supported_features": F.PLAY | F.PAUSE,
                    **(player_attrs or {}),
                },
            ),
            "sensor.sonos_favorites": Entity("0", {"items": {"a": "Jazz", "b": "Radio"}}),
        }
    )
    page = MediaPage(app, {"page_id": _PAGE_ID})
    page.set_panel(HAUIPanel(app, {"type": "media", "item": _ENTITY_ID, **options}))
    return app, page


def _visible(app, name):
    shown = [cmd for cmd in app.cmds if cmd.startswith(f"vis {name},")]
    return shown[-1] == f"vis {name},1"


#: The header's secondary right slot, which the page keeps for the star.
_HEADER = MediaPage.COMPONENTS.fnc_right_sec.name


def _header_icon(app):
    """The last icon the header's secondary right button was given."""
    texts = [cmd for cmd in app.cmds if cmd.startswith(f"{_HEADER}.txt=")]
    return texts[-1] if texts else ""


def _star(app) -> bool:
    return _header_icon(app) == f'{_HEADER}.txt="{ICO_FAVORITE}"'


def test_the_star_takes_the_header_slot_only_with_a_favorite():
    """The page compiles no favorite widget, so the star lives in the header."""
    app, _page = _favorites_app()
    assert not _star(app)
    assert not _visible(app, _HEADER)

    app, _page = _favorites_app(media_favorites=["spotify:track:123"])
    assert _star(app)
    assert _visible(app, _HEADER)
    # a header button takes the theme's accent, not the body buttons' colour
    assert f"{_HEADER}.pco={app.theme.get('header_accent')}" in app.cmds


def test_the_media_page_has_no_power_button():
    """The star's slot is never the player's power or stop: the page plays and pauses."""
    app, _page = _favorites_app(media_favorites=["spotify:track:123"])

    assert not [cmd for cmd in app.cmds if ICO_POWER in cmd]

    app, _page = _favorites_app()
    assert not [cmd for cmd in app.cmds if ICO_POWER in cmd]


def test_the_source_list_takes_the_sonos_favorites_off_the_star():
    """Sonos favorites offered as sources are picked on the cover, not on the star."""
    app, _page = _favorites_app(
        sonos_favorites="sensor.sonos_favorites", sonos_favorites_in_source=True
    )
    assert not _star(app)

    app, _page = _favorites_app(sonos_favorites="sensor.sonos_favorites")
    assert _star(app)


def test_the_star_offers_the_sonos_favorites_and_the_media_favorites():
    app, page = _favorites_app(
        sonos_favorites="sensor.sonos_favorites", media_favorites=["http://radio.example/jazz"]
    )

    page.callback_function_component(_HEADER, "favorites")

    ((popup, kwargs),) = app.navigation.opened
    assert popup == PopupPanelKey.POPUP_SELECT
    assert kwargs["title"] == "Favorites"
    assert kwargs["items"] == [
        {"value": "sonos_favorites:Jazz", "name": "Jazz"},
        {"value": "sonos_favorites:Radio", "name": "Radio"},
        {"value": "media_favorites:music:http://radio.example/jazz", "name": "jazz"},
    ]


def test_a_sonos_favorite_is_picked_as_a_source():
    app, page = _favorites_app(sonos_favorites="sensor.sonos_favorites")
    page.callback_function_component(_HEADER, "favorites")

    app.navigation.opened[0][1]["selection_callback_fnc"]("sonos_favorites:Radio")

    assert app.entities[_ENTITY_ID].calls == [("select_source", {"source": "Radio"})]


@pytest.mark.parametrize("marker", [{"app_id": "music_assistant"}, {"mass_player_type": "player"}])
def test_a_music_assistant_favorite_is_played_from_its_library(marker):
    """Music Assistant keeps its favorites in its library, not among its sources."""
    app, page = _favorites_app(
        player_attrs=marker,
        sonos_favorites="sensor.sonos_favorites",
    )
    app.config_entries["music_assistant"] = ["entry"]
    app.responses["music_assistant.search"] = {
        "radio": [{"name": "Radio", "uri": "library://radio/1", "media_type": "radio"}]
    }
    page.callback_function_component(_HEADER, "favorites")

    app.navigation.opened[0][1]["selection_callback_fnc"]("sonos_favorites:Radio")

    # the name is searched in the library, and the item it names is what plays
    ((service, kwargs),) = app.services
    assert service == "music_assistant.search"
    assert kwargs["service_data"]["name"] == "Radio"
    assert kwargs["service_data"]["library_only"] is True
    assert kwargs["service_data"]["config_entry_id"] == "entry"
    assert app.entities[_ENTITY_ID].calls == [
        ("play_media", {"media_content_type": "radio", "media_content_id": "library://radio/1"})
    ]


def test_a_music_assistant_favorite_the_library_lacks_starts_nothing():
    """Handing the name over instead would let the player's own search pick a match."""
    app, page = _favorites_app(
        player_attrs={"app_id": "music_assistant"},
        sonos_favorites="sensor.sonos_favorites",
    )
    app.config_entries["music_assistant"] = ["entry"]
    app.responses["music_assistant.search"] = {"radio": [], "playlist": []}
    page.callback_function_component(_HEADER, "favorites")

    app.navigation.opened[0][1]["selection_callback_fnc"]("sonos_favorites:Radio")

    assert app.entities[_ENTITY_ID].calls == []


def test_a_music_assistant_favorite_is_looked_up_once():
    """A second tap replays what the first one found instead of searching again."""
    app, page = _favorites_app(
        player_attrs={"app_id": "music_assistant"},
        sonos_favorites="sensor.sonos_favorites",
    )
    app.config_entries["music_assistant"] = ["entry"]
    app.responses["music_assistant.search"] = {
        "playlist": [{"name": "Radio", "uri": "library://playlist/7", "media_type": "playlist"}]
    }
    page.callback_function_component(_HEADER, "favorites")
    callback = app.navigation.opened[0][1]["selection_callback_fnc"]

    callback("sonos_favorites:Radio")
    callback("sonos_favorites:Radio")

    assert len(app.services) == 1
    assert len(app.entities[_ENTITY_ID].calls) == 2


def test_a_source_of_a_music_assistant_player_is_still_selected():
    """A source it offers is a source: only the favorites come from the library."""
    app, page = _favorites_app(
        player_attrs={
            "app_id": "music_assistant",
            "supported_features": F.PLAY | F.PAUSE | F.SELECT_SOURCE,
            "source_list": ["Line-in"],
        },
        sonos_favorites="sensor.sonos_favorites",
        sonos_favorites_in_source=True,
    )
    app.config_entries["music_assistant"] = ["entry"]
    app.responses["music_assistant.search"] = {
        "radio": [{"name": "Radio", "uri": "library://radio/1", "media_type": "radio"}]
    }
    page.callback_select_source(HAUIEvent(ESPEvent.COMPONENT, f"{_PAGE_ID},0,0"), None)
    callback = app.navigation.opened[0][1]["selection_callback_fnc"]

    callback("Line-in")
    callback("Radio")

    assert app.entities[_ENTITY_ID].calls == [
        ("select_source", {"source": "Line-in"}),
        ("play_media", {"media_content_type": "radio", "media_content_id": "library://radio/1"}),
    ]


def test_a_media_favorite_is_played_with_its_content_type_and_id():
    app, page = _favorites_app(media_favorites=["spotify:track:123"])
    page.callback_function_component(_HEADER, "favorites")

    # a content id keeps its own colons: only the type is split off
    app.navigation.opened[0][1]["selection_callback_fnc"]("media_favorites:music:spotify:track:123")

    assert app.entities[_ENTITY_ID].calls == [
        ("play_media", {"media_content_type": "music", "media_content_id": "spotify:track:123"})
    ]


def test_a_media_favorite_entity_plays_what_the_entity_reports():
    app = PageApp(
        {
            _ENTITY_ID: Entity("playing", {"media_title": "Morning Coffee"}),
            "media_player.radio": Entity(
                "playing",
                {
                    "friendly_name": "Kitchen Radio",
                    "media_content_id": "http://radio.example/jazz",
                    "media_content_type": "music",
                },
            ),
        }
    )
    page = MediaPage(app, {"page_id": _PAGE_ID})
    page.set_panel(
        HAUIPanel(
            app, {"type": "media", "item": _ENTITY_ID, "media_favorites": ["media_player.radio"]}
        )
    )

    page.callback_function_component(_HEADER, "favorites")

    assert app.navigation.opened[0][1]["items"] == [
        {"value": "media_favorites:music:http://radio.example/jazz", "name": "Kitchen Radio"}
    ]


def test_the_favorites_popup_is_not_opened_without_a_favorite():
    app, page = _favorites_app()

    page.callback_function_component(_HEADER, "favorites")

    assert app.navigation.opened == []


# sleeve


def _sleeve_commands(app, command):
    return [cmd for cmd in app.cmds if cmd.startswith(f"tIcon.{command}=")]


def test_the_sleeve_is_a_rectangle_even_without_a_cover():
    """The HMI compiles the sleeve in the page colour: the page paints it as a card."""
    app, _page = _favorites_app()

    assert _sleeve_commands(app, "bco")[-1] == f"tIcon.bco={app.theme.get('component_background')}"


def test_the_sleeve_rectangle_stays_while_the_player_is_unavailable():
    app, page = _favorites_app()
    app.entities[_ENTITY_ID].state = "unavailable"
    app.cmds.clear()

    page.refresh_panel()

    assert _sleeve_commands(app, "bco")[-1] == f"tIcon.bco={app.theme.get('component_background')}"


def test_a_cover_is_not_erased_by_the_sleeve_background():
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,80,170,170,1"])
    app.cmds.clear()

    page.refresh_panel()

    assert _sleeve_commands(app, "bco") == []
    assert _icon_commands(app) == []


# cover art


def _cover_app(picture=None, device_info=None):
    """A real page app whose player publishes ``picture`` as its cover art."""
    attributes = {"media_title": "Morning Coffee"}
    if picture is not None:
        attributes["entity_picture"] = picture
    app = PageApp({_ENTITY_ID: Entity("playing", attributes)})
    app.device.device_info = dict(_DEVICE_INFO if device_info is None else device_info)
    return app


def _show_cover(app, **options):
    page = MediaPage(app, {"page_id": _PAGE_ID})
    page.set_panel(HAUIPanel(app, {"type": "media", "item": _ENTITY_ID, **options}))
    return page


def _icon_commands(app):
    return [cmd for cmd in app.cmds if cmd.startswith("tIcon.")]


def test_the_icon_rectangle_is_the_one_the_hmis_compile():
    """A cover is drawn where, and as large as, the page's own icon widget is."""
    for orientation in ("landscape", "portrait"):
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        media = next(p for p in layout["pages"].values() if p["name"] == "media")
        icon = next(c["attrs"] for c in media["components"] if c["name"] == "tIcon")
        app = _cover_app()
        app.device.is_portrait = orientation == "portrait"
        page = _show_cover(app)

        assert page.icon_rect == Rect(icon["x"], icon["y"], icon["w"], icon["h"]), orientation
        assert page.icon_rect == ICON_RECT[orientation]


def test_the_metadata_widgets_are_the_ones_the_hmis_compile():
    """The title and the artist are cut to the box, font and length the HMIs store."""
    for orientation in ("landscape", "portrait"):
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        media = next(p for p in layout["pages"].values() if p["name"] == "media")

        for widget, font in _METADATA_FONTS.items():
            attrs = next(c["attrs"] for c in media["components"] if c["name"] == widget)
            box = _METADATA_BOXES[orientation][widget]

            assert box.width == attrs["w"], (orientation, widget)
            assert box.height == attrs["h"], (orientation, widget)
            assert box.border == attrs["borderw"], (orientation, widget)
            assert box.max_len == attrs["txt_maxl"], (orientation, widget)
            assert font == attrs["font"], (orientation, widget)


def test_a_player_with_cover_art_draws_it_in_the_icon_rectangle():
    app = _cover_app(_PICTURE)
    page = _show_cover(app)

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert app.cover_requests[0]["rect"] == page.icon_rect

    app.cover(["fill 12,68,50,50,1"])

    assert app.cmds[-1] == "fill 12,68,50,50,1"


def test_a_player_without_cover_art_keeps_the_icon():
    app = _cover_app()
    _show_cover(app)

    assert app.cover_requests == []
    assert _icon_commands(app)


def test_a_pause_keeps_the_cover_and_a_stop_gives_the_icon_back():
    """The status says *when* the sleeve may change; the picture says *what* is in it.

    A paused player still holds its song, so its cover stays there - a player that is
    paused when the page opens gets the cover too. Only a player with nothing to show,
    or with no picture at all, gets the icon, and that is the moment the sleeve is free
    to take the next track's picture.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    app.cmds.clear()

    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})

    # the song is still the one in the sleeve: neither the icon nor a second fetch
    assert _icon_commands(app) == []
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]

    del player.attributes["entity_picture"]
    player.state = "idle"
    page.callback_media_entity(_ENTITY_ID, "state", "paused", "idle", {})

    assert _icon_commands(app)

    app.cmds.clear()
    player.attributes["entity_picture"] = _PICTURE
    player.state = "playing"
    page.callback_media_entity(_ENTITY_ID, "state", "idle", "playing", {})

    assert _icon_commands(app) == []
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, _PICTURE]


def test_a_pause_keeps_the_cover_when_the_player_drops_its_picture():
    """A paused player publishes no `entity_picture` for a moment now and then.

    The song is still the one the sleeve holds, so a picture that goes away and comes
    back is that song's cover: nothing is written into the rectangle, and the URL that
    returns is not fetched a second time.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    app.cmds.clear()

    del player.attributes["entity_picture"]
    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})

    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)
    assert page.holds_widget(page.COMPONENTS.t_icon) is True

    player.attributes["entity_picture"] = _PICTURE
    page.callback_media_entity(_ENTITY_ID, "entity_picture", None, _PICTURE, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)


def test_a_pause_keeps_the_cover_when_the_picture_url_changes():
    """The picture a paused player publishes with another token is the same cover.

    Asking for it again would paint the rectangle from the first fill, so a cover that
    is already up would look like it was reset by the pause.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/same.png"
    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})
    app.cmds.clear()

    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)

    # and the song it resumed is the same song: its cover stays through that too
    player.state = "playing"
    page.callback_media_entity(_ENTITY_ID, "state", "paused", "playing", {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_pause_takes_the_next_tracks_cover_when_the_track_moves_on():
    """A paused player that is nexted holds another track, and its picture is the sleeve's.

    The track key is what tells this apart from the paused song's own picture blinking:
    the pause is not the end of the sleeve's claim, the track change is.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/evening.png"
    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})
    app.cmds.clear()

    player.attributes.update(
        media_title="Evening Tea", media_content_id="track-2", entity_picture=second
    )
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert _icon_commands(app) == []


def test_a_pause_that_moves_to_a_track_without_cover_art_gives_the_icon_back():
    """The track the paused player moved to publishes no picture: the icon is the sleeve's.

    Keeping the previous track's art up would show the art of a song the player is not on.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})
    app.cmds.clear()

    player.attributes.update(media_title="Evening Tea", media_content_id="track-2")
    del player.attributes["entity_picture"]
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, None, {})

    assert _icon_commands(app)
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert page.holds_widget(page.COMPONENTS.t_icon) is False


def test_a_player_paused_when_the_page_opens_gets_its_cover():
    """A cover exists and none is loaded: the sleeve loads it, playing or not."""
    app = _cover_app(_PICTURE)
    app.entities[_ENTITY_ID].state = "paused"
    page = _show_cover(app)

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    app.cover(["fill 12,76,170,170,16"])

    assert app.cmds[-1] == "fill 12,76,170,170,16"
    assert _icon_commands(app) == []
    assert page.holds_widget(page.COMPONENTS.t_icon) is True


def test_a_stop_cuts_the_pass_before_the_icon_goes_in():
    """The icon lands after the pass is cut: no band of it follows the icon down."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    app.cmds.clear()

    del player.attributes["entity_picture"]
    player.state = "idle"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})

    assert controller.draw_cancels == 1
    assert _icon_commands(app)


def test_the_next_tracks_cover_takes_the_sleeve_when_the_player_stops():
    """Next song: the cover swaps at the stop, and the old pass is cut for the new one.

    A player stops for a moment between two tracks and publishes the new art there, so
    that is where the sleeve takes it - never while the song that claimed it still
    plays. The pass still carrying the old track must not paint into the rectangle the
    new one is drawn in.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/second.png"
    app.cmds.clear()

    player.state = "idle"
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})
    app.cmds.clear()
    app.cover(["fill 12,76,170,170,9"])

    assert controller.draw_cancels == 1
    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == ["fill 12,76,170,170,9"]
    assert _icon_commands(app) == []
    controller.finish_draw(True)
    assert app.covers == [{"url": second, "rect": page.icon_rect, "runs": ["fill 12,76,170,170,9"]}]


def test_a_panel_that_turns_the_cover_art_off_keeps_the_icon():
    """Showing the player's cover is the panel's choice, and it is on unless set off."""
    app = _cover_app(_PICTURE)

    _show_cover(app, show_cover_art=False)

    assert app.cover_requests == []
    assert _icon_commands(app)


def test_firmware_without_a_draw_action_keeps_the_icon():
    """An old firmware would be sent a program it cannot paint."""
    app = _cover_app(_PICTURE, device_info={})
    page = _show_cover(app)

    assert app.cover_requests == []
    assert _icon_commands(app)
    assert page._cover_supported is False


def test_a_shown_cover_is_not_painted_over_by_the_icon():
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,68,50,50,1"])
    app.cmds.clear()

    page.refresh_panel()

    assert _icon_commands(app) == []


def test_the_cover_stays_when_the_player_blinks_unavailable():
    """A player that drops out for a moment must not wipe the picture that is up."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,72,170,170,1"])
    app.cmds.clear()

    app.entities[_ENTITY_ID].state = "unavailable"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "unavailable", {})

    assert _icon_commands(app) == []
    app.entities[_ENTITY_ID].state = "playing"
    page.callback_media_entity(_ENTITY_ID, "state", "unavailable", "playing", {})
    # the picture on the display is still this track's: it is neither fetched
    # again nor painted over
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_picture_that_cannot_be_fetched_leaves_the_icon_in_the_sleeve():
    """A failed fetch is the one way back to the icon once a cover was up.

    The track that ended had its cover and the next one published a picture the hub
    could not fetch: the sleeve must not keep showing the track that is over, so the
    icon stands there until a picture arrives.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,72,170,170,1"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/second.png"
    player.state = "idle"
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})
    app.cmds.clear()

    app.cover(None, RuntimeError("404"))

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert "fill" not in " ".join(app.cmds)
    # and the widget is the page's again, so the icon can be written at all
    assert page.holds_widget(page.COMPONENTS.t_icon) is False


def test_a_track_whose_picture_blinks_keeps_its_cover():
    """The player dropping ``entity_picture`` for a moment is not the end of a track."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,68,50,50,1"])
    app.cmds.clear()

    app.entities[_ENTITY_ID].attributes.pop("entity_picture")
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, None, {})

    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)
    # the picture that comes back is the one already on the sleeve: not fetched twice
    app.entities[_ENTITY_ID].attributes["entity_picture"] = _PICTURE
    page.callback_media_entity(_ENTITY_ID, "entity_picture", None, _PICTURE, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_station_logo_that_blinks_mid_station_is_not_fetched_again():
    """A station publishes one logo for every track, so its picture follows the track.

    Without that, a blink on the next track would look like another track's picture,
    clear the URL the page holds, and fetch and repaint the same logo again.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,68,50,50,1"])
    attributes = app.entities[_ENTITY_ID].attributes
    attributes["media_title"] = "Second Cup"
    page.callback_media_entity(_ENTITY_ID, "media_title", "Morning Coffee", "Second Cup", {})
    attributes.pop("entity_picture")
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, None, {})
    attributes["entity_picture"] = _PICTURE
    app.cmds.clear()

    page.callback_media_entity(_ENTITY_ID, "entity_picture", None, _PICTURE, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)


def test_a_new_track_without_cover_art_keeps_the_cover_up():
    """A title that changes with no ``entity_picture`` does not rub the cover out.

    A player publishes the new title before the new ``entity_picture``, and one that
    drops the picture for a moment must not rub the cover out: the sleeve follows the
    state, so the cover stays until the player stops and starts the next track.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,68,50,50,1"])
    attributes = app.entities[_ENTITY_ID].attributes
    attributes["media_content_id"] = "track:2"
    attributes["media_title"] = "Second Cup"
    attributes.pop("entity_picture")
    app.cmds.clear()

    page.callback_media_entity(_ENTITY_ID, "media_title", "Morning Coffee", "Second Cup", {})

    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]


def test_a_cover_for_the_previous_track_is_dropped():
    """An answer that arrives for a track the player has left paints nothing."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    answer_first = app.cover_requests[0]["on_done"]
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/other.png"
    player.state = "idle"
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})
    app.cmds.clear()
    answer_first(["fill 12,68,50,50,1"], None)

    assert [request["url"] for request in app.cover_requests][-1] == second
    assert app.cmds == []


def test_a_cover_that_could_not_be_fetched_leaves_the_icon():
    app = _cover_app(_PICTURE)
    _show_cover(app)
    app.cmds.clear()

    app.cover(None, RuntimeError("404"))

    assert "fill" not in " ".join(app.cmds)


def test_a_picture_that_could_not_be_fetched_is_not_asked_for_again():
    """A player that sits paused keeps publishing the same URL, once a second.

    Asking for it again on every one of its updates would fetch a picture that cannot
    be drawn on every tick, so the sleeve remembers the URL it failed on and keeps the
    icon until the player publishes another one.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(None, RuntimeError("404"))
    app.cmds.clear()

    page.callback_media_entity(_ENTITY_ID, "volume_level", None, 0.5, {})
    page.refresh_panel()

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_cover_the_panel_painted_whole_is_kept_for_its_card():
    """A card has neither the network nor the worker, so it replays this program.

    The sleeve is a picture the panel paints, so a card of the media page has no
    other way to show it: the program is kept under the URL and the rectangle the
    panel really drew, and only once the whole pass arrived.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    program = ["fill 12,76,170,170,16", "fill 40,100,20,20,2016"]

    app.cover(program)

    assert app.covers == [{"url": _PICTURE, "rect": page.icon_rect, "runs": program}]


def test_a_cover_that_did_not_land_whole_is_not_kept_for_a_card():
    """A pass cancelled mid-way leaves the sleeve half-painted: not a picture."""
    app = _cover_app(_PICTURE)
    _show_cover(app)
    app.cmds.clear()

    def half_painted(runs, *, on_done=None):
        on_done(False)
        return True

    app.controller["esphome"].draw_stream_frame = half_painted
    app.cover(["fill 12,76,170,170,16"])

    assert app.covers == []
    assert _icon_commands(app)


def test_a_cover_that_arrives_after_the_page_is_left_is_dropped():
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    answer = app.cover_requests[0]["on_done"]

    page.set_panel(None)
    app.cmds.clear()
    answer(["fill 12,68,50,50,1"], None)

    assert app.cmds == []


def test_every_display_model_is_painted_in_its_own_sleeve():
    for portrait in (False, True):
        app = _cover_app(_PICTURE)
        app.device.is_portrait = portrait
        _show_cover(app)

        assert [req["rect"] for req in app.cover_requests] == [
            ICON_RECT["portrait" if portrait else "landscape"]
        ]
        assert "fill" not in " ".join(app.cmds)


def test_a_picture_requested_before_the_page_was_loaded_again_is_dropped():
    """The page that comes back asks for its own picture: the old answer is not it."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    answer = app.cover_requests[0]["on_done"]
    page.set_panel(page.panel)
    assert len(app.cover_requests) == 2
    app.cmds.clear()

    answer(["fill 0,50,270,270,1"], None)

    assert app.cmds == []


@pytest.mark.parametrize("change", ["url_removed", "unavailable"])
def test_a_picture_on_its_way_lands_even_if_the_player_blinks(change):
    """A picture asked for is the sleeve's until it answers.

    The blink says nothing about it - a player that drops ``entity_picture`` for a
    moment between two updates, or that dips out of ``unavailable``, is still the
    player of the track that is up. Written before the pass starts, the icon would
    repaint the rectangle the pass then paints into.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    if change == "unavailable":
        app.entities[_ENTITY_ID].state = "unavailable"
    else:
        del app.entities[_ENTITY_ID].attributes["entity_picture"]
    page.refresh_panel()
    app.cmds.clear()

    app.cover(["fill 0,50,270,270,1"], None)

    assert app.cmds == ["fill 0,50,270,270,1"]


def test_a_pass_that_lands_after_the_picture_went_writes_nothing(monkeypatch):
    """A pass that finished for a picture the page still wants settles on its own."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    draw = Mock(return_value=True)
    monkeypatch.setattr(app.controller["esphome"], "draw_stream_frame", draw)
    app.cover(["fill 0,50,270,270,1"])
    del app.entities[_ENTITY_ID].attributes["entity_picture"]
    app.cmds.clear()

    page.refresh_panel()

    assert _icon_commands(app) == []
    # The pass arrives whole after the player blinked the picture away, for a track
    # that did not change: the sleeve holds this track's picture, so nothing is
    # written and the widget stays the picture's.
    draw.call_args.kwargs["on_done"](True)
    assert _icon_commands(app) == []
    assert "ref tIcon" not in app.cmds
    page.set_component_text(page.COMPONENTS.t_icon, "music")
    assert _icon_commands(app) == []


def test_the_sleeve_is_left_alone_while_its_picture_is_on_its_way():
    """The picture's program is streamed at once, the page's own writes wait in a batch.

    So the sleeve is not written while a picture is coming: written then, the
    ``tIcon`` command lands in the batch *below* the pass (or repaints a picture
    that is still up), which is what put the icon on top of the cover art.
    """
    app = _cover_app(_PICTURE)
    answers = []
    app.request_picture = lambda url, rect, on_done: answers.append(on_done)
    _show_cover(app)

    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)

    answers[0](["fill 12,76,170,170,16"], None)

    assert "fill 12,76,170,170,16" in app.cmds
    assert _icon_commands(app) == []


def test_a_picture_with_nothing_to_draw_puts_the_sleeve_back_to_its_icon():
    """A render with no kept program for the picture answers with nothing to paint.

    That is no picture at all rather than a failure: the sleeve keeps the icon it
    would show anyway, and nothing is logged as a warning for a card that simply
    has not seen this picture yet.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cmds.clear()

    app.cover([], None)

    assert _icon_commands(app)
    # the sleeve's widget is the page's again, so the icon can be written at all
    assert page.holds_widget(page.COMPONENTS.t_icon) is False


def _hold_pass(app):
    """Have the panel take the next cover pass and keep it going, as a real draw does.

    A cover is seconds of bands, which is the whole window the sleeve must stay
    untouched in; ``controller.finish_draw()`` is the display confirming the last one.
    """
    controller = app.controller["esphome"]
    controller.draw_stream_frame = controller.hold_draw
    return controller


def test_the_sleeve_takes_no_write_while_a_pass_paints_it():
    """A re-render writes no widget a pass is painting into, and settles on its own."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    app.cmds.clear()

    page.refresh_panel()
    app.entities[_ENTITY_ID].attributes.pop("entity_picture")
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, None, {})

    # the icon must not go in now, because a write would repaint the rectangle and
    # erase what the pass has already painted
    assert _icon_commands(app) == []
    controller.finish_draw(True)
    # and not afterwards either: the picture is this track's own, it only blinked
    assert _icon_commands(app) == []


def test_a_pass_that_lands_after_another_track_took_over_writes_nothing():
    """A pass for a track the player has left paints nothing and settles nothing."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    program_a = ["fill 12,76,170,170,16"]
    program_b = ["fill 12,76,170,170,9"]
    app.cover(program_a)
    first_pass = controller.draw_done
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/other.png"
    player.state = "idle"
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})
    app.cover(program_b)
    app.cmds.clear()

    first_pass(True)

    # the pass is the old track's: it neither writes the sleeve nor stands for a card
    assert _icon_commands(app) == []
    assert app.covers == []
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]


def test_a_pass_that_did_not_land_whole_is_painted_again():
    """A half-painted sleeve is never handed back to the icon: the picture goes again.

    A pass the display did not take whole leaves it with holes in it, and the icon
    written over that is exactly the sleeve that looks broken. The program is still
    the page's, and its first fill covers the whole rectangle, so the repair is the
    same picture once more - and only a picture that keeps failing gives up.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    program = ["fill 12,76,170,170,16", "fill 40,100,20,20,2016"]
    app.cover(program)
    app.cmds.clear()

    controller.finish_draw(False)

    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == program
    assert _icon_commands(app) == []
    # and the second attempt is the one that counts
    controller.finish_draw(True)
    assert app.covers == [{"url": _PICTURE, "rect": page.icon_rect, "runs": program}]
    assert _icon_commands(app) == []


def test_a_sleeve_that_keeps_failing_falls_back_to_the_icon():
    """Two repairs, then the icon: a picture that never lands must not loop."""
    app = _cover_app(_PICTURE)
    _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    app.cmds.clear()

    for _ in range(COVER_REPAINT_LIMIT + 1):
        controller.finish_draw(False)

    assert _icon_commands(app)


def test_a_write_that_tries_to_reach_the_painted_sleeve_paints_it_again():
    """A held write is dropped, but the picture cannot know whether one got through.

    A command buffered before the widget was taken, a transport that reorders: the
    page counts every write it kept away and paints the picture again when the pass
    ends, so a stray write costs a repaint instead of a hole in the cover.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    program = ["fill 12,76,170,170,16"]
    app.cover(program)
    app.cmds.clear()

    page.set_component_text(page.COMPONENTS.t_icon, "music")
    controller.finish_draw(True)

    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == program
    assert _icon_commands(app) == []


def test_a_clean_pass_is_not_painted_a_second_time():
    """A pass that landed whole costs one pass: this is the common case."""
    app = _cover_app(_PICTURE)
    _show_cover(app)
    program = ["fill 12,76,170,170,16", "fill 40,100,20,20,2016"]

    app.cover(program)

    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == program
    assert _icon_commands(app) == []


def test_a_stop_and_its_new_picture_in_one_update_still_swap_the_sleeve():
    """A player that keeps the old art while it stops publishes the next one when it plays.

    The claim is the stopped song's, and that song is over: the new picture takes the
    sleeve even though the update carrying it says ``playing``. What must never happen
    is a picture change *inside* one playback, and there is none here.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/second.png"
    player.state = "idle"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})
    # the player publishes no new art while it is stopped: the cover of the song that
    # ended stays up until the next one brings its own
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    app.cmds.clear()

    player.state = "playing"
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "state", "idle", "playing", {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert _icon_commands(app) == []


def test_a_pause_and_resume_does_not_free_the_sleeve_for_the_next_tracks_art():
    """The stop marks the claim ended; playing the same song again clears that.

    Otherwise a pause would be enough to fall back into following the attribute, and
    pressing next on the song that resumed would draw the next cover too early.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/second.png"

    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})
    player.state = "playing"
    page.callback_media_entity(_ENTITY_ID, "state", "paused", "playing", {})
    app.cmds.clear()

    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)


def test_a_picture_the_player_publishes_before_its_state_moves_is_left_alone():
    """The next track's art arrives while the current one plays: it is not the sleeve's.

    A player publishes the new ``entity_picture`` a moment before it says the track
    changed. Taking it then drew the next cover over a song that was still playing, so
    the sleeve waits for the state: the stop is where the new picture takes it.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/other.png"
    app.cmds.clear()

    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert controller.draw_cancels == 0
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)
    assert page.holds_widget(page.COMPONENTS.t_icon) is True

    player.state = "idle"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})

    # the song that claimed the sleeve is over, so the new picture takes it here, and
    # the pass still painting the old one is cut when its own program starts
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert _icon_commands(app) == []
    app.cover(["fill 12,76,170,170,9"])

    assert controller.draw_cancels == 1
    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == ["fill 12,76,170,170,9"]


def test_a_track_that_moves_on_without_a_stop_takes_its_cover():
    """An album running from one track into the next never leaves ``playing``.

    The only thing that changes is the metadata, so the update carrying the next track's
    art looks exactly like an art pre-announcement. Nothing is drawn while that is
    undecided; the sleeve takes the picture once the player is still playing it after
    the wait, which is what a track that really changed looks like.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/second.png"
    app.cmds.clear()

    player.attributes["entity_picture"] = second
    player.attributes["media_title"] = "Second Cup"
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    # undecided: the cover that is up stays, and no second fetch is made
    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert controller.draw_cancels == 0
    assert _icon_commands(app) == []
    assert "fill" not in " ".join(app.cmds)

    app.fire_timers()

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert _icon_commands(app) == []
    app.cover(["fill 12,76,170,170,9"])

    # the pass still painting the old track is cut when the new picture's starts
    assert controller.draw_cancels == 1
    assert [cmd for cmd in app.cmds if cmd.startswith("fill ")] == ["fill 12,76,170,170,9"]


def test_a_wait_for_the_next_track_ends_when_the_player_stops():
    """The art a player publishes before it says the track changed stays unpainted.

    That pre-announcement is why the wait exists: the stop that follows it takes the
    sleeve in the same update, and the wait it overtook must paint nothing afterwards.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/other.png"
    player.attributes["entity_picture"] = second
    player.attributes["media_title"] = "Other Song"
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    player.state = "idle"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "idle", {})

    # the stopped song's claim is gone: the new picture is the sleeve's, and the wait
    # that the stop overtook is cancelled rather than left to run
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]
    assert app.timers == {}

    app.fire_timers()

    assert [request["url"] for request in app.cover_requests] == [_PICTURE, second]


def test_an_announcement_the_player_takes_back_takes_nothing():
    """Art published for a moment and withdrawn is not a track the player moved to.

    A player that goes back to the picture of the song it is playing says the change
    never happened, so the sleeve keeps its picture and nothing is fetched at all.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/maybe.png"
    player.attributes["entity_picture"] = second
    player.attributes["media_title"] = "Maybe"
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})
    assert app.timers

    player.attributes["entity_picture"] = _PICTURE
    player.attributes["media_title"] = "Morning Coffee"
    page.callback_media_entity(_ENTITY_ID, "entity_picture", second, _PICTURE, {})

    assert app.timers == {}
    app.fire_timers()

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_pause_and_a_resume_do_not_fetch_the_same_cover_under_another_url():
    """A proxied picture comes back with another token on every resume.

    Same track, same art: the wait belongs to a *track* the player moved to, so another
    URL for the song the sleeve already holds never even starts one.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    player = app.entities[_ENTITY_ID]
    second = "http://radio.example/same.png"
    player.state = "paused"
    page.callback_media_entity(_ENTITY_ID, "state", "playing", "paused", {})
    player.attributes["entity_picture"] = second
    page.callback_media_entity(_ENTITY_ID, "entity_picture", _PICTURE, second, {})

    player.state = "playing"
    page.callback_media_entity(_ENTITY_ID, "state", "paused", "playing", {})

    assert app.timers == {}
    app.fire_timers()

    assert [request["url"] for request in app.cover_requests] == [_PICTURE]
    assert _icon_commands(app) == []


def test_a_panel_rendered_again_keeps_the_picture_the_display_holds():
    """A settings reload renders the displayed panel again without loading the page.

    The cover is still on the display, so the render asks for its picture anew
    rather than writing the icon into the rectangle the pass painted - the write
    would sit in the batch below the new pass anyway.
    """
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    app.cover(["fill 12,76,170,170,16"])
    app.cmds.clear()

    page.set_panel(HAUIPanel(app, {"type": "media", "item": _ENTITY_ID}))

    assert _icon_commands(app) == []
    assert [request["url"] for request in app.cover_requests] == [_PICTURE, _PICTURE]


def test_the_cover_keeps_its_touch_target_while_a_pass_paints_it():
    """``tsw`` paints nothing, so it is not a write the picture has to fear."""
    app = _cover_app(_PICTURE)
    player = app.entities[_ENTITY_ID]
    player.attributes.update(supported_features=F.SELECT_SOURCE, source_list=[])
    page = _show_cover(app)
    _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    player.attributes["source_list"] = ["Aux"]
    app.cmds.clear()

    page.refresh_panel()

    assert [cmd for cmd in app.cmds if cmd.startswith("tsw tIcon,")] == ["tsw tIcon,1"]


def test_leaving_the_page_cuts_its_pass_short():
    """The rest of a pass paints the old track over the panel that comes next."""
    app = _cover_app(_PICTURE)
    page = _show_cover(app)
    controller = _hold_pass(app)
    app.cover(["fill 12,76,170,170,16"])
    app.cmds.clear()

    page.set_panel(None)

    assert controller.draw_cancels == 1
    assert app.cmds == []
    # the panel that comes back asks for its picture again rather than writing the
    # sleeve: the pass it starts paints what is there, so nothing else may
    page.set_panel(HAUIPanel(app, {"type": "media", "item": _ENTITY_ID}))
    assert _icon_commands(app) == []
    assert len(app.cover_requests) == 2


def test_an_update_that_leaves_the_sleeve_alone_does_not_repaint_it():
    """A widget write repaints the sleeve, so only a changed one is written again."""
    app = _cover_app()
    page = _show_cover(app)
    app.cmds.clear()

    page.callback_media_entity(_ENTITY_ID, "volume_level", None, 0.5, {})
    page.refresh_panel()

    assert _icon_commands(app) == []


def _tap(page, component):
    # Release is buffered until the swipe detector has had a chance to cancel it.
    timer = page.app.run_in = Mock(return_value="timer")
    page.process_event(HAUIEvent(ESPEvent.COMPONENT, f"{_PAGE_ID},{component.id},0"))
    if timer.called:
        timer.call_args.args[0]()


def test_the_cover_is_the_source_touch_only_while_the_player_has_sources():
    app = _cover_app()
    player = app.entities[_ENTITY_ID]
    player.attributes.update(supported_features=F.SELECT_SOURCE, source_list=[])
    page = _show_cover(app)
    assert [cmd for cmd in app.cmds if cmd.startswith("tsw tIcon,")][-1] == "tsw tIcon,0"

    player.attributes["source_list"] = ["Aux"]
    page.refresh_panel()
    assert [cmd for cmd in app.cmds if cmd.startswith("tsw tIcon,")][-1] == "tsw tIcon,1"

    player.state = "unavailable"
    page.refresh_panel()
    assert [cmd for cmd in app.cmds if cmd.startswith("tsw tIcon,")][-1] == "tsw tIcon,0"


@pytest.mark.parametrize("portrait", [False, True])
def test_the_metadata_scrolls_only_when_it_overflows_its_widget(portrait):
    app = _cover_app()
    app.device.is_portrait = portrait
    # Much too wide for the widget in either title font.
    title = "MWWWWWXXWWWWYY" * 2
    app.entities[_ENTITY_ID].attributes.update(media_title=title, media_artist="trio")
    timers = app.run_every = Mock(return_value="interval")
    page = _show_cover(app)
    scroll = timers.call_args.args[0]
    first = next(c for c in app.cmds if c.startswith("tMTitle.txt="))
    assert first.startswith('tMTitle.txt="MW') and title not in first
    app.cmds.clear()
    scroll()
    page.callback_media_entity(_ENTITY_ID, "volume_level", None, 0.5, {})
    scroll()
    titles = [c for c in app.cmds if c.startswith("tMTitle.txt=")]
    assert len(titles) == 2 and all(c.startswith('tMTitle.txt="WW') for c in titles)
    assert not any(c.startswith("tMInterpret.txt=") for c in app.cmds)


def test_primary_sleeve_action_follows_playback_state():
    app = _cover_app()
    player = app.entities[_ENTITY_ID]
    player.attributes.update(supported_features=F.PLAY | F.PAUSE)
    page = _show_cover(app)
    assert f'bPlay.txt="{ICO_PAUSE}"' in app.cmds
    player.state = "paused"
    page.refresh_panel()
    assert f'bPlay.txt="{ICO_PLAY}"' in app.cmds

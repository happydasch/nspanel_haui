"""Notify popup: notification text size and manual paging."""

import json
from pathlib import Path

from custom_components.nspanel_haui.haui.page.notify import (
    _FNC_NEXT_PAGE,
    _TEXT_BOXES,
    PICTURE_RECT,
    NotifyPage,
)
from custom_components.nspanel_haui.haui.picture.image_stream import DEFAULT_QUALITY, QUALITY
from custom_components.nspanel_haui.haui.utils.color import parse_color_value
from custom_components.nspanel_haui.haui.utils.text import fit_text

LAYOUTS = Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"

# Fills two pages of the small font in every text box.
LONG = "The washing machine has finished. Please empty it soon. " * 4
# Fits one page at the medium font beside the icon, not at the large one.
MEDIUM = "The washing machine has finished. Please empty it before the clothes get wrinkled."
# Needs the small font beside the icon; the full width fits it at the medium font.
WIDE = (
    "The dishwasher has finished. Please open the door and let the dishes dry "
    "before you put them away in the cupboard. Check the filter too."
)


class _Device:
    is_portrait = False
    #: What the firmware reports; empty means an older one that cannot draw pictures.
    device_info: dict = {}

    def get(self, key, default=None):
        return {}.get(key, default)

    def get_locale(self):
        return "en_US"

    def get_slug(self):
        return "test_slug"


class _App:
    device = _Device()
    controller: dict = {}

    def log(self, msg, **kwargs):
        pass


class _Panel:
    def get(self, key, default=None):
        return default

    def get_title(self, default=""):
        return default

    def get_state(self, key, default=None):
        return default

    def set_state(self, key, value):
        pass

    def show_in_navigation(self):
        return False

    def show_home_button(self):
        return False

    def show_idle_button(self):
        return False

    def show_notifications_button(self):
        return False


def _build_page(notification: str) -> NotifyPage:
    page = NotifyPage(_App(), {"page_id": 4})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    page._icon = "mdi:information"
    page._notification = notification
    page._btn_left = ""
    page._btn_right = ""
    page._text_size = "auto"
    page.set_function_component(
        page.COMPONENTS.fnc_right_sec,
        page.FNC_BTN_R_SEC,
        _FNC_NEXT_PAGE,
        icon="\ue900",
        color=0,
        visible=False,
    )
    return page


def test_short_message_does_not_show_next_page_button():
    page = _build_page("Short message")

    page.render_panel(_Panel())

    commands = " ".join(page.cmds)
    assert "tText.font=3" in commands
    assert "vis bFncRSec,0" in commands
    assert "vis bFncRSec,1" not in commands
    assert not hasattr(page, "_page_handle")


def test_long_notification_title_is_shortened_to_fit_header():
    page = _build_page("Short message")

    class _LongTitlePanel(_Panel):
        def get_title(self, default=""):
            return "A notification title that is too long for the header"

    page.render_panel(_LongTitlePanel())

    command = next(cmd for cmd in page.cmds if cmd.startswith("tTitle.txt="))
    assert command.endswith('.."')


def test_long_message_shows_next_page_button_without_timer():
    page = _build_page(LONG)

    page.render_panel(_Panel())

    commands = " ".join(page.cmds)
    assert "tText.font=1" in commands
    assert page._total_pages == 2
    assert "vis bFncRSec,1" in commands
    assert not hasattr(page, "_page_handle")


def test_next_page_button_advances_manually():
    page = _build_page(LONG)
    page.render_panel(_Panel())
    assert page._total_pages == 2

    page.cmds.clear()
    page.callback_function_component(page.FNC_BTN_R_SEC, _FNC_NEXT_PAGE)

    commands = " ".join(page.cmds)
    second_page = fit_text(LONG, 1, _TEXT_BOXES["landscape"]["tText"])[1]
    assert f'tText.txt="{second_page}"'.replace("\n", "\\r") in commands
    assert "tTitle.txt=" in commands
    assert "(2/2)" in commands
    # final page: button hidden again
    assert "vis bFncRSec,0" in commands


def test_next_page_button_does_not_advance_past_last_page():
    page = _build_page(LONG)
    page.render_panel(_Panel())
    page.callback_function_component(page.FNC_BTN_R_SEC, _FNC_NEXT_PAGE)

    page.cmds.clear()
    page.callback_function_component(page.FNC_BTN_R_SEC, _FNC_NEXT_PAGE)

    assert "tText.txt=" not in " ".join(page.cmds)


def test_refresh_preserves_the_current_text_page():
    page = _build_page(LONG)
    page.render_panel(_Panel())
    page.callback_function_component(page.FNC_BTN_R_SEC, _FNC_NEXT_PAGE)
    second_page = page._chunks[1]

    page.cmds.clear()
    page.render_panel(_Panel())

    assert page._current_page == 1
    assert f'tText.txt="{second_page}"'.replace("\n", "\\r") in " ".join(page.cmds)

    page.start_panel(_Panel())
    page.cmds.clear()
    page.render_panel(_Panel())
    assert page._current_page == 0


def test_stop_panel_runs_the_close_callback_and_keeps_notification_page_hold():
    page = _build_page(LONG)
    page.start_panel(_Panel())
    page.render_panel(_Panel())
    closed = []
    page._close_callback_fnc = lambda: closed.append(True)

    page._stop_panel(_Panel())

    assert closed == [True]
    assert page.suspends_auto_page() is True


def test_explicit_icon_color_colours_the_icon():
    page = _build_page("Short message")
    page.get_color = lambda key: {
        "component_text": 1,
        "header_accent": 2,
        "component_active": 3,
        "header_background": 4,
        "background": 5,
    }.get(key, 0)

    class _ColoredPanel(_Panel):
        def get(self, key, default=None):
            return "#4aa5ee" if key == "icon_color" else default

    page.render_panel(_ColoredPanel())

    expected = parse_color_value("#4aa5ee")
    assert f"tIcon.pco={expected}" in " ".join(page.cmds)


def test_icon_uses_the_theme_text_color_without_an_icon_color():
    page = _build_page("Short message")
    page.get_color = lambda key: {
        "component_text": 1,
        "header_accent": 2,
        "component_active": 3,
        "header_background": 4,
        "background": 5,
    }.get(key, 0)

    page.render_panel(_Panel())

    assert "tIcon.pco=1" in " ".join(page.cmds)


def test_no_icon_hides_icon_component():
    page = _build_page("Short message")
    page._icon = ""

    page.render_panel(_Panel())

    commands = " ".join(page.cmds)
    assert "vis tIcon,0" in commands
    assert "tIcon.txt=" not in commands
    assert "tIcon.pco=" not in commands


def test_auto_text_size_picks_the_largest_font_that_fits_one_page():
    box = _TEXT_BOXES["landscape"]["tText"]
    assert len(fit_text(MEDIUM, 3, box)) > 1
    page = _build_page(MEDIUM)

    page.render_panel(_Panel())

    assert "tText.font=2" in " ".join(page.cmds)
    assert page._total_pages == 1
    assert "vis bFncRSec,1" not in " ".join(page.cmds)


def test_fixed_text_size_is_paged_at_that_size():
    page = _build_page(MEDIUM)
    page._text_size = 3

    page.render_panel(_Panel())

    assert "tText.font=3" in " ".join(page.cmds)
    assert page._total_pages == len(fit_text(MEDIUM, 3, _TEXT_BOXES["landscape"]["tText"])) > 1


def test_text_boxes_match_the_hmi_layouts():
    """The fitting geometry must follow the HMIs (rerun gen_virtual_layout after changes)."""
    for orientation, boxes in _TEXT_BOXES.items():
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        widgets = {c["name"]: c["attrs"] for c in layout["pages"]["4"]["components"]}
        for name, box in boxes.items():
            attrs = widgets[name]
            assert box == (attrs["w"], attrs["h"], attrs["borderw"], attrs["txt_maxl"]), name


class _QueuedPanel(_Panel):
    """A queued-notification popup: carries the controller's ``notif_id`` marker."""

    def get(self, key, default=None):
        return "abc" if key == "notif_id" else default


def test_queued_notification_popup_only_holds_off_the_page_switch():
    """The display keeps dimming and turning off: the popup must not keep it lit."""
    page = _build_page("Short message")

    page.start_panel(_QueuedPanel())

    assert page.suspends_auto_page() is True


def test_ad_hoc_popup_only_suspends_automatic_page_switching():
    page = _build_page("Short message")

    page.start_panel(_Panel())

    assert page.suspends_auto_page() is True


def test_message_beside_an_icon_uses_the_narrow_text_box():
    page = _build_page("Short message")

    page.render_panel(_Panel())

    commands = " ".join(page.cmds)
    assert 'tText.txt="Short' in commands
    assert "vis tText,1" in commands
    assert "vis tTextFull,0" in commands


def test_message_without_an_icon_uses_the_full_width():
    page = _build_page("Short message")
    page._icon = ""

    page.render_panel(_Panel())

    commands = " ".join(page.cmds)
    assert "tTextFull.font=3" in commands
    assert 'tTextFull.txt="Short message"' in commands
    assert "vis tTextFull,1" in commands
    assert "vis tText,0" in commands
    assert "tText.txt=" not in commands


def test_full_width_fits_a_larger_font():
    beside_icon = _build_page(WIDE)
    beside_icon.render_panel(_Panel())
    full_width = _build_page(WIDE)
    full_width._icon = ""
    full_width.render_panel(_Panel())

    assert "tText.font=1" in " ".join(beside_icon.cmds)
    assert "tTextFull.font=2" in " ".join(full_width.cmds)
    assert full_width._total_pages == 1


def test_full_width_pages_advance_in_the_full_width_box():
    page = _build_page(LONG)
    page._icon = ""
    page.render_panel(_Panel())
    assert page._total_pages == 2

    page.cmds.clear()
    page.callback_function_component(page.FNC_BTN_R_SEC, _FNC_NEXT_PAGE)

    commands = " ".join(page.cmds)
    assert 'tTextFull.txt="' in commands
    assert "tText.txt=" not in commands


def test_portrait_full_height_box_fits_a_larger_font():
    # Portrait stacks the icon above the text: without it the text box is taller.
    class _PortraitDevice(_Device):
        is_portrait = True

    beside_icon = _build_page(MEDIUM)
    beside_icon.app.device = _PortraitDevice()
    beside_icon.render_panel(_Panel())
    full_width = _build_page(MEDIUM)
    full_width.app.device = _PortraitDevice()
    full_width._icon = ""
    full_width.render_panel(_Panel())

    assert "tText.font=2" in " ".join(beside_icon.cmds)
    assert "tTextFull.font=3" in " ".join(full_width.cmds)


# a firmware that can stream a draw program (haui/version.py DRAW_RUNS_FIRMWARE_VERSION)
DRAWABLE = "0.6.0"


class _Draw:
    """The ESPHome controller as a page paints with it: one ordered timeline."""

    def __init__(self, timeline: list[str]):
        self.timeline = timeline
        #: how often the page cut a pass short, and the callback it still owed
        self.cancels = 0
        self.done = None

    def draw_stream_frame(self, runs, on_done=None):
        self.timeline.extend(runs)
        if on_done:
            on_done(True)
        return True

    def hold(self) -> None:
        """Keep the next pass painting, the way a real draw's slices do."""
        self.draw_stream_frame = self._hold_frame

    def _hold_frame(self, runs, on_done=None):
        self.timeline.extend(runs)
        self.done = on_done
        return True

    def cancel_draw(self) -> None:
        """Cut the pass in flight short: the content it painted is gone."""
        self.cancels += 1
        done, self.done = self.done, None
        if done is not None:
            done(False)


class _PictureApp(_App):
    """A popup app, recording what it handed to the hub and what came back."""

    def __init__(self, yaml_version: str = DRAWABLE):
        self.device = _Device()
        self.device.device_info = {"yaml_version": yaml_version} if yaml_version else {}
        self.controller: dict = {}
        # what the camera stream was asked to do, in order
        self.streams: list[dict] = []
        self.stream_stops = 0
        # the picture requests, the areas they own, and stream repaints
        self.pictures: list[dict] = []
        # the camera snapshots the popup asked for, instead of a stream
        self.camera_pictures: list[dict] = []
        self.repaints = 0
        self.painted: list = []
        # the frame a render replays instead of streaming one
        self.frame: list[str] = []
        self.logs: list[str] = []

    def log(self, msg, **kwargs):
        self.logs.append(str(msg))

    def start_camera_page_stream(self, **kwargs):
        self.streams.append(kwargs)

    def stop_camera_page_stream(self):
        self.stream_stops += 1

    def camera_page_frame(self):
        return list(self.frame)

    def repaint_camera_page_frame(self):
        self.repaints += 1

    def paint_rect(self, rect):
        self.painted.append(rect)

    def request_picture(self, url, rect, on_done):
        self.pictures.append({"url": url, "rect": rect, "on_done": on_done})

    def request_camera_picture(self, entity_id, rect, quality, on_done):
        self.camera_pictures.append(
            {
                "entity_id": entity_id,
                "rect": rect,
                "quality": quality,
                "on_done": on_done,
            }
        )


class _PicturePanel(_Panel):
    """A notification popup that names its picture, with the options it sets."""

    def __init__(self, **values):
        self._values = {key: value for key, value in values.items() if value}

    def get(self, key, default=None):
        return self._values.get(key, default)

    def get_title(self, default=""):
        return self._values.get("title", default)


def _picture_page(yaml_version: str = DRAWABLE, **values) -> tuple[NotifyPage, _PicturePanel]:
    """A started popup page and the panel it was started with.

    The page's commands and the draw program it hands over go to one timeline,
    the way the display receives them.
    """
    values.setdefault("icon", "mdi:bell")
    page = NotifyPage(_PictureApp(yaml_version), {"page_id": 4})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: 0
    page.app.controller["esphome"] = _Draw(page.cmds)
    panel = _PicturePanel(**values)
    page.start_panel(panel)
    return page, panel


def test_picture_rects_match_the_hmi_layouts():
    """The rectangle the hub draws into follows the HMIs, like the text boxes."""
    for orientation, rects in PICTURE_RECT.items():
        layout = json.loads((LAYOUTS / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        widgets = {c["name"]: c["attrs"] for c in layout["pages"]["4"]["components"]}
        for name, rect in rects.items():
            attrs = widgets[name]
            assert (rect.x, rect.y, rect.w, rect.h) == (
                attrs["x"],
                attrs["y"],
                attrs["w"],
                attrs["h"],
            ), name


def test_camera_content_streams_into_the_body_area():
    page, panel = _picture_page(camera="camera.front_door", notification="Someone is here")

    page.render_panel(panel)

    # the message is drawn first: the first fill has to land after it
    assert 'tText.txt="Someone' in " ".join(page.cmds)
    (stream,) = page.app.streams
    assert stream["entity_id"] == "camera.front_door"
    assert (stream["rect"].x, stream["rect"].w) == (130, 310)
    assert stream["quality"].cell == QUALITY[DEFAULT_QUALITY].cell
    assert page._picture_shown is False


def test_the_first_camera_frame_takes_the_message_away():
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM)
    page.render_panel(panel)
    page.cmds.clear()

    page.app.streams[0]["on_first_frame"]()

    command = " ".join(page.cmds)
    assert "vis tText,0" in command
    assert "tText.txt=" not in command
    assert page._picture_shown is True
    # a picture has no pages: its counter and next-page button go with the text
    assert page._total_pages == 0
    assert "vis bFncRSec,1" not in command


def test_a_shown_camera_picture_is_repainted_not_written_over():
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM)
    page.render_panel(panel)
    page.app.streams[0]["on_first_frame"]()
    page.cmds.clear()
    page.app.repaints = 0

    page.render_panel(panel)

    assert "tText.txt=" not in " ".join(page.cmds)
    assert page.app.repaints == 1


def test_a_card_render_replays_the_frame_it_was_given():
    """A render has no stream: the frame it carries is the picture the card shows."""
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM)
    page.app.frame = ["fill 154,70,2,2,65535"]

    page.render_panel(panel)

    assert page.app.repaints == 1
    assert page._picture_shown is True
    assert "tText.txt=" not in " ".join(page.cmds)


def test_a_popup_set_again_has_its_picture_painted_whole_again():
    """The message of a fresh panel cannot outlive the picture under it."""
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM)
    page.render_panel(panel)
    page.app.streams[0]["on_first_frame"]()
    # the same popup page, set again: the running stream is kept
    page.start_panel(panel)
    page.app.repaints = 0

    page.render_panel(panel)

    assert page.app.repaints == 1, "only a whole paint repairs the body area"


def test_image_content_requests_the_picture_and_paints_it_after_the_text():
    page, panel = _picture_page(image="/local/doorbell.jpg", notification="Someone is here")
    page.render_panel(panel)
    page.cmds.clear()

    page.app.pictures[0]["on_done"](["fill 154,70,2,2,65535"], None)

    assert (page.app.pictures[0]["url"], page.app.pictures[0]["rect"].x) == (
        "/local/doorbell.jpg",
        130,
    )
    assert page.cmds[-1] == "fill 154,70,2,2,65535"
    assert "vis tText,0" in page.cmds[: page.cmds.index(page.cmds[-1])]


def test_an_image_is_requested_once_per_address():
    page, panel = _picture_page(image="/local/doorbell.jpg", notification=MEDIUM)

    page.render_panel(panel)
    page.render_panel(panel)

    assert len(page.app.pictures) == 1


def test_a_picture_answer_for_another_panel_is_dropped():
    page, panel = _picture_page(image="/local/doorbell.jpg", notification=MEDIUM)
    page.render_panel(panel)
    answer = page.app.pictures[0]["on_done"]
    page.start_panel(_PicturePanel(image="/local/other.jpg", notification=MEDIUM))
    page.cmds.clear()

    answer(["fill 154,70,2,2,65535"], None)

    assert "fill 154,70,2,2,65535" not in page.cmds
    assert page._picture_shown is False


def test_a_picture_that_could_not_be_drawn_keeps_the_message():
    page, panel = _picture_page(image="/local/missing.jpg", notification="Someone is here")
    page.render_panel(panel)

    page.app.pictures[0]["on_done"](None, ValueError("404"))

    assert page._picture_shown is False
    assert any("was not drawn" in message for message in page.app.logs)


def test_an_older_firmware_keeps_the_message_instead_of_a_picture():
    page, panel = _picture_page(yaml_version="", camera="camera.front_door", notification=MEDIUM)

    page.render_panel(panel)

    assert page.app.streams == []
    assert 'tText.txt="' in " ".join(page.cmds)
    assert any("cannot draw a picture" in message for message in page.app.logs)


def test_a_picture_only_notification_writes_nothing_into_the_body():
    """No message means no text at all: not the camera's name, not the file's."""
    camera, camera_panel = _picture_page(camera="camera.front_door")
    camera.render_panel(camera_panel)
    image, image_panel = _picture_page(image="/local/doorbell.jpg")
    image.render_panel(image_panel)

    for page in (camera, image):
        assert not [cmd for cmd in page.cmds if cmd.startswith("tText")], page.cmds
        assert "vis tText,0" in page.cmds, "the widget goes, so a previous popup's text goes"
    assert [stream["entity_id"] for stream in camera.app.streams] == ["camera.front_door"]
    assert [picture["url"] for picture in image.app.pictures] == ["/local/doorbell.jpg"]


def test_closing_the_popup_gives_the_camera_stream_back():
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM)
    page.render_panel(panel)

    page._stop_panel(panel)

    assert page.app.stream_stops == 1


def test_closing_the_popup_cuts_the_pass_that_paints_its_picture():
    """The rest of a picture's pass would land over the popup that comes next."""
    page, panel = _picture_page(image="/local/doorbell.jpg", notification=MEDIUM)
    page.render_panel(panel)
    draw = page.app.controller["esphome"]
    draw.hold()
    page.app.pictures[0]["on_done"](["fill 154,70,2,2,65535"], None)
    page.cmds.clear()

    page._stop_panel(panel)

    assert draw.cancels == 1
    assert page.cmds == []


def test_a_popup_that_paints_nothing_of_its_own_cuts_nothing():
    """A popup showing a message must not cut a service image drawn onto the page."""
    page, panel = _picture_page(notification=MEDIUM)
    page.render_panel(panel)
    draw = page.app.controller["esphome"]

    page._stop_panel(panel)

    assert draw.cancels == 0


def test_a_picture_answer_after_the_popup_closed_is_dropped():
    page, panel = _picture_page(image="/local/doorbell.jpg", notification=MEDIUM)
    page.render_panel(panel)
    answer = page.app.pictures[0]["on_done"]
    page._stop_panel(panel)
    page.cmds.clear()

    answer(["fill 154,70,2,2,65535"], None)

    assert "fill 154,70,2,2,65535" not in page.cmds


def test_an_unknown_picture_quality_falls_back_with_a_warning():
    page, panel = _picture_page(camera="camera.front_door", notification=MEDIUM, quality="ultra")

    page.render_panel(panel)

    assert page.app.streams[0]["quality"].cell == QUALITY[DEFAULT_QUALITY].cell
    assert any("unknown picture quality" in message for message in page.app.logs)


def test_a_notification_can_pick_the_quality_its_camera_is_drawn_at():
    """The popup's option is the default, not the rule: one notification may differ."""
    page, panel = _picture_page(
        camera="camera.front_door", notification=MEDIUM, camera_quality="high"
    )

    page.render_panel(panel)

    assert page.app.streams[0]["quality"].cell == QUALITY["high"].cell


def test_a_still_camera_asks_for_one_snapshot_instead_of_a_stream():
    page, panel = _picture_page(
        camera="camera.front_door", camera_mode="still", notification="Someone is here"
    )

    page.render_panel(panel)

    assert page.app.streams == []
    (request,) = page.app.camera_pictures
    assert request["entity_id"] == "camera.front_door"
    assert (request["rect"].x, request["rect"].w) == (130, 310)
    assert request["quality"].cell == QUALITY[DEFAULT_QUALITY].cell
    # the message is drawn first: the first fill has to land after it
    assert 'tText.txt="Someone' in " ".join(page.cmds)


def test_a_still_camera_paints_its_snapshot_after_the_text():
    page, panel = _picture_page(
        camera="camera.front_door", camera_mode="still", notification=MEDIUM
    )
    page.render_panel(panel)
    page.cmds.clear()

    page.app.camera_pictures[0]["on_done"](["fill 154,70,2,2,65535"], None)

    assert page.cmds[-1] == "fill 154,70,2,2,65535"
    assert "vis tText,0" in page.cmds[: page.cmds.index(page.cmds[-1])]
    assert page._picture_shown is True
    # a picture has no pages: its counter and next-page button go with the text
    assert page._total_pages == 0


def test_a_still_camera_is_snapshotted_once_per_popup():
    page, panel = _picture_page(camera="camera.front_door", camera_mode="still")

    page.render_panel(panel)
    page.render_panel(panel)
    page.start_panel(panel)
    page.render_panel(panel)

    assert len(page.app.camera_pictures) == 2, "a fresh popup takes a fresh snapshot"


def test_a_still_camera_snapshot_that_fails_keeps_the_message():
    page, panel = _picture_page(
        camera="camera.front_door", camera_mode="still", notification="Someone is here"
    )
    page.render_panel(panel)

    page.app.camera_pictures[0]["on_done"](None, RuntimeError("no camera"))

    assert page._picture_shown is False
    assert any("was not drawn" in message for message in page.app.logs)


def test_closing_a_still_camera_popup_gives_no_stream_back():
    page, panel = _picture_page(camera="camera.front_door", camera_mode="still")
    page.render_panel(panel)

    page._stop_panel(panel)

    assert page.app.stream_stops == 0


def test_an_unknown_camera_mode_falls_back_to_live_with_a_warning():
    page, panel = _picture_page(camera="camera.front_door", camera_mode="cinema")

    page.render_panel(panel)

    assert page.app.camera_pictures == []
    assert page.app.streams[0]["entity_id"] == "camera.front_door"
    assert any("unknown camera mode" in message for message in page.app.logs)

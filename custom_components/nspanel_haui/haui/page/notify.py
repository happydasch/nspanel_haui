from __future__ import annotations

from functools import partial

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_event import HAUIEvent
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..mapping.const import CAMERA_MODES, DEFAULT_CAMERA_MODE, PopupPanelKey
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_NEXT_PAGE
from ..picture.image_program import Rect
from ..picture.image_stream import DEFAULT_QUALITY, QUALITY, PictureQuality
from ..utils.icon import parse_icon
from ..utils.text import TextBox, fit_text, fit_text_auto, parse_notification_text
from ..version import firmware_supports_draw_runs
from .camera import QUALITY_CHOICES, quality_profile

# Custom function name for the manual next-page header button.
_FNC_NEXT_PAGE = "notif_next_page"

# The page's text widgets as the HMIs define them (w, h, borderw, txt_maxl).
# tests/test_page_notify.py checks them against the exported layouts.
_TEXT_BOXES: dict[str, dict[str, TextBox]] = {
    "landscape": {
        "tText": TextBox(310, 185, 2, 150),
        "tTextFull": TextBox(430, 185, 2, 200),
    },
    "portrait": {
        "tText": TextBox(296, 240, 2, 150),
        "tTextFull": TextBox(296, 335, 2, 200),
    },
}
# Where a notification's picture goes: the body widget the icon rule chose, in
# the display pixels of each HMI. The page hands this rectangle to the hub - a
# Nextion reads back a widget's ``.txt`` and ``.val``, never its position or size
# - so the values are the ones its layout was compiled from, and
# ``tests/test_page_notify.py`` checks them against both generated layouts.
PICTURE_RECT: dict[str, dict[str, Rect]] = {
    "landscape": {
        "tText": Rect(130, 60, 310, 185),
        "tTextFull": Rect(10, 60, 430, 185),
    },
    "portrait": {
        "tText": Rect(12, 155, 296, 240),
        "tTextFull": Rect(12, 60, 296, 335),
    },
}


def body_widget(icon: str) -> str:
    """The body widget a notification draws into.

    Args:
        icon: The notification's icon as the display draws it (``parse_icon``),
            empty when the notification sets none.

    Returns:
        ``tText`` beside the icon, ``tTextFull`` over its slot.
    """
    return "tText" if icon else "tTextFull"


def picture_rect(portrait: bool, widget: str) -> Rect:
    """The body area a display of this orientation hands to a picture.

    Args:
        portrait: Whether the display is the portrait model.
        widget: The body widget ``body_widget`` chose.
    """
    return PICTURE_RECT["portrait" if portrait else "landscape"][widget]


class CommonNotifyPage(HAUIPage):
    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        # tText beside the icon; tTextFull spans the icon area without one.
        t_text_full=Component(8, "tTextFull"),
        t_text=Component(9, "tText"),
        t_icon=Component(10, "tIcon"),
        btn_left=Component(11, "bBtnLeft"),
        btn_right=Component(12, "bBtnRight"),
    )


class NotifyPage(CommonNotifyPage):
    DESCRIPTOR = PageDescriptor(
        type_key="notify",
        page_name="notify",
        page_id=4,
        label=_("Notification"),
        description=_("Pop-up notification panel with icon and optional buttons."),
        is_system=True,
        sys_panel_default={
            "key": PopupPanelKey.POPUP_NOTIFY,
            "show_in_navigation": False,
        },
        can_show_popup=True,
        icon="mdi:email-outline",
        options=[
            PageOption(
                key="icon_color",
                kind="color",
                label=_("Icon color"),
                description=_("Leave empty to use the theme color."),
            ),
            PageOption(
                key="quality",
                kind="select",
                default=DEFAULT_QUALITY,
                label=_("Picture quality"),
                description=_(
                    "How fine a notification's picture is, and how often a camera frame arrives."
                ),
                choices=QUALITY_CHOICES,
            ),
        ],
    )

    # panel

    def prepare(self) -> None:

        self._icon = ""
        self._text_box = self.COMPONENTS.t_text
        self._notification = ""
        self._title = ""
        self._chunks: list[str] = []
        self._current_page = 0
        self._total_pages = 0
        self._btn_left = ""
        self._btn_right = ""
        self._button_callback_fnc = None
        self._close_callback_fnc = None
        # The notification's one picture: a live camera or a still image, what
        # the display was asked for, whether it holds one, a token that drops
        # an answer meant for content that is no longer shown, and whether this
        # page's own pass is still painting one.
        self._image = ""
        self._camera = ""
        # A camera draws as a stream, or as the one snapshot this popup takes.
        self._camera_mode = DEFAULT_CAMERA_MODE
        self._camera_still = False
        # The quality the notification named, "" for the popup's own option.
        self._camera_quality = ""
        self._picture_requested = ""
        self._picture_shown = False
        self._picture_token = 0
        self._picture_drawing = False
        self._picture_supported = False

    def suspends_auto_page(self) -> bool:
        """Keep a notification visible instead of switching to the idle page."""
        return True

    def start_panel(self, panel: HAUIPanel) -> None:
        self._current_page = 0
        self._icon = parse_icon(panel.get("icon", ""))
        self._notification = parse_notification_text(panel.get("notification", ""))
        self._btn_left = parse_icon(panel.get("btn_left", ""))
        self._btn_right = parse_icon(panel.get("btn_right", ""))
        self._text_size = panel.get("text_size", "auto")
        self._button_callback_fnc = panel.get("button_callback_fnc", None)
        self._close_callback_fnc = panel.get("close_callback_fnc", None)
        self._image = str(panel.get("image", "") or "").strip()
        self._camera = str(panel.get("camera", "") or "").strip()
        self._camera_mode = (
            str(panel.get("camera_mode", DEFAULT_CAMERA_MODE) or DEFAULT_CAMERA_MODE)
            .strip()
            .lower()
        )
        if self._camera_mode not in CAMERA_MODES:
            self.log(
                f"notification popup: unknown camera mode {self._camera_mode!r}, "
                f"using {DEFAULT_CAMERA_MODE}",
                level="WARNING",
            )
            self._camera_mode = DEFAULT_CAMERA_MODE
        self._camera_still = self._camera_mode == "still"
        self._camera_quality = str(panel.get("camera_quality", "") or "").strip().lower()
        # A picture still on its way belongs to content that is no longer shown;
        # the token this panel takes with it drops that answer.
        self._picture_requested = ""
        self._picture_shown = False
        self._picture_token += 1
        self._picture_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if (self._image or self._camera) and not self._picture_supported:
            self.log(
                "notification popup: this panel's firmware cannot draw a picture, so "
                "the message stays instead. Update the firmware to show it.",
                level="WARNING",
            )

        # set button callbacks
        self.on_release(
            {
                self.COMPONENTS.btn_left: self.callback_button,
                self.COMPONENTS.btn_right: self.callback_button,
            }
        )

        # set function buttons
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            self.COMPONENTS.fnc_right_sec,
        )

        # The manual next-page button uses the inner-right slot, hidden until
        # the text needs pages; the outer slot stays NAV_CLOSE.
        self.set_function_component(
            self.COMPONENTS.fnc_right_sec,
            self.FNC_BTN_R_SEC,
            _FNC_NEXT_PAGE,
            icon=ICO_NEXT_PAGE,
            color=self.get_color("header_accent"),
            visible=False,
        )

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # A picture still on its way, and a pass still painting one, belong to a
        # panel that is gone: the slices still to come are seconds of bands that
        # would land over the popup that comes next. A camera stream is the
        # display's to give up before the close callback opens that popup, which
        # hands over its own area; a snapshot owns no stream.
        self._picture_token += 1
        if self._picture_drawing:
            self._picture_drawing = False
            self.cancel_draw()
        if self._camera and not self._camera_still:
            self.app.stop_camera_page_stream()
        # run the close callback
        if self._close_callback_fnc:
            self._close_callback_fnc()

    def render_panel(self, panel: HAUIPanel) -> None:
        # Keep the configured title as the base; _start_paging appends the page counter.
        self._title = panel.get_title()
        self.set_title(self._title)

        # The icon decides which body widget the text and the picture take.
        self._text_box = (
            self.COMPONENTS.t_text
            if body_widget(self._icon) == "tText"
            else self.COMPONENTS.t_text_full
        )
        if self._icon:
            icon_color = self.option(panel, "icon_color")
            if icon_color is None or icon_color == "":
                icon_color = self.get_color("component_text")
            self.set_component_text_color(self.COMPONENTS.t_icon, icon_color)
            self.set_component_text(self.COMPONENTS.t_icon, self._icon)
            self.show_component(self.COMPONENTS.t_icon)
            self.hide_component(self.COMPONENTS.t_text_full)
        else:
            # No icon: hide its slot and give the text the full width.
            self.hide_component(self.COMPONENTS.t_icon)
            self.hide_component(self.COMPONENTS.t_text)

        if self._btn_left:
            btn_left_color = panel.get("btn_left_color", self.get_color("component_text"))
            btn_left_back_color = panel.get("btn_left_back_color", self.get_color("background"))
            self.set_component_text_color(self.COMPONENTS.btn_left, btn_left_color)
            self.set_component_back_color(self.COMPONENTS.btn_left, btn_left_back_color)
            self.set_component_text(self.COMPONENTS.btn_left, self._btn_left)
            self.show_component(self.COMPONENTS.btn_left)

        if self._btn_right:
            btn_right_color = panel.get("btn_right_color", self.get_color("component_text"))
            btn_right_back_color = panel.get("btn_right_back_color", self.get_color("background"))
            self.set_component_text_color(self.COMPONENTS.btn_right, btn_right_color)
            self.set_component_back_color(self.COMPONENTS.btn_right, btn_right_back_color)
            self.set_component_text(self.COMPONENTS.btn_right, self._btn_right)
            self.show_component(self.COMPONENTS.btn_right)

        # A picture takes the body area over; without one the message has it, and
        # paging shows page 1 with its counter and next-page button.
        if self._picture_set():
            self._render_picture(panel)
            return
        self._render_text()

    # text

    def _render_text(self) -> None:
        """Draw the message into the body widget, paged when it does not fit."""
        font_size, self._chunks = self._fit_text()
        self.send_cmd(f"{self._text_box.name}.font={font_size}")
        self._start_paging()

    def _fit_text(self) -> tuple[int, list[str]]:
        """Font size and pages for the shown text widget.

        ``auto`` picks the largest of the three offered fonts (48, 32 and 24 px)
        that fits one page, else the smallest, which pages the message.
        """
        box = _TEXT_BOXES["portrait" if self.app.device.is_portrait else "landscape"][
            self._text_box.name
        ]
        text = self._notification
        if self._text_size != "auto":
            font = int(self._text_size)
            return font, fit_text(text, font, box)
        return fit_text_auto(text, box)

    # picture

    def _picture_set(self) -> bool:
        """Whether this notification asks for a picture this display can draw."""
        return self._picture_supported and bool(self._camera or self._image)

    @property
    def picture_rect(self) -> Rect:
        """The rectangle of the body area on this device's display."""
        return picture_rect(self.app.device.is_portrait, self._text_box.name)

    def _render_picture(self, panel: HAUIPanel) -> None:
        """Give the body area to the picture, or repaint the one it already holds.

        The message is drawn first and the picture handed over second: a widget
        write repaints its rectangle, so the first fill has to land after the text.
        A popup that names no message leaves the area empty instead: neither the
        picture's name nor a word about its camera is written over a picture.
        """
        if self._camera and not self._camera_still:
            self._start_stream(panel)
            if self._picture_shown or self.app.camera_page_frame():
                # The picture is on the display: nothing writes into the body any
                # more (a card render has no stream and replays its frame in the
                # repaint below).
                self._picture_shown = True
                self._drop_text()
            elif self._notification.strip():
                self._render_text()
            else:
                self._drop_text()
            # The stream is the only thing that paints here, so it paints the
            # rectangle whole again: a page that is set again draws its own widgets
            # where the picture was, and only a whole paint knows what to repair.
            self.app.repaint_camera_page_frame()
            return
        if self._picture_shown:
            # A still picture stays as it is: a refresh repaints widgets, not the
            # page, and nothing here writes into its area.
            return
        if self._notification.strip():
            self._render_text()
        else:
            self._drop_text()
        if self._camera:
            self._request_camera_image(panel)
        else:
            self._request_image()

    def _start_stream(self, panel: HAUIPanel) -> None:
        """Hand the body area to the camera stream (a no-op while one runs)."""
        self.app.start_camera_page_stream(
            entity_id=self._camera,
            rect=self.picture_rect,
            quality=self.quality(panel),
            on_first_frame=partial(self._stream_started, self._picture_token),
        )

    def _request_image(self) -> None:
        """Ask the hub for a still picture's program, once per address."""
        if self._image == self._picture_requested:
            return
        self._picture_requested = self._image
        self.app.request_picture(
            self._image,
            self.picture_rect,
            partial(self._picture_ready, self._picture_token),
        )

    def _request_camera_image(self, panel: HAUIPanel) -> None:
        """Ask the hub for one snapshot of the camera, once per popup.

        The notification's own picture quality is what it is planned at; without
        one that is the popup's **Picture quality** option. A panel set again
        takes a fresh snapshot, so a persistent notification re-opens with the
        moment it re-opens at.
        """
        if self._camera == self._picture_requested:
            return
        self._picture_requested = self._camera
        self.app.request_camera_picture(
            self._camera,
            self.picture_rect,
            self.quality(panel),
            partial(self._picture_ready, self._picture_token),
        )

    def _stream_started(self, token: int) -> None:
        """The camera's first frame is on the display: take the message away."""
        if token != self._picture_token:
            return
        self._picture_shown = True
        self._drop_text()

    def _picture_ready(
        self, token: int, runs: list[str] | None, error: BaseException | None
    ) -> None:
        """Paint the picture the hub prepared, once it is still this panel's."""
        if token != self._picture_token:
            # other content, another panel or a closed page took its place
            return
        if error is not None:
            self.log(
                f"notification popup: {self._camera or self._image} was not drawn "
                f"({error}); the area stays empty",
                level="WARNING",
            )
            return
        if not runs:
            # nothing to draw - a render has no program for this picture: the body
            # says what it said, and that is not a failure to warn about
            return
        self._picture_shown = True
        self._picture_drawing = True
        # Hiding the body repaints its rectangle, so it goes before the fills.
        self._drop_text()
        self.draw_runs(runs, rect=self.picture_rect, on_done=self._picture_painted)

    def _picture_painted(self, _ok: bool) -> None:
        """This page's pass settled: there is nothing left of it to cut."""
        self._picture_drawing = False

    def _drop_text(self) -> None:
        """Take the message away: the picture has the area now, and has no pages."""
        self._total_pages = 0
        self._current_page = 0
        with self.rec_cmd:
            self.hide_component(self._text_box)
            self.set_title(self._title)
            self._update_next_page_button()

    def quality(self, panel: HAUIPanel) -> PictureQuality:
        """The picture quality this notification's camera is drawn with.

        A notification may name its own (``camera_quality``), which is how one
        doorbell is drawn fine while the popup's option stays coarse for the
        rest; without one the popup's option decides. A value the editor does not
        offer can only come from a hand-edited config; the popup still has to
        draw something, so it says so and falls back to the default the lookup
        knows (``quality_profile``).
        """
        value = self._camera_quality or str(self.option(panel, "quality"))
        if value not in QUALITY:
            self.log(
                f"notification popup: unknown picture quality {value!r}, using {DEFAULT_QUALITY}",
                level="WARNING",
            )
        return quality_profile(value)

    # paging

    def _start_paging(self) -> None:
        """Show the first page; paging is manual and the final page stays up."""
        self._total_pages = len(self._chunks)
        # a redraw keeps the current page unless the text lost it
        self._current_page = min(self._current_page, max(self._total_pages - 1, 0))

        if self._total_pages > 1:
            self._set_page_text()
        else:
            self.set_component_text(
                self._text_box,
                self._chunks[0] if self._chunks else self._notification,
            )
        self.show_component(self._text_box)
        self._update_next_page_button()

    def _set_page_text(self) -> None:
        """Render the current page and its ``(page/total)`` title counter."""
        self.set_component_text(self._text_box, self._chunks[self._current_page])
        counter = f"({self._current_page + 1}/{self._total_pages})"
        self.set_title(self._title, reserve=counter)
        self._update_next_page_button()

    def _update_next_page_button(self) -> None:
        """Show the manual next-page button only while another page remains."""
        if self.FNC_BTN_R_SEC not in self._fnc_items:
            return
        self.update_function_component(
            self.FNC_BTN_R_SEC,
            visible=self._total_pages > 1 and self._current_page < self._total_pages - 1,
        )

    def _advance_page(self, _data: dict | None = None) -> None:
        """Advance to the next page of the notification text."""
        if not self._chunks or self._current_page >= self._total_pages - 1:
            return

        self._current_page += 1
        self._set_page_text()

    # callback

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Handle the manual next-page header button."""
        if fnc_name == _FNC_NEXT_PAGE:
            self._advance_page()

    def callback_button(self, event: HAUIEvent, component: Component) -> None:
        self.log(f"Got button press: {component}")
        if self._button_callback_fnc:
            btn_left = True if component == self.COMPONENTS.btn_left else False
            btn_right = True if component == self.COMPONENTS.btn_right else False
            self._button_callback_fnc(btn_left, btn_right)
        close_on_button = self.panel.get("close_on_button", True) if self.panel else True
        if close_on_button:
            self.log("Closing panel on button press")
            navigation = self.app.controller["navigation"]
            navigation.close_panel()

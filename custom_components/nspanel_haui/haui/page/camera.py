"""The camera page: one camera's picture kept current on the panel.

The picture is not part of the render's widget commands. A Nextion has no image
buffer and the page API can only replay commands, so the frame itself is a program
of ``fill`` rectangles that the hub's stream draws into the page's picture area
after the page is up (``hub/camera_stream.py``). The page therefore owns the
picture area it hands over, the title, the quality the picture is drawn at, and
the empty area it holds until the stream's first frame: nothing is written into
that rectangle - not the camera's name, not a word about waiting for it.

The area is the display's own ``camera`` page: its big view widget, the way the
media page's cover art goes where its icon widget is. The page is a solid page
with one large body area between two columns of buttons in landscape and
above a 3 x 2 block of them in portrait, each button with its shortcut's reading
under it, so the coordinates are the ones that widget was compiled at. The
header's zoom button hands the stream the whole content below the header instead
(``FULL_RECT``) and hides the page's own buttons and their labels, which are the
only widgets that would otherwise sit on top of the picture. Frames are cropped
to fill the area in either case instead of letterboxed, because a camera's 16:9
image in a portrait panel's tall area would otherwise spend most of it on empty
bands.
"""

from __future__ import annotations

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..abstract.mixins.entity_bar_mixin import EntityBarMixin, item_bar_option
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_ZOOM
from ..picture.image_program import Rect, clear_run
from ..picture.image_stream import DEFAULT_QUALITY, QUALITY, PictureQuality

#: Where the picture goes: the camera page's big view area (``tView``), in the
#: display pixels of each HMI. The page hands this rectangle to the hub instead of
#: asking the display for it - a Nextion reads back a widget's ``.txt`` and
#: ``.val``, never its position or size - so the values are the ones its layout was
#: compiled from, and ``tests/test_page_camera.py`` checks them against both
#: generated layouts.
PICTURE_RECT: dict[str, Rect] = {
    "landscape": Rect(65, 65, 320, 240),
    "portrait": Rect(10, 60, 300, 270),
}
#: Where the picture goes when the page shows it over the whole content (the
#: header's zoom button): everything below the header, across the display's full
#: width. The header stays outside it, so the button that gives the page its
#: buttons back is still reachable; the page's own shortcut buttons are inside it
#: and hidden while the picture is there, because a Nextion sends a touch to the
#: widget under the finger, never to the pixels a picture painted over it.
#: ``tests/test_page_camera.py`` checks both areas against both layouts.
FULL_RECT: dict[str, Rect] = {
    "landscape": Rect(0, 50, 450, 270),
    "portrait": Rect(0, 50, 320, 430),
}

#: The zoom button's function name: it toggles the whole-content picture.
FNC_ZOOM = "zoom"

#: Whether a panel starts with the picture over the whole content. The
#: descriptor's default and the area a card render plans are the same one.
DEFAULT_START_ENLARGED = False

#: What the panel editor offers, in the order it lists it. The values are the
#: profiles in ``image_stream.QUALITY``; the labels say what they buy, because
#: "high" on its own does not tell a user that the picture is a third as grainy
#: and arrives half as often.
QUALITY_CHOICES: list[tuple[str, str]] = [
    ("high", _("High (finest picture, slower)")),
    ("mid", _("Medium")),
    ("low", _("Low (coarsest picture, fastest)")),
]


def picture_rect(portrait: bool, enlarged: bool = False) -> Rect:
    """The picture area of a display of this orientation (``PICTURE_RECT``).

    Args:
        portrait: Whether the display is the portrait model.
        enlarged: Whether the panel starts with the picture over the whole
            content (``FULL_RECT``), which is also what a card of it plans.
    """
    areas = FULL_RECT if enlarged else PICTURE_RECT
    return areas["portrait" if portrait else "landscape"]


def quality_profile(value: object) -> PictureQuality:
    """The profile a stored ``quality`` value names, the default when it names none.

    A card render plans its picture before the page runs, so it needs the panel's
    quality without the page's own warning about a value the editor does not offer:
    the page it is about to render logs that warning itself.
    """
    return QUALITY.get(str(value), QUALITY[DEFAULT_QUALITY])


class CameraPage(EntityBarMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="camera",
        page_name="camera",
        page_id=16,
        label=_("Camera"),
        description=_("One camera's live picture, refreshed several times a second."),
        category="entities",
        options=[
            PageOption(
                key="item",
                kind="item",
                domain="camera",
                required=True,
                description=_("Camera whose picture the page shows."),
                section=_("Camera"),
            ),
            PageOption(
                key="quality",
                kind="select",
                default=DEFAULT_QUALITY,
                label=_("Picture quality"),
                description=_("How fine the picture is, and how often a frame arrives."),
                section=_("Camera"),
                choices=QUALITY_CHOICES,
            ),
            PageOption(
                key="start_enlarged",
                kind="bool",
                default=DEFAULT_START_ENLARGED,
                label=_("Start enlarged"),
                description=_("Start with the picture over the whole content, its buttons hidden."),
                section=_("Display"),
            ),
            item_bar_option(6),
        ],
        can_show_popup=True,
        icon="mdi:video-outline",
    )

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        # the camera page's view area, handed to the camera stream as its rectangle
        picture_area=Component(8, "tView"),
        # the page's own six buttons: two columns beside the picture in landscape,
        # a 3 x 2 block below it in portrait, each with its shortcut label under it
        entity_1=Component(9, "bEntity1"),
        entity_2=Component(10, "bEntity2"),
        entity_3=Component(11, "bEntity3"),
        entity_4=Component(12, "bEntity4"),
        entity_5=Component(13, "bEntity5"),
        entity_6=Component(14, "bEntity6"),
        entity_label_1=Component(15, "tEntity1"),
        entity_label_2=Component(16, "tEntity2"),
        entity_label_3=Component(17, "tEntity3"),
        entity_label_4=Component(18, "tEntity4"),
        entity_label_5=Component(19, "tEntity5"),
        entity_label_6=Component(20, "tEntity6"),
        # the hotspot over each button and its label: the display reports it as the tap
        entity_overlay_1=Component(21, "oEntity1"),
        entity_overlay_2=Component(22, "oEntity2"),
        entity_overlay_3=Component(23, "oEntity3"),
        entity_overlay_4=Component(24, "oEntity4"),
        entity_overlay_5=Component(25, "oEntity5"),
        entity_overlay_6=Component(26, "oEntity6"),
    )

    ENTITY_BAR = ("entity_1", "entity_2", "entity_3", "entity_4", "entity_5", "entity_6")

    ENTITY_LABELS = (
        "entity_label_1",
        "entity_label_2",
        "entity_label_3",
        "entity_label_4",
        "entity_label_5",
        "entity_label_6",
    )

    ENTITY_OVERLAYS = (
        "entity_overlay_1",
        "entity_overlay_2",
        "entity_overlay_3",
        "entity_overlay_4",
        "entity_overlay_5",
        "entity_overlay_6",
    )

    # panel

    def prepare(self) -> None:
        self._init_entity_bar()
        self._entity_id = ""
        self._title = ""
        #: Whether the picture covers the whole content (the header's zoom button),
        #: which also holds off the idle page for as long as it is on.
        self._is_enlarged = False
        #: Whether the shortcut labels are off the display (an enlarged picture), so a
        #: state change redraws nothing: they are not function components, so nothing
        #: else remembers their visibility.
        self._labels_hidden = False
        #: Whether this page has put its picture on the display. A refresh
        #: repaints widgets, not the page background, so once the picture is up it
        #: stays up - drawing it again would flash the whole area for no gain.
        self._picture_shown = False

    def start_panel(self, panel: HAUIPanel) -> None:
        self._is_enlarged = self.option(panel, "start_enlarged")
        # zoom button on the right-secondary slot, the way the QR page offers its
        # big code: the picture is worth a whole screen, and the button that
        # enlarges it has to stay reachable while it is
        zoom_btn = {
            "fnc_component": self.COMPONENTS.fnc_right_sec,
            "fnc_name": FNC_ZOOM,
            "fnc_args": {"icon": ICO_ZOOM, "visible": False},
        }
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            zoom_btn,
        )
        item = self._resolve_panel_item(panel)
        self._entity_id = item.get_item_id() if item is not None else ""
        self._title = panel.get_title(item.get_name() if item is not None else "")
        self.set_title(self._title)
        # The stream belongs to the panel, not to a render: it is asked for once,
        # here, when the page that will show it is up. A start that asks for the
        # picture already running is a no-op, so a panel that is set again keeps
        # the stream - and its planner, which is the model of what the display
        # shows.
        self._start_stream(panel)
        self.setup_entity_bar(panel)
        self._apply_zoom_state()

    def render_panel(self, panel: HAUIPanel) -> None:
        self.set_title(self._title)
        self._apply_zoom_state()
        if not self._picture_shown:
            # This page has just been drawn, so the picture area shows whatever
            # the page's own widgets put there - and the picture is fills, so those
            # widgets go rather than say anything. The stream paints the rectangle
            # whole to put the picture back: replaying the frame the page remembers
            # would be a second paint path - stale, and cut short by the pass
            # already in flight.
            self.blank_picture_area()
            if self.app.camera_page_frame():
                self.picture_shown()
            self.app.repaint_camera_page_frame()

    def suspends_auto_page(self) -> bool:
        """Keep the enlarged picture on screen while someone is watching it."""
        return self._is_enlarged

    def suspends_auto_dimming(self) -> bool:
        """Keep the enlarged picture lit while someone is watching it."""
        return self._is_enlarged

    def blank_picture_area(self) -> None:
        """Keep the picture area empty: nothing is written into it, ever.

        A frame is a program of ``fill`` rectangles, so the page's own big widget
        goes instead of saying what the area waits for or which camera it belongs
        to: a widget write repaints its rectangle, and text of its own would be
        painted back over the picture - or show through the bands of a pass that is
        still drawing.
        """
        self.hide_component(self.COMPONENTS.picture_area)

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Handle a press on the page's own six buttons, or on the zoom button."""
        if fnc_name == FNC_ZOOM:
            self._set_enlarged(not self._is_enlarged)
            return
        if not self.callback_entity_bar(fnc_id, fnc_name):
            self.log(f"{fnc_id}, {fnc_name}")

    def _stop_panel(self, panel: HAUIPanel) -> None:
        self.app.stop_camera_page_stream()

    # layout

    def update_entity_bar(self) -> None:
        """Draw the row's items and their labels, or keep the row out of the picture's way.

        An enlarged picture covers the whole content, which is where the row is: the
        buttons and the labels under them go rather than being merely painted over,
        because a hidden widget takes no touch and the picture is not clickable anyway.
        The buttons hide through their function items, so a state change that redraws
        the row while the picture is enlarged sends nothing at all; the labels go once
        per visit (``_labels_hidden``), since they are not function components.
        """
        if self._is_enlarged:
            for component in (*self.entity_bar_components(), *self.entity_overlay_components()):
                self.update_function_component(component.name, visible=False)
            self._hide_entity_labels()
            return
        self._labels_hidden = False
        super().update_entity_bar()

    def _hide_entity_labels(self) -> None:
        """Take the shortcut labels off the picture, once per visit."""
        if self._labels_hidden:
            return
        for label in self.entity_label_components():
            self.hide_component(label)
        self._labels_hidden = True

    def _apply_zoom_state(self) -> None:
        """Lay the page out for the current state: picture alone, or beside its buttons."""
        self.update_entity_bar()
        self.update_function_component(
            self.FNC_BTN_R_SEC,
            visible=True,
            color=self.get_color("header_accent" if self._is_enlarged else "header_text"),
        )

    def _set_enlarged(self, enlarged: bool) -> None:
        """Show the picture over the whole content, or give the page its buttons back."""
        if enlarged == self._is_enlarged:
            return
        self._is_enlarged = enlarged
        # The picture belongs to a rectangle that is about to change, so the one
        # the display holds - and the fills the replay describes - go first: the
        # whole area in the page colour, then the widgets that belong to the new
        # layout, and the stream's first frame paints the new rectangle over it.
        self._picture_shown = False
        with self.rec_cmd:
            self.send_cmd(clear_run(self.full_rect, self.get_color("background")))
            self._apply_zoom_state()
            self.blank_picture_area()
        # A stream draws one rectangle: asking for the other one replaces it, and
        # the replacement paints its whole area, which is what the new layout shows.
        if self.panel is not None:
            self._start_stream(self.panel)

    # stream

    def _start_stream(self, panel: HAUIPanel) -> None:
        """Hand this panel's picture area to the hub's camera stream."""
        if not self._entity_id:
            self.log("camera page has no camera entity", level="WARNING")
            return
        self.app.start_camera_page_stream(
            entity_id=self._entity_id,
            rect=self.picture_rect,
            quality=self.quality(panel),
            on_first_frame=self.picture_shown,
        )

    def quality(self, panel: HAUIPanel) -> PictureQuality:
        """The picture quality this panel is set to, with its density and budgets.

        A value the editor does not offer can only come from a hand-edited
        config; the page still has to draw something, so it says so and falls
        back to the default the lookup knows (``quality_profile``).
        """
        value = str(self.option(panel, "quality"))
        if value not in QUALITY:
            self.log(
                f"camera page: unknown picture quality {value!r}, using {DEFAULT_QUALITY}",
                level="WARNING",
            )
        return quality_profile(value)

    @property
    def picture_rect(self) -> Rect:
        """The rectangle of the picture area on this device's display."""
        return picture_rect(self.app.device.is_portrait, self._is_enlarged)

    @property
    def full_rect(self) -> Rect:
        """The whole content area below the header, whatever the page shows now."""
        return picture_rect(self.app.device.is_portrait, True)

    @property
    def entity_id(self) -> str:
        """The camera this page was started for; empty when the panel names none.

        A card render reads it to tell whose picture the device is holding: the
        device's frame is only this panel's while both name the same camera.
        """
        return self._entity_id

    def picture_shown(self) -> None:
        """The stream's first frame is on its way to the display now.

        Called as the stream's ``on_first_frame``, before that frame is submitted,
        so it writes nothing: a widget write repaints its rectangle, and the bands
        of the pass that follows would leave a hole there. The area was emptied by
        the render that started the stream.
        """
        self._picture_shown = True

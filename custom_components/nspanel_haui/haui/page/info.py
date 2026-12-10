"""An info panel: pages of a text or a picture, with the panel's shortcut row under them.

Where the notification page shows what the hub pushes to it, this page is a panel
the user fills in: its ``pages`` option lists one or more pages, each a text or a
picture, and the panel shows one at a time. A text is fitted to the page's text area
in the size that page asks for, a picture is drawn into it, and the header's inner
right button turns to the next page once there is more than one.

A picture's address is a full ``http(s)`` URL, a path Home Assistant serves - a file
in the configuration's ``www`` folder is ``/local/…`` - or the address an uploaded
file got (``/api/nspanel_haui/image/…``). A picture is drawn into the info page's own
text area as a program of ``fill`` rectangles - the display has no image buffer (see
``haui/page/camera.py``) - and nothing is written there meanwhile: the page's text
widget goes, so the area holds the picture and nothing else. Nothing names the
picture, not even on a card: the hub plans the picture before a render starts, so a
card and a thumbnail show it too (``web/preview/panel_cards.py``).

A text may name an icon - ``mdi:lightbulb``, ``hass:home`` - and the display draws that
icon's glyph where the name was; every display font carries the MDI set, so the glyph
takes its place in the same area. A name no icon matches stays exactly as it was
written and is logged, so a typo is found instead of drawn as the wrong picture. A
panel that has no pages yet shows ``DEFAULT_PAGES``: a short demo of what a page can be,
which the user replaces from the editor.

The area is the display's own ``info`` page: its big text widget, with the six buttons
of the panel's shortcut row below it - each showing its item's icon and, in the label
the HMI compiles under it, that item's own reading - so the rectangle is the one the
HMI compiled and ``tests/test_page_info.py`` checks it against both generated layouts.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import ClassVar

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..abstract.mixins.entity_bar_mixin import EntityBarMixin, item_bar_option
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_NEXT_PAGE
from ..picture.image_program import Rect
from ..utils.icon import parse_text_icons
from ..utils.text import AUTO_FONTS, TextBox, fit_text, fit_text_auto
from ..version import firmware_supports_draw_runs

#: The ``type`` of a stored page: a picture, or a text.
_PICTURE_PREFIX = "image"
_TEXT_PREFIX = "text"

#: The function name of the header button that turns to the next page.
_NEXT_PAGE = "info_next_page"

#: What an Info panel with no pages of its own shows: a text per page, the two things a
#: page can be. It is the option's default, so the panel and the editor agree - the
#: editor's pages field starts with these too, and saving an untouched panel stores
#: them as the user's own pages.
DEFAULT_PAGES: list[dict[str, str]] = [
    {
        "type": _TEXT_PREFIX,
        "text": "mdi:information-outline Your own page of text.\nEdit this panel to write it.",
    },
    {
        "type": _TEXT_PREFIX,
        "text": "mdi:chevron-double-down The header's button turns the pages.\n"
        "A page can be a picture too.",
    },
]

#: Where a picture goes: the info page's text area (``tText``), in the display pixels
#: of each HMI. A Nextion reads back a widget's ``.txt`` and ``.val``, never its position or
#: size, so the values are the ones its layout was compiled from.
PICTURE_RECT: dict[str, Rect] = {
    "landscape": Rect(10, 60, 430, 190),
    "portrait": Rect(10, 60, 300, 280),
}

#: The page's text widget per orientation, as the HMIs compile it (w, h, borderw,
#: txt_maxl); ``tests/test_page_info.py`` checks it against both layouts.
_TEXT_BOXES: dict[str, TextBox] = {
    "landscape": TextBox(430, 190, 2, 200),
    "portrait": TextBox(300, 280, 2, 200),
}
#: The text sizes a page offers: the automatic one, or one of the three fonts.
#: The ``pages`` option carries them as its ``choices``, so the editor renders the
#: size select of a text page from this one list, and the first entry is the default.
TEXT_SIZE_CHOICES: list[tuple[str, str]] = [
    ("auto", _("Auto")),
    ("3", _("Large")),
    ("2", _("Medium")),
    ("1", _("Small")),
]
_DEFAULT_SIZE = TEXT_SIZE_CHOICES[0][0]


def picture_rect(portrait: bool) -> Rect:
    """The picture area of a display of this orientation (``PICTURE_RECT``)."""
    return PICTURE_RECT["portrait" if portrait else "landscape"]


def text_box(portrait: bool) -> TextBox:
    """The text widget of a display of this orientation (``_TEXT_BOXES``)."""
    return _TEXT_BOXES["portrait" if portrait else "landscape"]


@dataclass(frozen=True)
class PageContent:
    """One page of an Info panel: a text, or the address of a picture."""

    text: str = ""
    picture: str = ""
    size: str = _DEFAULT_SIZE

    @property
    def is_picture(self) -> bool:
        """Whether this page shows a picture instead of a text."""
        return bool(self.picture)

    @property
    def font(self) -> int | None:
        """The font this page's ``size`` pins, or ``None`` for the automatic one."""
        return None if self.size == _DEFAULT_SIZE else int(self.size)


def parse_pages(value: object) -> list[PageContent]:
    """The panel's content option as its pages, in the order it lists them.

    The editor stores a list of entries, one page each - a text, whose own line breaks
    stay together, or a picture::

        [{"type": "text", "text": "…", "size": "3"},
         {"type": "image", "image": "…"}]

    A text entry may pin its size (``TEXT_SIZE_CHOICES``); without one its text is
    fitted automatically. An entry that holds nothing to show, or whose ``type`` is
    neither of the two, is no page.

    Args:
        value: The stored option: a list of entries.

    Returns:
        The pages, a text or a picture each.
    """
    if not isinstance(value, (list, tuple)):
        return []
    return [page for page in map(_page_from_entry, value) if page is not None]


def _entry_size(entry: dict) -> str:
    """The size a stored text entry pins, ``auto`` when it names none this build knows."""
    size = str(entry.get("size", "")).strip().lower()
    return size if size in dict(TEXT_SIZE_CHOICES) else _DEFAULT_SIZE


def _page_from_entry(entry: object) -> PageContent | None:
    """One stored entry as a page, or None when it holds nothing to show."""
    if not isinstance(entry, dict):
        return None
    kind = str(entry.get("type", "")).strip().lower()
    if kind == _PICTURE_PREFIX:
        picture = str(entry.get("image", "")).strip()
        return PageContent(picture=picture) if picture else None
    if kind != _TEXT_PREFIX:
        return None
    text = str(entry.get("text", "")).strip()
    return PageContent(text=text, size=_entry_size(entry)) if text else None


class InfoPage(EntityBarMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="info",
        page_name="info",
        page_id=5,
        label=_("Info"),
        description=_("Pages of a text or a picture, with the panel's shortcuts under them."),
        category="tools",
        options=[
            PageOption(
                key="pages",
                kind="list_content",
                default=DEFAULT_PAGES,
                label=_("Pages"),
                description=_("A page per entry: a text, or a picture from an address or a file."),
                # A text page's size is chosen per page, so the choices travel with the
                # option the pages are stored under; the first one is the default.
                choices=TEXT_SIZE_CHOICES,
                section=_("Content"),
            ),
            item_bar_option(6),
        ],
        icon="mdi:information-outline",
    )

    #: The header's title box, narrowed to the space the header's outer buttons
    #: leave free: in portrait the title widget spans the whole width and the
    #: buttons sit on top of it, so a longer title would run under them.
    TITLE_BOX: ClassVar[dict[str, TextBox]] = {
        "landscape": TextBox(250, 50, 2, 40),
        "portrait": TextBox(220, 50, 2, 40),
    }

    COMPONENTS = ComponentRegistry(
        header=Component(2, "tHeader"),
        title=Component(3, "tTitle"),
        fnc_left_pri=Component(4, "bFncLPri"),
        fnc_left_sec=Component(5, "bFncLSec"),
        fnc_right_pri=Component(6, "bFncRPri"),
        fnc_right_sec=Component(7, "bFncRSec"),
        # the text area: the page's text, and the empty area a picture is painted
        # into (the widget goes, so nothing is written over the picture)
        text_area=Component(8, "tText"),
        entity_1=Component(9, "bEntity1"),
        entity_2=Component(10, "bEntity2"),
        entity_3=Component(11, "bEntity3"),
        entity_4=Component(12, "bEntity4"),
        entity_5=Component(13, "bEntity5"),
        entity_6=Component(14, "bEntity6"),
        # the reading under each button, in the same order
        entity_label_1=Component(15, "tEntity1"),
        entity_label_2=Component(16, "tEntity2"),
        entity_label_3=Component(17, "tEntity3"),
        entity_label_4=Component(18, "tEntity4"),
        entity_label_5=Component(19, "tEntity5"),
        entity_label_6=Component(20, "tEntity6"),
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

    # panel

    def prepare(self) -> None:
        self._init_entity_bar()
        self._title = ""
        # the pages, and what each one puts on the display: a fitted text, or an
        # empty string for a picture, with the font its text is shown in
        self._pages: list[PageContent] = []
        self._page_texts: list[str] = []
        self._page_fonts: list[int] = []
        self._current_page = 0
        self._font = AUTO_FONTS[-1]
        self._sent_font: int | None = None
        # the picture: its address, whether the display holds it, a token that
        # drops an answer meant for content that is no longer shown, and whether
        # this page's own pass is still painting one
        self._picture_url = ""
        self._picture_shown = False
        self._picture_token = 0
        self._picture_drawing = False
        self._picture_supported = False

    def start_panel(self, panel: HAUIPanel) -> None:
        stored_pages = self.option(panel, "pages")
        pages = parse_pages(stored_pages)
        if not pages and stored_pages:
            # A value that is no list of entries (an older build's lines, a hand-edited
            # config) is not read: silence here would look like a panel that is empty
            # on purpose.
            self.log(
                "info page: this panel's pages are no list of text or picture entries, "
                "so nothing is shown. Set them again in the editor.",
                level="WARNING",
            )
        self._title = panel.get_title()
        self._plan_pages(pages)
        self._current_page = self._saved_page(panel)
        self._picture_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if not self._picture_supported and any(page.is_picture for page in self._pages):
            self.log(
                "info page: this panel's firmware cannot draw an image, so a picture's "
                "page stays empty. Update the firmware to show it.",
                level="WARNING",
            )
        # The header's inner right button turns the page; with one page it keeps
        # the notification indicator it usually shows.
        btn_right_sec: tuple | dict = self.COMPONENTS.fnc_right_sec
        if len(self._pages) > 1:
            btn_right_sec = {
                "fnc_component": self.COMPONENTS.fnc_right_sec,
                "fnc_name": _NEXT_PAGE,
                "fnc_args": {
                    "icon": ICO_NEXT_PAGE,
                    "color": self.get_color("header_accent"),
                    "visible": True,
                },
            }
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            btn_right_sec,
        )
        self.setup_entity_bar(panel)

    def render_panel(self, panel: HAUIPanel) -> None:
        self.set_title(self._title)
        self._show_page()
        self.update_entity_bar()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # a picture still on its way, and a pass still painting one, belong to a
        # panel that is gone
        self._drop_picture()

    def _plan_pages(self, pages: list[PageContent]) -> None:
        """What each page shows, its text in the font its own size asks for.

        The panel shows one page at a time, so every text is fitted to its own screen:
        in the largest font that holds it when the page leaves its size on ``auto``,
        or in the font it pins. A picture page holds no text at all, so it only keeps
        the smallest font for the area it leaves empty. A text's ``mdi:``/``hass:`` names
        become the icons' glyphs before they are fitted, so an icon is measured as the
        square it is drawn as.
        """
        self._pages = pages
        self._page_texts = []
        self._page_fonts = []
        box = text_box(self.app.device.is_portrait)
        for number, page in enumerate(pages, start=1):
            if page.is_picture:
                self._page_texts.append("")
                self._page_fonts.append(AUTO_FONTS[-1])
                continue
            text, unknown = parse_text_icons(page.text)
            if unknown:
                names = ", ".join(f"mdi:{name}" for name in unknown)
                self.log(
                    f"info page: page {number} names {names}, which no icon matches; "
                    "the name stays as it is",
                    level="WARNING",
                )
            pinned = page.font
            if pinned is None:
                font, screens = fit_text_auto(text, box)
            else:
                font = pinned
                screens = fit_text(text, font, box)
            if len(screens) > 1:
                self.log(
                    f"info page: page {number} is longer than the area at font {font}, "
                    "so it is cut after the first screen. Shorten it, or give the rest "
                    "its own page.",
                    level="WARNING",
                )
            self._page_texts.append(screens[0] if screens else page.text)
            self._page_fonts.append(font)

    def _saved_page(self, panel: HAUIPanel) -> int:
        """The page the panel was left on, kept only while the panel still has it."""
        saved = panel.get_state("current_page", 0)
        if isinstance(saved, int) and 0 <= saved < len(self._pages):
            return saved
        return 0

    # display

    @property
    def picture_rect(self) -> Rect:
        """The rectangle of the info page's picture area on this display."""
        return picture_rect(self.app.device.is_portrait)

    def _show_page(self) -> None:
        """Put the current page on the display."""
        with self.rec_cmd:
            if not self._pages:
                self._set_font(AUTO_FONTS[-1])
                self._show_text(self.translate("Nothing to show"))
                return
            page = self._pages[self._current_page]
            self._set_font(self._page_fonts[self._current_page])
            if page.is_picture:
                self._show_picture(page.picture)
            else:
                self._show_text(self._page_texts[self._current_page])

    def _set_font(self, font: int) -> None:
        """Put the text area on a page's font, unless the display is already on it.

        The font is the widget's, so it outlives a panel; changing pages sends it
        only when the next page asks for another size.
        """
        self._font = font
        if self._sent_font == font:
            return
        self.send_cmd(f"{self.COMPONENTS.text_area.name}.font={font}")
        self._sent_font = font

    def _advance_page(self) -> None:
        """Turn to the next page, wrapping, and remember it on the panel."""
        if len(self._pages) < 2:
            return
        self._current_page = (self._current_page + 1) % len(self._pages)
        if self.panel is not None:
            self.panel.set_state("current_page", self._current_page)

    def _show_text(self, text: str) -> None:
        """Show a page's text; the text widget covers the picture area.

        A picture still on its way, or a pass still painting one, belongs to content
        that is no longer shown: the first is dropped by the token, the second cut,
        so neither paints over the text (``_drop_picture``).
        """
        self._drop_picture()
        self.set_component_text(self.COMPONENTS.text_area, text)
        self.show_component(self.COMPONENTS.text_area)

    def _show_picture(self, url: str) -> None:
        """Show a page's picture, with the area empty until its fills arrive.

        The widget that holds the area goes rather than saying anything: a picture's
        name is not the picture, and the text of the page before it cannot stay
        under a picture that is still on its way. Hiding repaints the rectangle, so
        it goes before the request - the first fill has to land after it.
        """
        if self._picture_url == url and self._picture_shown:
            # a refresh repaints widgets, not the page: the picture stays as it is
            return
        if self._picture_url != url:
            # the area belongs to another picture now, so the one it holds goes first
            self._drop_picture()
            self._picture_url = url
            if self._picture_supported:
                self.app.request_picture(
                    url,
                    self.picture_rect,
                    partial(self._picture_ready, self._picture_token),
                )
        self.hide_component(self.COMPONENTS.text_area)

    def _drop_picture(self) -> None:
        """Give the picture area back: what still paints it belongs to content that is gone.

        Pagination keeps the display on the same page, so nothing else ends a pass
        that is drawing the picture: the slices still to come would paint the
        previous page's picture over the text that replaced it - or over the next
        page's picture - for as long as the whole pass took. The token drops a
        picture still on its way, the cancel the one already painting, and the
        address is forgotten so the page that comes back paints it again.

        Only this page's own pass is cut: a service image drawn onto the area is
        somebody else's picture to finish.
        """
        self._picture_url = ""
        self._picture_shown = False
        self._picture_token += 1
        if self._picture_drawing:
            self._picture_drawing = False
            self.cancel_draw()

    def _picture_painted(self, _ok: bool) -> None:
        """This page's pass settled: there is nothing left of it to cut."""
        self._picture_drawing = False

    def _picture_ready(
        self, token: int, runs: list[str] | None, error: BaseException | None
    ) -> None:
        """Paint the picture the hub prepared, once it is still this page's."""
        if token != self._picture_token:
            # other content, another page, another panel or a closed page took its place
            return
        if error is not None:
            self.log(
                f"info page: {self._picture_url} was not drawn ({error}); the area stays empty",
                level="WARNING",
            )
            return
        if not runs:
            # nothing to draw - a render has no program for this picture: the area
            # stays empty, and that is not a failure to warn about
            return
        self._picture_shown = True
        self._picture_drawing = True
        self.draw_runs(runs, rect=self.picture_rect, on_done=self._picture_painted)

    # callback

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Handle a press on the page's button or on one of the panel's shortcuts."""
        if fnc_name == _NEXT_PAGE:
            self._advance_page()
            self._show_page()
            return
        if not self.callback_entity_bar(fnc_id, fnc_name):
            self.log(f"{fnc_id}, {fnc_name}")

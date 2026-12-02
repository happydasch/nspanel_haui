"""An info panel: pages of a text or a picture, with the panel's shortcut row under them.

Where the notification page shows what the hub pushes to it, this page is a panel
the user fills in: its ``pages`` option lists one or more pages, each a text or a
picture, and the panel shows one at a time. A text is fitted to the page's text
area, a picture is drawn into it, and the header's inner right button turns to the
next page once there is more than one.

A picture's address is a full ``http(s)`` URL, a path Home Assistant serves - a file
in the configuration's ``www`` folder is ``/local/…`` - or the address an uploaded
file got (``/api/nspanel_haui/image/…``). A picture is drawn into the info page's own
text area as a program of ``fill`` rectangles - the display has no image buffer (see
``haui/page/camera.py``) - and the text widget names the picture until it is painted.
A card or a thumbnail has no picture to fetch, so it shows that name, not a guess at
the picture.

A text may name an icon - ``mdi:lightbulb``, ``hass:home`` - and the display draws that
icon's glyph where the name was; every display font carries the MDI set, so the glyph
takes its place in the same area. A name no icon matches stays exactly as it was
written and is logged, so a typo is found instead of drawn as the wrong picture. A
panel that has no pages yet shows ``DEFAULT_PAGES``: a short demo of what a page can be,
which the user replaces from the editor.

The area is the display's own ``info`` page: its big text widget, with the six buttons
of the panel's shortcut row below it, so the rectangle is the one the HMI compiled
and ``tests/test_page_info.py`` checks it against both generated layouts.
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
from ..utils.text import TextBox, fit_line, fit_text, picture_label
from ..version import firmware_supports_draw_runs

#: What marks a picture; everything else is text. The same two words are the ``type``
#: of a stored entry, so a page reads the same whichever shape it is saved in.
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
    "landscape": Rect(12, 60, 426, 190),
    "portrait": Rect(12, 60, 296, 290),
}

#: The page's text widget per orientation, as the HMIs compile it (w, h, borderw,
#: txt_maxl); ``tests/test_page_info.py`` checks it against both layouts.
_TEXT_BOXES: dict[str, TextBox] = {
    "landscape": TextBox(426, 190, 2, 200),
    "portrait": TextBox(296, 290, 2, 200),
}
#: Fonts the automatic text size picks from, largest first: 48, 32 and 24 px.
_AUTO_FONTS = (3, 2, 1)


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

    @property
    def is_picture(self) -> bool:
        """Whether this page shows a picture instead of a text."""
        return bool(self.picture)


def parse_pages(value: object) -> list[PageContent]:
    """The panel's content option as its pages, in the order it lists them.

    Two shapes are read. The editor stores a list of entries, one page each - a text,
    whose own line breaks stay together, or a picture::

        [{"type": "text", "text": "…"}, {"type": "image", "image": "…"}]

    A panel saved before the option became a list holds text instead: one line per
    entry, *image:* and *text:* marking the kind. It keeps the one screen it used to
    show - its lines make one text - unless it names pictures, which then become
    pages of their own.

    Args:
        value: The stored option: a list of entries, or the older string, list of
            strings or list of {"item": …} entries.

    Returns:
        The pages, a text or a picture each.
    """
    if isinstance(value, (list, tuple)) and any(_is_entry(entry) for entry in value):
        return [page for page in map(_page_from_entry, value) if page is not None]
    return _saved_pages(value)


def _is_entry(entry: object) -> bool:
    """Whether a stored entry is one of the option's own pages."""
    if not isinstance(entry, dict):
        return False
    return str(entry.get("type", "")).strip().lower() in (_PICTURE_PREFIX, _TEXT_PREFIX)


def _page_from_entry(entry: object) -> PageContent | None:
    """One stored entry as a page, or None when it holds nothing to show."""
    if not isinstance(entry, dict):
        return None
    if str(entry.get("type", "")).strip().lower() == _PICTURE_PREFIX:
        picture = str(entry.get("image", "")).strip()
        return PageContent(picture=picture) if picture else None
    text = str(entry.get("text", "")).strip()
    return PageContent(text=text) if text else None


def _saved_pages(value: object) -> list[PageContent]:
    """An older content option as pages, keeping the one screen it used to be."""
    entries: list[PageContent] = []
    for line in _saved_lines(value):
        stripped = line.strip()
        if not stripped:
            continue
        head, separator, rest = stripped.partition(":")
        kind = head.strip().lower()
        if separator and kind in (_PICTURE_PREFIX, _TEXT_PREFIX):
            content = rest.strip()
            if not content:
                continue
            if kind == _PICTURE_PREFIX:
                entries.append(PageContent(picture=content))
                continue
            stripped = content
        entries.append(PageContent(text=stripped))
    if any(entry.is_picture for entry in entries):
        return entries
    text = "\n".join(entry.text for entry in entries)
    return [PageContent(text=text)] if text else []


def _saved_lines(value: object) -> list[str]:
    """The lines an older content option holds: a textarea keeps one per line."""
    if isinstance(value, str):
        return value.splitlines()
    lines: list[str] = []
    if isinstance(value, (list, tuple)):
        for entry in value:
            raw = entry.get("item", "") if isinstance(entry, dict) else entry
            lines.extend(str(raw).splitlines())
    return lines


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
        # the text area: the page's text, the picture's name while its picture is
        # on its way, and the area a picture is painted into
        text_area=Component(8, "tText"),
        entity_1=Component(9, "bEntity1"),
        entity_2=Component(10, "bEntity2"),
        entity_3=Component(11, "bEntity3"),
        entity_4=Component(12, "bEntity4"),
        entity_5=Component(13, "bEntity5"),
        entity_6=Component(14, "bEntity6"),
    )

    ENTITY_BAR = ("entity_1", "entity_2", "entity_3", "entity_4", "entity_5", "entity_6")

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
        self._font = _AUTO_FONTS[-1]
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
        self._title = panel.get_title()
        self._plan_pages(parse_pages(self.option(panel, "pages")))
        self._current_page = self._saved_page(panel)
        self._picture_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if not self._picture_supported and any(page.is_picture for page in self._pages):
            self.log(
                "info page: this panel's firmware cannot draw an image, so a picture's "
                "name stays instead. Update the firmware to show it.",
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
        """What each page shows, its text in the largest font that holds it.

        The panel shows one page at a time, so every text gets the font of its own
        screen instead of the smallest one all of them would need. A picture's name
        is fitted in the smallest font, the size a name is most likely to fit whole
        in. A text's ``mdi:``/``hass:`` names become the icons' glyphs before they are
        fitted, so an icon is measured as the square it is drawn as.
        """
        self._pages = pages
        self._page_texts = []
        self._page_fonts = []
        box = text_box(self.app.device.is_portrait)
        for number, page in enumerate(pages, start=1):
            if page.is_picture:
                self._page_texts.append("")
                self._page_fonts.append(_AUTO_FONTS[-1])
                continue
            text, unknown = parse_text_icons(page.text)
            if unknown:
                names = ", ".join(f"mdi:{name}" for name in unknown)
                self.log(
                    f"info page: page {number} names {names}, which no icon matches; "
                    "the name stays as it is",
                    level="WARNING",
                )
            font = _AUTO_FONTS[-1]
            screens: list[str] = []
            for candidate in _AUTO_FONTS:
                screens = fit_text(text, candidate, box)
                if len(screens) <= 1:
                    font = candidate
                    break
            if len(screens) > 1:
                self.log(
                    f"info page: page {number} is longer than the area at the smallest "
                    "font, so it is cut after the first screen. Shorten it, or give the "
                    "rest its own page.",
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
                self._set_font(_AUTO_FONTS[-1])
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
        """Show a page's picture, or its name until the picture is on the display."""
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
        box = text_box(self.app.device.is_portrait)
        label = fit_line([picture_label(url)], self._font, box)
        self.set_component_text(self.COMPONENTS.text_area, label)
        self.show_component(self.COMPONENTS.text_area)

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
                f"info page: {self._picture_url} was not drawn ({error}); its name stays",
                level="WARNING",
            )
            return
        if not runs:
            # nothing to draw - a render has no program for this picture: its name
            # stays, and that is not a failure to warn about
            return
        self._picture_shown = True
        self._picture_drawing = True
        # Hiding the text area repaints its whole rectangle, so it goes before the
        # fills: only the first pass of a plan covers the area (``image_program``),
        # every pass after it paints just the blocks the one before got wrong, so a
        # repaint under a running pass stays as a hole the rest of the picture
        # never fills.
        with self.rec_cmd:
            self.hide_component(self.COMPONENTS.text_area)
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

"""An info panel: its own pages of text, or one picture each.

Where the notification page shows what the hub pushes to it, this page is a panel
the user fills in. Every line of the panel's ``pages`` option is one page of the
display, and the page shows one of them at a time: the page's own two arrows turn
the pages and the header's title carries a ``(page/total)`` counter, the way the
notification page pages a long text.

A line is text, or a picture when it is marked with a prefix::

    text: Doors are locked after 22:00.
    image: /local/hallway.jpg

The address is a full ``http(s)`` URL or a path Home Assistant serves, so a file in
the configuration's ``www`` folder is ``/local/…``. A picture is drawn into the info
page's own text area as a program of ``fill`` rectangles - the display has no image
buffer (see ``haui/page/camera.py``) - and the area's text widget names the picture
until it is painted. A card or a thumbnail has no picture to fetch, so it shows that
name, not a guess at the picture.

The area is the display's own ``info`` page: its big text widget (the six mode
buttons beside it stay hidden), so the rectangle is the one the HMI compiled and
``tests/test_page_info.py`` checks it against both generated layouts.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import ClassVar
from urllib.parse import unquote, urlsplit

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_NEXT_PAGE, ICO_PREV_PAGE
from ..utils.image_program import Rect
from ..utils.text import TextBox, fit_line, fit_text
from ..version import firmware_supports_draw_runs

# Custom function names of the page's own pager.
_FNC_PREV_PAGE = "info_prev_page"
_FNC_NEXT_PAGE = "info_next_page"

#: What marks a picture page; everything else is text. Both prefixes are
#: accepted, so a text that starts with "image:" can still be a text page.
_PICTURE_PREFIX = "image"
_TEXT_PREFIX = "text"

#: Where a picture goes: the info page's text area (``tText``), in the display
#: pixels of each HMI. A Nextion reads back a widget's ``.txt`` and ``.val``, never
#: its position or size, so the values are the ones its layout was compiled from.
PICTURE_RECT: dict[str, Rect] = {
    "landscape": Rect(12, 65, 260, 240),
    "portrait": Rect(12, 55, 296, 335),
}

#: The page's text widget per orientation, as the HMIs compile it (w, h, borderw,
#: txt_maxl); ``tests/test_page_info.py`` checks it against both layouts.
_TEXT_BOXES: dict[str, TextBox] = {
    "landscape": TextBox(260, 240, 2, 200),
    "portrait": TextBox(296, 335, 2, 200),
}
#: Fonts the automatic text size picks from, largest first: 48, 32 and 24 px.
_AUTO_FONTS = (3, 2, 1)


def picture_rect(portrait: bool) -> Rect:
    """The picture area of a display of this orientation (``PICTURE_RECT``)."""
    return PICTURE_RECT["portrait" if portrait else "landscape"]


def text_box(portrait: bool) -> TextBox:
    """The text widget of a display of this orientation (``_TEXT_BOXES``)."""
    return _TEXT_BOXES["portrait" if portrait else "landscape"]


def picture_label(url: str) -> str:
    """The name of a picture page while the picture is not on the display.

    The last segment of its path, so a card and a waiting panel say *hallway.jpg*
    rather than the whole address; a URL without a path keeps its address.
    """
    path = urlsplit(url).path.rstrip("/")
    return unquote(path.rsplit("/", 1)[-1]) or url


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
    """The panel's ``pages`` option as its entries.

    A textarea keeps one page per line, so a plain string is split on its line
    breaks; a list is accepted too, and either shape may carry blank lines.

    Args:
        value: The stored option: a string, a list of strings, or a list of
            ``{"item": …}`` entries.

    Returns:
        The entries, in the order the panel shows them.
    """
    lines: list[str] = []
    if isinstance(value, str):
        lines = value.splitlines()
    elif isinstance(value, (list, tuple)):
        for entry in value:
            raw = entry.get("item", "") if isinstance(entry, dict) else entry
            lines.extend(str(raw).splitlines())

    entries: list[PageContent] = []
    for line in lines:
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
    return entries


class InfoPage(HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="info",
        page_name="info",
        page_id=5,
        label=_("Info"),
        description=_("Pages of text or a picture, one page at a time."),
        category="tools",
        options=[
            PageOption(
                key="pages",
                kind="list_str",
                label=_("Pages"),
                description=_("One page per line: a text, or image: and the address of a picture"),
                section=_("Pages"),
            ),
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
        # the page's text area: the text of a text page, the picture's name while
        # its picture is on its way, and the area a picture is painted into
        text_area=Component(8, "tText"),
        # the pager: two of the page's own mode buttons, which sit beside the
        # text area in landscape and below it in portrait. The header's inner
        # slots are the obvious place for arrows, but in portrait the title
        # widget spans them, so a title and a pager would cover each other.
        pager_prev=Component(11, "btMode3"),
        pager_next=Component(12, "btMode4"),
    )

    # panel

    def prepare(self) -> None:
        self._title = ""
        self._entries: list[PageContent] = []
        self._pages: list[PageContent] = []
        self._current_page = 0
        self._font = _AUTO_FONTS[-1]
        self._font_sent = False
        # the picture page: its address, whether the display holds it, and a token
        # that drops an answer meant for a page that is no longer shown
        self._picture_url = ""
        self._picture_shown = False
        self._picture_token = 0
        self._picture_supported = False

    def start_panel(self, panel: HAUIPanel) -> None:
        self._title = panel.get_title()
        self._entries = parse_pages(self.option(panel, "pages"))
        self._font, self._pages = self._plan_pages()
        # a redraw keeps the page it was on, unless the pages lost it
        self._current_page = min(self._current_page, max(len(self._pages) - 1, 0))
        self._picture_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if not self._picture_supported and any(page.is_picture for page in self._pages):
            self.log(
                "info page: this panel's firmware cannot draw an image, so a picture "
                "page shows the picture's name instead. Update the firmware to show it.",
                level="WARNING",
            )
        self._set_up_pager()

    def render_panel(self, panel: HAUIPanel) -> None:
        if not self._font_sent:
            self.send_cmd(f"{self.COMPONENTS.text_area.name}.font={self._font}")
            self._font_sent = True
        self._show_page()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # a picture still on its way belongs to a page that is gone
        self._picture_token += 1

    def _set_up_pager(self) -> None:
        """Register the page's own two arrows; the header keeps its navigation."""
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            self.COMPONENTS.fnc_right_sec,
        )
        accent = self.get_color("component_active")
        self.set_function_component(
            self.COMPONENTS.pager_prev,
            _FNC_PREV_PAGE,
            icon=ICO_PREV_PAGE,
            color=accent,
            visible=False,
        )
        self.set_function_component(
            self.COMPONENTS.pager_next,
            _FNC_NEXT_PAGE,
            icon=ICO_NEXT_PAGE,
            color=accent,
            visible=False,
        )

    def _plan_pages(self) -> tuple[int, list[PageContent]]:
        """The pages to show, and the font the texts are drawn in.

        One entry is one page, except a text that does not fit its page: it takes
        the pages it needs. The font is the largest whose page holds every text
        whole, else the smallest one there is, so the pages of one panel share a
        size instead of jumping between them.
        """
        box = text_box(self.app.device.is_portrait)
        texts = [entry.text for entry in self._entries if not entry.is_picture]
        if not texts:
            return _AUTO_FONTS[-1], [entry for entry in self._entries if entry.is_picture]

        font = _AUTO_FONTS[-1]
        for candidate in _AUTO_FONTS:
            if all(len(fit_text(text, candidate, box)) <= 1 for text in texts):
                font = candidate
                break

        chunks = [fit_text(text, font, box) for text in texts]
        pages: list[PageContent] = []
        next_text = 0
        for entry in self._entries:
            if entry.is_picture:
                pages.append(entry)
                continue
            pages.extend(PageContent(text=chunk) for chunk in chunks[next_text] or [""])
            next_text += 1
        return font, pages

    # display

    @property
    def picture_rect(self) -> Rect:
        """The rectangle of the info page's picture area on this display."""
        return picture_rect(self.app.device.is_portrait)

    def _show_page(self) -> None:
        """Put the current page on the display, with its counter and pager."""
        with self.rec_cmd:
            self._show_counter()
            self._update_pager()
            content = self._pages[self._current_page] if self._pages else None
            if content is None:
                self._show_text(self.translate("No pages configured"))
            elif content.is_picture:
                self._show_picture(content.picture)
            else:
                self._show_text(content.text)

    def _show_counter(self) -> None:
        """Show the title, with the ``(page/total)`` counter while there are pages."""
        total = len(self._pages)
        if total > 1:
            self.set_title(self._title, reserve=f"({self._current_page + 1}/{total})")
        else:
            self.set_title(self._title)

    def _update_pager(self) -> None:
        """Show an arrow only while there is a page in that direction."""
        total = len(self._pages)
        if _FNC_PREV_PAGE in self._fnc_items:
            self.update_function_component(
                _FNC_PREV_PAGE, visible=total > 1 and self._current_page > 0
            )
        if _FNC_NEXT_PAGE in self._fnc_items:
            self.update_function_component(
                _FNC_NEXT_PAGE, visible=total > 1 and self._current_page < total - 1
            )

    def _show_text(self, text: str) -> None:
        """Show a page of text; the text widget covers the picture area.

        A picture still on its way belongs to the page before it: the token drops
        it, so a slow fetch cannot paint over the page the user already turned to.
        """
        self._picture_token += 1
        self._picture_url = ""
        self._picture_shown = False
        self.set_component_text(self.COMPONENTS.text_area, text)
        self.show_component(self.COMPONENTS.text_area)

    def _show_picture(self, url: str) -> None:
        """Show a page's picture, or its name until the picture is on the display."""
        if self._picture_url == url and self._picture_shown:
            # a refresh repaints widgets, not the page: the picture stays as it is
            return
        if self._picture_url != url:
            self._picture_url = url
            self._picture_shown = False
            self._picture_token += 1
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

    def _picture_ready(
        self, token: int, runs: list[str] | None, error: BaseException | None
    ) -> None:
        """Paint the picture the hub prepared, once it is still this page's."""
        if token != self._picture_token:
            # another page, another panel or a closed page took its place
            return
        if error is not None or not runs:
            self.log(
                f"info page: {self._picture_url} was not drawn"
                f" ({error or 'no picture in it'}); its name stays",
                level="WARNING",
            )
            return
        self._picture_shown = True
        self.draw_runs(runs, rect=self.picture_rect)
        with self.rec_cmd:
            self.hide_component(self.COMPONENTS.text_area)

    # paging

    def _turn_page(self, step: int) -> None:
        """Turn ``step`` pages, when there is a page in that direction."""
        target = self._current_page + step
        if not 0 <= target < len(self._pages):
            return
        self._current_page = target
        self._show_page()

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Handle the page's own two pager buttons."""
        if fnc_id == _FNC_NEXT_PAGE:
            self._turn_page(1)
        elif fnc_id == _FNC_PREV_PAGE:
            self._turn_page(-1)

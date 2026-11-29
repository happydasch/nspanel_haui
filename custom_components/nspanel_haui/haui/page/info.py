"""An info panel: a text or a picture, with the panel's shortcut row under it.

Where the notification page shows what the hub pushes to it, this page is a panel
the user fills in: the lines of its `content` option are one text, fitted to the
page's text area, or - marked with a prefix - a picture::

    Doors are locked after 22:00.
    image: /local/hallway.jpg

The address is a full `http(s)` URL or a path Home Assistant serves, so a file in the
configuration's `www` folder is `/local/…`. A picture is drawn into the info page's own
text area as a program of `fill` rectangles - the display has no image buffer (see
`haui/page/camera.py`) - and the text widget names the picture until it is painted. A
card or a thumbnail has no picture to fetch, so it shows that name, not a guess at
the picture.

The area is the display's own `info` page: its big text widget, with the six buttons
of the panel's shortcut row below it, so the rectangle is the one the HMI compiled
and `tests/test_page_info.py` checks it against both generated layouts.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import ClassVar
from urllib.parse import unquote, urlsplit

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..abstract.mixins.entity_bar_mixin import EntityBarMixin, item_bar_option
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..utils.image_program import Rect
from ..utils.text import TextBox, fit_line, fit_text
from ..version import firmware_supports_draw_runs

#: What marks a picture; everything else is text. Both prefixes are accepted, so
#: a text that starts with "image:" can still be a text.
_PICTURE_PREFIX = "image"
_TEXT_PREFIX = "text"

#: Where a picture goes: the info page's text area (`tText`), in the display pixels
#: of each HMI. A Nextion reads back a widget's `.txt` and `.val`, never its position or
#: size, so the values are the ones its layout was compiled from.
PICTURE_RECT: dict[str, Rect] = {
    "landscape": Rect(12, 65, 426, 180),
    "portrait": Rect(12, 55, 296, 293),
}

#: The page's text widget per orientation, as the HMIs compile it (w, h, borderw,
#: txt_maxl); `tests/test_page_info.py` checks it against both layouts.
_TEXT_BOXES: dict[str, TextBox] = {
    "landscape": TextBox(426, 180, 2, 200),
    "portrait": TextBox(296, 293, 2, 200),
}
#: Fonts the automatic text size picks from, largest first: 48, 32 and 24 px.
_AUTO_FONTS = (3, 2, 1)


def picture_rect(portrait: bool) -> Rect:
    """The picture area of a display of this orientation (`PICTURE_RECT`)."""
    return PICTURE_RECT["portrait" if portrait else "landscape"]


def text_box(portrait: bool) -> TextBox:
    """The text widget of a display of this orientation (`_TEXT_BOXES`)."""
    return _TEXT_BOXES["portrait" if portrait else "landscape"]


def picture_label(url: str) -> str:
    """The name of a picture while the picture is not on the display.

    The last segment of its path, so a card and a waiting panel say *hallway.jpg*
    rather than the whole address; a URL without a path keeps its address.
    """
    path = urlsplit(url).path.rstrip("/")
    return unquote(path.rsplit("/", 1)[-1]) or url


@dataclass(frozen=True)
class PageContent:
    """What an Info panel shows: a text, or the address of a picture."""

    text: str = ""
    picture: str = ""

    @property
    def is_picture(self) -> bool:
        """Whether this shows a picture instead of a text."""
        return bool(self.picture)


def parse_pages(value: object) -> list[PageContent]:
    """The panel's content option as its entries, in the order it lists them.

    A textarea keeps one entry per line, so a plain string is split on its line
    breaks; a list is accepted too, and either shape may carry blank lines.

    Args:
        value: The stored option: a string, a list of strings, or a list of
            {"item": …} entries.

    Returns:
        The entries, a text or a picture each.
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


class InfoPage(EntityBarMixin, HAUIPage):
    DESCRIPTOR = PageDescriptor(
        type_key="info",
        page_name="info",
        page_id=5,
        label=_("Info"),
        description=_("A text or a picture, with the panel's shortcuts under it."),
        category="tools",
        options=[
            PageOption(
                key="pages",
                kind="list_str",
                label=_("Content"),
                description=_("A text, or image: and the address of a picture."),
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
        # the text area: the panel's text, the picture's name while its picture is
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
        self._content = PageContent()
        self._font = _AUTO_FONTS[-1]
        self._font_sent = False
        # the picture: its address, whether the display holds it, and a token that
        # drops an answer meant for content that is no longer shown
        self._picture_url = ""
        self._picture_shown = False
        self._picture_token = 0
        self._picture_supported = False

    def start_panel(self, panel: HAUIPanel) -> None:
        self._title = panel.get_title()
        self._content = self._plan_content(parse_pages(self.option(panel, "pages")))
        self._picture_supported = firmware_supports_draw_runs(
            (self.app.device.device_info or {}).get("yaml_version")
        )
        if not self._picture_supported and self._content.is_picture:
            self.log(
                "info page: this panel's firmware cannot draw an image, so the picture's "
                "name stays instead. Update the firmware to show it.",
                level="WARNING",
            )
        self.set_function_buttons(
            self.COMPONENTS.fnc_left_pri,
            self.COMPONENTS.fnc_left_sec,
            self.COMPONENTS.fnc_right_pri,
            self.COMPONENTS.fnc_right_sec,
        )
        self.setup_entity_bar(panel)

    def render_panel(self, panel: HAUIPanel) -> None:
        if not self._font_sent:
            self.send_cmd(f"{self.COMPONENTS.text_area.name}.font={self._font}")
            self._font_sent = True
        self.set_title(self._title)
        self._show_content()
        self.update_entity_bar()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        # a picture still on its way belongs to a panel that is gone
        self._picture_token += 1

    def _plan_content(self, entries: list[PageContent]) -> PageContent:
        """The one content this panel shows, in the largest font that holds it.

        The page has no pager, so it shows one screen: the panel's texts make one
        text, and a picture is shown when the panel's single entry is one.
        """
        pictures = [entry for entry in entries if entry.is_picture]
        if pictures and len(entries) > 1:
            self.log(
                "info page: this page shows one thing, so a text and a picture cannot "
                "share it; the first line is shown. Give the picture its own panel.",
                level="WARNING",
            )
            return entries[0]
        if pictures:
            return pictures[0]
        text = "\n".join(entry.text for entry in entries)
        if not text:
            return PageContent()
        # the largest font that still fits the text on the one screen the page shows
        box = text_box(self.app.device.is_portrait)
        pages: list[str] = []
        for font in _AUTO_FONTS:
            pages = fit_text(text, font, box)
            if len(pages) <= 1:
                break
        self._font = font
        if len(pages) > 1:
            self.log(
                "info page: the text is longer than the page's area at the smallest "
                "font, so it is cut after the first screen. Shorten it, or give the "
                "rest its own info panel.",
                level="WARNING",
            )
        return PageContent(text=pages[0] if pages else text)

    # display

    @property
    def picture_rect(self) -> Rect:
        """The rectangle of the info page's picture area on this display."""
        return picture_rect(self.app.device.is_portrait)

    def _show_content(self) -> None:
        """Put the panel's content on the display."""
        with self.rec_cmd:
            if not self._content.text and not self._content.is_picture:
                self._show_text(self.translate("Nothing to show"))
            elif self._content.is_picture:
                self._show_picture(self._content.picture)
            else:
                self._show_text(self._content.text)

    def _show_text(self, text: str) -> None:
        """Show the panel's text; the text widget covers the picture area.

        A picture still on its way belongs to content that is no longer shown: the
        token drops it, so a slow fetch cannot paint over the text.
        """
        self._picture_token += 1
        self._picture_url = ""
        self._picture_shown = False
        self.set_component_text(self.COMPONENTS.text_area, text)
        self.show_component(self.COMPONENTS.text_area)

    def _show_picture(self, url: str) -> None:
        """Show the panel's picture, or its name until the picture is on the display."""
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
        """Paint the picture the hub prepared, once it is still this panel's."""
        if token != self._picture_token:
            # other content, another panel or a closed page took its place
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

    # callback

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        """Handle a press on one of the panel's shortcut buttons."""
        if not self.callback_entity_bar(fnc_id, fnc_name):
            self.log(f"{fnc_id}, {fnc_name}")

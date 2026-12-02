"""Setup and teardown shared by the clock, clocktwo and weather pages."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

from ..mapping.background import BACKGROUNDS, background_variant
from ..mapping.descriptor import PageOption, _
from ..utils.text import TextBox, fit_line

LIGHT_BACKGROUND_TEXT_COLOR = 10565  # RGB565 #282828
BACKGROUND_CHOICES = [
    ("dark", _("Dark Color")),
    ("light", _("Light Color")),
    ("modern", _("Modern")),
    ("cool_glow", _("Cool Glow")),
    ("warm_glow", _("Warm Glow")),
    ("dusk", _("Dusk")),
    ("spring", _("Spring")),
    ("summer", _("Summer")),
    ("autumn", _("Autumn")),
    ("winter", _("Winter")),
    ("dog_1", _("Dog 1")),
    ("dog_2", _("Dog 2")),
    ("cat", _("Cat")),
]


class LineBox(NamedTuple):
    """A page's reading line: the font it draws in and its widget box, per orientation."""

    fonts: dict[str, int]
    boxes: dict[str, TextBox]


def background_option() -> PageOption:
    """Return the shared background selector used by the clock-style pages."""
    return PageOption(
        key="background",
        kind="select",
        default="dark",
        allow_template=True,
        label=_("Background"),
        description=_("Choose the picture the panel is drawn on."),
        choices=BACKGROUND_CHOICES.copy(),
        section=_("Appearance"),
    )


def entry_option(key: str, label: str, description: str) -> PageOption:
    """One of the two reading lines a clock-style page offers: ``key`` holds its entries.

    A line shows two places, each drawn as its entry's icon, name and value, so a place
    left empty takes no room and the entries after it stay where they are.
    """
    return PageOption(
        key=key,
        kind="item_list",
        max_items=2,
        slots=2,
        label=label,
        description=description,
        section=_("Items"),
    )


def background_choice(page: Any, panel: HAUIPanel) -> str:
    """Resolve the panel's background picture.

    Unknown values fall back to the theme's fill, so the display never keeps
    the previous panel's picture.
    """
    background = page.render_template(page.option(panel, "background"), False)
    if background in BACKGROUNDS:
        return background
    page.log(f"Background {background!r} is not a picture; using the theme's fill", level="WARNING")
    return panel.theme.background_variant()


def set_background_mode(page: Any, panel: HAUIPanel) -> None:
    """Resolve the contrast palette paired with the page's background picture."""
    page._background_variant = background_variant(background_choice(page, panel))
    page._light_background = page._background_variant == "light"


def readable_foreground_color(
    color: int,
    light: bool,
    text_color: int = LIGHT_BACKGROUND_TEXT_COLOR,
) -> int:
    """Replace pure white foregrounds on a light background with its palette's text colour."""
    if light and color == 65535:
        return text_color
    return color


def orientation(page: Any) -> str:
    """The display model a page draws on, as the HMIs name theirs."""
    return "portrait" if page.app.device.is_portrait else "landscape"


def fitted_line(page: Any, line: LineBox, *candidates: str) -> str:
    """The first of *candidates* the page's line shows whole.

    The clock and the weather page draw their entries in the same widgets, so both declare
    them as a ``LineBox`` (font plus box per orientation) and offer the forms they would
    like, widest first; a form too wide for the display is cut and ends in ``..``
    (``fit_line``).
    """
    texts = [text for text in candidates if text]
    if not texts:
        return ""
    model = orientation(page)
    return fit_line(texts, line.fonts[model], line.boxes[model])


def info_entry(item: HAUIItem, *, with_name: bool = True) -> str:
    """One entry as a reading line shows it.

    The name is what tells the icon and the value apart, so without one the icon and the
    value sit together, as a temperature entry draws them (``21°C``).

    Args:
        item: The entry the panel offers for that place.
        with_name: Draw the entry's name between its icon and its value.
    """
    icon = item.get_icon()
    name = item.get_name() if with_name else ""
    value = item.get_value()
    head = f"{icon}{name}"
    return f"{head} {value}" if name and value else f"{head}{value}"


def entry_line(page: Any, line: LineBox, items: list[HAUIItem], lead: str = "") -> str:
    """A reading line: the optional *lead* text, then the panel's entries.

    Each entry is drawn as its icon, the selected entry's name and its value, so the line
    says what a reading belongs to; the name is the one set on the entry, else the
    entity's own. What does not fit gives way in the order it matters: the names first, so
    a narrow line shows the readings unnamed rather than dropping one, and only the
    unnamed form is ever cut.

    Args:
        page: The page drawing the line.
        line: The ``LineBox`` of the widget that draws it.
        items: The panel's entries; a ``skip`` place stays empty.
        lead: Text the line opens with, the date on the date line.
    """
    entries = [item for item in items if not item.is_skip()]
    parts = [lead] if lead else []
    named = "  ".join([*parts, *(info_entry(item) for item in entries)])
    bare = "  ".join([*parts, *(info_entry(item, with_name=False) for item in entries)])
    return fitted_line(page, line, named, bare)


def date_line(page: Any, text: str, card_box: CardBox, items: list[HAUIItem]) -> str:
    """The date line: the card's own line, then the panel's date entries.

    The widget and its font are the ones the cycle cards draw the date in
    (``CARD_BOXES``), so the date and the entries share one fitted line.

    Args:
        page: The page drawing the line.
        text: What the cycle card puts under its big text, the date on the time card.
        card_box: The date widget's ``CardBox``.
        items: The panel's date entries, drawn after the text.
    """
    line = LineBox({orientation(page): card_box.font}, {orientation(page): card_box.box})
    return entry_line(page, line, items, lead=text)


if TYPE_CHECKING:
    from ..abstract.haui_item import HAUIItem
    from ..abstract.haui_panel import HAUIPanel
    from ..abstract.mixins.cycle_cards_mixin import CardBox


def background_picture_id(page: Any, panel: HAUIPanel) -> int:
    """Return the picture the page shows as its background."""
    return BACKGROUNDS[background_choice(page, panel)]


def background_commands(page: Any, panel: HAUIPanel) -> list[str]:
    """Set the system picture id first, before the target page's Preinitialize reads it."""
    return [f"system.vBackground.val={background_picture_id(page, panel)}"]


def subscribe_ticks(page: Any, *, with_date: bool = True) -> None:
    """Subscribes to the shared device-wide minute tick (and hour tick for the date)."""
    page.app.subscribe_tick("minute", page.callback_update_time)
    if with_date:
        page.app.subscribe_tick("hour", page.callback_update_date)


def release_ticks(page: Any, *, with_date: bool = True) -> None:
    """Undoes ``subscribe_ticks`` and unregisters the page from the shared notification blinker."""
    page.app.unsubscribe_tick("minute", page.callback_update_time)
    if with_date:
        page.app.unsubscribe_tick("hour", page.callback_update_date)
    page.app.controller["notification"].clear_blinker_callback()

"""Setup and teardown shared by the clock, clocktwo and weather pages."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

from ..mapping.background import BACKGROUNDS, background_variant
from ..mapping.descriptor import PageOption, _
from ..utils.text import TextBox, fit_line
from ..utils.value import format_reading

LIGHT_BACKGROUND_TEXT_COLOR = 10565  # RGB565 #282828
BACKGROUND_CHOICES = [
    ("dark", _("Dark Color")),
    ("light", _("Light Color")),
    ("modern", _("Modern")),
    ("cool_glow", _("Cool Glow")),
    ("warm_glow", _("Warm Glow")),
    ("dusk", _("Dusk")),
    ("spring", _("Spring")),
    ("spring_night", _("Spring Night")),
    ("summer", _("Summer")),
    ("summer_night", _("Summer Night")),
    ("autumn", _("Autumn")),
    ("autumn_night", _("Autumn Night")),
    ("winter", _("Winter")),
    ("winter_night", _("Winter Night")),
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


def entry_option(key: str, heading: str, description: str) -> PageOption:
    """One of the reading lines a clock-style page offers: ``key`` holds its entries.

    ``heading`` is the editor section the line gets to itself, so its two entries are not
    listed among the panel's other item lists.
    A line shows two places, each drawn as its entry's icon and value (``21°C``), so a
    place left empty takes no room.
    """
    return PageOption(
        key=key,
        kind="item_list",
        max_items=2,
        slots=2,
        description=description,
        section=heading,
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


def info_entry(item: HAUIItem) -> str:
    """One entry as a reading line draws it: its icon and its value (``21°C``).

    Args:
        item: The entry the panel offers for that place.
    """
    return f"{item.get_icon()}{format_reading(item.get_value(), item.get_reading_unit())}"


def entry_line(
    page: Any, line: LineBox, items: list[HAUIItem], trail: str = "", *, upper: bool = False
) -> str:
    """A reading line: the panel's entries, then the optional *trail* text.

    Each entry is drawn as its icon and its value, two spaces apart, so a line reads as
    ``21°C  45%`` without a name to keep short: what does not fit is cut and ends in
    ``..``.

    Args:
        page: The page drawing the line.
        line: The ``LineBox`` of the widget that draws it.
        items: The panel's entries; a ``skip`` place draws nothing.
        trail: Text the line ends with, the date on the date line.
        upper: Draw the line in capitals, for the widget paired with the big time.
    """
    parts = [entry for entry in (info_entry(item) for item in items if not item.is_skip()) if entry]
    if trail:
        parts.append(trail)
    text = "  ".join(parts)
    # The fitting runs on the capitals that are drawn: they are the wider form.
    return fitted_line(page, line, text.upper() if upper else text)


def date_line(page: Any, text: str, card_box: CardBox, items: list[HAUIItem]) -> str:
    """The date line: the panel's date entries, then the card's own line.

    The widget and its font are the ones the cycle cards draw the date in
    (``CARD_BOXES``), so the entries and the date share one fitted line.

    The line is drawn in capitals only, date and entries alike: its box overlaps the
    big time widget's, so a lowercase letter's descender would be drawn into the time.

    Args:
        page: The page drawing the line.
        text: What the cycle card puts under its big text, the date on the time card.
        card_box: The date widget's ``CardBox``.
        items: The panel's date entries, drawn before the date.
    """
    line = LineBox({orientation(page): card_box.font}, {orientation(page): card_box.box})
    return entry_line(page, line, items, trail=text, upper=True)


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

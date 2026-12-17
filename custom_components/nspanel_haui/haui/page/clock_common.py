"""Setup and teardown shared by the clock, clocktwo and weather pages."""

from __future__ import annotations

from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

from ..mapping.background import (
    BACKGROUNDS,
    SEASONAL_BACKGROUND,
    background_variant,
    season,
    seasonal_picture,
)
from ..mapping.descriptor import PageOption, _
from ..utils.text import TextBox, fit_line
from ..utils.value import format_reading

LIGHT_BACKGROUND_TEXT_COLOR = 10565  # RGB565 #282828
#: Home Assistant's sun entity, and the state that means the sun is up.  Only a
#: seasonal background reads it, and only where no sunrise or sunset exists.
SUN_ENTITY = "sun.sun"
SUN_ABOVE_HORIZON = "above_horizon"
#: The value of a seasonal selector that follows the calendar or the sun rather than
#: naming one; with both selectors on it, the panel draws the season it is in by day
#: and by night.
AUTO = "auto"
BACKGROUND_CHOICES = [
    ("dark", _("Dark Color")),
    ("light", _("Light Color")),
    ("modern", _("Modern")),
    ("cool_glow", _("Cool Glow")),
    ("warm_glow", _("Warm Glow")),
    ("dusk", _("Dusk")),
    ("dog_1", _("Dog 1")),
    ("dog_2", _("Dog 2")),
    ("cat", _("Cat")),
    (SEASONAL_BACKGROUND, _("Seasonal")),
]
#: The season a seasonal background is pinned to, or **Auto** for the calendar's.
SEASON_CHOICES = [
    (AUTO, _("Auto")),
    ("spring", _("Spring")),
    ("summer", _("Summer")),
    ("autumn", _("Autumn")),
    ("winter", _("Winter")),
]
#: The half of the day a seasonal background is pinned to, or **Auto** for the sun's.
DAY_NIGHT_CHOICES = [
    (AUTO, _("Auto")),
    ("day", _("Day")),
    ("night", _("Night")),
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


def background_season_option() -> PageOption:
    """Return the season selector that narrows a **Seasonal** background."""
    return PageOption(
        key="background_season",
        kind="select",
        default=AUTO,
        label=_("Season"),
        description=_(
            "Which season's pictures a seasonal background draws. Auto follows the month."
        ),
        choices=SEASON_CHOICES.copy(),
        section=_("Appearance"),
        show_if={"background": (SEASONAL_BACKGROUND,)},
    )


def background_day_night_option() -> PageOption:
    """Return the day/night selector that narrows a **Seasonal** background."""
    return PageOption(
        key="background_day_night",
        kind="select",
        default=AUTO,
        label=_("Day or night"),
        description=_(
            "Which half of the day a seasonal background draws. Auto follows sunrise and sunset."
        ),
        choices=DAY_NIGHT_CHOICES.copy(),
        section=_("Appearance"),
        show_if={"background": (SEASONAL_BACKGROUND,)},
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


def rendered_background(page: Any, panel: HAUIPanel) -> str:
    """The panel's **Background** as it resolves: the template's value, or the name."""
    return page.render_template(page.option(panel, "background"), False)


def background_choice(page: Any, panel: HAUIPanel) -> str:
    """Resolve the panel's background picture.

    A **Seasonal** background resolves to the day or night scene of the season the
    panel is in (``seasonal_choice``).  Unknown values fall back to the theme's fill,
    so the display never keeps the previous panel's picture.
    """
    return resolve_background(page, panel, rendered_background(page, panel))


def resolve_background(page: Any, panel: HAUIPanel, background: str) -> str:
    """The picture a resolved **Background** value names, ``seasonal`` included."""
    if background == SEASONAL_BACKGROUND:
        return seasonal_choice(page, panel)
    if background in BACKGROUNDS:
        return background
    page.log(f"Background {background!r} is not a picture; using the theme's fill", level="WARNING")
    return panel.theme.background_variant()


def seasonal_choice(page: Any, panel: HAUIPanel) -> str:
    """The season's day or night picture, as the panel's two selectors narrow it.

    **Auto** follows the calendar: the season comes from the panel's month and the half
    of the world Home Assistant is configured for, and day is the time between today's
    sunrise and sunset, which the hub calculates without needing an entity.  Where the
    sun does not cross the horizon (a polar day or night), the ``sun`` entity's own
    state answers instead.
    """
    now = page.app.now()
    name = seasonal_setting(page, panel, "background_season", SEASON_CHOICES)
    if name == AUTO:
        name = season(now.month, southern=page.app.get_latitude() < 0)
    day_night = seasonal_setting(page, panel, "background_day_night", DAY_NIGHT_CHOICES)
    if day_night == AUTO:
        day = is_daytime(page, now)
    else:
        day = day_night == "day"
    return seasonal_picture(name, day=day)


def seasonal_setting(page: Any, panel: HAUIPanel, key: str, choices: list[tuple[str, str]]) -> str:
    """One of a seasonal background's selectors, or **Auto** for a value none of them name.

    The hub refuses to save such a value, so only a hand-written config carries one; the
    warning says which, and the panel draws the calendar's picture rather than nothing.
    """
    value = page.option(panel, key)
    if value in dict(choices):
        return value
    page.log(f"{key} {value!r} is not one of its choices; following the calendar", level="WARNING")
    return AUTO


def is_daytime(page: Any, now: datetime) -> bool:
    """Whether *now* sits between today's sunrise and sunset."""
    sunrise, sunset = sun_times(page, now)
    if sunrise is not None and sunset is not None:
        return sunrise <= now < sunset
    return sun_above_horizon(page)


def sun_times(page: Any, now: datetime) -> tuple[datetime | None, datetime | None]:
    """Today's sunrise and sunset on the panel's own clock.

    Either is ``None`` where the sun does not cross the horizon that day.  Both are the
    same for the whole day, and a panel on a seasonal background asks once a minute, so
    the day's answer is kept until the date changes rather than calculated again.
    """
    today = now.date()
    if page._sun_times is not None and page._sun_times[0] == today:
        return page._sun_times[1], page._sun_times[2]
    sunrise = page.app.get_sun_time("sunrise", today)
    sunset = page.app.get_sun_time("sunset", today)
    page._sun_times = (today, sunrise, sunset)
    return sunrise, sunset


def sun_above_horizon(page: Any) -> bool:
    """Whether Home Assistant's sun entity reports the sun up.

    A panel without that entity keeps the day scene; the warning names the reason once.
    """
    if page.app.item_exists(SUN_ENTITY):
        return page.app.get_item(SUN_ENTITY).get_state() == SUN_ABOVE_HORIZON
    page.app.warn_missing_entity(SUN_ENTITY, "the day and night scenes of a seasonal background")
    return True


def set_background_mode(page: Any, panel: HAUIPanel) -> None:
    """Resolve the contrast palette paired with the page's background picture.

    A **Seasonal** background starts following the calendar here, so the page shows
    itself again when the picture it resolves changes.  A season or a half of the day
    the panel pins never changes, so pinning both arms nothing.
    """
    background = rendered_background(page, panel)
    choice = resolve_background(page, panel, background)
    page._background_variant = background_variant(choice)
    page._light_background = page._background_variant == "light"
    page._background_picture = choice
    if background == SEASONAL_BACKGROUND and seasonal_follows(page, panel):
        watch_seasonal_background(page)


def seasonal_follows(page: Any, panel: HAUIPanel) -> bool:
    """Whether a seasonal background may resolve to another picture later on."""
    return AUTO in (
        page.option(panel, "background_season"),
        page.option(panel, "background_day_night"),
    )


def watch_seasonal_background(page: Any) -> None:
    """Follow the season and the sun for as long as the page is shown."""
    if page._background_tick is None:
        page._background_tick = partial(check_seasonal_background, page)
        page.app.subscribe_tick("minute", page._background_tick)


def check_seasonal_background(page: Any, _cb_args: dict[str, Any] | None = None) -> None:
    """Show the page again when the season or the sun changes its picture.

    Only a page on screen is shown again; one that is not shown resolves its picture
    the next time it opens anyway.
    """
    panel = page.panel
    navigation = page.app.controller.get("navigation")
    if panel is None or navigation is None or navigation.page is not page:
        return
    if background_choice(page, panel) == page._background_picture:
        return
    page.log("Seasonal background changed; showing the page again", level="DEBUG")
    navigation.open_panel(panel.id, force=True)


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
    if page._background_tick is not None:
        page.app.unsubscribe_tick("minute", page._background_tick)
        page._background_tick = None
    page.app.controller["notification"].clear_blinker_callback()

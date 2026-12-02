"""Date and time strings for the display: one renderer, one language.

Every date and every time a panel draws comes from here.  A pattern is a
strftime pattern; only the name directives (``%A %a %B %b``) are resolved
through `locale_data`, so month and day names follow the device language
(Polish and Slovak genitive months included) while the rest keeps plain strftime
semantics - one mechanism, one hint text, one validator.
"""

from __future__ import annotations

import datetime
import zoneinfo

from .locale_data import get_day_name, get_month_name

# The directives that name a weekday or a month; they are filled in from
# `locale_data` instead of strftime's process locale.
_NAME_DIRECTIVES = frozenset("AaBb")


def now(timezone: str) -> datetime.datetime:
    """The current time in *timezone*.

    Args:
        timezone: IANA timezone string, always Home Assistant's
            (`app.get_timezone()`): the host clock must never reach a display
            string.

    Returns:
        datetime.datetime: The current datetime in that timezone.
    """
    return datetime.datetime.now(tz=zoneinfo.ZoneInfo(timezone))


def _name(value: datetime.date, directive: str, locale: str) -> str:
    """The weekday or month name a name directive asks for."""
    if directive == "A":
        return get_day_name(locale, value.weekday())
    if directive == "a":
        return get_day_name(locale, value.weekday(), abbreviated=True)
    if directive == "B":
        return get_month_name(locale, value.month)
    return get_month_name(locale, value.month, abbreviated=True)


def _expand_names(pattern: str, value: datetime.date, locale: str) -> str:
    """*pattern* with its name directives filled in.

    Every other directive - padding flags and `%%` included - is copied through
    untouched, so `strftime` still decides what it means.
    """
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char != "%" or index + 1 == len(pattern):
            parts.append(char)
            index += 1
            continue
        directive = pattern[index + 1]
        if directive in _NAME_DIRECTIVES:
            parts.append(_name(value, directive, locale))
        else:
            # Consumed as a pair, so the second character of "%%" or of a
            # padding flag is never read as a directive of its own.
            parts.append(pattern[index : index + 2])
        index += 2
    return "".join(parts)


def format_date(value: datetime.date, pattern: str, locale: str) -> str:
    """A date in a strftime pattern, with the names of *locale*.

    Args:
        value: The date to draw.
        pattern: strftime pattern, e.g. `%d.%m.%Y`.
        locale: Locale of the day and month names, e.g. `de_DE`.

    Returns:
        str: The formatted date.
    """
    return value.strftime(_expand_names(pattern, value, locale))


def format_time(value: datetime.datetime | datetime.time, pattern: str) -> str:
    """A time in a strftime pattern; a time carries no language of its own."""
    return value.strftime(pattern)


def format_datetime(
    value: datetime.datetime, date_pattern: str, time_pattern: str, locale: str
) -> str:
    """A date followed by its time, each in its own pattern."""
    return f"{format_date(value, date_pattern, locale)} {format_time(value, time_pattern)}"


def _parse_iso(state: str) -> datetime.date | datetime.time | None:
    """A date, a time or a date and time in ISO 8601, as Home Assistant states hold them."""
    try:
        return datetime.date.fromisoformat(state)
    except ValueError:
        pass
    try:
        return datetime.time.fromisoformat(state)
    except ValueError:
        pass
    try:
        return datetime.datetime.fromisoformat(state)
    except ValueError:
        return None


def format_state_datetime(
    state: str,
    time_pattern: str,
    date_pattern: str,
    locale: str,
    timezone: str,
) -> str | None:
    """An entity state holding a date, a time or both, in the device's formats.

    A date and time is shown as the date followed by the time; one with a UTC
    offset (a timestamp) is first moved to Home Assistant's time zone.

    Args:
        state (str): entity state, e.g. "2026-11-14T09:30:00+00:00"
        time_pattern (str): strftime time pattern
        date_pattern (str): strftime date pattern
        locale (str): locale of the day and month names
        timezone (str): IANA time zone of Home Assistant

    Returns:
        str | None: The formatted state, None when it is no date or time
            (unknown, unavailable).
    """
    value = _parse_iso(state)
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        if value.tzinfo is not None:
            value = value.astimezone(zoneinfo.ZoneInfo(timezone))
        return format_datetime(value, date_pattern, time_pattern, locale)
    if isinstance(value, datetime.date):
        return format_date(value, date_pattern, locale)
    return format_time(value, time_pattern)

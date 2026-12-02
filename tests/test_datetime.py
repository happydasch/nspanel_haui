"""The one date and time renderer: name directives and patterns."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from custom_components.nspanel_haui.haui.utils.datetime import (
    format_date,
    format_datetime,
    format_state_datetime,
    format_time,
    now,
)

THURSDAY = date(2026, 11, 12)


def test_the_name_directives_follow_the_locale():
    """%A %a %B %b are the device language's names, not the process locale's."""
    assert format_date(THURSDAY, "%A, %d. %B %Y", "de_DE") == "Donnerstag, 12. November 2026"
    assert format_date(THURSDAY, "%a %d %b", "de_DE") == "Do. 12 Nov."
    assert format_date(THURSDAY, "%A %B", "sk_SK") == "štvrtok novembra"
    assert format_date(THURSDAY, "%A %B", "en_US") == "Thursday November"


def test_an_escaped_percent_stays_a_literal_percent():
    """%%A is a percent sign followed by the letter A, not a weekday."""
    assert format_date(THURSDAY, "%%A", "en_US") == "%A"


def test_every_other_directive_keeps_plain_strftime_semantics():
    """Padding flags, numbers and literals are strftime's business, not ours."""
    assert format_date(THURSDAY, "%d.%m.%Y", "de_DE") == "12.11.2026"
    assert format_date(date(2026, 1, 5), "%-d.%-m.", "de_DE") == "5.1."
    assert format_date(THURSDAY, "%j", "en_US") == "316"


def test_a_time_carries_no_language_of_its_own():
    value = datetime(2026, 11, 12, 14, 30)

    assert format_time(value, "%H:%M") == "14:30"
    assert format_time(value, "%I:%M %p") == "02:30 PM"


def test_a_datetime_is_the_date_then_its_time():
    value = datetime(2026, 11, 12, 14, 30)

    assert format_datetime(value, "%d.%m.", "%H:%M", "de_DE") == "12.11. 14:30"


def test_now_reads_the_timezone_it_is_given():
    """Home Assistant's zone, never the host clock, decides what a panel shows."""
    assert now("Europe/Berlin").tzinfo is not None
    assert now("UTC").utcoffset().total_seconds() == 0


# entity states

_US_STATE = {"time_pattern": "%I:%M %p", "date_pattern": "%m/%d/%Y", "locale": "en_US"}
_BERLIN = "Europe/Berlin"


def _state(state: str) -> str | None:
    return format_state_datetime(state, timezone=_BERLIN, **_US_STATE)


def test_a_timestamp_moves_to_the_home_assistant_time_zone():
    assert _state("2026-11-14T09:30:00+00:00") == "11/14/2026 10:30 AM"


def test_a_date_state_shows_the_date_only():
    assert _state("2026-11-14") == "11/14/2026"


def test_a_time_state_shows_the_time_only():
    assert _state("09:30:00") == "09:30 AM"


def test_a_state_without_a_date_or_time_is_not_formatted():
    for state in ("unknown", "unavailable", "on", "", "21.4"):
        assert _state(state) is None, state


@pytest.mark.parametrize("state", ["2026-11-14T09:30:00", "2026-11-14 09:30:00"])
def test_a_naive_datetime_is_drawn_as_it_stands(state):
    assert _state(state) == "11/14/2026 09:30 AM"


def test_a_time_of_day_keeps_seconds_when_the_pattern_asks_for_them():
    assert format_time(time(9, 30, 15), "%H:%M:%S") == "09:30:15"


def test_the_offset_of_a_timestamp_is_kept_until_it_reaches_the_zone():
    """A timestamp stored in UTC is shown in Home Assistant's zone, not UTC."""
    utc = datetime(2026, 11, 14, 23, 30, tzinfo=UTC)

    assert format_datetime(utc.astimezone(now(_BERLIN).tzinfo), "%d.%m.", "%H:%M", "de_DE") == (
        "15.11. 00:30"
    )

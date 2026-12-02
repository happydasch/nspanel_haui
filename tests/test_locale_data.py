"""The date pattern a locale suggests, and the retired layout names."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.nspanel_haui.haui.device_config import LOCALE_OPTIONS
from custom_components.nspanel_haui.haui.utils.datetime import format_date
from custom_components.nspanel_haui.haui.utils.locale_data import (
    DEFAULT_TIME_FORMAT,
    date_default,
)

THURSDAY = date(2026, 11, 12)
LOCALES = [locale for locale, _label in LOCALE_OPTIONS]


@pytest.mark.parametrize("locale", LOCALES)
def test_every_locale_suggests_a_date(locale):
    """A panel left at Default still draws a date."""
    pattern = date_default(locale)

    assert pattern.strip()
    assert "%A" in pattern, locale


def test_the_default_dates_are_each_languages_own_order():
    """One date per language: the weekday, the day, the month and the year."""
    assert format_date(THURSDAY, date_default("de_DE"), "de_DE") == (
        "Donnerstag, 12. November 2026"
    )
    assert format_date(THURSDAY, date_default("en_US"), "en_US") == ("Thursday, November 12, 2026")
    assert format_date(THURSDAY, date_default("sk_SK"), "sk_SK") == ("štvrtok 12. novembra 2026")


def test_a_language_this_build_does_not_know_raises():
    """A broken locale names itself instead of quietly drawing another language."""
    with pytest.raises(KeyError, match="xx_XX"):
        date_default("xx_XX")


def test_the_clock_is_twenty_four_hour_unless_the_panel_says_otherwise():
    """Default is the previous clock, so no language starts a 12-hour clock."""
    assert DEFAULT_TIME_FORMAT == "%H:%M"

"""The date pattern a locale suggests."""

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
# The languages whose own date spells the month out.
MONTH_NAME_LOCALES = {"hu_HU"}


@pytest.mark.parametrize("locale", LOCALES)
def test_every_locale_suggests_a_date(locale):
    """A panel left at Default still draws a date, in numbers or with the month's name."""
    pattern = date_default(locale)
    rendered = format_date(THURSDAY, pattern, locale)

    assert pattern.strip()
    assert any(char.isalpha() for char in rendered) == (locale in MONTH_NAME_LOCALES), rendered
    assert "2026" in rendered


def test_the_default_dates_are_each_languages_own_order():
    """One date per language: English leads with the month, Hungarian with the year, the rest with the day."""
    assert format_date(THURSDAY, date_default("de_DE"), "de_DE") == "12.11.2026"
    assert format_date(THURSDAY, date_default("en_US"), "en_US") == "11/12/2026"
    assert format_date(THURSDAY, date_default("sk_SK"), "sk_SK") == "12.11.2026"
    assert format_date(THURSDAY, date_default("hu_HU"), "hu_HU") == "2026. november 12."


def test_a_language_this_build_does_not_know_raises():
    """A broken locale names itself instead of quietly drawing another language."""
    with pytest.raises(KeyError, match="xx_XX"):
        date_default("xx_XX")


def test_the_clock_is_twenty_four_hour_unless_the_panel_says_otherwise():
    """Default is the previous clock, so no language starts a 12-hour clock."""
    assert DEFAULT_TIME_FORMAT == "%H:%M"

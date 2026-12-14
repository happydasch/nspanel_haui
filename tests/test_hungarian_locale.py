"""Hungarian catalogs must load without English fallback or broken placeholders."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

from custom_components.nspanel_haui.haui.utils.datetime import format_date
from custom_components.nspanel_haui.haui.utils.locale_data import (
    date_default,
    get_day_name,
    get_month_name,
)
from custom_components.nspanel_haui.haui.utils.text import (
    get_state_translation,
    get_translation,
    has_glyphs,
)

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "nspanel_haui"


def _leaves(value, path=()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, (*path, key))
    else:
        yield path, value


@pytest.mark.parametrize("directory", ["haui/locale", "translations"])
def test_hungarian_catalog_matches_english_keys_and_placeholders(directory):
    english = dict(_leaves(json.loads((ROOT / directory / "en.json").read_text())))
    hungarian = dict(_leaves(json.loads((ROOT / directory / "hu.json").read_text())))
    assert hungarian.keys() == english.keys()
    for path, source in english.items():
        translated = hungarian[path]
        assert isinstance(translated, str) and translated.strip(), path
        assert sorted(re.findall(r"\{[^{}]*\}", translated)) == sorted(
            re.findall(r"\{[^{}]*\}", source)
        ), path


@pytest.mark.parametrize("locale", ["hu", "hu_HU", "hu-HU", "HU-hu"])
def test_hungarian_language_variants_load_the_catalog(locale):
    assert get_translation("Settings", locale) == "Beállítások"
    assert get_state_translation("weather", "snowy-rainy", locale) == "Havas eső"
    assert get_state_translation("climate", "dry", locale) == "Párátlanítás"


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 11, 12), "2026. november 12."),
        (date(2026, 3, 5), "2026. március 5."),
        (date(2026, 9, 30), "2026. szeptember 30."),
    ],
)
def test_hungarian_default_date_puts_the_year_first_without_a_padded_day(day, expected):
    assert format_date(day, date_default("hu_HU"), "hu_HU") == expected


def test_hungarian_dates_use_local_names():
    day = date(2026, 11, 12)
    assert format_date(day, "%Y. %B %-d., %A", "hu_HU") == "2026. november 12., csütörtök"
    assert format_date(day, "%Y. %m. %d.", "hu_HU") == "2026. 11. 12."
    assert format_date(day, "%Y. %b %-d.", "hu_HU") == "2026. nov. 12."
    assert get_day_name("hu_HU", 2, abbreviated=True) == "Sze"
    assert get_day_name("hu_HU", 6) == "vasárnap"
    assert get_month_name("hu_HU", 1) == "január"


@pytest.mark.parametrize("font", range(5))
def test_display_text_fonts_support_hungarian_alphabet(font):
    assert has_glyphs("áéíóöőúüűÁÉÍÓÖŐÚÜŰ", font)

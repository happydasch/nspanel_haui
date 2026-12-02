"""Tests for the value buttons' helpers: the slots a panel's row has.

The same cases run through the editor's mirror
(``tests/frontend/preset-values.test.mjs``), so a slot carries the same number
in the panel editor as on the display.
"""

import pytest

from custom_components.nspanel_haui.haui.abstract.mixins.preset_buttons_mixin import (
    PRESET_COUNT,
    fill,
    parse_preset_count,
    parse_presets,
    slots_in_use,
    spread,
)


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (5, [0, 1, 2, 3, 4]),
        # three buttons are the column's top, middle and bottom, not its top three
        (3, [0, 2, 4]),
        (2, [0, 4]),
        (4, [0, 1, 3, 4]),
        # a single button sits in the middle, as its one value does in the range
        (1, [2]),
        (0, []),
    ],
)
def test_slots_in_use_spreads_a_row_over_the_column(count, expected):
    assert slots_in_use(count) == expected


@pytest.mark.parametrize(
    ("low", "high", "count", "expected"),
    [
        (0, 100, 5, [0, 25, 50, 75, 100]),
        # a row may run downward, as a cover's does beside its slider
        (100, 0, 5, [100, 75, 50, 25, 0]),
        (0, 100, 4, [0, 33, 67, 100]),
        (0, 100, 3, [0, 50, 100]),
        # a single button is a step in the middle, not a reset to the bottom
        (25, 100, 1, [62]),
        # the even spread rounds to even on a tie, as the display does
        (25, 100, 5, [25, 44, 62, 81, 100]),
        (2000, 6500, 5, [2000, 3125, 4250, 5375, 6500]),
        (0, 100, 0, []),
    ],
)
def test_spread(low, high, count, expected):
    assert spread(low, high, count) == expected


@pytest.mark.parametrize(
    ("overrides", "count", "low", "high", "expected"),
    [
        ([], 5, 0, 100, [0, 25, 50, 75, 100]),
        # a descending row keeps its own values where the panel set them
        ([], 3, 100, 0, [100, 50, 0]),
        ([90], 3, 100, 0, [90, 50, 0]),
        ([10, 90], 3, 0, 100, [10, 90, 100]),
        # a hole keeps its place, so the slot below it keeps its own value
        ([10, None, 80], 3, 0, 100, [10, 50, 80]),
        ([10, 20, 30], 2, 0, 100, [10, 20]),
        # without a range only the panel's own values make a button
        ([10], 3, None, None, [10]),
        ([None], 1, None, None, []),
        ([], 0, 0, 100, []),
    ],
)
def test_fill(overrides, count, low, high, expected):
    assert fill(overrides, count, low=low, high=high) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("", 0), (None, 0), ("1", 1), ("3", 3), (5, 5), ("0", 0)],
)
def test_parse_preset_count(raw, expected):
    assert parse_preset_count(raw, page="test") == expected


def test_a_count_outside_the_row_falls_back_to_the_whole_row():
    logged = []

    assert parse_preset_count("9", page="test", log=logged.append) == PRESET_COUNT
    assert parse_preset_count("two", page="test", log=logged.append) == PRESET_COUNT
    assert len(logged) == 2


def test_parse_presets_keeps_holes_and_drops_unusable_values():
    logged = []

    assert parse_presets(
        [10, None, 120, "x", "40"], low=0, high=100, page="test", key="p", log=logged.append
    ) == [10, None, 40]
    assert len(logged) == 2

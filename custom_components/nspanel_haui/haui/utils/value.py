from __future__ import annotations

from math import isfinite
from typing import Any


def scale(val: float, src: tuple | list, dst: tuple | list) -> float:
    """Scale the value

    Scale the given value from the scale of src
    to the scale of dst.

    Args:
        val (int): Value to scale
        src (list): List containing src min max values
        dst (list): List containing src min max values

    Returns:
        int: The scaled value
    """
    return ((val - src[0]) / (src[1] - src[0])) * (dst[1] - dst[0]) + dst[0]


def format_reading(value: Any, unit: Any) -> str:
    """A value with the unit it is measured in, spaced the way the display expects.

    Degrees and percent hang on the number (``21°C``, ``48%``); every other unit takes a
    space (``1013 hPa``). A reading without a unit is its value alone.

    Args:
        value: The reading, already as text.
        unit: The unit its entity reports, empty when it has none.

    Returns:
        str: The reading as it is drawn.
    """
    text = "" if value is None else str(value)
    unit = "" if unit is None else str(unit)
    if not text or not unit:
        return text
    separator = "" if unit.startswith("°") or unit == "%" else " "
    return f"{text}{separator}{unit}"


def round_reading(value: Any, precision: int | None) -> str:
    """A numeric reading rounded to *precision* decimals, any other text as it is.

    Home Assistant draws a sensor rounded to its display precision, so ``25.25554847``
    with one decimal is ``25.3`` there; the panel rounds the same way, which also turns
    ``-0.0`` into ``0.0``. A reading that is not a number (``on``, a date) and a missing
    precision are left alone.

    Args:
        value: The reading as text.
        precision: Decimals to draw it with, None to draw it as it is.

    Returns:
        str: The reading as it is drawn.
    """
    text = "" if value is None else str(value)
    if precision is None or not text:
        return text
    try:
        number = float(text)
    except ValueError:
        return text
    if not isfinite(number):
        return text
    return f"{number:z.{precision}f}"


def format_number(value: Any) -> str:
    """Text for a numeric attribute, a whole float without its trailing ".0".

    Integrations report the same reading as ``1012`` or ``1012.0``; the editor
    preview receives both as the JavaScript number ``1012``, so the panel
    prints both that way too.

    Args:
        value: Attribute value to print

    Returns:
        str: The value as text
    """
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# States Home Assistant reports for an entity that has no value yet: ``unknown``
# before its integration published one, ``unavailable`` while it cannot reach it.
UNRESOLVED_STATES: tuple[Any, ...] = (None, "", "unknown", "unavailable")


def number_state(state: Any) -> float | None:
    """A numeric entity state, or None while Home Assistant has no value for it.

    ``unknown`` and ``unavailable`` are Home Assistant states, not numbers: an
    ESPHome number a device has not reported yet reads ``unknown``, and converting
    it raises.  Anything else that is not numeric is a real bug and raises.

    Args:
        state: The entity's state

    Returns:
        float | None: The number, or None while the state is unresolved
    """
    if state in UNRESOLVED_STATES:
        return None
    return float(state)


def merge_dicts(dict1: dict, dict2: dict) -> None:
    """Merge two dicts together

    This function will merge the source dict into
    the destination dict.

    Args:
        dict1 (dict): destination dict
        dict2 (dict): source dict
    """
    for key, value in dict2.items():
        if key in dict1 and isinstance(dict1[key], dict) and isinstance(value, dict):
            merge_dicts(dict1[key], value)
        else:
            dict1[key] = value

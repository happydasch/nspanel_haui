from __future__ import annotations

import re

from ..mapping.icon_mapping import (
    ALARM_CONTROL_PANEL_MAPPING,
    CLIMATE_MAPPING,
    COVER_MAPPING,
    ICON_MAPPING,
    SENSOR_MAPPING,
    SENSOR_MAPPING_OFF,
    SENSOR_MAPPING_ON,
    WEATHER_MAPPING,
)


def parse_icon(template: str) -> str:
    """Returns the parsed string with icons replaced.

    Args:
        icon_name (str): Icon name

    Returns:
        str: Icon character
    """

    def replace_icon(match: re.Match[str]) -> str:
        icon_name = match.group(2)
        icon = get_icon(icon_name)
        return f"{icon}{match.group(3)}"

    if template != "":
        template = re.sub(r"(mdi|hass):(\S+)($|\s)", replace_icon, template)
    if template and template in ICON_MAPPING:
        template = ICON_MAPPING[template]
    return template


#: An icon a free text names: ``mdi:lightbulb``, ``hass:home``. A word boundary
#: starts it, so ``/local/hallway.jpg`` is no icon, and the name may touch the
#: punctuation a sentence puts after it.
_ICON_TOKEN = re.compile(r"\b(?:mdi|hass):([a-z0-9]+(?:-[a-z0-9]+)*)", re.IGNORECASE)


def parse_text_icons(text: str) -> tuple[str, list[str]]:
    """A text with every icon it names by name drawn as that icon's glyph.

    Unlike ``parse_icon``, which reads a single value, this reads a text a
    person wrote: a name the display has no glyph for stays exactly as it was
    written and is returned, so the page showing the text can say which one it
    was instead of putting an alert glyph where a typo sits. Everything else -
    line breaks, punctuation, capitalisation - is left untouched.

    Args:
        text: The text as the user wrote it.

    Returns:
        The text with the known icons replaced, and the names no icon matched.

    Example:
        >>> glyph, unknown = parse_text_icons("mdi:lightbulb on, mdi:nope off")
        >>> unknown
        ['nope']
    """
    unknown: list[str] = []

    def replace_token(match: re.Match[str]) -> str:
        name = match.group(1).lower()
        if name in ICON_MAPPING:
            return ICON_MAPPING[name]
        if name not in unknown:
            unknown.append(name)
        return match.group(0)

    return _ICON_TOKEN.sub(replace_token, text), unknown


def get_icon(icon_name: str) -> str:
    """Returns the icon chr value from icon name.

    Args:
        icon_name (str): Icon name

    Returns:
        str: Icon character
    """
    if ":" in icon_name:
        icon_name = icon_name.split(":")[1]
    if icon_name in ICON_MAPPING:
        return ICON_MAPPING[icon_name]
    return ICON_MAPPING["alert-circle-outline"]


# Icon for an entity type, whatever its state.
_FIXED_STATE_ICONS: dict[str, str] = {
    "script": "script-text",
    "alarm-arm-fail": "progress-alert",
}
# Entity type -> (state that picks the first icon, first icon, icon for any other state).
_TWO_STATE_ICONS: dict[str, tuple[str, str, str]] = {
    "light": ("on", "lightbulb", "lightbulb-off"),
    "fan": ("on", "fan", "fan-off"),
    "input_boolean": ("on", "check-circle-outline", "close-circle-outline"),
    "lock": ("unlocked", "lock-open", "lock"),
    "sun": ("above_horizon", "weather-sunset-up", "weather-sunset-down"),
}
# Entity type -> state -> icon.
_STATE_ICON_MAPPINGS: dict[str, dict[str, str]] = {
    "weather": WEATHER_MAPPING,
    "alarm_control_panel": ALARM_CONTROL_PANEL_MAPPING,
    "climate": CLIMATE_MAPPING,
}


# The open/stop/close icons of a cover the mapping names no device class for;
# what the plain arrow classes of ``COVER_MAPPING`` carry anyway.
_GENERIC_COVER_ACTION_ICONS: dict[str, str] = {
    "open": "arrow-up",
    "stop": "stop",
    "close": "arrow-down",
}


def get_icon_name_by_state(
    item_type: str, item_state: str, device_class: str | None = None
) -> str | None:
    """Returns the icon for the the given entity state.

    Args:
        item_type (str): Item type
        item_state (str): Item state
        device_class (str): Device class, optional, Defaults to None

    Returns:
        str: Icon name
    """
    if item_type in _FIXED_STATE_ICONS:
        return _FIXED_STATE_ICONS[item_type]
    if item_type in _TWO_STATE_ICONS:
        match_state, matched_icon, other_icon = _TWO_STATE_ICONS[item_type]
        return matched_icon if item_state == match_state else other_icon
    if item_type in _STATE_ICON_MAPPINGS:
        return _STATE_ICON_MAPPINGS[item_type].get(item_state)
    if item_type == "cover":
        if device_class not in COVER_MAPPING:
            return None
        cover_icons = COVER_MAPPING[device_class]
        return cover_icons[1] if item_state == "closed" else cover_icons[0]
    if item_type == "sensor":
        return SENSOR_MAPPING.get(device_class) if device_class else None
    if item_type == "binary_sensor":
        if item_state == "on":
            return SENSOR_MAPPING_ON.get(device_class or "", "checkbox-marked-circle")
        return SENSOR_MAPPING_OFF.get(device_class or "", "radiobox-blank")
    return None


def get_icon_name_by_action(
    item_type: str, action: str, device_class: str | None = None
) -> str | None:
    """Returns the icon for the given action.

    Args:
        item_type (str): Item type
        action (str): Action
        device_class (str, optional): Device class. Defaults to None.

    Returns:
        str: Icon name
    """
    action_icon = None
    if item_type == "cover":
        # A cover whose device class names nothing (Home Assistant leaves it
        # None) keeps the plain arrows rather than a window's shutters.
        icons = COVER_MAPPING.get(device_class or "")
        if icons is None:
            action_icon = _GENERIC_COVER_ACTION_ICONS.get(action)
        elif action == "open":
            action_icon = icons[2]
        elif action == "close":
            action_icon = icons[4]
        elif action == "stop":
            action_icon = icons[3]
    return action_icon

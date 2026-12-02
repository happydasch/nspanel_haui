"""Standard per-item override options shared by HAUIItem and HAUIEntity."""

from __future__ import annotations

from .descriptor import PageOption, _


class ItemOptions:
    """Standard per-item override options available to all item-based panels.

    These define the common overrides (name, icon, color, value, state, etc.)
    that users can configure per item in any item_list.  Pages that need
    additional per-item options call ``ItemOptions.extend_with(extra)``.
    """

    STANDARD_OPTIONS: list[PageOption] = [
        PageOption(
            key="item",
            kind="item",
            label=_("Entity"),
            description=_("Entity to display and control."),
        ),
        PageOption(
            key="popup_key",
            kind="generic",
            label=_("Popup override"),
            description=_("Override the default popup panel type for this item."),
        ),
        PageOption(
            key="state",
            kind="generic",
            label=_("State override"),
            description=_(
                "Override the entity state. Use an attribute key to read state from an entity attribute."  # noqa: E501
            ),
        ),
        PageOption(
            key="value",
            kind="generic",
            label=_("Value override"),
            description=_("Override the displayed value of this item."),
        ),
        PageOption(
            key="precision",
            kind="int",
            default=None,
            label=_("Decimals"),
            description=_("Decimals shown for the value; empty uses the entity's precision."),
        ),
        PageOption(
            key="name",
            kind="generic",
            label=_("Name override"),
            description=_("Override the displayed name of this item."),
        ),
        PageOption(
            key="icon",
            kind="icon",
            label=_("Icon override"),
            description=_("Override the icon of this item."),
        ),
        PageOption(
            key="color",
            kind="color",
            label=_("Color override"),
            description=_("Override the color of this item."),
        ),
    ]

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _(text: str) -> str:
    """Mark a string as translatable.

    At class-definition time this is a no-op identity so descriptors continue
    to hold their raw English strings (which the frontend t() then translates).
    Used purely as a signal to the extraction script.
    """
    return text


@dataclass(frozen=True)
class PageCategory:
    """One group of panel types in the editor's *Add panel* catalog.

    The catalog lists the types of a category together, and the categories in
    the order of ``PANEL_CATEGORIES``.
    """

    key: str
    label: str
    icon: str


PANEL_CATEGORIES: tuple[PageCategory, ...] = (
    PageCategory("backgrounds", _("Backgrounds"), "mdi:wallpaper"),
    PageCategory("entities", _("Entities"), "mdi:lightbulb-on-outline"),
    PageCategory("grouping", _("Grouping"), "mdi:view-grid-plus-outline"),
    PageCategory("tools", _("Tools"), "mdi:tools"),
)

_CATEGORIES_BY_KEY: dict[str, PageCategory] = {c.key: c for c in PANEL_CATEGORIES}


def page_category(key: str) -> PageCategory:
    """Return the panel category registered under ``key``.

    Raises ``ValueError`` for an unknown key: a panel type the catalog cannot
    group is a bug, not something to hide in a catch-all group.
    """
    try:
        return _CATEGORIES_BY_KEY[key]
    except KeyError:
        raise ValueError(f"Unknown panel category: {key!r}") from None


@dataclass(frozen=True)
class PresetValues:
    """How a page's value buttons are edited, for a ``list_ints`` option.

    A page with value buttons beside a slider (cover, fan, light) saves those
    values as a list of whole numbers, but the editor shows them the way the
    buttons use them: one field per slot, with the unit the panel displays and
    the value a field falls back to, so a panel is configured by what it shows
    rather than by a bare list.

    Attributes:
        unit: Suffix the slots carry in the editor and on the buttons (``%``, ``K``).
        spread: The even range an empty slot falls back to, both ends included, read in
            slot order — the first entry is the top button, so the range may run
            downward (the cover's ``(100, 0)`` follows its slider, open at the top);
            ``None`` means the range of the entity the page controls, which the
            panel knows and the editor cannot.
        count_key: Key of the ``select`` option that says how many buttons show.
        kelvin_key: Key of the ``bool`` option that shows colour temperature in
            Kelvin; with it off the editor types the slots in mireds while the
            saved values stay kelvin, so flipping the readout never changes what
            a button does.
    """

    unit: str
    spread: tuple[int, int] | None
    count_key: str
    kelvin_key: str | None = None


@dataclass
class PageOption:
    """Describes one configurable option that a page accepts in its panel config.

    Used by the integration's config flow to render appropriate form controls
    per panel type. ``kind`` determines the control:

      - bool         → toggle (ha-switch)
      - int / float  → number input
      - str          → text input
      - color        → text input with color picker button; primary format is RGB565 int,
                        also accepts "[r,g,b]" and "#rrggbb" strings
      - icon         → icon picker (searchable MDI grid)
      - generic      → generic text input (catch-all for custom values)
      - item         → item selector (filtered by ``domain`` if set)
      - select       → dropdown (uses ``choices``)
      - list_items   → list editor with one input per item plus add/remove buttons
                        (select if ``choices`` set, otherwise plain text input)
      - list_ints    → list editor of whole numbers, each checked against ``min`` and
                        ``max``; a page's value buttons read their presets from one, and
                        its ``presets`` field turns the list into one field per button
      - list_entities → list editor for entity IDs with one entity picker per item
                        plus add/remove buttons; ``domain`` filters the picker
      - list_str     → multi-line text input, one item per line
      - list_content → list editor of text-or-picture entries, each one page of an
                        info panel, with a file picker for a picture and a size select
                        per text page; ``choices`` are the sizes a text page may pin,
                        the first one the default (``auto``)
      - item_list    → item list editor with modal config dialog
    """

    key: str
    kind: str
    default: Any = None
    label: str | None = None
    description: str | None = None
    domain: str | None = None
    choices: list[tuple[str, str]] | None = None
    section: str | None = None
    max_items: int | None = None
    """Maximum number of items allowed in an item_list. ``None`` means unlimited (default)."""
    slots: int | None = None
    """How many entries one page of an ``item_list`` shows.

    The editor opens the list with that many places, the unused ones as ``skip``
    entries, so a place is filled in rather than added. ``None`` falls back to
    ``max_items``; a list with neither pads nothing.
    """
    allow_template: bool = False
    """For a ``select``: also offer a Home Assistant template instead of a fixed choice."""
    required: bool = False
    """The panel cannot work without a value (``haui/option_rules.py``).

    A panel saved under a popup key is exempt for its ``item``: the popup takes
    its entity from the context it opens with.
    """
    min: float | None = None
    """Smallest value an ``int`` / ``float`` option accepts; ``None`` means no limit."""
    max: float | None = None
    """Largest value an ``int`` / ``float`` option accepts; ``None`` means no limit."""
    presets: PresetValues | None = None
    """Set on a page's value list: how the editor edits what the buttons apply."""
    show_if: dict[str, tuple[str, ...]] | None = None
    """Only show this option while another option of the panel holds one of the values.

    ``{"background": ("seasonal",)}`` puts an option on the form beside a seasonal
    background only, which is the only mode that reads it.  A value it holds is kept
    while it is hidden, so switching the background away and back keeps the choice.
    The editor renders the form (``frontend/form-fields.js``); a panel saved with the
    value is never refused for it.
    """


@dataclass
class PageDescriptor:
    type_key: str
    page_name: str
    label: str
    description: str
    is_system: bool = False
    options: list[PageOption] = field(default_factory=list)
    item_options: list[PageOption] = field(default_factory=list)
    """Extra options the editor offers on each item of this panel type."""
    can_show_popup: bool = False
    """True if this panel type supports overlay (popup) display.

    Single-entity panels (light, climate, media, cover, vacuum, timer,
    camera) and system popup panels set this to True. Multi-entity panels (grid,
    row, clock, weather) set this to False — they display as full-page
    subpanels when show_in_navigation is False.
    """
    icon: str = ""
    """MDI icon string to display alongside the panel type in the editor UI."""
    category: str = ""
    """Key of the ``PANEL_CATEGORIES`` entry the *Add panel* catalog files this
    type under (``backgrounds``, ``entities``, ``grouping``, ``tools``).

    Only user-visible panel types have one; system panels and popups never
    reach the catalog's panel type list.
    """
    sys_panel_default: dict | None = None
    """Default panel config dict for system panels.

    When set, the page class defines its own system-panel default config.
    Keys include ``key``, ``show_in_navigation``, ``show_home_button``, etc.
    Only relevant for pages where ``is_system=True``.
    """
    popup_alias_for: str | None = None
    """When set, this page is a popup variant of another page type.

    The value is the ``type_key`` of the parent page (e.g. ``"alarm"``
    for ``popup_unlock``).  Popup aliases are auto-registered and do
    **not** appear as user-selectable panel types.
    """
    page_id: int | None = None
    """Nextion page ID number for this page.

    Each page maps to a numeric page ID in the Nextion firmware.  Popup
    aliases (``popup_alias_for``) share the aliased page's ID.
    ``None`` means the page class does not have a dedicated Nextion page
    (e.g. runtime-only overlay logic).
    """
    has_nav_buttons: bool = True
    """Whether this page type draws the navigation buttons in its header.

    Most panel pages show the 4 function buttons (``bFnc*``) at the top of the
    display. Blank, Clock, Clock Two, Weather and System have none: they are no
    navigation target, and the editor offers **Long press to go back** on them
    instead. It says nothing about the header bar itself - the System page has
    no buttons but does have a title.
    """

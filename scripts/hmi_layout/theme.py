"""Compiled widget colours shared by ``landscape_layout.py`` and ``portrait_layout.py``.

The page colour (``background`` #101010) fills widgets with a solid background,
while the header bar keeps #181818. Widgets whose colour follows their state are
listed too, so a page matches before its first render; a widget the hub always
writes in one colour is compiled in it, so it never changes colour once shown.
"""

from __future__ import annotations

Attrs = dict[str, dict[str, dict[str, int]]]

PAGE_BACKGROUND = 4226

_BG = {"bco": PAGE_BACKGROUND}
# The card a page draws a picture or a track on (the media sleeve, a slider's rail as
# the HMIs compile it): the hub repaints it with ``component_background``, so the value
# is only the stand-in the editor and the pre-render page show.
_CARD = {"bco": 12678}
# The hub writes the clock and weather pages' readings in ``header_text``.
_HEADER_TEXT = {"pco": 65535}
_FLAT = {"bco": PAGE_BACKGROUND, "bco2": PAGE_BACKGROUND}  # pressed state stays flat


def _on_page(page: str, *names: str) -> dict[str, dict[str, int]]:
    """The page component and ``names`` drawn on the page background."""
    return {page: _BG, **{name: _BG for name in names}}


def _numbered(template: str, count: int) -> list[str]:
    return [template.format(n=n) for n in range(1, count + 1)]


THEME_ATTRS: Attrs = {
    "blank": _on_page("blank"),
    "light": {
        **_on_page(
            "light", *_numbered("btLightFnc{n}", 4), *map(str, _numbered("bAdd{n}", 4)), "tInfo"
        ),
        "bPower": _FLAT,
    },
    "cover": _on_page("cover", "bUp", "bStop", "bDown", "tInfo", *_numbered("bAdd{n}", 4)),
    "media": {
        # The sleeve is a card, not a hole in the page: it is compiled in the card
        # colour (the same stand-in a slider's rail uses) and the hub keeps it the
        # theme's component background, so it stays a rectangle without a cover.
        "tIcon": _CARD,
        **_on_page(
            "media",
            "tMTitle",
            "tMInterpret",
            "bPrev",
            "bPlay",
            "bNext",
            "bVolDown",
            "bVolUp",
        ),
    },
    "settings": _on_page(
        "settings", "tBrghtTitle", "tBrghtIco", "tBrghtPct", "tBrghtDimIco", "tBrghtDimPct"
    ),
    "notify": _on_page("notify", "tTextFull", "tText", "tIcon", "bBtnLeft", "bBtnRight"),
    "select": _on_page("select", *_numbered("bSelFull{n}", 4), *_numbered("bSel{n}", 12)),
    "qr": _on_page(
        "qr", *[f"q{n}{part}" for n in (1, 2) for part in ("Icon", "Title", "Text", "TextAdd")]
    ),
    "vacuum": _on_page(
        "vacuum", "bFan", "bAction", "bHome", "bLocate", "tStatus", *_numbered("bEntity{n}", 6)
    ),
    "climate": _on_page(
        "climate",
        "tTemp",
        "bUp",
        "bDown",
        "xSet",
        "tUnit",
        *[f"{part}{n}" for n in (1, 2) for part in ("bUp", "bDown", "xSet", "tUnit")],
        *_numbered("btMode{n}", 6),
        "bFan",
        "bPreset",
        "bSwing",
    ),
    "grid": _on_page(
        "grid",
        *[f"g{n}{part}" for n in range(1, 7) for part in ("Btn", "Icon", "Name", "Power")],
    ),
    "timer": _on_page(
        "timer",
        "tMin",
        "tSpace",
        "tSec",
        *_numbered("bUp{n}", 4),
        *_numbered("bDown{n}", 4),
        "bStart",
        "bStop",
    ),
    "alarm": _on_page(
        "alarm",
        *[f"bKey{key}" for key in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clr", "0", "Del")],
        *_numbered("b{n}Fnc", 4),
    ),
    "row": _on_page(
        "row",
        *[
            f"r{n}{part}"
            for n in range(1, 6)
            for part in ("Icon", "Name", "BtnUp", "BtnStop", "BtnDown", "SliderTxt", "BtnText")
        ],
    ),
    "clock": {"tMainText": _HEADER_TEXT, "tSubText": _HEADER_TEXT},
    "weather": {"tMainText": _HEADER_TEXT, "tSubText": _HEADER_TEXT},
}


def with_theme(attrs: Attrs) -> Attrs:
    """Merge ``THEME_ATTRS`` under a spec's own per-widget attributes."""
    merged: Attrs = {
        page: {name: dict(values) for name, values in widgets.items()}
        for page, widgets in THEME_ATTRS.items()
    }
    for page, widgets in attrs.items():
        for name, values in widgets.items():
            merged.setdefault(page, {}).setdefault(name, {}).update(values)
    return merged

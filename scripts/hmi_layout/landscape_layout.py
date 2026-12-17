"""Landscape (480x320) refinements for ``nspanel_haui.HMI``.

Unlike ``portrait_layout.py`` this spec is *partial*: it lists only the widgets it
changes, and the rest keep the geometry the Nextion Editor saved. Apply it with
``python -m scripts.hmi_layout.gen_layout`` (the default spec). Both HMIs are
addressed by the same ``COMPONENTS`` registries, so every change here must be
mirrored in ``portrait_layout.py`` — and the other way round.

Rules:

- 10 px side margins, so content ends at x 439; the EU bezel hides x >= 450. The select
  and about pages and the weather columns keep a 12 px inset, ending at x 437.
- 8 px gutters between controls, 50 px header.
- Grid tiles and sliders keep their compact design, which reads better on the
  device: 140 px tiles with 5 px gaps and slim 30 px tracks whose cursor is a 1 px
  line across the track, as wide as a vertical track and as tall as a horizontal
  one (``ATTRS`` sets the cursor size; the hub colours it at render time).
"""

from __future__ import annotations

from .theme import with_theme

Rect = tuple[int, int, int, int]

WIDTH = 480
HEIGHT = 320
VISIBLE_W = 450
MARGIN = 10
RIGHT = VISIBLE_W - MARGIN - 1  # 439, the last content column
CONTENT_W = RIGHT - MARGIN + 1  # 430
HMI_NAME = "nspanel_haui.HMI"
PARTIAL = True

# Slider cursor attributes as the project compiles them: a 1 px line across the track,
# as wide as a vertical track and as tall as a horizontal one, in the track's own
# colour; the hub overrides the colour at render time with the slider's.
_H_SLIDER = {"wid": 1, "hig": 30, "pco": 12678}
_V_SLIDER = {"wid": 90, "hig": 1, "pco": 12678}
_ROW_SLIDER = {"wid": 1, "hig": 40, "pco": 12678}

# Six 50 px buttons across the content width: 10, 86, 162, 238, 314, 390.
_SIX_ACROSS = [MARGIN + round(i * (CONTENT_W - 50) / 5) for i in range(6)]


def _grid() -> dict[str, Rect]:
    """3 x 2 tiles of 140 px with 5 px gaps, from x 10 to x 439."""
    layout: dict[str, Rect] = {}
    tile_w, tile_h, gap = 140, 123, 5
    for n in range(6):
        x = MARGIN + (tile_w + gap) * (n % 3)
        y = 60 + (tile_h + gap) * (n // 3)
        g = f"g{n + 1}"
        layout.update(
            {
                f"{g}Btn": (x, y, tile_w, tile_h),
                f"{g}Icon": (x + 6, y + 29, 128, 48),
                f"{g}Name": (x + 6, y + 80, 128, 30),
                f"{g}Overlay": (x, y, tile_w, tile_h),
                f"{g}Power": (x + tile_w - 48, y, 48, 48),
            }
        )
    return layout


def _value_buttons() -> dict[str, Rect]:
    """The five value buttons down the right edge, ``bAdd1`` … ``bAdd5``.

    They run as one 200 px column of 40 px buttons, ending where the reading's
    text starts.
    """
    return {f"bAdd{n + 1}": (300, 70 + 40 * n, 140, 40) for n in range(5)}


def _info() -> dict[str, Rect]:
    # The text area spans the content width above one row of six buttons; ``InfoPage``
    # draws its text and its pictures into ``tText`` (``PICTURE_RECT``/``_TEXT_BOXES``
    # in ``haui/page/info.py``) and shows the panel's shortcuts on the row, whose
    # ``tEntity`` labels sit across the buttons' lower edge.
    layout: dict[str, Rect] = {"tText": (MARGIN, 60, CONTENT_W, 190)}
    layout.update(_six_buttons("bEntity", 250))
    layout.update(_entity_labels(250))
    return layout


def _camera() -> dict[str, Rect]:
    # The dedicated camera page: one large picture area between two columns of
    # buttons, each with its shortcut label under it. ``CameraPage`` paints ``tView``
    # as its picture (``PICTURE_RECT`` in ``haui/page/camera.py``: the widget's own
    # rectangle), so the columns stay clear of it.
    layout: dict[str, Rect] = {"tView": (65, 65, 320, 240)}
    for n in range(3):
        y = 65 + 85 * n
        layout[f"bEntity{n + 1}"] = (MARGIN, y, 50, 50)
        layout[f"bEntity{n + 4}"] = (RIGHT + 1 - 50, y, 50, 50)
        layout[f"tEntity{n + 1}"] = (MARGIN, y + 50, 50, 24)
        layout[f"tEntity{n + 4}"] = (RIGHT + 1 - 50, y + 50, 50, 24)
        # each column's tap hotspot: its button and the top of its label
        layout[f"oEntity{n + 1}"] = (MARGIN, y, 50, 61)
        layout[f"oEntity{n + 4}"] = (RIGHT + 1 - 50, y, 50, 61)
    return layout


def _row() -> dict[str, Rect]:
    """Rows keep their 51 px pitch; a 40 px slider bar ends where its value text starts."""
    layout: dict[str, Rect] = {}
    for i in range(5):
        y = 60 + 51 * i
        r = f"r{i + 1}"
        layout.update(
            {
                f"{r}Slider": (282, y + 5, 118, 40),
                f"{r}SliderTxt": (400, y, 50, 50),
            }
        )
    return layout


def _select() -> dict[str, Rect]:
    # The selection rows keep the 12 px inset: four 55 px rows on a 63 px pitch.
    layout: dict[str, Rect] = {}
    rows = (60, 123, 186, 249)
    for i, y in enumerate(rows):
        layout[f"bSelFull{i + 1}"] = (12, y, 426, 55)
    for n in range(12):
        layout[f"bSel{n + 1}"] = (12 + 144 * (n % 3), rows[n // 3], 136, 55)
    return layout


def _alarm() -> dict[str, Rect]:
    layout: dict[str, Rect] = {}
    cols = (MARGIN, MARGIN + 78, MARGIN + 156)
    rows = (60, 123, 186, 249)
    keys = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clr", "0", "Del")
    for i, key in enumerate(keys):
        layout[f"bKey{key}"] = (cols[i % 3], rows[i // 3], 70, 55)
    for i, y in enumerate(rows):
        layout[f"b{i + 1}Fnc"] = (250, y, RIGHT + 1 - 250, 55)
    return layout


def _weather() -> dict[str, Rect]:
    # The condition icon on the left, the reading line beside it, the date and time along
    # the right edge. Both right-hand widgets end at the page's right edge: the date line
    # takes 220 px above the wider time block, so its date and entries fit one line. The
    # icon sits 15 px inside the left margin, where the project has it drawn.
    layout: dict[str, Rect] = {
        "tTop": (MARGIN, 8, 200, 32),
        "tDate": (RIGHT + 1 - 220, 8, 220, 32),
        "tTime": (RIGHT + 1 - 300, 37, 300, 128),
        "tIcon": (25, 56, 96, 96),
    }
    for i in range(5):
        x = 12 + 86 * i  # 82 px columns, 4 px apart, ending at 437
        f = f"f{i + 1}"
        layout.update(
            {
                f"{f}Name": (x, 192, 82, 24),
                f"{f}Icon": (x, 216, 82, 48),
                f"{f}Val": (x, 264, 82, 24),
                f"{f}SubVal": (x, 288, 82, 24),
            }
        )
    return layout


def _six_buttons(prefix: str, y: int) -> dict[str, Rect]:
    return {f"{prefix}{i + 1}": (x, y, 50, 50) for i, x in enumerate(_SIX_ACROSS)}


def _entity_labels(y: int) -> dict[str, Rect]:
    """The six shortcut labels, one across the lower edge of each button."""
    return {f"tEntity{i + 1}": (x, y + 38, 50, 24) for i, x in enumerate(_SIX_ACROSS)}


def _entity_overlays(y: int) -> dict[str, Rect]:
    """The six tap hotspots: each covers its button and the top of its label.

    The hotspot is what the display reports to the hub, so the whole shortcut taps
    like its button; its own Touch Press/Release code forwards the press look.
    """
    return {f"oEntity{i + 1}": (x, y, 50, 61) for i, x in enumerate(_SIX_ACROSS)}


LAYOUT: dict[str, dict[str, Rect]] = {
    "info": _info(),
    "camera": _camera(),
    "settings": {
        "tBrghtTitle": (MARGIN, 60, CONTENT_W, 32),
        "tBrghtIco": (22, 100, 32, 40),
        "hBrght": (78, 105, 295, 30),
        "tBrghtPct": (380, 100, 60, 40),
        "tBrghtDimIco": (22, 150, 32, 40),
        "hBrghtDim": (78, 155, 295, 30),
        "tBrghtDimPct": (380, 150, 60, 40),
    },
    # The light page keeps the cover/fan control block: the two vertical sliders in the
    # middle, the four function buttons down the left edge, the reading along the bottom.
    "light": {
        "btLightFnc1": (MARGIN, 70, 50, 50),
        "btLightFnc2": (MARGIN, 128, 50, 50),
        "btLightFnc3": (MARGIN, 186, 50, 50),
        "btLightFnc4": (MARGIN, 244, 50, 50),
        # The colour wheel sits under the sliders; ``LightPage.PIC_COLOR_RECT_POS``
        # mirrors its origin, so a move here is also a code change.
        "pColorWheel": (125, 70, 200, 200),
        "hBrightness": (180, 70, 90, 200),
        "hColorTemp": (180, 70, 90, 200),
        "tInfo": (145, 278, 160, 32),
        # The five value buttons down the right edge, beside the slider.
        **_value_buttons(),
    },
    "cover": {
        "hPos": (180, 70, 90, 200),
        "tInfo": (145, 278, 160, 32),
        **_value_buttons(),
    },
    # The fan page mirrors the cover page's controls: two steppers around the
    # middle button, the vertical slider beside them, the reading below it.
    "fan": {
        "bUp": (60, 70, 60, 60),
        "bSet": (60, 140, 60, 60),
        "bDown": (60, 210, 60, 60),
        "hSpeed": (180, 70, 90, 200),
        "tInfo": (145, 278, 160, 32),
        "bPower": (172, 120, 105, 95),
        **_value_buttons(),
    },
    "media": {
        # A 170 px sleeve at the left under the header, with the track rail beside it:
        # the title and artist across the rail's top and the transport trio below; the
        # volume slider between its −/+ pair sits under the sleeve, and the progress bar
        # is the full visible width in the strip along the bottom edge. The cover art is
        # drawn into exactly the sleeve's rectangle (``haui/page/media.py``
        # ``ICON_RECT``), so its size is the sleeve's.
        "tIcon": (MARGIN, 65, 170, 170),
        "tMTitle": (195, 65, 245, 40),
        "tMInterpret": (195, 107, 245, 32),
        "jProgress": (0, 310, VISIBLE_W, 10),
        "bPrev": (225, 160, 50, 50),
        "bPlay": (290, 160, 50, 50),
        "bNext": (355, 160, 50, 50),
        "bVolDown": (MARGIN, 246, 50, 50),
        "hVolume": (70, 258, 310, 30),
        "bVolUp": (390, 246, 50, 50),
    },
    "row": _row(),
    "grid": _grid(),
    "select": _select(),
    "alarm": _alarm(),
    "climate": {
        "bFan": (MARGIN, 79, 50, 50),
        "bPreset": (MARGIN, 135, 50, 50),
        "bSwing": (MARGIN, 191, 50, 50),
        # Three set-point faces share the page; only the one the entity supports shows.
        # Single set-point: the number in the middle, up and down to its right.
        "tTemp": (184, 65, 120, 40),
        "xSet": (105, 115, 224, 112),
        "tUnit": (331, 126, 32, 32),
        "bUp": (377, 105, 60, 60),
        "bDown": (377, 165, 60, 60),
        # Dual set-point: two side-by-side blocks, each with up above and down below.
        "xSet1": (61, 108, 150, 96),
        "tUnit1": (211, 120, 32, 32),
        "bUp1": (116, 58, 60, 50),
        "bDown1": (116, 204, 60, 50),
        "xSet2": (256, 108, 150, 96),
        "tUnit2": (406, 120, 32, 32),
        "bUp2": (311, 58, 60, 50),
        "bDown2": (311, 204, 60, 50),
        **_six_buttons("btMode", 260),
    },
    "timer": {
        "bStart": (165, 250, 60, 60),
        "bStop": (235, 250, 60, 60),
    },
    "vacuum": {
        # The status line under the header, the four actions in a row beneath it and the
        # extra buttons (rooms, spot) at the foot. The HMI hides the extra buttons in its
        # Preinitialize event; only a vacuum that offers what they do shows them.
        "tStatus": (MARGIN, 60, CONTENT_W, 40),
        "bFan": (MARGIN, 110, 60, 60),
        "bAction": (133, 110, 60, 60),
        "bHome": (256, 110, 60, 60),
        "bLocate": (380, 110, 60, 60),
        "bAdd1": (MARGIN, 260, 210, 50),
        "bAdd2": (230, 260, 210, 50),
    },
    "clock": {
        # The clock's two reading lines, stacked at the page's left edge: the entries of
        # "Top line" in font 2 and those of "Small line" in font 1. The time block fills
        # the page between them and the date, and the weather icon sits in the top-right
        # corner. ``tBack`` is the plate behind the shortcut row: it spans the visible
        # width and wraps the buttons and their labels.
        "tTop": (MARGIN, 10, 340, 48),
        "tTopSmall": (MARGIN, 52, 340, 32),
        "tTime": (MARGIN, 70, CONTENT_W, 140),
        "tDate": (MARGIN, 210, CONTENT_W, 32),
        "tIcon": (370, 0, 72, 72),
        "tBack": (0, 245, VISIBLE_W, 72),
        **_six_buttons("bEntity", 250),
        **_entity_labels(250),
        **_entity_overlays(250),
    },
    "weather": _weather(),
    "qr": {"qrCode": (MARGIN, 85, 180, 180)},
    "notify": {
        "tTextFull": (MARGIN, 60, CONTENT_W, 185),
        "tIcon": (MARGIN, 60, 110, 185),
        "tText": (130, 60, RIGHT + 1 - 130, 185),
        "bBtnLeft": (MARGIN, 255, 210, 55),
        "bBtnRight": (230, 255, 210, 55),
    },
    "about": {
        # The about page keeps the 12 px inset, to x 437.
        "tAbout1": (12, 64, 426, 32),
        "tAbout2": (12, 96, 426, 32),
        "p0": (28, 183, 50, 50),
        "p1": (28, 245, 50, 50),
        "tDeviceName": (147, 160, 290, 30),
        "tIP": (147, 190, 290, 24),
        "tTftVers": (147, 222, 145, 24),
        "tTftVersVal": (297, 222, 141, 24),
        "tYamlVers": (147, 246, 145, 24),
        "tYamlVersVal": (297, 246, 141, 24),
        "tHAUIVers": (147, 271, 145, 24),
        "tHAUIVersVal": (297, 271, 141, 24),
    },
    "system": {
        "tTitle": (0, 12, VISIBLE_W, 32),
        "tMsg1": (0, 240, VISIBLE_W, 24),
        "tMsg2": (0, 270, VISIBLE_W, 24),
    },
}

# Slider cursors, the clock's touch setting and every solid widget's page colour (theme.py).
ATTRS: dict[str, dict[str, dict[str, int]]] = with_theme(
    {
        "settings": {"hBrght": _H_SLIDER, "hBrghtDim": _H_SLIDER},
        "light": {"hBrightness": _V_SLIDER, "hColorTemp": _V_SLIDER},
        "cover": {"hPos": _V_SLIDER},
        "fan": {"hSpeed": _V_SLIDER},
        "media": {
            "hVolume": _H_SLIDER,
            # The landscape rail hangs beside the sleeve; its two lines are centred in
            # it, the way the near full-width portrait ones are. The rail ends with the
            # volume row at 439.
            "tMTitle": {"xcen": 1, "font": 1},
            "tMInterpret": {"xcen": 1, "font": 0},
        },
        "row": {f"r{i + 1}Slider": _ROW_SLIDER for i in range(5)},
        # The top line's storage matches ``WeatherPage.TOP_LINE``: 40 bytes over 196 px at
        # font 1, so a two-entry line is cut by the width it is shown in, not by its storage.
        "weather": {"tTop": {"txt_maxl": 40}},
        # Send Component ID 2 (on press): tapping the time advances the clock's
        # cards. The portrait HMI copies it from this project (SIBLING_HMI). The time
        # block is bottom-aligned in its box and drawn centred in font 7, as the page
        # draws its cards.
        "clock": {"tTime": {"sendkey": 2, "font": 7, "xcen": 1, "ycen": 2}},
    }
)


def check_bounds() -> list[str]:
    """Return a description of every widget that leaves the visible 450x320 area."""
    problems = []
    for page, widgets in LAYOUT.items():
        for name, (x, y, w, h) in widgets.items():
            if x < 0 or y < 0 or x + w > VISIBLE_W or y + h > HEIGHT:
                problems.append(f"{page}.{name}: ({x}, {y}, {w}, {h}) leaves the visible area")
    return problems

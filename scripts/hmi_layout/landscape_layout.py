"""Landscape (480x320) refinements for ``nspanel_haui.HMI``.

Unlike ``portrait_layout.py`` this spec is *partial*: it lists only the widgets it
changes, and the rest keep the geometry the Nextion Editor saved. Apply it with
``python -m scripts.hmi_layout.gen_layout`` (the default spec). Both HMIs are
addressed by the same ``COMPONENTS`` registries, so every change here must be
mirrored in ``portrait_layout.py`` — and the other way round.

Rules:

- 12 px side margins; the EU bezel hides x >= 450, so content ends at x 438.
- 8 px gutters between controls, 50 px header.
- Grid tiles and sliders keep their compact design, which reads better on the
  device: 140 px tiles with 4 px gaps, slim 30 px tracks with a small 10 px knob,
  and flat fill bars without a knob on the light, cover and row pages
  (``ATTRS`` sets the cursor size; the hub colours the knob at render time).
"""

from __future__ import annotations

from .theme import with_theme

Rect = tuple[int, int, int, int]

WIDTH = 480
HEIGHT = 320
VISIBLE_W = 450
MARGIN = 12
RIGHT = VISIBLE_W - MARGIN  # 438
CONTENT_W = RIGHT - MARGIN  # 426
HMI_NAME = "nspanel_haui.HMI"
PARTIAL = True

# Slider cursor attributes: ``pco`` is the compiled fallback knob colour, which the
# hub overrides at render time; a 0 x 0 cursor draws no knob (a plain fill bar).
_H_SLIDER = {"wid": 10, "hig": 30, "pco": 15416}
_V_SLIDER = {"wid": 0, "hig": 0, "pco": 12678}
_ROW_SLIDER = {"wid": 0, "hig": 0, "pco": 19773}

# Six 50 px buttons across the content width: 12, 87, 162, 237, 313, 388.
_SIX_ACROSS = [MARGIN + round(i * (CONTENT_W - 50) / 5) for i in range(6)]


def _grid() -> dict[str, Rect]:
    """3 x 2 tiles of 140 px with 4 px gaps, ending at x 438."""
    layout: dict[str, Rect] = {}
    tile_w, tile_h, gap = 140, 123, 4
    for n in range(6):
        x = 11 + (tile_w + gap) * (n % 3)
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


def _info() -> dict[str, Rect]:
    # The text area spans the content width above one row of six buttons; ``InfoPage``
    # draws its text and its pictures into ``tText`` (``PICTURE_RECT``/``_TEXT_BOXES``
    # in ``haui/page/info.py``) and shows the panel's shortcuts on the row.
    layout: dict[str, Rect] = {"tText": (MARGIN, 65, CONTENT_W, 190)}
    layout.update(_six_buttons("bEntity", 259))
    return layout


def _camera() -> dict[str, Rect]:
    # The dedicated camera page: one large picture area between two columns of
    # buttons. ``CameraPage`` paints ``tView`` as its picture
    # (``PICTURE_RECT`` in ``haui/page/camera.py``: the widget's own rectangle),
    # so the columns stay clear of it.
    layout: dict[str, Rect] = {"tView": (65, 68, 320, 240)}
    for n in range(3):
        layout[f"bEntity{n + 1}"] = (MARGIN, 68 + 95 * n, 50, 50)
        layout[f"bEntity{n + 4}"] = (388, 68 + 95 * n, 50, 50)
    return layout


def _row() -> dict[str, Rect]:
    """Rows keep their 51 px pitch; a 40 px slider bar ends where its value text starts."""
    layout: dict[str, Rect] = {}
    for i in range(5):
        y = 56 + 51 * i
        r = f"r{i + 1}"
        layout.update(
            {
                f"{r}Slider": (282, y + 5, 118, 40),
                f"{r}SliderTxt": (400, y, 50, 50),
            }
        )
    return layout


def _select() -> dict[str, Rect]:
    layout: dict[str, Rect] = {}
    rows = (65, 128, 191, 254)
    for i, y in enumerate(rows):
        layout[f"bSelFull{i + 1}"] = (MARGIN, y, CONTENT_W, 55)
    for n in range(12):
        layout[f"bSel{n + 1}"] = (MARGIN + 144 * (n % 3), rows[n // 3], 136, 55)
    return layout


def _alarm() -> dict[str, Rect]:
    layout: dict[str, Rect] = {}
    cols = (MARGIN, MARGIN + 78, MARGIN + 156)
    rows = (60, 123, 186, 249)
    keys = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clr", "0", "Del")
    for i, key in enumerate(keys):
        layout[f"bKey{key}"] = (cols[i % 3], rows[i // 3], 70, 55)
    for i, y in enumerate(rows):
        layout[f"b{i + 1}Fnc"] = (250, y, RIGHT - 250, 55)
    return layout


def _weather() -> dict[str, Rect]:
    layout: dict[str, Rect] = {
        "tMainText": (MARGIN, 8, 136, 32),
        "tSubText": (MARGIN, 40, 136, 24),
        "tDate": (150, 8, RIGHT - 150, 32),
        "tTime": (176, 37, RIGHT - 176, 118),
        "tMainIcon": (MARGIN, 80, 72, 72),
        "d1Icon": (90, 93, 24, 24),
        "d2Icon": (90, 117, 24, 24),
        "d1Val": (118, 92, 56, 24),
        "d2Val": (118, 117, 56, 24),
    }
    for i in range(5):
        x = MARGIN + 86 * i  # 82 px columns, 4 px apart, ending at 438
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


LAYOUT: dict[str, dict[str, Rect]] = {
    "info": _info(),
    "camera": _camera(),
    "settings": {
        "tBrghtTitle": (MARGIN, 71, CONTENT_W, 32),
        "tBrghtIco": (22, 120, 32, 40),
        "hBrght": (78, 125, 295, 30),
        "tBrghtPct": (378, 120, 60, 40),
        "tBrghtDimIco": (22, 165, 32, 40),
        "hBrghtDim": (78, 170, 295, 30),
        "tBrghtDimPct": (378, 165, 60, 40),
    },
    "light": {
        "btLightFnc1": (MARGIN, 75, 50, 50),
        "btLightFnc2": (MARGIN, 133, 50, 50),
        "btLightFnc3": (MARGIN, 191, 50, 50),
        "btLightFnc4": (MARGIN, 249, 50, 50),
        "hBrightness": (180, 75, 95, 200),
        "hColorTemp": (180, 75, 95, 200),
        "tInfo": (280, 150, RIGHT - 280, 32),
    },
    "cover": {
        "hVertPos": (180, 75, 95, 200),
        "tInfo": (280, 150, RIGHT - 280, 32),
    },
    # The fan page mirrors the cover page's controls: two steppers around the
    # middle button, the vertical slider beside them, the reading below it.
    "fan": {
        "hVertPos": (180, 75, 95, 200),
        "tInfo": (280, 150, RIGHT - 280, 32),
    },
    "media": {
        # A 170 px sleeve at the left under the header, with the track rail beside it:
        # the title and artist across the rail's top, the progress bar under them, and
        # the transport trio below; the volume slider between its −/+ pair sits under the
        # sleeve. The cover art is drawn into exactly the sleeve's rectangle
        # (``haui/page/media.py`` ``ICON_RECT``), so its size is the sleeve's.
        "tIcon": (12, 76, 170, 170),
        "tMTitle": (196, 76, 242, 30),
        "tMInterpret": (196, 107, 242, 24),
        "jProgress": (196, 134, 242, 12),
        "bPrev": (225, 170, 50, 50),
        "bPlay": (290, 170, 50, 50),
        "bNext": (355, 170, 50, 50),
        "bVolDown": (12, 260, 50, 50),
        "hVolume": (70, 272, 310, 30),
        "bVolUp": (388, 260, 50, 50),
    },
    "row": _row(),
    "grid": _grid(),
    "select": _select(),
    "alarm": _alarm(),
    "climate": {
        "bFan": (MARGIN, 75, 50, 50),
        "bPreset": (MARGIN, 133, 50, 50),
        "bSwing": (MARGIN, 191, 50, 50),
        **_six_buttons("btMode", 259),
    },
    "timer": {
        "bStart": (165, 250, 60, 60),
        "bStop": (235, 250, 60, 60),
    },
    "vacuum": {
        "bFan": (MARGIN, 100, 60, 60),
        "bAction": (134, 100, 60, 60),
        "bHome": (256, 100, 60, 60),
        "bLocate": (378, 100, 60, 60),
        **_six_buttons("bEntity", 259),
    },
    "clock": _six_buttons("bEntity", 259),
    "weather": _weather(),
    "qr": {"qrCode": (MARGIN, 85, 180, 180)},
    "notify": {
        "tTextFull": (MARGIN, 70, CONTENT_W, 170),
        "tIcon": (MARGIN, 70, 134, 170),
        "tText": (154, 70, RIGHT - 154, 170),
        "bBtnLeft": (MARGIN, 253, 209, 55),
        "bBtnRight": (229, 253, 209, 55),
    },
    "about": {
        "tAbout1": (MARGIN, 64, CONTENT_W, 32),
        "tAbout2": (MARGIN, 96, CONTENT_W, 32),
        "p0": (28, 183, 50, 50),
        "p1": (28, 245, 50, 50),
        "tDeviceName": (147, 160, 290, 30),
        "tIP": (147, 190, 290, 24),
        "tTftVers": (147, 222, 145, 24),
        "tTftVersVal": (297, 222, RIGHT - 297, 24),
        "tYamlVers": (147, 246, 145, 24),
        "tYamlVersVal": (297, 246, RIGHT - 297, 24),
        "tHAUIVers": (147, 271, 145, 24),
        "tHAUIVersVal": (297, 271, RIGHT - 297, 24),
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
        "cover": {"hVertPos": _V_SLIDER},
        "fan": {"hVertPos": _V_SLIDER},
        "media": {
            "hVolume": _H_SLIDER,
            "tMTitle": {"xcen": 0, "font": 1},
            "tMInterpret": {"xcen": 0, "font": 0},
        },
        "row": {f"r{i + 1}Slider": _ROW_SLIDER for i in range(5)},
        # Send Component ID 2 (on press): tapping the time advances the clock's
        # cards. The portrait HMI copies it from this project (SIBLING_HMI).
        "clock": {"tTime": {"sendkey": 2}},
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

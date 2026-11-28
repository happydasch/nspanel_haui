"""Portrait (320x480) widget geometry for every page of ``nspanel_haui_portrait.HMI``.

The portrait TFT is a rotated sibling of the landscape project: same pages, same
object names and ids, different geometry. This module is the single source of truth
for that geometry; ``gen_layout.py --spec portrait`` applies it and refuses to run
when a page's visual widgets and this spec disagree. Both HMIs share the Python
``COMPONENTS`` registries, so every change needs its counterpart in
``landscape_layout.py``, and the other way round.

Layout rules (see ``docs/develop/nextion-editor.md``):

- 12 px side margins: content spans x 12..308.
- Pages with a header keep ``tHeader``/``tTitle`` across the top 50 px, with the four
  function buttons at its ends; content starts at y 50.
- Picture-only pages (clock, clocktwo, weather, system) use the whole height.
"""

from __future__ import annotations

from .theme import with_theme

Rect = tuple[int, int, int, int]

WIDTH = 320
HEIGHT = 480
MARGIN = 12
CONTENT_W = WIDTH - 2 * MARGIN  # 296
HEADER_H = 50


def _header(title: bool = True, buttons: bool = True) -> dict[str, Rect]:
    """Common header widgets of a page with function buttons."""
    layout: dict[str, Rect] = {"pGrid": (0, 0, WIDTH, HEIGHT)}
    if title:
        layout["tHeader"] = (0, 0, WIDTH, HEADER_H)
        layout["tTitle"] = (0, 0, WIDTH, HEADER_H)
    if buttons:
        layout.update(
            {
                "bFncLPri": (0, 0, 50, HEADER_H),
                "bFncLSec": (50, 0, 50, HEADER_H),
                "bFncRSec": (220, 0, 50, HEADER_H),
                "bFncRPri": (270, 0, 50, HEADER_H),
            }
        )
    return layout


def _about() -> dict[str, Rect]:
    layout = _header()
    del layout["tHeader"]  # the about page has no header background widget
    layout.update(
        {
            # the two about sentences word-wrap onto two lines each (PORTRAIT_ATTRS)
            "tAbout1": (12, 56, 296, 48),
            "tAbout2": (12, 104, 296, 48),
            "tDeviceName": (12, 160, 296, 30),
            "tIP": (12, 190, 296, 24),
            "tTftVers": (12, 271, 132, 24),
            "tTftVersVal": (158, 271, 150, 24),
            "tYamlVers": (12, 309, 132, 24),
            "tYamlVersVal": (158, 309, 150, 24),
            "tHAUIVers": (12, 347, 132, 24),
            "tHAUIVersVal": (158, 347, 150, 24),
            "p0": (12, 415, 50, 50),
            "p1": (72, 415, 50, 50),
        }
    )
    return layout


def _alarm() -> dict[str, Rect]:
    layout = _header()
    cols = (12, 114, 216)
    rows = (58, 121, 184, 247)
    keys = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clr", "0", "Del")
    for i, key in enumerate(keys):
        layout[f"bKey{key}"] = (cols[i % 3], rows[i // 3], 92, 55)
    layout.update(
        {
            "b1Fnc": (12, 352, 143, 55),
            "b2Fnc": (165, 352, 143, 55),
            "b3Fnc": (12, 412, 143, 55),
            "b4Fnc": (165, 412, 143, 55),
        }
    )
    return layout


def _blank() -> dict[str, Rect]:
    return {"hBlank": (0, 0, WIDTH, HEIGHT)}


def _climate() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "tTemp": (0, 54, WIDTH, 32),
            "bFan": (12, 95, 50, 50),
            "bPreset": (12, 151, 50, 50),
            "bSwing": (12, 207, 50, 50),
            # single set-point: up / number / down stacked vertically
            "bUp": (140, 92, 60, 50),
            "xSet": (60, 146, 200, 112),
            "tUnit": (270, 166, 32, 32),
            "bDown": (140, 262, 60, 50),
            # dual set-point: two stacked blocks, up/down to the right
            "xSet1": (70, 92, 150, 96),
            "tUnit1": (222, 112, 32, 32),
            "bUp1": (258, 92, 50, 50),
            "bDown1": (258, 142, 50, 50),
            "xSet2": (70, 200, 150, 96),
            "tUnit2": (222, 220, 32, 32),
            "bUp2": (258, 200, 50, 50),
            "bDown2": (258, 250, 50, 50),
        }
    )
    for i in range(6):
        layout[f"btMode{i + 1}"] = (10 + 50 * i, 417, 50, 50)
    return layout


def _entity_rows(layout: dict[str, Rect], y_rows: tuple[int, int]) -> None:
    """Six entity shortcut buttons as two rows of three."""
    for i in range(6):
        layout[f"bEntity{i + 1}"] = (35 + 100 * (i % 3), y_rows[i // 3], 50, 50)


def _clock() -> dict[str, Rect]:
    layout = _header(title=False, buttons=False)
    layout.update(
        {
            "tMainIcon": (224, 0, 96, 96),
            "tMainText": (10, 4, 210, 48),
            "tSubText": (10, 44, 210, 32),
            "tTime": (0, 120, WIDTH, 140),
            "tDate": (0, 262, WIDTH, 32),
        }
    )
    _entity_rows(layout, (357, 417))
    return layout


def _clocktwo() -> dict[str, Rect]:
    layout = _header(title=False, buttons=False)
    # 11 x 10 letter matrix, in reading order
    for k in range(110):
        layout[f"l{k + 1}"] = (17 + 26 * (k % 11), 90 + 30 * (k // 11), 24, 24)
    layout.update(
        {
            "s1": (17, 56, 24, 24),
            "s2": (277, 56, 24, 24),
            "s3": (17, 396, 24, 24),
            "s4": (277, 396, 24, 24),
            "tNotif": (136, 420, 48, 48),
        }
    )
    return layout


def _cover() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "bUp": (68, 96, 60, 60),
            "bStop": (68, 202, 60, 60),
            "bDown": (68, 308, 60, 60),
            "hVertPos": (146, 74, 90, 304),
            "tInfo": (12, 390, 296, 36),
        }
    )
    return layout


def _fan() -> dict[str, Rect]:
    # The fan page is the cover page with speed buttons: same three buttons on the
    # left, the same slider beside them and the same info line below. No page class
    # renders it yet, but the spec is complete, so the geometry cannot drift.
    layout = _header()
    layout.update(
        {
            "bUp": (68, 96, 60, 60),
            "bStop": (68, 202, 60, 60),
            "bDown": (68, 308, 60, 60),
            "hVertPos": (146, 74, 90, 304),
            "tInfo": (12, 390, 296, 36),
        }
    )
    return layout


def _grid() -> dict[str, Rect]:
    layout = _header()
    tile_w, tile_h = 147, 130
    for n in range(6):
        x = 11 + 151 * (n % 2)
        y = 56 + 132 * (n // 2)
        g = f"g{n + 1}"
        layout.update(
            {
                f"{g}Btn": (x, y, tile_w, tile_h),
                f"{g}Icon": (x + 40, y + 17, 66, 66),
                f"{g}Name": (x + 6, y + 89, 135, 32),
                f"{g}Overlay": (x, y, tile_w, tile_h),
                f"{g}Power": (x + 39, y + 16, 68, 68),
            }
        )
    return layout


def _info() -> dict[str, Rect]:
    # The info page carries the largest text area of any page above a row of six
    # mode buttons.
    layout = _header()
    layout["tText"] = (12, 55, 296, 335)
    for i in range(6):
        layout[f"btMode{i + 1}"] = (10 + 50 * i, 417, 50, 50)
    return layout


def _camera() -> dict[str, Rect]:
    # The dedicated camera page lays its picture area out the same way the info page
    # does, a little shorter so the area stays square-ish: ``CameraPage`` paints
    # ``tText`` as its picture (``PICTURE_RECT`` in ``haui/page/camera.py``).
    layout = _header()
    layout["tText"] = (12, 55, 290, 290)
    for i in range(6):
        layout[f"btMode{i + 1}"] = (10 + 50 * i, 417, 50, 50)
    return layout


def _light() -> dict[str, Rect]:
    layout = _header()
    for i in range(4):
        layout[f"btLightFnc{i + 1}"] = (12 + 82 * i, 417, 50, 50)
    layout.update(
        {
            # LightPage.PIC_COLOR_RECT_POS draws the colour marker relative to this
            "pColorWheel": (60, 124, 200, 200),
            "hBrightness": (112, 100, 95, 250),
            "hColorTemp": (112, 100, 95, 250),
            "bPower": (108, 160, 105, 95),
            "tInfo": (12, 373, 296, 32),
        }
    )
    return layout


def _media() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            # A 250 px sleeve at the top; under it the title and artist with the
            # favorites and group shortcuts on their right, then the progress bar,
            # the transport trio and the volume slider along the bottom.
            "tIcon": (35, 55, 250, 250),
            "tMTitle": (12, 314, 296, 28),
            "tMInterpret": (12, 342, 296, 22),
            "jProgress": (12, 365, 296, 6),
            "hVolume": (12, 435, 296, 30),
        }
    )
    for name, x in (("bPrev", 74), ("bPlay", 135), ("bNext", 196)):
        layout[name] = (x, 373, 50, 50)
    # Shortcut pair in the transport row: favorites left, speaker group right.
    for prefix, x in (("m1", 12), ("m2", 258)):
        layout[f"{prefix}Btn"] = layout[f"{prefix}Overlay"] = (x, 373, 50, 50)
        layout[f"{prefix}Icon"] = (x + 2, 375, 46, 46)
    return layout


def _notify() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "tTextFull": (12, 55, 296, 335),
            "tIcon": (12, 55, 296, 90),
            "tText": (12, 150, 296, 240),
            "bBtnLeft": (12, 411, 145, 55),
            "bBtnRight": (163, 411, 145, 55),
        }
    )
    return layout


def _qr() -> dict[str, Rect]:
    layout = _header()
    layout.update({"qrCodeBig": (40, 100, 240, 240), "qrCode": (70, 56, 180, 180)})
    for i, y in enumerate((246, 340)):
        q = f"q{i + 1}"
        layout.update(
            {
                f"{q}Icon": (12, y, 48, 32),
                f"{q}Title": (60, y, 248, 32),
                f"{q}Text": (12, y + 34, 296, 26),
                f"{q}TextAdd": (12, y + 60, 296, 26),
            }
        )
    return layout


def _row() -> dict[str, Rect]:
    layout = _header()
    for i in range(5):
        y = 52 + 78 * i
        row = i + 1
        layout.update(
            {
                f"r{row}Icon": (12, y + 1, 30, 26),
                f"r{row}Name": (46, y + 1, 262, 26),
                # Keep the tap-to-open hotspot clear of the control strip.
                f"r{row}Overlay": (12, y, CONTENT_W, 28),
                f"r{row}BtnUp": (32, y + 28, 56, 50),
                f"r{row}BtnStop": (132, y + 28, 56, 50),
                f"r{row}BtnDown": (232, y + 28, 56, 50),
                f"r{row}BtnText": (64, y + 28, 192, 50),
                f"r{row}Slider": (50, y + 32, 200, 42),
                f"r{row}SliderTxt": (256, y + 32, 52, 42),
                f"r{row}Toggle": (126, y + 28, 68, 50),
            }
        )
    return layout


def _select() -> dict[str, Rect]:
    layout = _header()
    for i in range(4):
        layout[f"bSelFull{i + 1}"] = (12, 56 + 118 * i, CONTENT_W, 55)
    for n in range(12):
        layout[f"bSel{n + 1}"] = (12 + 151 * (n % 2), 56 + 71 * (n // 2), 145, 55)
    return layout


def _settings() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "tBrghtTitle": (12, 60, 296, 32),
            "tBrghtIco": (12, 125, 44, 50),
            "hBrght": (64, 135, 184, 30),
            "tBrghtPct": (252, 125, 56, 50),
            "tBrghtDimIco": (12, 300, 44, 50),
            "hBrghtDim": (64, 310, 184, 30),
            "tBrghtDimPct": (252, 300, 56, 50),
        }
    )
    return layout


def _system() -> dict[str, Rect]:
    return {
        "tTitle": (0, 40, WIDTH, 32),
        "qrUrl": (90, 160, 140, 140),
        # the spinner sprite sheets are drawn at this position (gen_spinner.py)
        "hSpinner": (90, 160, 140, 140),
        "tMsg1": (0, 400, WIDTH, 24),
        "tMsg2": (0, 430, WIDTH, 24),
    }


def _timer() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "tMin": (30, 158, 110, 96),
            "tSpace": (140, 158, 40, 96),
            "tSec": (180, 158, 110, 96),
            "bStart": (78, 360, 72, 60),
            "bStop": (170, 360, 72, 60),
        }
    )
    for i, x in enumerate((35, 85, 185, 235)):
        layout[f"bUp{i + 1}"] = (x, 106, 50, 50)
        layout[f"bDown{i + 1}"] = (x, 260, 50, 50)
    return layout


def _vacuum() -> dict[str, Rect]:
    layout = _header()
    for i, name in enumerate(("bFan", "bAction", "bHome", "bLocate")):
        layout[name] = ((12, 91, 170, 248)[i], 80, 60, 60)
    layout["tStatus"] = (12, 160, 296, 32)
    _entity_rows(layout, (360, 420))
    return layout


def _weather() -> dict[str, Rect]:
    layout = _header(title=False, buttons=False)
    layout.update(
        {
            "tMainText": (10, 4, 300, 32),
            "tSubText": (10, 36, 300, 24),
            "tTime": (0, 64, WIDTH, 118),
            "tDate": (0, 182, WIDTH, 32),
            "tMainIcon": (40, 243, 72, 72),
            "d1Icon": (120, 255, 24, 24),
            "d1Val": (150, 254, 100, 24),
            "d2Icon": (120, 279, 24, 24),
            "d2Val": (150, 279, 100, 24),
        }
    )
    for i in range(5):
        x = 10 + 60 * i
        f = f"f{i + 1}"
        layout.update(
            {
                f"{f}Name": (x, 347, 58, 24),
                f"{f}Icon": (x, 371, 58, 48),
                f"{f}Val": (x, 419, 58, 24),
                f"{f}SubVal": (x, 443, 58, 24),
            }
        )
    return layout


PORTRAIT_LAYOUT: dict[str, dict[str, Rect]] = {
    "about": _about(),
    "alarm": _alarm(),
    "blank": _blank(),
    "camera": _camera(),
    "climate": _climate(),
    "clock": _clock(),
    "clocktwo": _clocktwo(),
    "cover": _cover(),
    "fan": _fan(),
    "grid": _grid(),
    "info": _info(),
    "light": _light(),
    "media": _media(),
    "notify": _notify(),
    "qr": _qr(),
    "row": _row(),
    "select": _select(),
    "settings": _settings(),
    "system": _system(),
    "timer": _timer(),
    "vacuum": _vacuum(),
    "weather": _weather(),
}


# Attribute overrides: ``isbr`` enables word wrap and ``font`` picks a smaller embedded
# font where the narrower widget would clip; the slider entries give every slider the
# landscape layout's cursor (see landscape_layout.py).
_H_SLIDER = {"wid": 10, "hig": 30, "pco": 15416}
_V_SLIDER = {"wid": 0, "hig": 0, "pco": 12678}
_ROW_SLIDER = {"wid": 0, "hig": 0, "pco": 19773}

PORTRAIT_ATTRS: dict[str, dict[str, dict[str, int]]] = {
    "about": {"tAbout1": {"isbr": 1}, "tAbout2": {"isbr": 1}},
    "grid": {f"g{i + 1}Power": {"font": 3} for i in range(6)},
    "row": {
        **{f"r{i + 1}Icon": {"font": 1} for i in range(5)},
        **{f"r{i + 1}Slider": _ROW_SLIDER for i in range(5)},
    },
    "settings": {"tBrghtTitle": {"font": 0}, "hBrght": _H_SLIDER, "hBrghtDim": _H_SLIDER},
    "light": {"hBrightness": _V_SLIDER, "hColorTemp": _V_SLIDER},
    "cover": {"hVertPos": _V_SLIDER},
    "media": {
        "hVolume": _H_SLIDER,
        "tMTitle": {"xcen": 0, "font": 1},
        "tMInterpret": {"xcen": 0, "font": 0},
    },
    # The portrait weather time/date are full-width, so the landscape ``xcen=2``
    # (right-aligned) attribute would push them against the screen edge.
    "weather": {"tTime": {"xcen": 1}, "tDate": {"xcen": 1}},
    # The portrait clock time uses font 6 (larger), which must survive HMI
    # regeneration.
    "clock": {"tTime": {"font": 6}},
}


# Generic spec interface read by gen_layout.py (``--spec portrait``).
HMI_NAME = "nspanel_haui_portrait.HMI"
# Touch settings (Send Component ID) are copied from the landscape project: the
# hub addresses both TFTs by the same widget names and expects the same events.
SIBLING_HMI = "nspanel_haui.HMI"
LAYOUT = PORTRAIT_LAYOUT
# Every solid widget's page-background colour is shared with the landscape HMI
ATTRS = with_theme(PORTRAIT_ATTRS)
PARTIAL = False  # every visual widget of every page must be in LAYOUT


def check_bounds() -> list[str]:
    """Return a description of every widget that leaves the 320x480 canvas."""
    problems = []
    for page, widgets in PORTRAIT_LAYOUT.items():
        for name, (x, y, w, h) in widgets.items():
            if x < 0 or y < 0 or x + w > WIDTH or y + h > HEIGHT:
                problems.append(f"{page}.{name}: ({x}, {y}, {w}, {h}) leaves the canvas")
    return problems


if __name__ == "__main__":
    for page, widgets in PORTRAIT_LAYOUT.items():
        print(f"{page}: {len(widgets)} widgets")
    for problem in check_bounds():
        print("ERROR", problem)

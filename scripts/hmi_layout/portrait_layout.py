"""Portrait (320x480) widget geometry for every page of ``nspanel_haui_portrait.HMI``.

The portrait TFT is a rotated sibling of the landscape project: same pages, same
object names and ids, different geometry. This module is the single source of truth
for that geometry; ``gen_layout.py --spec portrait`` applies it and refuses to run
when a page's visual widgets and this spec disagree. Both HMIs share the Python
``COMPONENTS`` registries, so every change needs its counterpart in
``landscape_layout.py``, and the other way round.

Layout rules (see ``docs/develop/nextion-editor.md``):

- 12 px side margins: content spans x 12..308. The light, media, cover, fan, info and
  camera pages run the full width, x 10..309.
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
            "tTemp": (0, 60, WIDTH, 32),
            "bFan": (12, 123, 50, 50),
            "bPreset": (12, 179, 50, 50),
            "bSwing": (12, 235, 50, 50),
            # single set-point: up / number / down stacked vertically
            "bUp": (140, 120, 60, 50),
            "xSet": (60, 174, 200, 112),
            "tUnit": (270, 194, 32, 32),
            "bDown": (140, 290, 60, 50),
            # dual set-point: two stacked blocks, up/down to the right
            "xSet1": (70, 120, 150, 96),
            "tUnit1": (222, 140, 32, 32),
            "bUp1": (258, 120, 50, 50),
            "bDown1": (258, 170, 50, 50),
            "xSet2": (70, 228, 150, 96),
            "tUnit2": (222, 248, 32, 32),
            "bUp2": (258, 228, 50, 50),
            "bDown2": (258, 278, 50, 50),
        }
    )
    for name, rect in (
        ("btMode1", (35, 367, 50, 50)),
        ("btMode2", (135, 367, 50, 50)),
        ("btMode3", (235, 367, 50, 50)),
        ("btMode4", (35, 420, 50, 50)),
        ("btMode5", (135, 420, 50, 50)),
        ("btMode6", (235, 420, 50, 50)),
    ):
        layout[name] = rect
    return layout


def _entity_rows(layout: dict[str, Rect], y_rows: tuple[int, int]) -> None:
    """Six entity shortcut buttons as two rows of three."""
    for i in range(6):
        layout[f"bEntity{i + 1}"] = (35 + 100 * (i % 3), y_rows[i // 3], 50, 50)


def _entity_labels(y_rows: tuple[int, int]) -> dict[str, Rect]:
    """The six shortcut labels, one across the lower edge of each button."""
    return {f"tEntity{i + 1}": (35 + 100 * (i % 3), y_rows[i // 3], 50, 24) for i in range(6)}


def _entity_overlays(y_rows: tuple[int, int]) -> dict[str, Rect]:
    """The six tap hotspots: each covers its button and the label under it.

    The hotspot is what the display reports to the hub, so the whole shortcut taps
    like its button; its own Touch Press/Release code forwards the press look.
    """
    return {f"oEntity{i + 1}": (35 + 100 * (i % 3), y_rows[i // 3], 50, 68) for i in range(6)}


def _clock() -> dict[str, Rect]:
    layout = _header(title=False, buttons=False)
    layout.update(
        {
            "tIcon": (224, 0, 96, 96),
            # The clock's two reading lines, stacked at the page's left edge: the entries
            # of "Top line" in font 2 and those of "Small line" in font 1.
            "tTop": (10, 10, 210, 48),
            "tTopSmall": (10, 52, 210, 32),
            "tTime": (0, 154, WIDTH, 118),
            "tDate": (0, 268, WIDTH, 32),
            # The plate behind the two shortcut rows: full width, from above the first
            # row of buttons to the page's lower edge.
            "tBack": (0, 329, WIDTH, 145),
        }
    )
    _entity_rows(layout, (335, 400))
    layout.update(_entity_labels((378, 443)))
    layout.update(_entity_overlays((335, 400)))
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


def _right_tiles(x: int, y: int, w: int, h: int, pitch: int) -> dict[str, Rect]:
    """The five buttons down the right edge, ``bAdd1`` … ``bAdd5``."""
    return {f"bAdd{n + 1}": (x, y + pitch * n, w, h) for n in range(5)}


def _cover() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "bUp": (30, 112, 60, 60),
            "bStop": (30, 218, 60, 60),
            "bDown": (30, 324, 60, 60),
            "hPos": (115, 90, 90, 304),
            "tInfo": (10, 430, 300, 36),
        }
    )
    layout.update(_right_tiles(212, 90, 96, 40, 66))
    return layout


def _fan() -> dict[str, Rect]:
    # Same controls as the cover page: two steppers around the middle button, the
    # vertical slider beside them, the reading line below — with the power tile the
    # light page carries.
    layout = _header()
    layout.update(
        {
            "bUp": (30, 112, 60, 60),
            "bSet": (30, 218, 60, 60),
            "bDown": (30, 324, 60, 60),
            "hSpeed": (115, 90, 90, 304),
            "bPower": (108, 176, 105, 95),
            "tInfo": (10, 430, 300, 36),
        }
    )
    layout.update(_right_tiles(212, 90, 96, 40, 66))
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
                # the power button in the tile's top-right corner, over the icon's own
                f"{g}Power": (x + tile_w - 68, y, 68, 68),
            }
        )
    return layout


def _info() -> dict[str, Rect]:
    # The info page carries the largest text area of any page, above a block of six
    # buttons that show the panel's shortcuts.
    layout = _header()
    layout["tText"] = (10, 60, 300, 280)
    _entity_rows(layout, (345, 412))
    layout.update(_entity_labels((388, 450)))
    return layout


def _camera() -> dict[str, Rect]:
    # The dedicated camera page lays its picture area out the same way the info page
    # does, its own width and height taken from that page's text area so a picture
    # fills the page: ``CameraPage`` paints ``tView`` as its picture
    # (``PICTURE_RECT`` in ``haui/page/camera.py``), with its shortcuts in a 3 x 2
    # block below it, each button's label across its lower edge.
    layout = _header()
    layout["tView"] = (10, 60, 300, 270)
    _entity_rows(layout, (335, 400))
    layout.update(_entity_labels((378, 443)))
    layout.update(_entity_overlays((335, 400)))
    return layout


def _light() -> dict[str, Rect]:
    layout = _header()
    # Four buttons across the full width: 10, 93, 176, 260, ending at 309.
    for i, x in enumerate((10, 93, 176, 260)):
        layout[f"btLightFnc{i + 1}"] = (x, 420, 50, 50)
    layout.update(
        {
            # LightPage.PIC_COLOR_RECT_POS draws the colour marker relative to this
            "pColorWheel": (60, 124, 200, 200),
            "hBrightness": (112, 100, 95, 250),
            "hColorTemp": (112, 100, 95, 250),
            "bPower": (108, 160, 105, 95),
            # The reading sits under the track, as on the cover and fan pages;
            # its own height keeps it clear of the four function buttons at y 420.
            "tInfo": (10, 370, 300, 32),
        }
    )
    layout.update(_right_tiles(212, 98, 96, 40, 53))
    return layout


def _media() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            # The progress bar is the full width in the strip along the bottom edge, then
            # the track title and artist, a 170 px sleeve, and the transport trio beside
            # it over the volume slider between its −/+ pair.
            "jProgress": (0, 470, WIDTH, 10),
            "tMTitle": (10, 60, 300, 40),
            "tMInterpret": (10, 102, 300, 32),
            "tIcon": (75, 150, 170, 170),
            "bPrev": (52, 337, 50, 50),
            "bPlay": (135, 337, 50, 50),
            "bNext": (218, 337, 50, 50),
            "bVolDown": (10, 406, 50, 50),
            "hVolume": (68, 418, 184, 30),
            "bVolUp": (260, 406, 50, 50),
        }
    )
    return layout


def _notify() -> dict[str, Rect]:
    layout = _header()
    layout.update(
        {
            "tTextFull": (12, 60, 296, 335),
            "tIcon": (12, 60, 296, 90),
            "tText": (12, 155, 296, 240),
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
                f"r{row}Slider": (35, y + 32, 210, 42),
                f"r{row}SliderTxt": (260, y + 32, 50, 50),
                f"r{row}Toggle": (260, y + 28, 50, 50),
            }
        )
    return layout


def _select() -> dict[str, Rect]:
    layout = _header()
    for i in range(4):
        layout[f"bSelFull{i + 1}"] = (12, 59 + 88 * i, CONTENT_W, 55)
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
            "tBrghtDimIco": (12, 191, 44, 50),
            "hBrghtDim": (64, 201, 184, 30),
            "tBrghtDimPct": (252, 191, 56, 50),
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
    # The status line under the header, the four actions in a row beneath it and the two
    # extra buttons (rooms, spot) at the foot. The HMI hides the extra buttons in its
    # Preinitialize event; only a vacuum that offers what they do shows them.
    layout = _header()
    for i, name in enumerate(("bFan", "bAction", "bHome", "bLocate")):
        layout[name] = (11 + 79 * i, 100, 60, 60)
    # The second tile sits one pixel higher in the HMI.
    layout["bAdd1"] = (11, 420, 145, 50)
    layout["bAdd2"] = (164, 419, 145, 50)
    layout["tStatus"] = (10, 60, 300, 32)
    return layout


def _weather() -> dict[str, Rect]:
    # The condition icon on the left, the top line beside it, then the time and its date
    # line across the middle above the forecast row: the date sits under the time, where
    # the landscape project keeps it beside the top line.
    layout = _header(title=False, buttons=False)
    layout.update(
        {
            "tIcon": (0, 0, 96, 96),
            "tTop": (100, 28, 210, 48),
            "tTime": (0, 154, WIDTH, 118),
            "tDate": (0, 268, WIDTH, 32),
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
# cursor the project compiles (a 1 px line across the track, in the track's colour, see
# landscape_layout.py), and the cover and fan pages' track is 5 px narrower.
_H_SLIDER = {"wid": 1, "hig": 30, "pco": 12678}
_V_SLIDER = {"wid": 95, "hig": 1, "pco": 12678}
_V_SLIDER_NARROW = {"wid": 90, "hig": 1, "pco": 12678}
_ROW_SLIDER = {"wid": 1, "hig": 40, "pco": 12678}

PORTRAIT_ATTRS: dict[str, dict[str, dict[str, int]]] = {
    "about": {"tAbout1": {"isbr": 1}, "tAbout2": {"isbr": 1}},
    "grid": {f"g{i + 1}Power": {"font": 3} for i in range(6)},
    "row": {
        **{f"r{i + 1}Icon": {"font": 1} for i in range(5)},
        **{f"r{i + 1}Slider": _ROW_SLIDER for i in range(5)},
    },
    "settings": {"tBrghtTitle": {"font": 0}, "hBrght": _H_SLIDER, "hBrghtDim": _H_SLIDER},
    "light": {"hBrightness": _V_SLIDER, "hColorTemp": _V_SLIDER},
    "cover": {"hPos": _V_SLIDER_NARROW},
    "fan": {"hSpeed": _V_SLIDER_NARROW},
    "media": {
        "hVolume": _H_SLIDER,
        # Centred in the rail, as the landscape page's two lines are.
        "tMTitle": {"xcen": 1, "font": 1},
        "tMInterpret": {"xcen": 1, "font": 0},
    },
    # The portrait weather time/date are full-width, so the landscape ``xcen=2``
    # (right-aligned) attribute would push them against the screen edge.  The top line
    # beside the icon is right-aligned instead: it grows towards the icon as it fills,
    # so the temperature and the entries meet the date block's right edge.  Its font 2
    # (``WeatherPage.TOP_LINE``) must survive regeneration, as the clock time's does.
    "weather": {
        "tTime": {"xcen": 1},
        "tDate": {"xcen": 1},
        # The top line's storage matches ``WeatherPage.TOP_LINE``: 40 bytes, so a two-entry
        # line is cut by the 206 px it is shown in, not by what the widget can store.
        "tTop": {"xcen": 2, "font": 2, "txt_maxl": 40},
    },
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

from __future__ import annotations

import datetime
import re
import zoneinfo
from typing import Any

from ..abstract.component import Component, ComponentRegistry
from ..abstract.haui_page import HAUIPage
from ..abstract.haui_panel import HAUIPanel
from ..mapping.descriptor import PageDescriptor, PageOption, _
from ..mapping.icons import ICO_MESSAGE, ICO_SPECIAL
from ..utils.color import contrast_ratio, mix_rgb565
from .clock_common import (
    background_commands,
    background_day_night_option,
    background_option,
    background_picture_id,
    background_season_option,
    release_ticks,
    set_background_mode,
    subscribe_ticks,
)

MATRIX = {
    "en": (
        "ITLISBFAMPM"  # 0
        "ACQUARTERDC"  # 11
        "TWENTYFIVEX"  # 22
        "HALFBTENFTO"  # 33
        "PASTERUNINE"  # 44
        "ONESIXTHREE"  # 55
        "FOURFIVETWO"  # 66
        "EIGHTELEVEN"  # 77
        "SEVENTWELVE"  # 88
        "TENSE[O']CLOCK"  # 99
    ),
    "de": (
        "ESKISTAFÜNF"  # 0
        "ZEHNZWANZIG"  # 11
        "DREIVIERTEL"  # 22
        "VORFUNKNACH"  # 33
        "HALBAELFÜNF"  # 44
        "EINSXAMZWEI"  # 55
        "DREIPMJVIER"  # 66
        "SECHSNLACHT"  # 77
        "SIEBENZWÖLF"  # 88
        "ZEHNEUNKUHR"  # 99
    ),
    "pl": (
        "ZAEKWADRANS"  # 0
        "DWADZIEŚCIA"  # 11
        "DZIESIĘĆ[PI]ĘĆ"  # 22
        "WPÓŁPODOESR"  # 33
        "[PI]ERWSZA[PI]ĄTA"  # 44
        "DRUGATRZE[CI]A"  # 55
        "ÓSMACZWARTA"  # 66
        "SZÓSTA[SI]ÓDMA"  # 77
        "DWUD[ZI]EWS[IĄ]TA"  # 88
        "[JE]DENASTAIEJ"  # 99
    ),
}

MATRIX_WORDS: dict[str, dict] = {
    "en": {
        "it-is": [0, 1, 3, 4],  # it is
        "am": [7, 8],  # am
        "pm": [9, 10],  # pm
        "to": [42, 43],  # to
        "past": [44, 45, 46, 47],  # past
        #
        "five-u": [28, 29, 30, 31],  # five
        "ten-u": [38, 39, 40],  # ten
        "quarter-u": [13, 14, 15, 16, 17, 18, 19],  # quarter
        "twenty-u": [22, 23, 24, 25, 26, 27],  # twenty
        "half-u": [33, 34, 35, 36, 44, 45, 46, 47],  # half past
        #
        "one": [55, 56, 57],  # one
        "two": [74, 75, 76],  # two
        "three": [61, 62, 63, 64, 65],  # three
        "four": [66, 67, 68, 69],  # four
        "five": [70, 71, 72, 73],  # five
        "six": [58, 59, 60],  # six
        "seven": [88, 89, 90, 91, 92],  # seven
        "eight": [77, 78, 79, 80, 81],  # eight
        "nine": [51, 52, 53, 54],  # nine
        "ten": [99, 100, 101],  # ten
        "eleven": [82, 83, 84, 85, 86, 87],  # eleven
        "twelve": [93, 94, 95, 96, 97, 98],  # twelve
        "oclock": [104, 105, 106, 107, 108, 109],  # oclock
    },
    "de": {
        "it-is": [0, 1, 3, 4, 5],  # es is
        "am": [],  # am
        "pm": [],  # pm
        "to": [33, 34, 35],  # vor
        "past": [40, 41, 42, 43],  # nach
        "five-u": [7, 8, 9, 10],  # fünf
        "ten-u": [11, 12, 13, 14],  # zehn
        "quarter-u": [26, 27, 28, 29, 30, 31, 32],  # viertel, in dreiviertel
        "twenty-u": [15, 16, 17, 18, 19, 20, 21],  # zwanzig
        "half-u": [44, 45, 46, 47],  # halb
        #
        # ein uhr, but halb eins and viertel vor eins
        "one": {"oclock": [55, 56, 57], "*": [55, 56, 57, 58]},
        "two": [62, 63, 64, 65],  # zwei
        "three": [66, 67, 68, 69],  # drei
        "four": [73, 74, 75, 76],  # vier
        "six": [77, 78, 79, 80, 81],  # sechs
        "seven": [88, 89, 90, 91, 92, 93],  # sieben
        "eight": [84, 85, 86, 87],  # acht
        "nine": [102, 103, 104, 105],  # neun
        "eleven": [49, 50, 51],  # elf
        "twelve": [94, 95, 96, 97, 98],  # zwölf
        "five": [51, 52, 53, 54],  # fünf
        "ten": [99, 100, 101, 102],  # zehn
        "oclock": [107, 108, 109],  # uhr
    },
    "pl": {
        "it-is": [],  # -
        "am": [],  # am
        "pm": [],  # pm
        "to": [0, 1],  # za
        "past": [37, 38],  # po
        "five-u": [30, 31, 32],  # piec
        "ten-u": [22, 23, 24, 25, 26, 27, 28, 29],  # dziesiec
        "quarter-u": [3, 4, 5, 6, 7, 8, 9, 10],  # kwadrans
        "twenty-u": [11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21],  # dwadziescia
        "half-u": [33, 34, 35, 36, 39, 40],  # wpol do
        "one": {
            "*": [44, 45, 46, 47, 48, 49, 108, 109],  # pierwszej
            "to": [44, 45, 46, 47, 48, 49, 50],  # pierwsza
            "oclock": [44, 45, 46, 47, 48, 49, 50],  # pierwsza
        },
        "two": {
            "*": [55, 56, 57, 58, 107, 108, 109],  # drugiej
            "to": [55, 56, 57, 58, 59],  # druga
            "oclock": [55, 56, 57, 58, 59],  # druga
        },
        "three": {
            "*": [60, 61, 62, 63, 64, 108, 109],  # trzeciej
            "to": [60, 61, 62, 63, 64, 65],  # trzecia
            "oclock": [60, 61, 62, 63, 64, 65],  # trzecia
        },
        "four": {
            "*": [70, 71, 72, 73, 74, 75, 108, 109],  # czwartej
            "to": [70, 71, 72, 73, 74, 75, 76],  # czwarta
            "oclock": [70, 71, 72, 73, 74, 75, 76],  # czwarta
        },
        "five": {
            "*": [51, 52, 53, 108, 109],  # piatej
            "to": [51, 52, 53, 54],  # piata
            "oclock": [51, 52, 53, 54],  # piata
        },
        "six": {
            "*": [77, 78, 79, 80, 81, 108, 109],  # szostej
            "to": [77, 78, 79, 80, 81, 82],  # szosta
            "oclock": [77, 78, 79, 80, 81, 82],  # szosta
        },
        "seven": {
            "*": [83, 84, 85, 86, 108, 109],  # siodmej
            "to": [83, 84, 85, 86, 87],  # siodma
            "oclock": [83, 84, 85, 86, 87],  # siodma
        },
        "eight": {
            "*": [66, 67, 68, 108, 109],  # osmej
            "to": [66, 67, 68, 69],  # osma
            "oclock": [66, 67, 68, 69],  # osma
        },
        "nine": {
            "*": [91, 92, 93, 94, 96, 97, 108, 109],  # dziewiątej
            "to": [91, 92, 93, 94, 96, 97, 98],  # dziewiąta
            "oclock": [91, 92, 93, 94, 96, 97, 98],  # dziewiąta
        },
        "ten": {
            "*": [91, 92, 93, 95, 96, 97, 108, 109],  # dziesiątej
            "to": [91, 92, 93, 95, 96, 97, 98],  # dziesiąta
            "oclock": [91, 92, 93, 95, 96, 97, 98],  # dziesiąta
        },
        "eleven": {
            "*": [99, 100, 101, 102, 103, 104, 105, 108, 109],  # jedenstej
            "to": [99, 100, 101, 102, 103, 104, 105, 106],  # jedensta
            "oclock": [99, 100, 101, 102, 103, 104, 105, 106],  # jedensta
        },
        "twelve": {
            "*": [88, 89, 90, 102, 103, 104, 105, 108, 109],  # dwunastej
            "to": [88, 89, 90, 102, 103, 104, 105, 106],  # dwunasta
            "oclock": [88, 89, 90, 102, 103, 104, 105, 106],  # dwunasta
        },
        "oclock": [],  # -
    },
}

NEXT_HOUR_START = {
    "en": 35,
    "de": 25,
    "pl": 30,
}

HOUR_WORDS = [
    "twelve",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
]

MINUTE_RANGES: dict[str, list[tuple[int, int, list[str]]]] = {
    "en": [
        (5, 10, ["five-u", "past"]),
        (10, 15, ["ten-u", "past"]),
        (15, 20, ["quarter-u", "past"]),
        (20, 25, ["twenty-u", "past"]),
        (25, 30, ["twenty-u", "five-u", "past"]),
        (30, 35, ["half-u"]),
        (35, 40, ["twenty-u", "five-u", "to"]),
        (40, 45, ["twenty-u", "to"]),
        (45, 50, ["quarter-u", "to"]),
        (50, 55, ["ten-u", "to"]),
        (55, 60, ["five-u", "to"]),
    ],
    # German counts to the coming half hour, so :25 is "fünf vor halb zwei"
    # and :35 "fünf nach halb zwei": one of vor/nach, never both. The
    # three-quarter mark keeps VIERTEL and says vor.
    "de": [
        (5, 10, ["five-u", "past"]),
        (10, 15, ["ten-u", "past"]),
        (15, 20, ["quarter-u", "past"]),
        (20, 25, ["twenty-u", "past"]),
        (25, 30, ["five-u", "to", "half-u"]),
        (30, 35, ["half-u"]),
        (35, 40, ["five-u", "past", "half-u"]),
        (40, 45, ["twenty-u", "to"]),
        (45, 50, ["quarter-u", "to"]),
        (50, 55, ["ten-u", "to"]),
        (55, 60, ["five-u", "to"]),
    ],
}
MINUTE_RANGES["pl"] = MINUTE_RANGES["en"]  # Polish counts from the hour too

INDEX_LETTER_START = 2
INDEX_LETTER_LENGTH = 110
INDEX_SPECIAL_START = 112
INDEX_SPECIAL_LENGTH = 4


# How far unlit letters stand off a light picture: a soft watermark, well
# below the lit words.
UNLIT_LETTER_CONTRAST = 1.4


def unlit_letter_color(page: Any) -> int:
    """Tone for the unlit letters on the picture the page shows.

    Dark pictures use the card tone; light ones mix towards the text colour
    just enough to stay a faint grid.
    """
    if page._background_variant != "light":
        return page.get_color("component_background")
    page_color = page.get_color("background")
    text_color = page.get_color("text")
    low, high = 0.0, 1.0
    while high - low > 0.01:
        middle = (low + high) / 2
        mixed = mix_rgb565(page_color, text_color, middle)
        if contrast_ratio(mixed, page_color) < UNLIT_LETTER_CONTRAST:
            low = middle
        else:
            high = middle
    return mix_rgb565(page_color, text_color, high)


class ClockTwoPage(HAUIPage):
    USE_SYSTEM_COLORS = False
    DESCRIPTOR = PageDescriptor(
        type_key="clocktwo",
        page_name="clocktwo",
        page_id=9,
        label=_("Clock Two"),
        description=_("Word-clock display in multiple languages."),
        category="backgrounds",
        options=[
            background_option(),
            background_season_option(),
            background_day_night_option(),
            PageOption(
                key="clock_language",
                kind="select",
                default="en",
                label=_("Clock language"),
                description=_("Language for the word clock text matrix."),
                section=_("Appearance"),
                choices=[("en", _("English")), ("de", _("German")), ("pl", _("Polish"))],
            ),
            PageOption(
                key="show_ampm",
                kind="bool",
                default=False,
                label=_("Show AM/PM"),
                description=_("Show AM/PM indicator on the word clock display."),
                section=_("Time"),
            ),
            PageOption(
                key="show_intro_text",
                kind="bool",
                default=True,
                label=_("Show intro text"),
                description=_("Show intro text ('IT IS') at start of word clock display."),
                section=_("Time"),
            ),
            PageOption(
                key="show_intro_text_full_hour",
                kind="bool",
                default=False,
                label=_("Show intro text on full hour"),
                description=_("Show 'IT IS' text on full hour (e.g. 'IT IS FIVE OCLOCK')."),
                section=_("Time"),
            ),
            PageOption(
                key="off_color",
                kind="color",
                label=_("Off-letter color"),
                description=_("Leave empty to use the color that matches the background."),
                section=_("Colors"),
            ),
            PageOption(
                key="letter_color",
                kind="color",
                label=_("Active letter color"),
                description=_("Leave empty to use the color that matches the background."),
                section=_("Colors"),
            ),
            PageOption(
                key="special_color",
                kind="color",
                label=_("Special letter color"),
                description=_("Leave empty to use the color that matches the background."),
                section=_("Colors"),
            ),
            PageOption(
                key="show_notifications",
                kind="bool",
                default=True,
                label=_("Show notifications"),
                description=_("Show notification indicator icon on the word clock screen."),
                section=_("Notifications"),
            ),
        ],
        icon="mdi:clock-edit-outline",
        has_nav_buttons=False,
    )

    # components, skipping l1-110 and s1-4 (letters); no header buttons
    COMPONENTS = ComponentRegistry(
        t_notif=Component(116, "tNotif"),
    )

    # panel

    def prepare(self) -> None:
        self._show_notifications = True
        self._letter_current_state: list[bool] = []
        self._special_current_state: list[bool] = []
        self._clock_letters: list[str] = []
        self._light_background = False

    def page_load_commands(self, panel: HAUIPanel) -> list[str]:
        return [*background_commands(self, panel), *super().page_load_commands(panel)]

    def read_options(self, panel: HAUIPanel) -> None:
        """Read the word clock's options; each panel shown on the page reads them anew."""
        set_background_mode(self, panel)
        self._off_color = self.option(panel, "off_color")
        if self._off_color in (None, ""):
            self._off_color = unlit_letter_color(self)
        self._letter_color = self.option(panel, "letter_color")
        if self._letter_color in (None, ""):
            self._letter_color = self.get_color("component_text")
        if self._light_background and self._letter_color == 65535:
            self._letter_color = self.get_color("component_text")
        self._special_color = self.option(panel, "special_color")
        if self._special_color in (None, ""):
            self._special_color = self.get_color("component_accent")
        self._clock_language = self.option(panel, "clock_language")
        self._show_ampm = self.option(panel, "show_ampm")
        self._show_intro_text = self.option(panel, "show_intro_text")
        self._show_intro_text_full_hour = self.option(panel, "show_intro_text_full_hour")

    def start_panel(self, panel: HAUIPanel) -> None:
        self.read_options(panel)
        subscribe_ticks(self, with_date=False)
        # Preinitialize skips widget 112 (the top-left dot), not the grid
        # picture; send the dot's crop or it stays dark on a light background.
        self.send_cmd(
            f"{self.get_special_component(0).name}.picc={background_picture_id(self, panel)}"
        )
        # Register notification indicator with the shared blinker
        self.app.controller["notification"].set_blinker_callback(self._refresh_notif)
        # notification
        self._show_notifications = self.option(panel, "show_notifications")
        self.set_function_component(
            self.COMPONENTS.t_notif,
            self.COMPONENTS.t_notif.name,
            visible=self._show_notifications,
        )

    def render_panel(self, panel: HAUIPanel) -> None:
        # The whole matrix again, not only the letters that changed: a command
        # the display lost — a Nextion RX overflow — leaves a letter dark or
        # lit, and the tick's delta would never correct it. A render is where
        # that is repaired.
        self.write_matrix()
        self.update_interface()
        self.app.controller["notification"].blinker.refresh()

    def _stop_panel(self, panel: HAUIPanel) -> None:
        release_ticks(self, with_date=False)

    # clock

    def write_matrix(self) -> None:
        """Write the whole letter matrix: every letter's text and unlit colour.

        Every render starts here, so nothing a lost command left behind on the
        display survives it.
        """
        pattern = re.compile(r"\[([^\]]+)\]|.")
        self._clock_letters = [
            (match.group(1) if match.group(1) else match.group(0)) or ""
            for match in pattern.finditer(MATRIX[self._clock_language])
        ]
        letter_components = []
        special_components = []
        specials = []
        for i in range(INDEX_LETTER_LENGTH):
            component = self.get_letter_component(i)
            letter_components.append(component)
        for i in range(INDEX_SPECIAL_LENGTH):
            component = self.get_special_component(i)
            special_components.append(component)
            specials.append(ICO_SPECIAL)
        components = letter_components + special_components
        components_text = self._clock_letters + specials
        with self.rec_cmd:
            for component, component_text in zip(components, components_text, strict=True):
                self.set_component_text_color(component, self._off_color)
                self.set_component_text(component, text=component_text or "")
        self._letter_current_state = [False] * INDEX_LETTER_LENGTH
        self._special_current_state = [False] * INDEX_SPECIAL_LENGTH

    def update_interface(self) -> None:
        timezone = self.app.get_timezone()
        current_time = datetime.datetime.now(tz=zoneinfo.ZoneInfo(timezone))
        letters_active, specials_active, time_words = self.get_matrix_from_time(current_time)

        matrix_text = ""
        for letter_index in range(INDEX_LETTER_LENGTH):
            if letters_active[letter_index] is True:
                if letter_index > 0 and letters_active[letter_index - 1] is False:
                    matrix_text += " "
                matrix_text += self._clock_letters[letter_index]
        self.log(f"text: {matrix_text} for words: {' '.join(time_words)}")
        for i, old, new in zip(
            range(INDEX_LETTER_LENGTH), self._letter_current_state, letters_active, strict=True
        ):
            component = self.get_letter_component(i)
            if old != new:
                if new is True:
                    self.set_component_text_color(component, self._letter_color)
                else:
                    self.set_component_text_color(component, self._off_color)
                self._letter_current_state[i] = new
        for i, old, new in zip(
            range(INDEX_SPECIAL_LENGTH), self._special_current_state, specials_active, strict=True
        ):
            component = self.get_special_component(i)
            if old != new:
                if new is True:
                    self.set_component_text_color(component, self._special_color)
                else:
                    self.set_component_text_color(component, self._off_color)
                self._special_current_state[i] = new

    def get_matrix_from_time(
        self, time: datetime.datetime
    ) -> tuple[list[bool], list[bool], list[str]]:
        words_index = MATRIX_WORDS[self._clock_language]
        time_words, specials = self.get_words_from_time(time)
        letters_active = [False] * INDEX_LETTER_LENGTH
        specials_active = [False] * INDEX_SPECIAL_LENGTH

        for word in time_words:
            if word in words_index:
                lit = words_index[word]
                if isinstance(lit, list):
                    # list with letters
                    for i in lit:
                        letters_active[i] = True
                elif isinstance(lit, dict):
                    # dict rules: a tuple key needs every word, a string key
                    # that word, "*" is the fallback
                    lit_key: tuple | str | None = None
                    for key in lit.keys():
                        if isinstance(key, tuple):
                            lit_key = key
                            for k in key:
                                if k not in time_words:
                                    lit_key = None
                                    break
                        elif key in time_words:
                            lit_key = key
                            break
                        if lit_key is not None:
                            break
                    if lit_key is None and "*" in lit:
                        lit_key = "*"
                    if lit_key is not None:
                        for i in lit[lit_key]:
                            letters_active[i] = True

        for idx in range(INDEX_SPECIAL_LENGTH):
            specials_active[idx] = specials[idx]

        return letters_active, specials_active, time_words

    def get_words_from_time(self, time: datetime.datetime) -> tuple[list[str], list[bool]]:
        minutes = time.minute
        hours = time.hour % 12
        words = []
        # intro text: always, only on the full hour, or never
        if self._show_intro_text or (minutes < 5 and self._show_intro_text_full_hour):
            words += ["it-is"]
        # set minutes
        for start, end, range_words in MINUTE_RANGES[self._clock_language]:
            if start <= minutes < end:
                words += range_words
                break
        # adjust the hour based on minutes
        temp_hours = hours
        if minutes >= NEXT_HOUR_START[self._clock_language]:
            temp_hours = (hours + 1) % 12
        words.append(HOUR_WORDS[temp_hours])
        # on full hours
        if minutes < 5:
            words += ["oclock"]
        # am/pm
        if self._show_ampm:
            if time.hour >= 12:
                words.append("pm")
            else:
                words.append("am")

        # specials
        specials = [i < minutes % 5 for i in range(INDEX_SPECIAL_LENGTH)]

        return words, specials

    def get_letter_component(self, idx: int) -> Component:
        return Component(INDEX_LETTER_START + idx, f"l{idx + 1}")

    def get_special_component(self, idx: int) -> Component:
        return Component(INDEX_SPECIAL_START + idx, f"s{idx + 1}")

    def _refresh_notif(self) -> None:
        if not self._show_notifications:
            return
        notification = self.app.controller["notification"]
        notif_blinker = notification.blinker
        if notif_blinker.new_notifications:
            color = self.get_color("component_accent")
            visible = datetime.datetime.now().second % 2 == 0
        else:
            color = self.get_color("component_text")
            visible = notification.has_notifications()
        # Batch so the icon update doesn't interleave with a panel render.
        with self.rec_cmd:
            self.update_function_component(
                self.COMPONENTS.t_notif.name,
                icon=ICO_MESSAGE,
                visible=visible,
                color=color,
            )

    # callback

    def callback_update_time(self, cb_args: dict[str, Any]) -> None:
        # Batch the matrix update so it doesn't interleave with a panel render.
        with self.rec_cmd:
            self.update_interface()

    def callback_function_component(self, fnc_id: str, fnc_name: str) -> None:
        if fnc_id == self.COMPONENTS.t_notif.name:
            self.app.controller["notification"].open_notifications()

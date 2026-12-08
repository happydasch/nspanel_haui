"""Clocktwo (word clock) page."""

import datetime
import re

import pytest
from support.page_app import PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.background import BACKGROUNDS
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.page.clocktwo import MATRIX, ClockTwoPage
from custom_components.nspanel_haui.haui.utils.color import contrast_ratio


def _panel(app: PageApp, config: dict | None = None) -> HAUIPanel:
    return HAUIPanel(app, {"type": "clocktwo", **(config or {})})


def _page(app: PageApp) -> ClockTwoPage:
    return ClockTwoPage(app, {"page_id": ClockTwoPage.DESCRIPTOR.page_id})


def _letters(language: str) -> list[str]:
    """The alphabet a matrix spells, one entry per letter widget."""
    return [
        match.group(1) if match.group(1) else match.group(0)
        for match in re.finditer(r"\[([^\]]+)\]|.", MATRIX[language])
    ]


def _phrase(page: ClockTwoPage, when: datetime.datetime, language: str) -> str:
    """What the lit letters of a time read, a space wherever the words leave a gap."""
    active, _specials, _words = page.get_matrix_from_time(when)
    letters = _letters(language)
    text = ""
    for index, lit in enumerate(active):
        if not lit:
            continue
        text += (" " if index and not active[index - 1] else "") + letters[index]
    return text


def test_a_render_writes_the_whole_matrix_again():
    """A command the display lost leaves a letter dark or lit; a render repairs it."""
    app = PageApp({})
    page = _page(app)
    page.set_panel(_panel(app))
    app.cmds.clear()

    page.refresh_panel()

    texts = [cmd for cmd in app.cmds if re.fullmatch(r"[ls]\d+\.txt=.*", cmd)]
    colors = [cmd for cmd in app.cmds if re.fullmatch(r"[ls]\d+\.pco=\d+", cmd)]
    assert len(texts) == 110 + 4
    assert len(colors) == 110 + 4


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (13, 0, "ES IST EIN UHR"),
        (13, 5, "ES IST FÜNF NACH EINS"),
        (13, 10, "ES IST ZEHN NACH EINS"),
        (13, 15, "ES IST VIERTEL NACH EINS"),
        (13, 20, "ES IST ZWANZIG NACH EINS"),
        (13, 25, "ES IST FÜNF VOR HALB ZWEI"),
        (13, 30, "ES IST HALB ZWEI"),
        (13, 35, "ES IST FÜNF NACHHALB ZWEI"),
        (13, 40, "ES IST ZWANZIG VOR ZWEI"),
        (13, 45, "ES IST VIERTELVOR ZWEI"),
        (13, 50, "ES IST ZEHN VOR ZWEI"),
        (13, 55, "ES IST FÜNF VOR ZWEI"),
    ],
)
def test_german_reads_the_time_the_way_german_counts(hour, minute, expected):
    """One of vor/nach, never both, and the three-quarter mark keeps VIERTEL.

    German counts to the coming half hour: :25 is "fünf vor halb zwei" and :35
    "fünf nach halb zwei". NACH and HALB are neighbours in the row, and so are
    DREIVIERTEL's VIERTEL and VOR, so those runs read joined.
    """
    app = PageApp({})
    page = _page(app)
    page.read_options(_panel(app, {"clock_language": "de"}))

    assert _phrase(page, datetime.datetime(2026, 1, 1, hour, minute), "de") == expected


def test_the_half_hour_phrases_lit_their_own_half_hour_word():
    """A stray VOR next to NACH is what read as "fünf vor nachhalb"."""
    app = PageApp({})
    page = _page(app)
    page.read_options(_panel(app, {"clock_language": "de"}))

    before, _specials, _words = page.get_matrix_from_time(datetime.datetime(2026, 1, 1, 13, 25))
    after, _specials, _words = page.get_matrix_from_time(datetime.datetime(2026, 1, 1, 13, 35))

    vor, nach, halb = range(33, 36), range(40, 44), range(44, 48)
    assert all(before[index] for index in [*vor, *halb])
    assert not any(before[index] for index in nach)
    assert all(after[index] for index in [*nach, *halb])
    assert not any(after[index] for index in vor)


def test_intro_text_full_hour_default_matches_descriptor():
    """The editor shows the descriptor default for panels without the key."""
    (option,) = [o for o in ClockTwoPage.DESCRIPTOR.options if o.key == "show_intro_text_full_hour"]
    app = PageApp({})
    page = _page(app)
    page.read_options(_panel(app, {"show_intro_text": False}))

    words, _ = page.get_words_from_time(datetime.datetime(2026, 1, 1, 15, 0))

    assert ("it-is" in words) is option.default


def test_dark_display_keeps_the_word_clock_current():
    """The dark display is awake; see test_page_clock."""
    app = PageApp({})
    app.device.device_info = {"display_state": "off"}
    page = _page(app)
    page.read_options(_panel(app))
    updated = []
    page.update_interface = lambda: updated.append(True)

    page.callback_update_time({})

    assert updated == [True]


def test_background_setting_selects_the_pictures_contrast_palette() -> None:
    """The picture decides the page's colors; the selected theme does not."""
    app = PageApp({})
    app.theme = Theme("light")
    page = _page(app)
    panel = _panel(app, {"background": "dark"})
    page.read_options(panel)

    assert page.get_color("background") == Theme("dark").get("background")
    commands = page.page_load_commands(panel)
    assert commands[0] == "system.vBackground.val=1"
    assert "thmBg=65535" in commands[1:]


def test_background_is_sent_before_the_page_loads():
    """The page's Preinitialize code draws the background picture it reads."""
    app = PageApp({})
    page = _page(app)

    commands = page.page_load_commands(_panel(app))

    assert commands == ["system.vBackground.val=1", *app.theme.display_commands()]


def test_options_saved_for_the_shown_panel_apply_without_a_page_load():
    """A panel shown again on the loaded page reads its options anew."""
    app = PageApp({})
    page = _page(app)
    page.read_options(_panel(app, {"clock_language": "de", "off_color": 5}))
    page.read_options(_panel(app))

    assert page._clock_language == "en"
    assert page._off_color == app.theme.get("component_background")


def test_the_page_load_leaves_no_dot_on_the_compiled_picture() -> None:
    """The HMI's own loop skips the top-left dot; the hub sends its crop itself."""
    for background in ("dark", "light", "cat"):
        app = PageApp({})
        page = _page(app)

        page.start_panel(_panel(app, {"background": background}))

        assert f"s1.picc={BACKGROUNDS[background]}" in app.cmds


def test_a_light_page_keeps_the_unlit_letters_visible_but_quiet() -> None:
    """No light palette tone sits where a grid needs to: its card all but
    disappears on the page, and much above 2:1 competes with the lit words. The
    letters are mixed to the contrast target the dark page's own grid reads at."""
    app = PageApp({})
    app.theme = Theme("light")
    page = _page(app)

    page.read_options(_panel(app, {"background": "light"}))

    page_color = page.get_color("background")
    off_page = contrast_ratio(page._off_color, page_color)
    # A soft watermark: above the card tone's 1.16:1, well below the 2.3:1 that
    # started reading as a lit letter.
    assert 1.25 <= off_page <= 1.55, off_page
    assert contrast_ratio(page._off_color, page._letter_color) >= 8.0


def test_a_dark_page_keeps_its_quiet_card_tone() -> None:
    """The dark picture's card tone is already a step off the page."""
    app = PageApp({})
    page = _page(app)

    page.read_options(_panel(app, {"background": "dark"}))

    assert page._off_color == page.get_color("component_background")


def test_an_off_letter_color_the_user_set_wins_over_the_page_tone() -> None:
    app = PageApp({})
    app.theme = Theme("light")
    page = _page(app)

    page.read_options(_panel(app, {"background": "light", "off_color": 5}))

    assert page._off_color == 5

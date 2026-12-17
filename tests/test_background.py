"""Background choices and the picture each one draws."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image
from support.page_app import Entity, PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.mapping.background import (
    BACKGROUND_FILLS,
    BACKGROUNDS,
    LEGACY_SEASONAL_PICTURES,
    SEASONAL_BACKGROUND,
    SEASONS,
    season,
    seasonal_picture,
)
from custom_components.nspanel_haui.haui.mapping.color import Theme
from custom_components.nspanel_haui.haui.page.clock import ClockPage
from custom_components.nspanel_haui.haui.page.clock_common import (
    LIGHT_BACKGROUND_TEXT_COLOR,
    readable_foreground_color,
)
from custom_components.nspanel_haui.haui.page.clocktwo import ClockTwoPage
from custom_components.nspanel_haui.haui.page.weather import WeatherPage
from custom_components.nspanel_haui.haui.utils.color import rgb_to_rgb565

PAGES = (ClockPage, WeatherPage, ClockTwoPage)


def _page(page_cls, app: PageApp, background: dict | None = None):
    panel = HAUIPanel(app, {"type": page_cls.DESCRIPTOR.type_key, **(background or {})})
    return page_cls(app, {"page_id": page_cls.DESCRIPTOR.page_id}), panel


def _day(month: int, hour: int) -> datetime:
    return datetime(2026, month, 15, hour, 0, tzinfo=timezone.utc)


def _with_sun(app: PageApp, month: int, hour: int, *, up: bool = True) -> PageApp:
    """A page app on a day the sun rises at 6 and sets at 20, at *hour*."""
    app.now_at = _day(month, hour)
    app.sun_times = {"sunrise": _day(month, 6), "sunset": _day(month, 20)}
    return app


def _option(page_cls, key: str):
    return next(option for option in page_cls.DESCRIPTOR.options if option.key == key)


def test_each_background_page_offers_the_pictures_the_tft_embeds() -> None:
    """The Background field names a picture of the display, the dark fill by default.

    The eight seasonal scenes are the **Seasonal** mode's pictures, not entries of their
    own: the field names the mode and the two selectors narrow it.
    """
    assert BACKGROUNDS["light"] == 2
    named = [name for name in BACKGROUNDS if name not in LEGACY_SEASONAL_PICTURES]
    for page_cls in PAGES:
        option = _option(page_cls, "background")
        assert [key for key, _label in option.choices] == [*named, SEASONAL_BACKGROUND]
        assert option.default == "dark"

        season_option = _option(page_cls, "background_season")
        day_night_option = _option(page_cls, "background_day_night")
        assert [key for key, _label in season_option.choices] == ["auto", *SEASONS]
        assert [key for key, _label in day_night_option.choices] == ["auto", "day", "night"]
        assert (season_option.default, day_night_option.default) == ("auto", "auto")
        for narrowed in (season_option, day_night_option):
            assert narrowed.show_if == {"background": (SEASONAL_BACKGROUND,)}

        app = PageApp({})
        page, panel = _page(page_cls, app, {"background": "light"})
        page.prepare_page_load(panel)
        assert "system.vBackground.val=2" in app.cmds


@pytest.mark.parametrize(
    ("month", "hour", "southern", "picture"),
    [
        (4, 12, False, "spring"),
        (4, 23, False, "spring_night"),
        (7, 12, False, "summer"),
        (10, 23, False, "autumn_night"),
        (1, 12, False, "winter"),
        (1, 12, True, "summer"),
        (7, 23, True, "winter_night"),
    ],
)
def test_a_seasonal_background_follows_the_month_and_the_sun(
    month: int, hour: int, southern: bool, picture: str
) -> None:
    """**Seasonal** draws the season's own scene, by day or by night."""
    for page_cls in PAGES:
        app = _with_sun(PageApp({}), month, hour)
        app.latitude = -33.9 if southern else 52.5
        page, panel = _page(page_cls, app, {"background": SEASONAL_BACKGROUND})

        commands = page.page_load_commands(panel)

        assert commands[0] == f"system.vBackground.val={BACKGROUNDS[picture]}"


def test_the_sun_entity_answers_where_the_sun_never_crosses_the_horizon() -> None:
    """A polar day or night has no sunrise or sunset to compare, so the sun entity decides."""
    for state, picture in (("above_horizon", "summer"), ("below_horizon", "summer_night")):
        app = PageApp({"sun.sun": Entity(state, {})})
        app.now_at = _day(7, 12)
        page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})

        assert page.page_load_commands(panel)[0] == f"system.vBackground.val={BACKGROUNDS[picture]}"


def test_a_seasonal_background_without_the_sun_entity_keeps_the_day_scene() -> None:
    """The hub names the missing entity once instead of guessing the time of day."""
    app = PageApp({})
    app.now_at = _day(7, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})

    assert page.page_load_commands(panel)[0] == f"system.vBackground.val={BACKGROUNDS['summer']}"
    assert any("sun.sun" in line for line in app.logs)


@pytest.mark.parametrize(
    ("season_name", "day_night", "picture"),
    [
        ("winter", "night", "winter_night"),
        ("summer", "auto", "summer"),
        ("autumn", "day", "autumn"),
        ("auto", "night", "spring_night"),
    ],
)
def test_a_seasonal_selector_pins_the_picture_the_other_one_narrows(
    season_name: str, day_night: str, picture: str
) -> None:
    """A pinned season or half of the day keeps **Auto** on the other selector.

    The panel is drawn at noon in April, so **Auto** answers the calendar: spring, and
    the day the sun is up for.
    """
    for page_cls in PAGES:
        app = _with_sun(PageApp({}), 4, 12)
        page, panel = _page(
            page_cls,
            app,
            {
                "background": SEASONAL_BACKGROUND,
                "background_season": season_name,
                "background_day_night": day_night,
            },
        )

        assert page.page_load_commands(panel)[0] == f"system.vBackground.val={BACKGROUNDS[picture]}"


def test_a_seasonal_background_pinned_to_a_scene_does_not_follow_the_sun() -> None:
    """Neither a pinned season nor a pinned half of the day changes on its own."""
    pinned = {"background_season": "winter", "background_day_night": "night"}
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND, **pinned})
    page.set_panel(panel)

    assert page._background_tick is None
    assert app.ticks["minute"] == [page.callback_update_time]

    # One selector on Auto still turns with the calendar.
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(
        ClockPage, app, {"background": SEASONAL_BACKGROUND, "background_season": "winter"}
    )
    page.set_panel(panel)

    assert page._background_tick in app.ticks["minute"]


def test_a_seasonal_selector_naming_no_choice_follows_the_calendar() -> None:
    """Only a hand-written config carries such a value; the warning names it."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(
        ClockPage,
        app,
        {
            "background": SEASONAL_BACKGROUND,
            "background_season": "summer ",
            "background_day_night": "dusk",
        },
    )

    assert page.page_load_commands(panel)[0] == f"system.vBackground.val={BACKGROUNDS['spring']}"
    assert any("background_day_night 'dusk'" in line for line in app.logs)


def test_a_seasonal_panel_is_shown_again_when_its_picture_changes() -> None:
    """The panel follows the sun while it is on screen, and only then."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})
    page.set_panel(panel)
    app.navigation.page = page

    page._background_tick({})
    assert app.navigation.opened == []

    app.now_at = _day(4, 21)
    page._background_tick({})
    assert app.navigation.opened == [(panel.id, {"force": True})]


def test_a_seasonal_panel_that_is_not_on_screen_is_not_shown_again() -> None:
    """A page nobody looks at resolves its picture the next time it opens."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})
    page.set_panel(panel)

    app.now_at = _day(4, 21)
    page._background_tick({})

    assert app.navigation.opened == []


def test_a_closed_seasonal_panel_stops_following_the_sun() -> None:
    """The tick belongs to the page that armed it: closing the panel drops it again."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})
    page.set_panel(panel)
    assert page._background_tick in app.ticks["minute"]

    page.stop_panel(panel)

    assert page._background_tick is None
    assert app.ticks["minute"] == []


def test_a_named_picture_does_not_follow_the_sun() -> None:
    """Only **Seasonal** reads the calendar; a chosen picture stays what it says."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": "cat"})
    page.set_panel(panel)

    assert page._background_tick is None
    assert app.ticks["minute"] == [page.callback_update_time]


def test_a_season_picture_a_panel_still_stores_draws_its_own_scene() -> None:
    """A template may render one of the retired entries, which name a picture still."""
    app = _with_sun(PageApp({}), 4, 12)
    for picture in LEGACY_SEASONAL_PICTURES:
        page, panel = _page(ClockPage, app, {"background": picture})

        assert page.page_load_commands(panel)[0] == f"system.vBackground.val={BACKGROUNDS[picture]}"


def test_a_template_that_renders_seasonal_follows_the_sun_too() -> None:
    """**Template…** reaches the same mode: the resolved value decides, not the option text."""
    app = _with_sun(PageApp({}), 4, 12)
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})
    app.render_template = lambda template: SEASONAL_BACKGROUND

    page.set_panel(panel)

    assert page._background_tick in app.ticks["minute"]


def test_the_days_sun_times_are_calculated_once() -> None:
    """A panel on a seasonal background asks once a minute; the day's answer is kept."""
    app = _with_sun(PageApp({}), 4, 12)
    asked: list[str] = []

    def get_sun_time(event: str, day) -> object:
        asked.append(event)
        return app.sun_times[event]

    app.get_sun_time = get_sun_time
    page, panel = _page(ClockPage, app, {"background": SEASONAL_BACKGROUND})
    page.set_panel(panel)
    app.navigation.page = page
    assert asked == ["sunrise", "sunset"]

    for _ in range(3):
        page._background_tick({})
    assert asked == ["sunrise", "sunset"]

    # the next day has its own times, so it is asked again
    app.now_at = _day(5, 13)
    app.sun_times = {"sunrise": _day(5, 6), "sunset": _day(5, 20)}
    page._background_tick({})

    assert asked == ["sunrise", "sunset", "sunrise", "sunset"]


def test_the_seasons_are_the_meteorological_ones_and_turn_with_the_hemisphere() -> None:
    assert [season(month) for month in range(1, 13)] == [
        "winter",
        "winter",
        "spring",
        "spring",
        "spring",
        "summer",
        "summer",
        "summer",
        "autumn",
        "autumn",
        "autumn",
        "winter",
    ]
    assert season(7, southern=True) == "winter"
    assert season(1, southern=True) == "summer"
    assert season(4, southern=True) == "autumn"


def test_a_seasons_night_picture_is_its_own_row() -> None:
    for name in ("spring", "summer", "autumn", "winter"):
        assert seasonal_picture(name, day=True) == name
        assert seasonal_picture(name, day=False) == f"{name}_night"
        assert seasonal_picture(name, day=False) in BACKGROUNDS


def test_a_panel_without_a_background_choice_draws_the_dark_fill() -> None:
    """The default picture is a picture of its own: a light theme does not change it."""
    for page_cls in PAGES:
        app = PageApp({})
        app.theme = Theme("light")
        page, panel = _page(page_cls, app)
        page.prepare_page_load(panel)
        page.start_panel(panel)

        assert f"system.vBackground.val={BACKGROUNDS['dark']}" in app.cmds
        assert page.get_color("text") == Theme("dark").get("text")


def test_light_background_uses_dark_foreground_for_contrast() -> None:
    assert readable_foreground_color(65535, True) == LIGHT_BACKGROUND_TEXT_COLOR
    assert readable_foreground_color(62694, True) == 62694


def test_a_background_that_names_no_picture_falls_back_to_the_themes_fill() -> None:
    """An empty, unknown or removed Background value must still set a picture."""
    for page_cls in PAGES:
        for background in ("", "unknown", "{{ broken", "scheme", "theme"):
            app = PageApp({})
            app.theme = Theme("ocean")
            page, panel = _page(page_cls, app, {"background": background})

            commands = page.page_load_commands(panel)

            expected = BACKGROUNDS[app.theme.background_variant()]
            assert commands[0] == f"system.vBackground.val={expected}"


def test_clock_paints_its_entity_buttons_in_the_background_palette() -> None:
    """The HMI compiles the clock's item buttons dark; a light page must repaint them.

    They take the tone of the picture they sit on, not a card, so the icon never
    reads as a switch.
    """
    for background, variant in (("light", "light"), ("cat", "dark")):
        app = PageApp({})
        app.theme = Theme("light")
        page, panel = _page(ClockPage, app, {"background": background})

        page.start_panel(panel)

        palette = Theme(variant)
        assert f"bEntity1.bco={BACKGROUND_FILLS[variant]}" in app.cmds
        assert f"bEntity1.bco={palette.get('component_background')}" not in app.cmds
        assert f"bEntity1.bco2={palette.get('component_pressed')}" in app.cmds


def test_the_background_fills_are_the_pictures_own_tone() -> None:
    """A shortcut on a picture page takes the picture's colour, not an approximation.

    ``BACKGROUND_FILLS`` is what the clock page paints its row with; the two flat
    pictures are one colour each, so the fill can be checked against them.
    """
    root = Path(__file__).resolve().parent.parent
    for orientation in ("landscape", "portrait"):
        for variant in ("dark", "light"):
            picture = root / "nextion/images/bkg" / orientation / f"{variant}.png"
            with Image.open(picture) as image:
                colors = image.convert("RGB").getcolors(maxcolors=1 << 16) or []
            assert len(colors) == 1, f"{picture} is not one flat colour"
            _count, rgb = colors[0]
            assert rgb_to_rgb565(rgb) == BACKGROUND_FILLS[variant], picture


def test_both_hmis_compile_the_clock_row_in_that_fill() -> None:
    """The editor, the preview and the device show the row the same way.

    The clock page is a picture page, so it carries no theme code: whatever the HMI
    compiles is what the panel shows before the hub's first render.
    """
    layouts = (
        Path(__file__).resolve().parent.parent / "custom_components/nspanel_haui/frontend/virtual"
    )
    for orientation in ("landscape", "portrait"):
        layout = json.loads((layouts / f"layout_{orientation}.json").read_text(encoding="utf-8"))
        page = next(p for p in layout["pages"].values() if p["name"] == "clock")
        buttons = [c for c in page["components"] if c["name"].startswith("bEntity")]
        assert len(buttons) == 6, orientation
        for button in buttons:
            assert button["attrs"]["bco"] == BACKGROUND_FILLS["dark"], (orientation, button["name"])

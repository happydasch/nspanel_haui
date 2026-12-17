# backgrounds: name -> picture_id. Picture 0 is the layout grid, not a background.
BACKGROUNDS = {
    "dark": 1,
    "light": 2,
    "modern": 3,
    "cool_glow": 4,
    "warm_glow": 5,
    "dusk": 6,
    "spring": 7,
    "spring_night": 8,
    "summer": 9,
    "summer_night": 10,
    "autumn": 11,
    "autumn_night": 12,
    "winter": 13,
    "winter_night": 14,
    "dog_1": 15,
    "dog_2": 16,
    "cat": 17,
}


BACKGROUND_VARIANTS = {
    "dark": "dark",
    "light": "light",
    "modern": "dark",
    "cool_glow": "dark",
    "warm_glow": "dark",
    "dusk": "dark",
    "spring": "dark",
    "spring_night": "dark",
    "summer": "dark",
    "summer_night": "dark",
    "autumn": "dark",
    "autumn_night": "dark",
    "winter": "dark",
    "winter_night": "dark",
    "dog_1": "dark",
    "dog_2": "dark",
    "cat": "dark",
}

#: The tone of each contrast variant's own picture, in the display's RGB565.
#:
#: A Nextion button cannot be transparent and takes no crop-picture fill, so a widget
#: that has to sit *on* a page background picture - the clock page's row of shortcuts -
#: has to carry the picture's own colour instead of a card's, or it draws a tile on the
#: picture. ``dark`` and ``light`` are the two flat pictures, so their tone is exact; a
#: gradient picture keeps the tone of its variant, which is what both HMIs compile for
#: that row (6339), so the editor, the preview and the device agree.
BACKGROUND_FILLS = {"dark": 6339, "light": 63422}


#: The background mode that follows the calendar and the sun instead of naming one
#: picture: each season is drawn by day and by night, so the panel shows the scene of
#: the season it is in and the half of the day it is in.
SEASONAL_BACKGROUND = "seasonal"

#: Meteorological seasons by month, in the northern hemisphere: March to May is
#: spring, June to August summer, September to November autumn, December to February
#: winter.
SEASON_BY_MONTH = {
    1: "winter",
    2: "winter",
    3: "spring",
    4: "spring",
    5: "spring",
    6: "summer",
    7: "summer",
    8: "summer",
    9: "autumn",
    10: "autumn",
    11: "autumn",
    12: "winter",
}

#: The season half a year away, which the southern hemisphere is in.
OPPOSITE_SEASON = {
    "winter": "summer",
    "spring": "autumn",
    "summer": "winter",
    "autumn": "spring",
}

#: The seasons a seasonal background is drawn for, in the year's order.
SEASONS: tuple[str, ...] = ("spring", "summer", "autumn", "winter")

#: Picture name -> the season and the half of the day it draws.  Each of these was
#: a **Background** entry of its own before the seasonal mode took them over.
LEGACY_SEASONAL_PICTURES: dict[str, tuple[str, str]] = {
    "spring": ("spring", "day"),
    "spring_night": ("spring", "night"),
    "summer": ("summer", "day"),
    "summer_night": ("summer", "night"),
    "autumn": ("autumn", "day"),
    "autumn_night": ("autumn", "night"),
    "winter": ("winter", "day"),
    "winter_night": ("winter", "night"),
}


def season(month: int, *, southern: bool = False) -> str:
    """Return the season of a month, ``southern`` being the half of the world it is in."""
    name = SEASON_BY_MONTH[month]
    return OPPOSITE_SEASON[name] if southern else name


def seasonal_picture(name: str, *, day: bool) -> str:
    """Return the picture of a season: its day scene, or the night scene of the same row."""
    return name if day else f"{name}_night"


def background_variant(background: str) -> str:
    """Return the contrast palette paired with a static page background."""
    return BACKGROUND_VARIANTS[background]


def background_fill(variant: str) -> int:
    """Return the fill of the page background picture with this contrast variant."""
    return BACKGROUND_FILLS[variant]

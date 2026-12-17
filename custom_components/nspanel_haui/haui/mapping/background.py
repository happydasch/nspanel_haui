# backgrounds: name -> picture_id. Picture 0 is the layout grid, not a background.
BACKGROUNDS = {
    "dark": 1,
    "light": 2,
    "modern": 3,
    "cool_glow": 4,
    "warm_glow": 5,
    "dusk": 6,
    "spring": 7,
    "summer": 8,
    "autumn": 9,
    "winter": 10,
    "dog_1": 11,
    "dog_2": 12,
    "cat": 13,
    "spring_night": 14,
    "summer_night": 15,
    "autumn_night": 16,
    "winter_night": 17,
}


BACKGROUND_VARIANTS = {
    "dark": "dark",
    "light": "light",
    "modern": "dark",
    "cool_glow": "dark",
    "warm_glow": "dark",
    "dusk": "dark",
    "spring": "dark",
    "summer": "dark",
    "autumn": "dark",
    "winter": "dark",
    "dog_1": "dark",
    "dog_2": "dark",
    "cat": "dark",
    "spring_night": "dark",
    "summer_night": "dark",
    "autumn_night": "dark",
    "winter_night": "dark",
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


def background_variant(background: str) -> str:
    """Return the contrast palette paired with a static page background."""
    return BACKGROUND_VARIANTS[background]


def background_fill(variant: str) -> int:
    """Return the fill of the page background picture with this contrast variant."""
    return BACKGROUND_FILLS[variant]

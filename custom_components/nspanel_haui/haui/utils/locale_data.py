"""Locale data for the date and time formats.

Provides the day and month names of the supported locales and the date pattern
each locale suggests.  Every lookup is strict: a locale outside
`LOCALE_OPTIONS` is a broken setting and raises a KeyError naming it, instead of
quietly drawing another language's dates.
"""

# The date pattern a locale suggests: a numeric date, month first in English
# and day first elsewhere.  Hungarian writes the year first, with the month name.
# A panel's own pattern and the hub default win over it; it is what "Default
# (locale-based)" means.
DATE_DEFAULTS: dict[str, str] = {
    "en_US": "%m/%d/%Y",
    "de_DE": "%d.%m.%Y",
    "nl_NL": "%d.%m.%Y",
    "pl_PL": "%d.%m.%Y",
    "fr_FR": "%d.%m.%Y",
    "sk_SK": "%d.%m.%Y",
    "hu_HU": "%Y. %B %-d.",
}

# The clock shown when nothing is set: 24-hour, in every language.
DEFAULT_TIME_FORMAT = "%H:%M"


def date_default(locale: str) -> str:
    """The date pattern a locale suggests.

    Args:
        locale: One of ``LOCALE_OPTIONS``.

    Returns:
        str: The strftime pattern.

    Raises:
        KeyError: The locale is not one this build knows.
    """
    return DATE_DEFAULTS[locale]


# Day names indexed by Python weekday (0=Monday, 6=Sunday)
# Each entry: (full_names_list, abbreviated_names_list)
DAY_NAMES = {
    "sk_SK": (
        ["pondelok", "utorok", "streda", "štvrtok", "piatok", "sobota", "nedeľa"],
        ["po", "ut", "st", "št", "pi", "so", "ne"],
    ),
    "en_US": (
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    ),
    "de_DE": (
        ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
        ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."],
    ),
    "nl_NL": (
        ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"],
        ["ma", "di", "wo", "do", "vr", "za", "zo"],
    ),
    "pl_PL": (
        ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"],
        ["pon", "wt", "sr", "czw", "pt", "sob", "nie"],
    ),
    "fr_FR": (
        ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
        ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."],
    ),
    "hu_HU": (
        ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"],
        ["H", "K", "Sze", "Cs", "P", "Szo", "V"],
    ),
}

# Month names indexed by calendar month (0=January, 11=December)
# Each entry: (full_names_list, abbreviated_names_list)
# Polish full months use genitive case (used in date format context like "15 stycznia 2025")
MONTH_NAMES = {
    "sk_SK": (
        # Genitive forms for dates, e.g. "12. novembra 2026".
        [
            "januára",
            "februára",
            "marca",
            "apríla",
            "mája",
            "júna",
            "júla",
            "augusta",
            "septembra",
            "októbra",
            "novembra",
            "decembra",
        ],
        ["jan", "feb", "mar", "apr", "máj", "jún", "júl", "aug", "sep", "okt", "nov", "dec"],
    ),
    "en_US": (
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    ),
    "de_DE": (
        [
            "Januar",
            "Februar",
            "März",
            "April",
            "Mai",
            "Juni",
            "Juli",
            "August",
            "September",
            "Oktober",
            "November",
            "Dezember",
        ],
        [
            "Jan.",
            "Feb.",
            "März",
            "Apr.",
            "Mai",
            "Juni",
            "Juli",
            "Aug.",
            "Sep.",
            "Okt.",
            "Nov.",
            "Dez.",
        ],
    ),
    "nl_NL": (
        [
            "januari",
            "februari",
            "maart",
            "april",
            "mei",
            "juni",
            "juli",
            "augustus",
            "september",
            "oktober",
            "november",
            "december",
        ],
        [
            "jan.",
            "feb.",
            "mrt.",
            "apr.",
            "mei",
            "jun.",
            "jul.",
            "aug.",
            "sep.",
            "okt.",
            "nov.",
            "dec.",
        ],
    ),
    "pl_PL": (
        # Genitive case - used in full/long/medium date format contexts
        [
            "stycznia",
            "lutego",
            "marca",
            "kwietnia",
            "maja",
            "czerwca",
            "lipca",
            "sierpnia",
            "września",
            "października",
            "listopada",
            "grudnia",
        ],
        ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"],
    ),
    "fr_FR": (
        [
            "janvier",
            "février",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
        ],
        [
            "janv.",
            "févr.",
            "mars",
            "avr.",
            "mai",
            "juin",
            "juil.",
            "août",
            "sept.",
            "oct.",
            "nov.",
            "déc.",
        ],
    ),
    "hu_HU": (
        [
            "január",
            "február",
            "március",
            "április",
            "május",
            "június",
            "július",
            "augusztus",
            "szeptember",
            "október",
            "november",
            "december",
        ],
        [
            "jan.",
            "febr.",
            "márc.",
            "ápr.",
            "máj.",
            "jún.",
            "júl.",
            "aug.",
            "szept.",
            "okt.",
            "nov.",
            "dec.",
        ],
    ),
}


def get_day_name(locale: str, weekday: int, abbreviated: bool = False) -> str:
    """Return the day name for a given locale and Python weekday index.

    Args:
        locale: Locale string (e.g. "en_US", "de_DE")
        weekday: Python weekday index (0=Monday, 6=Sunday)
        abbreviated: If True, return abbreviated name

    Returns:
        Localized day name string

    Raises:
        KeyError: The locale is not one this build knows.
    """
    names = DAY_NAMES[locale]
    idx = 1 if abbreviated else 0
    return names[idx][weekday]


def get_month_name(locale: str, month: int, abbreviated: bool = False) -> str:
    """Return the month name for a given locale and calendar month index.

    Args:
        locale: Locale string (e.g. "en_US", "de_DE")
        month: Calendar month index (1=January, 12=December)
        abbreviated: If True, return abbreviated name

    Returns:
        Localized month name string

    Raises:
        KeyError: The locale is not one this build knows.
    """
    names = MONTH_NAMES[locale]
    idx = 1 if abbreviated else 0
    return names[idx][month - 1]

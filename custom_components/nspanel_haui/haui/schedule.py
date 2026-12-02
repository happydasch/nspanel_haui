"""Device schedule: time windows that override sound, brightness, dimming and display-off.

An entry is active from its start to its end; each boundary is a local clock
time (``HH:MM``) or a sun event (``sunrise`` / ``sunset``) shifted by an offset
in minutes.  Outside every window the device's normal settings apply, and so
does every value an entry leaves unset (``None``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from typing import Any

SUN_EVENTS: tuple[str, ...] = ("sunrise", "sunset")

# Local time of a sun event on a date, or None where the sun does not rise or
# set that day.
SunTime = Callable[[str, date], datetime | None]


@dataclass(frozen=True)
class ScheduleEntry:
    """One schedule window and the settings it applies.

    A ``None`` value means the entry does not set it: the device setting of the
    same name applies.  ``sound``, ``display_off`` and ``auto_dimming`` are
    always explicit, because they are what the entry decides.
    """

    start: str
    end: str
    sound: bool
    brightness: int | None
    display_off: bool
    timeout_display_off: int | None
    # Whether the display dims during the window: an entry saved before this
    # setting existed dims, which is what its dimming values already did.
    auto_dimming: bool = True
    # Minutes added to a sun event boundary; unused for a clock time.
    start_offset: int = 0
    end_offset: int = 0
    brightness_dim: int | None = None
    timeout_dimming: int | None = None
    duration_dimming: float | None = None

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> ScheduleEntry:
        """Build an entry from one item of the ``schedule`` device setting."""
        return cls(
            start=config["start"],
            end=config["end"],
            sound=config["sound"],
            brightness=config.get("brightness"),
            display_off=config["display_off"],
            timeout_display_off=config.get("timeout_display_off"),
            auto_dimming=config.get("auto_dimming", True),
            start_offset=config.get("start_offset", 0),
            end_offset=config.get("end_offset", 0),
            brightness_dim=config.get("brightness_dim"),
            timeout_dimming=config.get("timeout_dimming"),
            duration_dimming=config.get("duration_dimming"),
        )


def parse_boundary(value: str) -> dt_time | None:
    """Return the clock time of ``HH:MM``, or None for a sun event.

    Raises:
        ValueError: ``value`` is neither a sun event nor a ``HH:MM`` time.
    """
    if value in SUN_EVENTS:
        return None
    return datetime.strptime(value, "%H:%M").time()


def _boundary(
    value: str, offset: int, day: date, now: datetime, sun_time: SunTime
) -> datetime | None:
    """The moment of a boundary on ``day``; None when the sun event is missing.

    A sun event's offset can move it past midnight, into the neighbouring day.
    """
    clock = parse_boundary(value)
    if clock is not None:
        return datetime.combine(day, clock, tzinfo=now.tzinfo)
    point = sun_time(value, day)
    return point + timedelta(minutes=offset) if point is not None else None


def _holds(start: dt_time, end: dt_time, now: dt_time) -> bool:
    """Whether a window from ``start`` to ``end`` contains ``now``.

    The end is exclusive; a window whose end is earlier than its start runs past
    midnight, and one with the same two times holds nothing.
    """
    if start < end:
        return start <= now < end
    if start > end:
        return now >= start or now < end
    return False


def _minutes(point: datetime, midnight: datetime) -> int:
    """Minutes of the local day ``point`` sits at, counted from ``midnight``."""
    return int((point - midnight).total_seconds() // 60)


def active_entry(
    entries: list[ScheduleEntry], now: datetime, sun_time: SunTime
) -> ScheduleEntry | None:
    """Return the first entry whose window contains ``now``.

    The end is exclusive and a window may span midnight.  Sun events use
    today's times for both boundaries.
    """
    now_time = now.time()
    for entry in entries:
        start = _boundary(entry.start, entry.start_offset, now.date(), now, sun_time)
        end = _boundary(entry.end, entry.end_offset, now.date(), now, sun_time)
        if start is None or end is None:
            continue
        if _holds(start.time(), end.time(), now_time):
            return entry
    return None


def next_change(
    entries: list[ScheduleEntry], now: datetime, sun_time: SunTime
) -> tuple[datetime, int, bool] | None:
    """Return the next moment any entry of the list starts or ends.

    Only moments after ``now`` count, up to the end of tomorrow, and yesterday's
    sun events count too: an offset can move one into today.

    Returns:
        tuple[datetime, int, bool] | None: the moment, the index of the entry it
        belongs to, and whether it starts that entry (False: it ends it).
    """
    future: list[tuple[datetime, int, bool]] = []
    for day_offset in (-1, 0, 1):
        day = now.date() + timedelta(days=day_offset)
        for index, entry in enumerate(entries):
            for value, offset, starts in (
                (entry.start, entry.start_offset, True),
                (entry.end, entry.end_offset, False),
            ):
                point = _boundary(value, offset, day, now, sun_time)
                if point is not None and point > now:
                    future.append((point, index, starts))
    # A moment that ends one window and starts the next reports the start: what
    # the device does from there on is the entry that takes over.
    return min(future, key=lambda change: (change[0], not change[2])) if future else None


def next_boundary(
    entries: list[ScheduleEntry], now: datetime, sun_time: SunTime
) -> datetime | None:
    """Return the next moment any entry starts or ends, up to the end of tomorrow."""
    change = next_change(entries, now, sun_time)
    return change[0] if change else None


def snapshot(entries: list[ScheduleEntry], now: datetime, sun_time: SunTime) -> dict[str, Any]:
    """Resolve a schedule onto today's clock, for the editor's day rail.

    A boundary is a minute of the local day, the way ``active_entry`` compares
    them: a window that ends before it starts runs past midnight, and a sun
    event keeps the clock time its offset moves it to.

    Returns:
        dict[str, Any]: ``now`` in minutes; ``windows``, one per entry in the
        order the entries apply, each with ``start`` and ``end`` in minutes
        (both None where a sun event does not happen today) and whether it
        ``holds`` ``now``; ``applying``, the index of the window the device
        applies (the first one that holds ``now``, as overlapping entries
        resolve in order) or None; and ``next``, the next boundary's ``at`` in
        minutes (above 1440 when it is tomorrow), the ``window`` it belongs to
        and whether it ``starts`` that window, or None without entries.
    """
    # A sun time costs a trip to Home Assistant's event loop, so a boundary that
    # both today's windows and the next moment ask for is looked up once.
    memo: dict[tuple[str, date], datetime | None] = {}

    def cached(event: str, day: date) -> datetime | None:
        key = (event, day)
        if key not in memo:
            memo[key] = sun_time(event, day)
        return memo[key]

    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    now_time = now.time()
    windows: list[dict[str, Any]] = []
    for entry in entries:
        start = _boundary(entry.start, entry.start_offset, now.date(), now, cached)
        end = _boundary(entry.end, entry.end_offset, now.date(), now, cached)
        if start is None or end is None:
            windows.append({"start": None, "end": None, "holds": False})
            continue
        windows.append(
            {
                "start": _minutes(start, midnight),
                "end": _minutes(end, midnight),
                "holds": _holds(start.time(), end.time(), now_time),
            }
        )
    change = next_change(entries, now, cached)
    upcoming = None
    if change is not None:
        moment, index, starts = change
        upcoming = {"at": _minutes(moment, midnight), "window": index, "starts": starts}
    applying = next((index for index, window in enumerate(windows) if window["holds"]), None)
    return {
        "now": _minutes(now, midnight),
        "windows": windows,
        "applying": applying,
        "next": upcoming,
    }

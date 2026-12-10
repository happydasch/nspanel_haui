"""The wire format of a draw program, and how one is split into slices.

A run is one Nextion ``fill x,y,w,h,colour`` display instruction. Only the five
numbers matter to the device, so the program the panel receives drops the
``fill `` prefix and writes them compactly, in one of three formats:

- **3** (``DRAW_FORMAT_COMPACT``) one base-62 number per run: ``x``, ``y``, ``w``
  and ``h`` in nine bits each and the colour in sixteen, so
  ``fill 479,319,1,1,65535`` arrives as ``jjYuRjHEH`` - under ten characters, the
  densest the five numbers can be written without losing colour depth;
- **2** (``DRAW_FORMAT_PACKED``) the five numbers in base 36, comma separated:
  ``3c,1s,8,8,1ekf``;
- **1** the instruction itself, which needs no decoder.

The firmware decodes either packed form back into the display instruction
(``esphome/nspanel_haui/image.yaml``), so everything above this module - page
replay, the previews, the golden tests - keeps speaking display commands.

Which format a panel gets is a firmware capability (``draw_format`` in
``esphome/nspanel_haui/version.yaml``, read with ``draw_format()``): a firmware
older than 2 has no decoder and streams the display instructions themselves, so
it is sent ``display_run`` instead of ``pack_run_compact`` and still paints the
image. The slice length follows the same capability (``draw_slice_chars``), because
a slice a firmware cannot stage is refused by name and the picture never appears.

A pass is also too long for one API message and too big for the panel's heap, so
it is sent as *slices*: ``program_slices`` cuts the ordered runs into programs the
firmware can stage one after another. The panel reports each slice when its last
run is on the wire, and the hub sends the next one; the picture therefore
appears in bands while RAM stays the size of one slice.

Pure and synchronous, no Home Assistant: the hub packs, the firmware unpacks.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Final

#: The ``draw_format`` a firmware reports when its ``draw_runs`` action decodes
#: one base-62 number per run, the densest of the three formats
#: (``esphome/nspanel_haui/version.yaml``).
DRAW_FORMAT_COMPACT: Final = 3
#: The ``draw_format`` a firmware reports when its ``draw_runs`` action decodes
#: base-36 runs (``esphome/nspanel_haui/version.yaml``). Firmware that reports 1
#: - or reports nothing, which is what a build without the decoder does - takes
#: the display instructions themselves.
DRAW_FORMAT_PACKED: Final = 2
#: The ``draw_pipeline`` a firmware reports when it takes one program while
#: another streams (``draw_pipeline()``). Read through ``draw_format``'s parser:
#: absent or unreadable is "no pipeline", which is the one-program-at-a-time path.
DRAW_PIPELINE: Final = 1
#: Longest program (packed characters) one ``draw_runs`` call carries to a
#: firmware that reports ``DRAW_FORMAT_COMPACT``. The firmware stages the program
#: as a second copy, so this is the panel's RAM budget, not an API limit: a slice
#: of 12 000 characters is two copies of it while it moves into place, about 24 KB
#: of heap. Format 3 spends that on the runs of a picture format 2 had to cut into
#: two slices.
DRAW_SLICE_CHARS: Final = 12000
#: The same cap for a firmware that reports ``DRAW_FORMAT_PACKED``: its runs are
#: half again as long, so the same heap holds ~8 000 characters of them and a
#: longer slice would be refused by name - the picture would not appear at all.
DRAW_SLICE_CHARS_PACKED: Final = 8000
#: Runs one slice may carry on a firmware that has no acknowledged draw
#: (``draw_format`` 1). Such a firmware streams a slice at the pacer's fixed pace
#: whatever the display needs, so a slice longer than the display's receive buffer
#: holds (about 40 instructions of 25 bytes) overruns it: the instructions in
#: flight are lost or truncated, which leaves thin gaps and stray coloured strips
#: in the picture. Cutting the slice short lets the fence - which the display only
#: answers after its last run - drain that backlog before the next slice arrives.
#: A firmware with the acknowledged draw needs none of this: it holds a window of
#: ``draw_window`` fills and paces itself, so its slices are as long as its own
#: format allows (``draw_slice_chars``).
LEGACY_SLICE_RUNS: Final = 64
#: Milliseconds the hub plans for one run: the firmware's pacer
#: (``command_spacing_ms``, ``esphome/nspanel_haui/base.yaml``), one command per
#: component phase. A draw switches the pacer off for its duration and keeps a
#: window of fills in flight instead (``image.yaml``), so the panel is usually
#: much faster than this - it is the pace the run budget is planned against, not
#: a measurement.
COMMAND_SPACING_MS: Final = 2
#: Milliseconds one run may take before the hub stops waiting for a slice's fence
#: and sends the next one anyway. The pacer paces nothing during a draw - the
#: pace is the display's own (``draw_window``) - and a slow panel legitimately
#: takes several times ``COMMAND_SPACING_MS`` per run. A slice cut short is not
#: harmless: the next one restarts the firmware's program, so this is pessimistic.
RUN_MS_CEILING: Final = 8.0
#: The display instruction a packed run expands to.
RUN_PREFIX: Final = "fill "
_RUN_FIELDS: Final = 5
_DIGITS: Final = "0123456789abcdefghijklmnopqrstuvwxyz"
#: The base-62 alphabet of a format-3 run: every digit a ``;``-separated program
#: can carry without colliding with the separator or with the commas of a
#: base-36 run, so a number is a run all by itself. Case is significant here.
_ALNUM: Final = _DIGITS + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
#: A format-3 run is four coordinates in nine bits each, then the 16-bit RGB565
#: colour: 52 bits, which is one ``uint64_t`` and at most nine characters. Nine
#: bits cover both displays (480 and 320 in the long axis) with room to spare.
_COORD_BITS: Final = 9
_COORD_MAX: Final = (1 << _COORD_BITS) - 1
_COLOUR_BITS: Final = 16
_COLOUR_MAX: Final = (1 << _COLOUR_BITS) - 1


class DrawWireError(ValueError):
    """A run could not be packed or unpacked."""


def base36(value: int) -> str:
    """``value`` in base 36, lowercase: 120 -> ``3c``, 65535 -> ``1ekf``.

    Raises:
        DrawWireError: When the value is negative.
    """
    if value < 0:
        raise DrawWireError(f"{value} has no base-36 form")
    digits: list[str] = []
    while True:
        value, remainder = divmod(value, 36)
        digits.append(_DIGITS[remainder])
        if not value:
            return "".join(reversed(digits))


def parse_base36(text: str) -> int:
    """The number ``text`` writes in base 36.

    Raises:
        DrawWireError: When ``text`` is empty or holds a digit outside base 36.
    """
    if not text:
        raise DrawWireError("an empty number")
    value = 0
    for char in text.lower():
        digit = _DIGITS.find(char)
        if digit < 0:
            raise DrawWireError(f"{text!r} is not a base-36 number")
        value = value * 36 + digit
    return value


def base62(value: int) -> str:
    """``value`` in base 62, ``0-9a-zA-Z``: 0 -> ``0``, 65535 -> ``h31``.

    Raises:
        DrawWireError: When the value is negative.
    """
    if value < 0:
        raise DrawWireError(f"{value} has no base-62 form")
    digits: list[str] = []
    while True:
        value, remainder = divmod(value, 62)
        digits.append(_ALNUM[remainder])
        if not value:
            return "".join(reversed(digits))


def parse_base62(text: str) -> int:
    """The number ``text`` writes in base 62; unlike base 36, case matters.

    Raises:
        DrawWireError: When ``text`` is empty or holds a character outside the
            alphabet.
    """
    if not text:
        raise DrawWireError("an empty number")
    value = 0
    for char in text:
        digit = _ALNUM.find(char)
        if digit < 0:
            raise DrawWireError(f"{text!r} is not a base-62 number")
        value = value * 62 + digit
    return value


def _fill_numbers(run: str) -> list[int]:
    """The five numbers of a display ``fill`` instruction.

    Raises:
        DrawWireError: When ``run`` is not a ``fill`` with five non-negative
            numbers - a program the device would drop should fail here, where
            the hub can say which run it was.
    """
    if not run.startswith(RUN_PREFIX):
        raise DrawWireError(f"{run!r} is not a {RUN_PREFIX.strip()} instruction")
    fields = run[len(RUN_PREFIX) :].split(",")
    if len(fields) != _RUN_FIELDS:
        raise DrawWireError(f"{run!r} does not hold {_RUN_FIELDS} numbers")
    try:
        numbers = [int(field) for field in fields]
    except ValueError as exc:
        raise DrawWireError(f"{run!r} holds a number that is not one: {exc}") from exc
    if any(number < 0 for number in numbers):
        raise DrawWireError(f"{run!r} holds a negative number")
    return numbers


def pack_run(run: str) -> str:
    """One display ``fill`` instruction as the ``x,y,w,h,colour`` of format 2.

    Raises:
        DrawWireError: When ``run`` is not a ``fill`` with five non-negative
            numbers.
    """
    return ",".join(base36(number) for number in _fill_numbers(run))


def pack_run_compact(run: str) -> str:
    """One display ``fill`` instruction as the one base-62 number of format 3.

    The four coordinates go in nine bits each and the colour in sixteen, most
    significant first, which is 52 bits: a run is one to nine characters and holds
    no comma, so the shape tells the two packed formats apart.

    Raises:
        DrawWireError: When ``run`` is not a ``fill`` with five non-negative
            numbers, when a coordinate is past ``_COORD_MAX`` or the colour past
            RGB565. Both are caller bugs that would otherwise wrap a picture into
            the wrong corner of the display instead of saying so.
    """
    x, y, w, h, colour = _fill_numbers(run)
    if max(x, y, w, h) > _COORD_MAX:
        raise DrawWireError(f"{run!r} does not fit {_COORD_BITS} bits of coordinate")
    if colour > _COLOUR_MAX:
        raise DrawWireError(f"{run!r} holds a colour past RGB565")
    coordinates = (((x << _COORD_BITS | y) << _COORD_BITS | w) << _COORD_BITS) | h
    return base62(coordinates << _COLOUR_BITS | colour)


def display_run(run: str) -> str:
    """``run`` unchanged: the program format of a firmware older than 2.

    Those firmwares stream the display instructions themselves, so the only job
    left here is the validation ``pack_run`` does - a run the device would drop
    fails on the hub, where the source can be named.

    Raises:
        DrawWireError: When ``run`` is not a ``fill`` with five non-negative
            numbers.
    """
    _fill_numbers(run)
    return run


def unpack_run(packed: str) -> str:
    """The display instruction ``packed`` stands for; the inverse of both packers.

    The shape picks the format: a format-2 run is five base-36 numbers, comma
    separated, and a format-3 run is one base-62 number that holds no comma.

    Only the tests and the docs need this - the panel decodes in C++.

    Raises:
        DrawWireError: When ``packed`` is neither, or a format-3 number carries
            more than the four coordinates and the colour it is laid out for.
    """
    if "," not in packed:
        value = parse_base62(packed)
        coordinates = value >> _COLOUR_BITS
        numbers = [0, 0, 0, 0]
        for index in range(3, -1, -1):
            coordinates, numbers[index] = divmod(coordinates, 1 << _COORD_BITS)
        if coordinates:
            raise DrawWireError(f"{packed!r} holds more than a run")
        return _instruction([*numbers, value & _COLOUR_MAX])
    fields = packed.split(",")
    if len(fields) != _RUN_FIELDS:
        raise DrawWireError(f"{packed!r} does not hold {_RUN_FIELDS} numbers")
    return _instruction([parse_base36(field) for field in fields])


def _instruction(numbers: Sequence[int]) -> str:
    """The display instruction five numbers make."""
    return RUN_PREFIX + ",".join(str(number) for number in numbers)


def pack_program(runs: Iterable[str], *, pack: Callable[[str], str] = pack_run_compact) -> str:
    """``runs`` as one program string, ``;`` separated, each packed by ``pack``."""
    return ";".join(pack(run) for run in runs)


def program_slices(
    runs: Sequence[str],
    *,
    max_chars: int = DRAW_SLICE_CHARS,
    max_runs: int | None = None,
    pack: Callable[[str], str] = pack_run_compact,
) -> list[list[str]]:
    """Cut ``runs`` into ordered programs within ``max_chars`` and ``max_runs``.

    A slice has to fit the firmware's own program limit and the panel's heap, so
    the length that matters is the packed one - ``pack`` is the firmware's format
    (``pack_run_compact`` for 3, ``pack_run`` for 2, ``display_run`` for an older
    one) and ``max_chars`` its own cap (``draw_slice_chars``). ``max_runs`` bounds
    it by count instead: on a firmware that streams a slice at a fixed pace, the
    count is what decides whether the display's receive buffer overflows
    (``LEGACY_SLICE_RUNS``).

    Order is preserved - the panel paints a slice as it arrives, so a slice is a
    band of the picture, not a random subset of it.

    Raises:
        DrawWireError: When a single run is longer than ``max_chars``, because a
            run cannot be split across two calls.
    """
    slices: list[list[str]] = []
    current: list[str] = []
    length = 0
    for run in runs:
        size = len(pack(run))
        if size > max_chars:
            raise DrawWireError(f"{run!r} does not fit a {max_chars}-character slice")
        full = length + 1 + size > max_chars
        if current and (full or (max_runs is not None and len(current) >= max_runs)):
            slices.append(current)
            current = []
            length = 0
        length += size + (1 if current else 0)
        current.append(run)
    if current:
        slices.append(current)
    return slices


def decode_program(program: str) -> list[str]:
    """The display instructions in ``program``, whichever format wrote them.

    For the previews, which replay what the panel paints: a run decodes by its
    own shape - a format-3 run holds no comma, a format-2 run always holds four,
    and neither can start with ``fill `` - so a viewer never has to know which
    firmware answered.

    Raises:
        DrawWireError: When a run is neither a ``fill`` instruction nor one of the
            two packed forms.
    """
    return [
        run if run.startswith(RUN_PREFIX) else unpack_run(run) for run in program.split(";") if run
    ]


def draw_format(reported: object) -> int:
    """The draw program format a firmware reported; 1 when it says nothing.

    ``device_info["draw_format"]`` (``esphome/nspanel_haui/version.yaml``) is the
    firmware's own statement of what its ``draw_runs`` action decodes: ``1`` the
    display instructions themselves, ``DRAW_FORMAT_PACKED`` the base-36 runs,
    ``DRAW_FORMAT_COMPACT`` one base-62 number per run. Reading it from the
    firmware is what keeps this honest - a version cannot: a build of an earlier
    commit reports the same version as one that has the packing, and the image
    would then not appear at all (every run is refused).

    Anything unreadable counts as 1: firmware that predates the field can only
    take display instructions, and whether it can draw at all is a separate
    question (``firmware_supports_draw_runs``).
    """
    return _reported_number(reported, absent=1)


def draw_slice_chars(program_format: int) -> int:
    """The longest program a firmware reporting ``program_format`` accepts.

    The slice cap is the firmware's, not the hub's: a longer program than the
    firmware stages is refused by name, and the picture never appears. So the cap
    follows the format the panel reported - ``DRAW_SLICE_CHARS`` for the compact
    runs of format 3, ``DRAW_SLICE_CHARS_PACKED`` for the base-36 runs of format 2
    and the display instructions of format 1, whose slices are cut by run count
    (``LEGACY_SLICE_RUNS``) well below either.
    """
    return DRAW_SLICE_CHARS if program_format >= DRAW_FORMAT_COMPACT else DRAW_SLICE_CHARS_PACKED


def run_packer(program_format: int) -> Callable[[str], str]:
    """The packing ``program_format`` takes: base-62 runs, base-36, or the instructions."""
    if program_format >= DRAW_FORMAT_COMPACT:
        return pack_run_compact
    return pack_run if program_format >= DRAW_FORMAT_PACKED else display_run


def draw_pipeline(reported: object) -> bool:
    """Whether a firmware takes a second program while one streams.

    ``device_info["draw_pipeline"]`` (``esphome/nspanel_haui/version.yaml``) is the
    firmware's own statement that it holds one program behind the one it streams
    and reports which program each fence belongs to (``draw_queue``,
    ``image.yaml``). A panel that says nothing - any firmware before the queue - is
    sent one program at a time, which is the path every hub has always used. The
    virtual panel reports it too, so a Simulated preview takes the same path a
    current panel does.

    Nothing reported is *not* ``draw_format``'s "assume the oldest": there the safe
    assumption is the plainest format, here it is no queue at all.

    Args:
        reported: The value the panel published, or ``None``.

    Returns:
        Whether the hub may send the next program before this one's fence.
    """
    return _reported_number(reported, absent=0) >= DRAW_PIPELINE


def _reported_number(reported: object, *, absent: int) -> int:
    """The number a firmware published in ``device_info``, or ``absent``.

    Both capabilities are one number the firmware states about itself, and both
    read the same way: a JSON string or an int, and nothing usable in anything
    else - a boolean reads as ``True``/``1`` from JSON, which is never a format.

    Args:
        reported: The value the panel published, or ``None``.
        absent: What "it said nothing readable" means to this caller. The two
            differ on purpose: the oldest format is the safe assumption for a
            format, and no queue at all is the safe one for a queue.

    Returns:
        The number, or ``absent``.
    """
    if isinstance(reported, bool) or not isinstance(reported, (int, str)):
        return absent
    try:
        return int(str(reported).strip())
    except ValueError:
        return absent

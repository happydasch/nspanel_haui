"""The draw program's wire format: the hub packs, the panel unpacks (image.yaml)."""

from __future__ import annotations

import pytest

from custom_components.nspanel_haui.haui.picture.draw_wire import (
    DRAW_SLICE_CHARS,
    DRAW_SLICE_CHARS_PACKED,
    DrawWireError,
    base36,
    base62,
    decode_program,
    display_run,
    draw_format,
    draw_pipeline,
    draw_slice_chars,
    pack_program,
    pack_run,
    pack_run_compact,
    parse_base36,
    parse_base62,
    program_slices,
    run_packer,
    unpack_run,
)


def test_a_run_costs_a_third_less_on_the_wire_than_its_display_command() -> None:
    """The panel decodes five base-36 numbers instead of reading a fill command."""
    run = "fill 120,64,8,8,65535"

    assert pack_run(run) == "3c,1s,8,8,1ekf"
    assert len(pack_run(run)) < len(run) * 0.7


@pytest.mark.parametrize(
    "value,text",
    [
        pytest.param(0, "0", id="zero"),
        pytest.param(9, "9", id="last digit"),
        pytest.param(10, "a", id="first letter"),
        pytest.param(120, "3c", id="a coordinate"),
        pytest.param(65535, "1ekf", id="a whole RGB565 colour"),
    ],
)
def test_base36_round_trips(value: int, text: str) -> None:
    assert base36(value) == text
    assert parse_base36(text) == value
    assert parse_base36(text.upper()) == value


def test_every_run_survives_the_round_trip() -> None:
    """The C++ decoder in image.yaml mirrors this; the panel must get the run back."""
    runs = [
        "fill 0,0,1,1,0",
        "fill 479,319,1,1,65535",
        "fill 480,320,480,320,65535",
        "fill 5,5,1,1,4226",
    ]

    assert [unpack_run(pack_run(run)) for run in runs] == runs


@pytest.mark.parametrize(
    "run",
    [
        pytest.param("cirs 10,10,6,0", id="not a fill"),
        pytest.param("fill 1,2,3,4", id="four numbers"),
        pytest.param("fill 1,2,3,4,5,6", id="six numbers"),
        pytest.param("fill 1,2,3,4,-5", id="negative"),
        pytest.param("fill 1,2,3,x,5", id="not a number"),
    ],
)
def test_a_run_the_panel_could_not_draw_is_refused_here(run: str) -> None:
    with pytest.raises(DrawWireError):
        pack_run(run)


def test_a_program_joins_its_runs_with_semicolons() -> None:
    runs = ["fill 1,2,3,4,5", "fill 6,7,8,9,10"]

    assert pack_program(runs) == "2vsWzlop;f1hxl8ka", "the default is the newest format"
    assert pack_program(runs, pack=pack_run) == "1,2,3,4,5;6,7,8,9,a"
    assert pack_program(runs, pack=display_run) == runs[0] + ";" + runs[1]


def test_a_pass_is_cut_into_slices_the_panel_can_stage() -> None:
    """Keep RAM flat: one slice in the panel at a time, in painting order."""
    runs = [f"fill {index % 480},{index % 320},8,8,65535" for index in range(2000)]

    slices = program_slices(runs)

    assert len(slices) > 1
    assert [run for part in slices for run in part] == runs
    for part in slices:
        assert 0 < len(pack_program(part)) <= DRAW_SLICE_CHARS


def test_a_slice_is_never_empty_and_a_short_pass_is_one_slice() -> None:
    assert program_slices([]) == []
    assert program_slices(["fill 1,2,3,4,5"]) == [["fill 1,2,3,4,5"]]


def test_a_run_longer_than_a_slice_is_refused() -> None:
    """A run cannot be split across two calls, so it fails instead of truncating."""
    with pytest.raises(DrawWireError):
        program_slices(["fill 65535,65535,65535,65535,65535"], max_chars=10)


def test_a_slice_is_also_bounded_by_its_run_count() -> None:
    """A firmware without the acknowledged draw needs slices the display can hold.

    It streams a slice at the pacer's fixed pace, so the count - not the length -
    decides whether the display's receive buffer overruns; the fence then drains
    that backlog before the next slice arrives.
    """
    runs = [f"fill {index % 480},{index // 480},8,8,65535" for index in range(200)]

    slices = program_slices(runs, max_runs=64)

    assert [run for part in slices for run in part] == runs
    assert all(len(part) <= 64 for part in slices)
    assert len(slices) == 4


# ── the two program formats ──────────────────────────────────────────────────


def test_the_instruction_format_carries_the_display_command_unchanged() -> None:
    """Format 1 is what a firmware without the decoder takes: the run itself."""
    run = "fill 120,64,8,8,65535"

    assert display_run(run) == run
    assert pack_program([run], pack=display_run) == run


def test_the_instruction_format_still_refuses_a_run_the_panel_could_not_draw() -> None:
    """Packing is skipped, validating is not: the hub says which run is wrong."""
    with pytest.raises(DrawWireError):
        display_run("cirs 10,10,6,0")


# ── the compact format (3) ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    "value,text",
    [
        pytest.param(0, "0", id="zero"),
        pytest.param(9, "9", id="last digit"),
        pytest.param(10, "a", id="first lowercase letter"),
        pytest.param(35, "z", id="last lowercase letter"),
        pytest.param(36, "A", id="first uppercase letter"),
        pytest.param(61, "Z", id="last digit of the alphabet"),
        pytest.param(62, "10", id="the first two-digit number"),
        pytest.param(65535, "h31", id="a whole RGB565 colour"),
        pytest.param((1 << 52) - 1, "kCQoBYJk3", id="the widest number a run can hold"),
    ],
)
def test_base62_round_trips(value: int, text: str) -> None:
    assert base62(value) == text
    assert parse_base62(text) == value


def test_base62_is_case_sensitive_where_base36_is_not() -> None:
    """``A`` and ``a`` are different digits here, so a number is read as written."""
    assert parse_base62("A") != parse_base62("a")
    assert parse_base62("A") == 36


@pytest.mark.parametrize(
    "run",
    [
        pytest.param("fill 0,0,0,0,0", id="nothing at all"),
        pytest.param("fill 0,0,1,1,0", id="one pixel of black"),
        pytest.param("fill 479,319,1,1,65535", id="the last pixel, white"),
        pytest.param("fill 480,320,480,320,65535", id="a whole landscape pass"),
        pytest.param("fill 320,480,320,480,4226", id="a whole portrait pass"),
        pytest.param("fill 511,511,511,511,65535", id="the widest the layout carries"),
    ],
)
def test_a_compact_run_survives_the_round_trip(run: str) -> None:
    """The C++ decoder in image.yaml mirrors this; the panel must get the run back."""
    packed = pack_run_compact(run)

    assert unpack_run(packed) == run
    assert "," not in packed
    assert 1 <= len(packed) <= 9


def test_a_compact_run_is_never_longer_than_nine_characters() -> None:
    """52 bits in base 62: the ceiling is what the firmware's buffer plans on."""
    assert len(pack_run_compact("fill 511,511,511,511,65535")) == 9
    for index in range(200):
        run = f"fill {index * 7 % 512},{index * 13 % 512},{index % 512},511,{index * 331 % 65536}"
        assert len(pack_run_compact(run)) <= 9


def test_the_compact_format_is_the_densest_of_the_three() -> None:
    """What the format buys: a third of the instruction, a quarter off format 2."""
    run = "fill 120,64,8,8,65535"

    compact = len(pack_run_compact(run))
    packed = len(pack_run(run))

    assert compact < packed < len(run)


@pytest.mark.parametrize(
    "run",
    [
        pytest.param("fill 512,0,0,0,0", id="x past nine bits"),
        pytest.param("fill 0,512,0,0,0", id="y past nine bits"),
        pytest.param("fill 0,0,512,0,0", id="w past nine bits"),
        pytest.param("fill 0,0,0,512,0", id="h past nine bits"),
        pytest.param("fill 0,0,0,0,65536", id="a colour past RGB565"),
        pytest.param("fill 0,0,0,0,-1", id="negative"),
        pytest.param("cirs 10,10,6,0", id="not a fill"),
    ],
)
def test_a_run_the_compact_decoder_could_not_read_is_refused_here(run: str) -> None:
    """Failing on the hub names the run; wrapping it would paint the wrong pixel."""
    with pytest.raises(DrawWireError):
        pack_run_compact(run)


def test_a_compact_number_past_its_layout_is_refused() -> None:
    """A number wider than four coordinates and a colour is not a run."""
    with pytest.raises(DrawWireError):
        unpack_run(base62(1 << 52))


@pytest.mark.parametrize(
    "reported,format_",
    [
        pytest.param(3, 3, id="the compact format"),
        pytest.param("3", 3, id="the compact format as text"),
        pytest.param(2, 2, id="the packed format"),
        pytest.param("2", 2, id="the packed format as text"),
        pytest.param(1, 1, id="the instruction format"),
        pytest.param(None, 1, id="firmware that predates the field"),
        pytest.param("", 1, id="an empty field"),
        pytest.param("packed", 1, id="unreadable"),
        pytest.param(True, 1, id="a boolean is not a format"),
    ],
)
def test_the_format_a_firmware_reports_is_read_from_the_handshake(reported, format_) -> None:
    packers = {3: pack_run_compact, 2: pack_run}

    assert draw_format(reported) == format_
    assert run_packer(format_) is packers.get(format_, display_run)


@pytest.mark.parametrize(
    "format_,chars",
    [
        pytest.param(3, DRAW_SLICE_CHARS, id="the compact runs"),
        pytest.param(2, DRAW_SLICE_CHARS_PACKED, id="the base-36 runs"),
        pytest.param(1, DRAW_SLICE_CHARS_PACKED, id="the instructions"),
    ],
)
def test_the_slice_cap_follows_the_format_the_panel_decodes(format_: int, chars: int) -> None:
    """A slice longer than the firmware stages is refused by name, never painted."""
    assert draw_slice_chars(format_) == chars
    assert chars >= len(pack_run_compact("fill 511,511,511,511,65535"))


def test_a_slice_is_sized_by_the_format_the_panel_decodes() -> None:
    """A longer run per slot means more slices for the same picture."""
    runs = [f"fill {index % 480},{index // 480},8,8,65535" for index in range(3000)]

    compact = program_slices(runs)
    packed = program_slices(runs, max_chars=DRAW_SLICE_CHARS_PACKED, pack=pack_run)
    displayed = program_slices(runs, max_chars=DRAW_SLICE_CHARS_PACKED, pack=display_run)

    assert len(compact) < len(packed) < len(displayed)
    for part in compact:
        assert 0 < len(pack_program(part)) <= DRAW_SLICE_CHARS
    for part in packed:
        assert 0 < len(pack_program(part, pack=pack_run)) <= DRAW_SLICE_CHARS_PACKED
    for part in displayed:
        assert 0 < len(pack_program(part, pack=display_run)) <= DRAW_SLICE_CHARS_PACKED
    assert [run for slices in (compact, packed, displayed) for part in slices for run in part] == (
        runs * 3
    )


@pytest.mark.parametrize(
    "reported,pipelines",
    [
        pytest.param(1, True, id="the queue"),
        pytest.param("1", True, id="the queue as text"),
        pytest.param(0, False, id="a firmware that declines it"),
        pytest.param(None, False, id="firmware that predates the field"),
        pytest.param("", False, id="an empty field"),
        pytest.param("queue", False, id="unreadable"),
        pytest.param(True, False, id="a boolean is not a capability"),
    ],
)
def test_the_queue_a_firmware_reports_is_read_from_the_handshake(reported, pipelines) -> None:
    """A program is only sent ahead to a panel that says it holds one.

    The default is the opposite of ``draw_format``'s: there, saying nothing means
    the plainest format; here it means no queue at all, because a program handed to
    a firmware that cannot hold it would be painted half.
    """
    assert draw_pipeline(reported) is pipelines


def test_a_program_is_decoded_by_the_shape_of_its_runs() -> None:
    """The previews replay any format without being told which one it is."""
    assert decode_program("3c,1s,8,8,1ekf") == ["fill 120,64,8,8,65535"]
    assert decode_program("jjYuRjHEH") == ["fill 479,319,1,1,65535"]
    assert decode_program("fill 120,64,8,8,65535") == ["fill 120,64,8,8,65535"]
    assert decode_program("fill 1,2,3,4,5;6,7,8,9,a") == [
        "fill 1,2,3,4,5",
        "fill 6,7,8,9,10",
    ]
    runs = ["fill 0,0,1,1,0", "fill 511,511,8,8,65535", "fill 10,68,2,2,63488"]
    assert decode_program(pack_program(runs)) == runs
    assert decode_program(pack_program(runs, pack=pack_run)) == runs

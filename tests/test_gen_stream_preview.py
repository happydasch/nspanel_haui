"""Tests for the camera-stream replay (``scripts/camera_stream``).

The script answers two questions offline - how long a pass holds the display, and
what the picture looks like at the cell that budget affords - so the tests pin the
loop it claims to be (a frame the panel cannot paint is dropped, a frame it already
shows costs nothing), the pacing of the animation and the layout of the sheet. The
planner's own numbers are ``tests/test_image_stream.py``.
"""

from __future__ import annotations

import io
import random
import shutil
import subprocess

import pytest
from PIL import Image, ImageDraw, ImageSequence

from custom_components.nspanel_haui.haui.page.camera import picture_rect
from custom_components.nspanel_haui.haui.picture.image_program import (
    Rect,
    decode_image,
    display_size,
)
from custom_components.nspanel_haui.haui.picture.image_stream import QUALITY
from custom_components.nspanel_haui.hub.camera_stream import settings_for, snapshot_size
from scripts.camera_stream.gen_stream_preview import (
    gif_delays,
    main,
    pan_frames,
    replay,
    shown_canvases,
    tile_indexes,
    video_frames,
    write_animation,
    write_sheet,
)


def _png(colour: tuple[int, int, int] = (40, 90, 160), size: int = 60) -> bytes:
    image = Image.new("RGB", (size, size), colour)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _stripes(size: int = 240) -> bytes:
    """Alternating vertical bands: a window walked across it really changes cells."""
    image = Image.new("RGB", (size, size), (20, 20, 20))
    drawing = ImageDraw.Draw(image)
    for left in range(0, size, 24):
        drawing.rectangle([left, 0, left + 11, size], fill=(210, 40, 40))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _settings(quality: str = "mid"):
    return settings_for(QUALITY[quality], picture_rect(False), cover=True, progressive=True)


def _busy(size: int = 240, block: int = 8) -> bytes:
    """Random colour blocks: a frame whose whole paint costs its entire budget."""
    rnd = random.Random(3)
    image = Image.new("RGB", (size, size), (12, 12, 16))
    drawing = ImageDraw.Draw(image)
    for y in range(0, size, block):
        for x in range(0, size, block):
            drawing.rectangle(
                [x, y, x + block - 1, y + block - 1],
                fill=(rnd.randrange(20, 240), rnd.randrange(20, 240), rnd.randrange(20, 240)),
            )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def test_a_still_photo_is_walked_across_a_window():
    """A static scene cannot show what a stream costs, so ``--pan`` walks it."""
    rect = picture_rect(False)

    frames = pan_frames(decode_image(_stripes()), rect, count=4, step=18)

    width, height = snapshot_size(rect)
    assert [frame.size for frame in frames] == [(width, height)] * 4
    assert len({frame.tobytes() for frame in frames}) == 4, "every frame is another view"


def test_a_frame_the_panel_cannot_paint_is_dropped():
    """The display's own rate decides, not the source's: a slow pass loses frames."""
    settings = _settings()
    frames = [decode_image(_busy())] * 12

    review = replay(frames, settings)

    assert review.dropped > 0, "a frame that arrives mid-draw is dropped, never queued"
    assert len(review.passes) < len(frames)
    assert review.rate < settings.fps, "a stream cannot paint faster than the display"


def test_a_frame_the_panel_already_shows_costs_nothing():
    """The arrival is two passes; the same frame after it is not a pass at all."""
    settings = _settings()

    review = replay([decode_image(_png())] * 4, settings)

    arrivals = [shown for shown in review.passes if shown.reason is not None]
    assert arrivals[0].reason.endswith("the first frame")
    assert review.unchanged >= 1, "a scene that does not move costs no run"


def test_the_animation_is_paced_by_the_passes(tmp_path):
    """A pass is on the screen for as long as the display took to paint it."""
    settings = _settings()
    review = replay([decode_image(_stripes())] * 3, settings)
    states = shown_canvases(review, False)
    assert len(states) == len(review.passes)

    out = tmp_path / "stream.gif"
    write_animation(review, states, scale=1, out=out)

    with Image.open(out) as animation:
        assert animation.n_frames == len(review.passes)
        assert animation.info["loop"] == 0
        durations = [frame.info["duration"] for frame in ImageSequence.Iterator(animation)]
    assert durations == [delay * 10 for delay in gif_delays(review.passes)]
    last = review.passes[-1]
    assert sum(durations) / 1000 == pytest.approx(last.started + last.duration, abs=0.05)


def test_the_sheet_shows_the_frame_and_the_moments(tmp_path):
    """The reference is the picture with no budget at all, so a tile can be judged."""
    clip = [decode_image(_stripes())] * 3
    review = replay(clip, _settings())
    out = tmp_path / "sheet.png"

    write_sheet(
        review, shown_canvases(review, False), clip, portrait=False, scale=1, tiles=2, out=out
    )

    width, height = display_size(False)
    with Image.open(out) as sheet:
        assert sheet.size == (3 * width + 2 * 8, height)


def test_tile_indexes_spread_the_moments_and_end_on_the_last():
    assert tile_indexes(3, 5) == [0, 1, 2]
    assert len(tile_indexes(10, 5)) == 5
    assert tile_indexes(10, 5) == sorted(set(tile_indexes(10, 5)))
    assert tile_indexes(10, 5)[-1] == 9
    assert tile_indexes(10, 1) == [9]


def test_the_command_line_writes_both_outputs(tmp_path):
    source = tmp_path / "stripe.png"
    source.write_bytes(_stripes())
    animation = tmp_path / "stream.gif"
    sheet = tmp_path / "sheet.png"

    assert (
        main(
            [
                str(source),
                "--pan",
                "12",
                "--frames",
                "4",
                "--gif",
                str(animation),
                "--sheet",
                str(sheet),
            ]
        )
        == 0
    )

    assert animation.is_file()
    assert sheet.is_file()


def test_the_command_line_refuses_a_file_that_is_no_image(tmp_path, capsys):
    source = tmp_path / "notes.txt"
    source.write_text("not an image")

    assert main([str(source), "--sheet", str(tmp_path / "x.png")]) == 1

    assert "not an image, a frame folder or a video" in capsys.readouterr().err


def test_a_video_needs_the_ffmpeg_binary(tmp_path, monkeypatch, capsys):
    """The panel has no video path; the dev machine's ffmpeg decodes the clip."""
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\x00" * 32)
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    assert main([str(clip), "--sheet", str(tmp_path / "x.png")]) == 1

    assert "no ffmpeg on this machine" in capsys.readouterr().err


def test_the_command_line_refuses_a_quality_no_preset_has(tmp_path, capsys):
    source = tmp_path / "stripe.png"
    source.write_bytes(_stripes())

    assert main([str(source), "--quality", "sharpest", "--sheet", str(tmp_path / "x.png")]) == 1

    assert "no such quality" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_a_video_is_decoded_at_the_size_a_camera_answers_with(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x120:rate=10:duration=0.6",
            "-pix_fmt",
            "yuv420p",
            str(clip),
        ],
        check=True,
    )
    rect = Rect(0, 0, 80, 60)

    frames = video_frames(clip, rect, fps=5.0, limit=2)

    width, height = snapshot_size(rect)
    assert len(frames) == 2
    assert [frame.size for frame in frames] == [(width, height)] * 2

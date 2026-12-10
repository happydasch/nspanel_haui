#!/usr/bin/env python3
"""Watch a camera stream without a panel and without a camera.

A stream is not video: the display has no framebuffer, so the hub reduces every
frame to the ``fill`` rectangles that differ from what the panel already shows
(``haui/picture/image_stream.py``), and what a viewer sees is whatever the
display's own fill rate affords. None of that is visible in a still picture, and a
panel whose stream is being tuned is a panel nobody can look at. This replays the
real planner over a clip - a video, a folder of frames, an animated GIF or a still
photo walked across - with a preset's budgets and the panel's measured fill rate,
and writes what the display would have shown:

- an animated GIF paced on the model's own timeline: a pass that takes ten seconds
  holds the display for ten seconds, and a frame that finds the display busy is
  dropped rather than queued, exactly as ``hub/camera_stream.py`` drops it - so a
  too-fine preset really does look like a slideshow;
- a sheet of moments, the frame as it should look beside them;
- one line per pass, then the totals a change is judged by (fills, cell, rate).

Usage:
    python -m scripts.camera_stream.gen_stream_preview clip.mp4
    python -m scripts.camera_stream.gen_stream_preview autumn.png --pan 12
    python -m scripts.camera_stream.gen_stream_preview clip.mp4 --quality high --enlarged

A video needs the ``ffmpeg`` binary (the dev machine's, not the panel's): every
frame is decoded to the size a real camera would answer Home Assistant with, which
is what the planner is tuned against.
"""

from __future__ import annotations

import argparse
import io
import shutil
import subprocess
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean, median

from PIL import Image, ImageChops, ImageDraw, ImageSequence, ImageStat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from custom_components.nspanel_haui.haui.page.camera import picture_rect  # noqa: E402
from custom_components.nspanel_haui.haui.picture.image_program import (  # noqa: E402
    ImageProgramError,
    Rect,
    cover_image,
    decode_image,
    display_size,
)
from custom_components.nspanel_haui.haui.picture.image_stream import (  # noqa: E402
    DEFAULT_QUALITY,
    FILLS_PER_SECOND,
    MAX_CHAINED_PASSES,
    QUALITY,
    DeltaPlanner,
)
from custom_components.nspanel_haui.haui.utils.color import (  # noqa: E402
    rgb565_to_rgb,
    rgb_to_rgb565,
)
from custom_components.nspanel_haui.hub.camera_stream import (  # noqa: E402
    StreamSettings,
    settings_for,
    snapshot_size,
)

#: What the display shows outside the picture. The rectangle's own clearing fill is
#: part of the program; the page under it belongs to the panel.
PAGE_RGB = rgb565_to_rgb(0x0000)
DEFAULT_GIF = ROOT / ".dev" / "stream-preview.gif"
DEFAULT_SHEET = ROOT / ".dev" / "stream-preview.png"
#: Frames a clip plays unless ``--frames`` says otherwise - about six seconds at the
#: presets' rates, long enough for the picture, a refinement and a few deltas.
DEFAULT_FRAMES = 18
#: Tiles on the sheet, the reference not counted.
DEFAULT_TILES = 5
#: A GIF stores a frame's delay in hundredths of a second, in two bytes.
MAX_GIF_DELAY = 65535
#: How much of a photo a panning window shows: the rest is what it walks across.
PAN_WINDOW = 0.7

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".apng"})
VIDEO_SUFFIXES = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"})

# RGB565 keeps each channel to itself, so the colours the display can show are one
# 256-entry table per bit depth: a ``fill`` carries a packed colour, and a picture
# the panel draws can never be finer than this.
_RED = [rgb565_to_rgb(rgb_to_rgb565((value, 0, 0)))[0] for value in range(256)]
_GREEN = [rgb565_to_rgb(rgb_to_rgb565((0, value, 0)))[1] for value in range(256)]
_BLUE = [rgb565_to_rgb(rgb_to_rgb565((0, 0, value)))[2] for value in range(256)]


class StreamPreviewError(Exception):
    """The clip could not be read, or the recipe is not one a panel has."""


@dataclass(frozen=True, slots=True)
class ShownPass:
    """One program the panel painted, and when.

    Attributes:
        frame: Index of the source frame it was planned from.
        started: When the panel began painting it, in seconds of the clip.
        duration: How long the display was held by it.
        runs: The ``fill`` instructions, top to bottom.
        reason: Why it painted the rectangle whole, or ``None`` for a delta.
        converging: Whether it left the frame unfinished.
    """

    frame: int
    started: float
    duration: float
    runs: tuple[str, ...]
    reason: str | None
    converging: bool

    @property
    def fills(self) -> int:
        """Runs the program carried - its time on the display."""
        return len(self.runs)


@dataclass(frozen=True, slots=True)
class Replay:
    """What the panel did with a clip.

    Attributes:
        passes: Every program it painted, in order.
        requested: Source frames the clip holds.
        unchanged: Frames that cost no pass at all - the panel already showed them.
        dropped: Frames that found the display busy and were never painted.
        seconds: Length of the clip, in the source's own time.
        settings: The budgets the stream drew with.
        planner: The planner state the stream ends in.
    """

    passes: list[ShownPass]
    requested: int
    unchanged: int
    dropped: int
    seconds: float
    settings: StreamSettings
    planner: DeltaPlanner

    @property
    def fills(self) -> int:
        """Runs every pass carried together."""
        return sum(shown.fills for shown in self.passes)

    @property
    def rate(self) -> float:
        """Programs a second the panel really painted."""
        return len(self.passes) / self.seconds if self.seconds > 0 else 0.0


def in_display_colours(image: Image.Image) -> Image.Image:
    """``image`` in the colours the panel can show, so a tile is not flattered.

    The reference tile sits next to passes drawn from packed RGB565 fills;
    comparing them against the source's 8-bit colours would call a correct stream
    wrong.
    """
    red, green, blue = image.split()
    return Image.merge("RGB", (red.point(_RED), green.point(_GREEN), blue.point(_BLUE)))


# --------------------------------------------------------------------------
# The clip: what a camera would hand over
# --------------------------------------------------------------------------


def _animated_frames(data: bytes, limit: int) -> list[Image.Image] | None:
    """Every frame of an animated GIF or APNG, or ``None`` for a still image."""
    with Image.open(io.BytesIO(data)) as opened:
        if getattr(opened, "n_frames", 1) <= 1:
            return None
        frames = [
            frame.copy().convert("RGB")
            for _index, frame in zip(range(limit), ImageSequence.Iterator(opened), strict=False)
        ]
    return frames or None


def pan_frames(image: Image.Image, rect: Rect, *, count: int, step: int) -> list[Image.Image]:
    """Walk a window across a photo: a still scene that moves like a panning camera.

    A camera that pans moves its whole field of view, so every cell of the picture
    changes at once and the planner has to spend a pass on the frame rather than on
    a subject. That is the case a stream fails at, and a still photo has to be
    walked to reproduce it.

    The window keeps the rectangle's shape and covers ``PAN_WINDOW`` of the photo,
    which is what leaves it room to walk.

    Args:
        image: The decoded photo.
        rect: The area the stream paints, which sets the window's shape.
        count: How many frames to walk.
        step: Pixels the window travels a frame. It walks back and forth, so the
            clip neither jumps nor ends on another view.

    Returns:
        ``count`` frames, at the size a camera would have answered with.
    """
    width, height = snapshot_size(rect)
    aspect = rect.w / rect.h
    window_w = max(1, round(image.width * PAN_WINDOW))
    window_h = max(1, round(window_w / aspect))
    if window_h > image.height:
        window_h = max(1, round(image.height * PAN_WINDOW))
        window_w = min(image.width, max(1, round(window_h * aspect)))
    travel = max(0, image.width - window_w)
    top = max(0, (image.height - window_h) // 2)
    frames: list[Image.Image] = []
    for index in range(count):
        walked = (index * step) % (2 * travel) if travel else 0
        offset = walked if walked <= travel else 2 * travel - walked
        window = image.crop((offset, top, offset + window_w, top + window_h))
        frames.append(window.resize((width, height), Image.Resampling.BOX))
    return frames


def video_frames(path: Path, rect: Rect, *, fps: float, limit: int) -> list[Image.Image]:
    """Decode a video with the ``ffmpeg`` binary, the size a camera answers with.

    Home Assistant asks a camera for a picture and the camera scales it itself, so
    a video is scaled the same way before the planner ever sees it - and cropped to
    the rectangle's shape, because a stream crops (``cover``) rather than
    letterboxing.

    Args:
        path: The clip.
        rect: The area the stream paints.
        fps: Frames a second to sample at - the rate the stream aims for, so one
            decoded frame is one stream frame.
        limit: How many frames to read.

    Returns:
        The frames, in order.

    Raises:
        StreamPreviewError: When ``ffmpeg`` is not installed, or cannot read the
            clip.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise StreamPreviewError(
            f"{path.name}: no ffmpeg on this machine, so a video cannot be decoded "
            "(a folder of frames or an animated GIF needs nothing)"
        )
    width, height = snapshot_size(rect)
    command = [
        ffmpeg,
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(path),
        "-vf",
        f"fps={fps:g},scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}",
        "-frames:v",
        str(limit),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    finished = subprocess.run(command, capture_output=True, check=False)
    if finished.returncode:
        reason = finished.stderr.decode(errors="replace").strip().splitlines()
        raise StreamPreviewError(f"{path.name}: {reason[-1] if reason else 'ffmpeg failed'}")
    decoded = finished.stdout
    window = width * height * 3
    return [
        Image.frombytes("RGB", (width, height), decoded[offset : offset + window])
        for offset in range(0, len(decoded) - window + 1, window)
    ]


def _folder_frames(path: Path, limit: int) -> list[Image.Image]:
    """A numbered frame sequence on disk (``ffmpeg -i clip.mp4 frames/%04d.png``)."""
    files = sorted(entry for entry in path.iterdir() if entry.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        raise StreamPreviewError(f"{path}: no images in that folder")
    return [decode_image(file.read_bytes()) for file in files[:limit]]


def load_frames(
    source: str,
    *,
    rect: Rect,
    fps: float,
    limit: int,
    pan: int = 0,
) -> list[Image.Image]:
    """Read the clip to replay.

    Args:
        source: A video, an image (animated or not), a folder of frames or an
            ``http(s)`` URL of an image.
        rect: The area the stream paints, which sets the size a frame is asked for.
        fps: Frames a second the stream aims for; a video and a pan are sampled
            at it.
        limit: How many frames to read.
        pan: Pixels a still photo's window travels a frame; 0 keeps it still.

    Returns:
        The frames, in playback order.

    Raises:
        StreamPreviewError: When the source cannot be read, or holds no frame.
    """
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=15) as response:
            data = response.read()
    else:
        path = Path(source)
        if not path.exists():
            raise StreamPreviewError(f"{source}: no such file or folder")
        if path.is_dir():
            frames = _folder_frames(path, limit)
            if not frames:
                raise StreamPreviewError(f"{source}: the folder holds no frames")
            return frames
        suffix = path.suffix.lower()
        if suffix in VIDEO_SUFFIXES:
            frames = video_frames(path, rect, fps=fps, limit=limit)
            if not frames:
                raise StreamPreviewError(f"{source}: ffmpeg decoded no frame")
            return frames
        if suffix not in IMAGE_SUFFIXES:
            raise StreamPreviewError(
                f"{source}: not an image, a frame folder or a video "
                f"({', '.join(sorted(IMAGE_SUFFIXES | VIDEO_SUFFIXES))})"
            )
        data = path.read_bytes()
        animated = _animated_frames(data, limit)
        if animated is not None:
            return animated
    image = decode_image(data)
    if pan > 0:
        return pan_frames(image, rect, count=limit, step=pan)
    # A still scene: one frame, over and over. The picture arrives, the refinement
    # has its chance and every delta after it is empty - which is worth watching.
    return [image] * limit


# --------------------------------------------------------------------------
# The panel: what it can paint, and when
# --------------------------------------------------------------------------


def replay(frames: Sequence[Image.Image], settings: StreamSettings) -> Replay:
    """Paint ``frames`` the way the hub would, one bounded pass at a time.

    The loop is ``hub/camera_stream.py``'s, on the panel's clock instead of a real
    one: a pass holds the display for its run count at ``FILLS_PER_SECOND``, a frame
    that finds the display busy is dropped rather than queued, a frame the panel
    already shows costs nothing, and a pass that leaves its frame unfinished
    (``converging``) continues with the same frame for at most
    ``MAX_CHAINED_PASSES`` passes - which is why one frame can take seconds while
    the stream's own interval is a third of one.

    Args:
        frames: The clip.
        settings: The budgets the stream draws with.

    Returns:
        What the panel painted, and what it never got to.
    """
    planner = settings.planner()
    interval = 1.0 / settings.fps
    passes: list[ShownPass] = []
    unchanged = 0
    dropped = 0
    busy_until = 0.0
    for index, frame in enumerate(frames):
        at = index * interval
        if at < busy_until:
            dropped += 1
            continue
        chained = 0
        while True:
            # Planned on a copy and committed on success, as the hub does: only a
            # pass the panel took may advance the model the next delta is read from.
            planned = planner.clone().plan(frame)
            planner = planned.planner
            if not planned.runs:
                unchanged += 1
                break
            duration = len(planned.runs) / FILLS_PER_SECOND
            passes.append(
                ShownPass(
                    frame=index,
                    started=at,
                    duration=duration,
                    runs=tuple(planned.runs),
                    reason=planned.reason,
                    converging=planned.converging,
                )
            )
            at += duration
            chained += 1
            if not planned.converging or chained >= MAX_CHAINED_PASSES:
                break
        busy_until = at
    return Replay(
        passes=passes,
        requested=len(frames),
        unchanged=unchanged,
        dropped=dropped,
        seconds=len(frames) * interval,
        settings=settings,
        planner=planner,
    )


def detail_state(settings: StreamSettings, planner: DeltaPlanner) -> str:
    """What the refinement of a picture is doing, as the hub reports it."""
    if settings.detail_cell is None:
        return "none"
    if planner.cell <= settings.detail_cell and not planner.refining:
        return "added"
    return "pending" if not planner.detail_done or planner.refining else "skipped"


# --------------------------------------------------------------------------
# What the display showed
# --------------------------------------------------------------------------


def paint(canvas: Image.Image, runs: Sequence[str]) -> None:
    """Draw one program onto ``canvas``, in the order the panel receives it."""
    drawing = ImageDraw.Draw(canvas)
    for run in runs:
        x, y, w, h, colour = (int(part) for part in run.split(" ")[1].split(","))
        # ``fill`` takes width and height, not a second corner.
        drawing.rectangle((x, y, x + w - 1, y + h - 1), fill=rgb565_to_rgb(colour))


def shown_canvases(review: Replay, portrait: bool) -> list[Image.Image]:
    """The whole display after each pass, in the panel's own colours."""
    canvas = Image.new("RGB", display_size(portrait), PAGE_RGB)
    states: list[Image.Image] = []
    for shown in review.passes:
        paint(canvas, shown.runs)
        states.append(canvas.copy())
    return states


def gif_delays(shown: Sequence[ShownPass]) -> list[int]:
    """How long each pass stays on the screen, in the GIF's own hundredths of a second.

    A pass is on the screen until the next one begins, so a pass the stream planned
    slowly (a picture, a refinement band) really holds the animation for that long.
    Hundredths of a second is what a GIF stores, and therefore the finest a viewer
    ever sees of it.
    """
    delays: list[int] = []
    for index, pass_ in enumerate(shown):
        ends = (
            shown[index + 1].started if index + 1 < len(shown) else pass_.started + pass_.duration
        )
        delay = round(max(pass_.duration, ends - pass_.started) * 100)
        delays.append(max(2, min(MAX_GIF_DELAY, delay)))
    return delays


def write_animation(
    review: Replay,
    states: Sequence[Image.Image],
    *,
    scale: int,
    out: Path,
) -> None:
    """Write the stream as an animated GIF, paced on the model's own timeline.

    This is the whole point of the tool: a quality is a rate and a density, and a
    still of the final picture says nothing about either.

    Args:
        review: The replay, for the per-pass delays.
        states: The display after each pass.
        scale: Integer zoom, so a coarse cell is visible.
        out: Where to write the animation.
    """
    if not states:
        raise StreamPreviewError("the clip painted nothing, so there is no animation")
    zoomed = [
        state.resize((state.width * scale, state.height * scale), Image.NEAREST) for state in states
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    zoomed[0].save(
        out,
        save_all=True,
        append_images=zoomed[1:],
        duration=[delay * 10 for delay in gif_delays(review.passes)],
        loop=0,
        optimize=True,
    )


def tile_indexes(count: int, tiles: int) -> list[int]:
    """Which passes the sheet shows: evenly spread, the last one always."""
    if count <= tiles:
        return list(range(count))
    if tiles <= 1:
        return [count - 1]
    return sorted({round(index * (count - 1) / (tiles - 1)) for index in range(tiles)})


def write_sheet(
    review: Replay,
    states: Sequence[Image.Image],
    frames: Sequence[Image.Image],
    *,
    portrait: bool,
    scale: int,
    tiles: int,
    out: Path,
) -> None:
    """Write the frame the last pass was planned from, followed by the moments.

    The reference is that frame with no budget at all (the rectangle's own crop, in
    the display's colours), so a tile is judged against the picture rather than
    against another render. It is the last *painted* frame, not the clip's last one:
    a frame that arrived while the panel was busy was never drawn.

    Args:
        review: The replay, for the pass order and the frame each was planned from.
        states: The display after each pass.
        frames: The clip.
        portrait: Whether the sheet is the portrait display.
        scale: Integer zoom of the tiles.
        tiles: How many moments to show.
        out: Where to write the sheet.
    """
    if not frames:
        raise StreamPreviewError("the clip has no frame to compare against")
    settings = review.settings
    rect = settings.rect
    index = review.passes[-1].frame if review.passes else len(frames) - 1
    width, height = display_size(portrait)
    reference = Image.new("RGB", (width, height), PAGE_RGB)
    picture = cover_image(frames[index], rect, resample=Image.Resampling.LANCZOS)
    reference.paste(in_display_colours(picture), (rect.x, rect.y))
    chosen = tile_indexes(len(states), max(1, tiles))
    sheet = Image.new(
        "RGB",
        ((1 + len(chosen)) * width * scale + len(chosen) * 8, height * scale),
        "black",
    )
    sheet.paste(reference.resize((width * scale, height * scale), Image.NEAREST), (0, 0))
    for column, index in enumerate(chosen, start=1):
        tile = states[index].resize((width * scale, height * scale), Image.NEAREST)
        sheet.paste(tile, (column * (width * scale + 8), 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------


def frame_error(
    review: Replay, states: Sequence[Image.Image], frames: Sequence[Image.Image]
) -> float:
    """Mean per-channel distance between the last pass and the frame it should show."""
    if not states or not frames:
        return 0.0
    rect = review.settings.rect
    shown = states[-1].crop((rect.x, rect.y, rect.right, rect.bottom))
    ideal = cover_image(frames[review.passes[-1].frame], rect, resample=Image.Resampling.BOX)
    difference = ImageChops.difference(shown, in_display_colours(ideal))
    return mean(ImageStat.Stat(difference).mean)


def report(review: Replay, states: Sequence[Image.Image], frames: Sequence[Image.Image]) -> None:
    """Print what the panel painted: one line per pass, then the totals."""
    settings = review.settings
    rect = settings.rect
    print(
        f"rect at ({rect.x}, {rect.y}) {rect.w}x{rect.h}, cell {settings.cell} px asked, "
        f"band {settings.band}, {settings.max_runs} runs a pass, "
        f"{settings.paint_runs} a picture, {settings.fps:g} fps"
    )
    print(f"{'#':>3} {'at':>6} {'fills':>6}  pass")
    for index, shown in enumerate(review.passes):
        kind = shown.reason or ("delta (unfinished)" if shown.converging else "delta")
        print(f"{index:3} {shown.started:6.2f} {shown.fills:6}  {kind}")
    fills = [shown.fills for shown in review.passes]
    print(
        f"{len(review.passes)} passes in {review.seconds:.1f} s of clip, "
        f"{review.dropped} of {review.requested} frames dropped while the panel was busy, "
        f"{review.unchanged} that changed nothing"
    )
    if fills:
        print(
            f"{review.fills} fills, mean {mean(fills):.0f} and median {median(fills):.0f} a pass, "
            f"{review.rate:.2f} passes/s of {settings.fps:g} asked"
        )
    arrivals = [shown for shown in review.passes if shown.reason is not None]
    if arrivals:
        print(
            f"{len(arrivals)} whole paints, the last one {arrivals[-1].started:.2f} s into the clip"
        )
    planner = review.planner
    print(
        f"the picture is {planner.cell} px, refinement {detail_state(settings, planner)}, "
        f"{planner.widened} widened, {planner.washed} washed, "
        f"mean error {frame_error(review, states, frames):.1f}/255 "
        "against its own frame"
    )


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def recipe(args: argparse.Namespace) -> tuple[StreamSettings, float, int]:
    """The settings, the frame rate and the frame count the flags add up to.

    Args:
        args: The parsed command line.

    Returns:
        ``(settings, fps, frames)``.

    Raises:
        StreamPreviewError: When the quality or the rate is not one a stream has.
    """
    if args.quality not in QUALITY:
        raise StreamPreviewError(f"{args.quality}: no such quality ({', '.join(sorted(QUALITY))})")
    preset = QUALITY[args.quality]
    settings = settings_for(
        preset,
        picture_rect(args.portrait, enlarged=args.enlarged),
        cover=True,
        progressive=True,
    )
    fps = preset.fps if args.fps is None else args.fps
    if fps <= 0:
        raise StreamPreviewError(f"{fps:g}: a stream needs a positive frame rate")
    return replace(settings, fps=fps), fps, args.frames or DEFAULT_FRAMES


def main(argv: list[str] | None = None) -> int:
    """Run the replay from the command line.

    Args:
        argv: Arguments to parse; ``sys.argv[1:]`` when None.

    Returns:
        The process exit status.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "source",
        help="a video (needs ffmpeg), an image (animated or not), a folder of frames, or a URL",
    )
    parser.add_argument(
        "--quality",
        default=DEFAULT_QUALITY,
        help=f"the preset a camera page draws with (default {DEFAULT_QUALITY}; "
        + ", ".join(sorted(QUALITY))
        + ")",
    )
    parser.add_argument("--fps", type=float, help="frames a second, instead of the preset's own")
    parser.add_argument("--portrait", action="store_true", help="320x480 instead of 480x320")
    parser.add_argument(
        "--enlarged",
        action="store_true",
        help="the whole-content picture (the header's zoom button) instead of the page's area",
    )
    parser.add_argument(
        "--frames",
        type=int,
        help=f"frames to replay (default {DEFAULT_FRAMES})",
    )
    parser.add_argument(
        "--pan",
        type=int,
        default=0,
        metavar="PIXELS",
        help="walk a window across a still photo by this many pixels a frame",
    )
    parser.add_argument(
        "--scale", type=int, default=1, help="zoom of the animation and the sheet (default 1)"
    )
    parser.add_argument(
        "--tiles",
        type=int,
        default=DEFAULT_TILES,
        help=f"moments on the sheet (default {DEFAULT_TILES})",
    )
    parser.add_argument(
        "--gif", type=Path, default=DEFAULT_GIF, help=f"animation to write (default {DEFAULT_GIF})"
    )
    parser.add_argument(
        "--sheet",
        type=Path,
        default=DEFAULT_SHEET,
        help=f"sheet to write (default {DEFAULT_SHEET})",
    )
    args = parser.parse_args(argv)

    try:
        settings, fps, frames = recipe(args)
        clip = load_frames(
            args.source,
            rect=settings.rect,
            fps=fps,
            limit=frames,
            pan=args.pan,
        )
        review = replay(clip, settings)
        states = shown_canvases(review, args.portrait)
        report(review, states, clip)
        write_animation(review, states, scale=max(1, args.scale), out=args.gif)
        write_sheet(
            review,
            states,
            clip,
            portrait=args.portrait,
            scale=max(1, args.scale),
            tiles=max(1, args.tiles),
            out=args.sheet,
        )
    except (StreamPreviewError, ImageProgramError, OSError) as exc:
        print(f"{exc}", file=sys.stderr)
        return 1
    print(f"wrote {args.gif} and {args.sheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

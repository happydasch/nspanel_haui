"""Render the display background tiles from the source pictures.

Reads every picture in ``nextion/src_images/bkg/`` and writes one dimmed,
cover-cropped PNG per orientation to ``nextion/images/bkg/<orientation>/`` (480x320
landscape, 320x480 portrait). The output name is the source stem, which must match the
key in ``haui/mapping/background.py`` (``system`` is the ``modern`` picture).

A picture in ``nextion/src_images/bkg/<orientation>/`` is composed for that orientation
alone, so art drawn as both a landscape and a portrait scene keeps both compositions;
a picture directly in ``nextion/src_images/bkg/`` is cropped to each.

Those PNGs are what both HMIs import as picture resources and what
``gen_virtual_layout`` renders the editor's preview pictures from, so a tile that is
not the render of its source is a display and a preview running different artwork.
``--check`` (run by the test suite) renders every source again and fails while a
committed tile is not that render, or is missing.

Usage::

    python -m scripts.backgrounds.gen_backgrounds [--only NAME ...]
    python -m scripts.backgrounds.gen_backgrounds --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "nextion" / "src_images" / "bkg"
OUT_DIR = ROOT / "nextion" / "images" / "bkg"
SOURCE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

SIZES = {
    "landscape": (480, 320),
    "portrait": (320, 480),
}

# Tiles sit behind text, so they are blended towards a dark gray (0 keeps the source).
DIM_COLOR = (35, 35, 35)
DIM_ALPHA = 0.8

# Per-picture overrides: ``focus`` is the point (x, y as fractions of the
# source) the crop window is centred on, ``dim`` replaces DIM_ALPHA.
OVERRIDES: dict[str, dict] = {
    # A plain off-white tile; preserve its contrast instead of dimming it.
    "light": {"dim": 0.0},
    # already dark and tuned for white text, keep it as drawn
    "system": {"dim": 0.0},
    # These dark gradients already have the contrast for white text.
    "cool_glow": {"dim": 0.0},
    "warm_glow": {"dim": 0.0},
    "dusk": {"dim": 0.0},
    # The seasonal scenes need less dimming for their illustrations to read clearly.
    "spring": {"dim": 0.4},
    "summer": {"dim": 0.4},
    "autumn": {"dim": 0.4},
    "winter": {"focus": (0.5, 0.56), "dim": 0.4},
    # The night scenes are drawn dark already, like the gradient pictures above.
    "spring_night": {"dim": 0.0},
    "summer_night": {"dim": 0.0},
    "autumn_night": {"dim": 0.0},
    "winter_night": {"dim": 0.0},
}


def cover_crop(img: Image.Image, size: tuple[int, int], focus: tuple[float, float]) -> Image.Image:
    """Scales the image to cover ``size`` and crops the window centred on ``focus``."""
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    sw, sh = round(img.width * scale), round(img.height * scale)
    scaled = img.resize((sw, sh), Image.LANCZOS)
    left = min(max(round(focus[0] * sw - tw / 2), 0), sw - tw)
    top = min(max(round(focus[1] * sh - th / 2), 0), sh - th)
    return scaled.crop((left, top, left + tw, top + th))


def dim(img: Image.Image, alpha: float) -> Image.Image:
    return Image.blend(img, Image.new("RGB", img.size, DIM_COLOR), alpha)


def _label(path: Path) -> str:
    """An asset path as the repository shows it; raw for a test's temp directory."""
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def _pictures(folder: Path) -> dict[str, Path]:
    """Every source picture directly in ``folder``, by stem."""
    return {
        path.stem: path
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix.lower() in SOURCE_SUFFIXES
    }


def sources() -> dict[str, dict[str, Path]]:
    """The source picture of every background key, per orientation.

    A picture in ``SRC_DIR`` is the artwork of both orientations and is cover-cropped
    to each. A picture in ``SRC_DIR/<orientation>/`` is composed for that orientation
    alone and wins over the shared one, which is how art that is drawn as a landscape
    *and* a portrait scene keeps both compositions instead of cropping one.
    """
    found: dict[str, dict[str, Path]] = {}
    for key, path in _pictures(SRC_DIR).items():
        found[key] = {orientation: path for orientation in SIZES}
    for orientation in SIZES:
        folder = SRC_DIR / orientation
        if not folder.is_dir():
            continue
        for key, path in _pictures(folder).items():
            found.setdefault(key, {})[orientation] = path
    return found


def render(key: str) -> dict[str, Image.Image]:
    """Every orientation's tile of a key's source, rendered from the picture it has.

    Compared by pixels, never by encoded bytes: the pixels are the artwork, while
    the bytes depend on the zlib build (Pillow 11, 12 and 13 write one of these
    tiles 1 byte apart at identical pixels), so bytes compare unequal on another
    machine with nothing changed. The pixels are the same on all three.
    """
    opts = OVERRIDES.get(key, {})
    focus = opts.get("focus", (0.5, 0.5))
    alpha = opts.get("dim", DIM_ALPHA)
    pictures = sources()[key]
    tiles: dict[str, Image.Image] = {}
    for orientation, size in SIZES.items():
        img = ImageOps.exif_transpose(Image.open(pictures[orientation])).convert("RGB")
        tiles[orientation] = dim(cover_crop(img, size, focus), alpha)
    return tiles


def write(key: str) -> None:
    """Write every orientation's tile of a key."""
    for orientation, tile in render(key).items():
        out = OUT_DIR / orientation / f"{key}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        tile.save(out, optimize=True)
        width, height = SIZES[orientation]
        print(f"{_label(out)}  {width}x{height}")


def check(key: str) -> list[str]:
    """Problems with a key's committed tiles: each must be its current render."""
    problems = []
    for orientation, tile in render(key).items():
        out = OUT_DIR / orientation / f"{key}.png"
        if not out.exists():
            problems.append(f"missing {_label(out)}")
            continue
        try:
            committed = Image.open(out).convert("RGB")
        except OSError:
            problems.append(f"{_label(out)} is not a readable picture")
            continue
        if committed.size != tile.size:
            problems.append(
                f"{_label(out)} is {committed.width}x{committed.height}, "
                f"its source renders {tile.width}x{tile.height}"
            )
        elif committed.tobytes() != tile.tobytes():
            problems.append(
                f"{_label(out)} is not the current render of {_label(sources()[key][orientation])}"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--only", nargs="*", metavar="NAME", help="render only these tiles")
    parser.add_argument(
        "--check", action="store_true", help="fail when a committed tile is not its source's render"
    )
    args = parser.parse_args(argv)
    keys = sorted(sources())
    if args.only:
        keys = [key for key in keys if key in args.only]
    if not keys:
        raise SystemExit(f"no source pictures found in {SRC_DIR}")
    problems: list[str] = []
    for key in keys:
        if args.check:
            problems += check(key)
        else:
            write(key)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print("Run: python -m scripts.backgrounds.gen_backgrounds", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

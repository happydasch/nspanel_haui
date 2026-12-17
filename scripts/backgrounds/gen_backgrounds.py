"""Render the display background tiles from the source pictures.

Reads every picture in ``nextion/src_images/bkg/`` and writes one dimmed,
cover-cropped PNG per orientation to ``nextion/images/bkg/<orientation>/`` (480x320
landscape, 320x480 portrait). The output name is the source stem, which must match the
key in ``haui/mapping/background.py`` (``system`` is the ``modern`` picture).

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


def render(source: Path) -> dict[str, Image.Image]:
    """Every orientation's tile, rendered from ``source``.

    Compared by pixels, never by encoded bytes: the pixels are the artwork, while
    the bytes depend on the zlib build (Pillow 11, 12 and 13 write one of these
    tiles 1 byte apart at identical pixels), so bytes compare unequal on another
    machine with nothing changed. The pixels are the same on all three.
    """
    opts = OVERRIDES.get(source.stem, {})
    focus = opts.get("focus", (0.5, 0.5))
    alpha = opts.get("dim", DIM_ALPHA)
    img = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
    return {o: dim(cover_crop(img, size, focus), alpha) for o, size in SIZES.items()}


def write(source: Path) -> None:
    """Write every orientation's tile next to the source's stem."""
    for orientation, tile in render(source).items():
        out = OUT_DIR / orientation / f"{source.stem}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        tile.save(out, optimize=True)
        width, height = SIZES[orientation]
        print(f"{_label(out)}  {width}x{height}")


def check(source: Path) -> list[str]:
    """Problems with a source's committed tiles: each must be its current render."""
    problems = []
    for orientation, tile in render(source).items():
        out = OUT_DIR / orientation / f"{source.stem}.png"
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
            problems.append(f"{_label(out)} is not the current render of {_label(source)}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--only", nargs="*", metavar="NAME", help="render only these tiles")
    parser.add_argument(
        "--check", action="store_true", help="fail when a committed tile is not its source's render"
    )
    args = parser.parse_args(argv)
    sources = sorted(p for p in SRC_DIR.iterdir() if p.suffix.lower() in SOURCE_SUFFIXES)
    if args.only:
        sources = [p for p in sources if p.stem in args.only]
    if not sources:
        raise SystemExit(f"no source pictures found in {SRC_DIR}")
    problems: list[str] = []
    for source in sources:
        if args.check:
            problems += check(source)
        else:
            write(source)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print("Run: python -m scripts.backgrounds.gen_backgrounds", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

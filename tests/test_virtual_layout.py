"""The virtual panel's layout files must match the HMI files they are exported from."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from custom_components.nspanel_haui.haui.mapping.panel import _page_classes

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_page_component_ids_match_layout(orientation):
    layout_path = (
        ROOT / "custom_components/nspanel_haui/frontend/virtual" / f"layout_{orientation}.json"
    )
    layout = json.loads(layout_path.read_text())

    for page_class in _page_classes:
        descriptor = getattr(page_class, "DESCRIPTOR", None)
        components = getattr(page_class, "COMPONENTS", None)
        if descriptor is None or components is None:
            continue

        page = layout["pages"].get(str(descriptor.page_id))
        assert page is not None, f"{page_class.__name__} has no layout page {descriptor.page_id}"
        layout_components = {component["name"]: component["id"] for component in page["components"]}

        for component in components.values():
            assert layout_components.get(component.name) == component.id, (
                f"{page_class.__name__}.{component.name} has ID {component.id}, "
                f"but {orientation} layout has ID {layout_components.get(component.name)}"
            )


def test_layouts_are_up_to_date():
    # A subprocess: the generator installs homeassistant stubs for itself.
    result = subprocess.run(
        [sys.executable, "-m", "scripts.hmi_layout.gen_virtual_layout", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


# Rendered into a temp directory, so the probe writes nothing committed. A
# subprocess: the generator installs homeassistant stubs for itself, which would
# replace the ones other test modules rely on.
_STALE_PICTURE_PROBE = """
import sys
from pathlib import Path

from scripts.hmi_layout import gen_virtual_layout as generator

out, orientation = Path(sys.argv[1]), sys.argv[2]
generator.OUT_DIR = out
generator.write_pictures(orientation)
assert generator.check_pictures(orientation) == [], "a fresh render must pass"

# The artwork of another background under this picture's name is drift.
import io

from PIL import Image

picture = out / "pictures" / orientation / "1.webp"
other = generator._picture_sources(orientation)[3]
buffer = io.BytesIO()
Image.open(other).convert("RGB").save(buffer, "WEBP", quality=85, method=6)
picture.write_bytes(buffer.getvalue())
problems = generator.check_pictures(orientation)
assert any("not the current render" in problem for problem in problems), problems

# A file that is no WebP at all is drift too, and a report rather than a crash.
picture.write_bytes(b"an older artwork")
problems = generator.check_pictures(orientation)
assert any("is not a WebP picture" in problem for problem in problems), problems
"""


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_check_pictures_rejects_a_stale_preview(orientation, tmp_path):
    """The preview draws these WebPs, so one nobody re-rendered is old artwork."""
    result = subprocess.run(
        [sys.executable, "-c", _STALE_PICTURE_PROBE, str(tmp_path), orientation],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

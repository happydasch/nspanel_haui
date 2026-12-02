"""The picture pipeline stays pure: no Home Assistant, no asyncio, no threads.

``haui/`` is the synchronous core, and ``haui/picture/`` turns an image into
display runs for it. Both halves are driven from the app's worker and from the
executor, so an import of ``homeassistant`` — or of a module that expects a
running event loop — would make the pipeline unusable in one of them.
"""

from __future__ import annotations

import ast
from pathlib import Path

PICTURE_DIR = (
    Path(__file__).resolve().parents[1] / "custom_components" / "nspanel_haui" / "haui" / "picture"
)
FORBIDDEN = ("asyncio", "homeassistant", "threading")


def _imported_roots(source: Path) -> set[str]:
    """Return the top-level module names ``source`` imports, relative ones aside.

    Args:
        source: The module to parse.

    Returns:
        The root of every absolute import in the file.
    """
    roots: set[str] = set()
    for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_picture_modules_import_neither_home_assistant_nor_asyncio() -> None:
    modules = sorted(PICTURE_DIR.glob("*.py"))
    offenders = {
        module.name: sorted(_imported_roots(module) & set(FORBIDDEN)) for module in modules
    }

    assert modules, "haui/picture/ holds the picture pipeline"
    assert {name: hits for name, hits in offenders.items() if hits} == {}

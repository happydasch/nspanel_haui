"""Tests for the translation maintenance scripts.

The scripts locate files relative to their own path, so each test runs copies
of them inside a temporary repo layout and never touches the real locale files.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "scripts" / "translations"


def _repo(tmp_path: Path) -> Path:
    scripts = tmp_path / "scripts" / "translations"
    scripts.mkdir(parents=True)
    for name in ("extract_translations.py", "merge_translations.py"):
        shutil.copy(SCRIPTS / name, scripts / name)
    locale = tmp_path / "custom_components" / "nspanel_haui" / "haui" / "locale"
    locale.mkdir(parents=True)
    (tmp_path / "custom_components" / "nspanel_haui" / "frontend").mkdir()
    (locale / "en.json").write_text(json.dumps({"component": {}, "text": {"Close": "Close"}}))
    (locale / "de.json").write_text(
        json.dumps({"component": {}, "text": {"Close": "Schließen"}}, ensure_ascii=False)
    )
    (scripts / "translate.json").write_text(json.dumps({"text": {"Close": ""}}))
    return tmp_path


def _run(repo: Path, script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(repo / "scripts" / "translations" / script), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )


def _mtimes(repo: Path) -> dict[str, int]:
    files = list(repo.rglob("*.json"))
    return {str(f): f.stat().st_mtime_ns for f in files}


def test_extract_help_prints_usage_and_writes_nothing(tmp_path):
    repo = _repo(tmp_path)
    before = _mtimes(repo)

    result = _run(repo, "extract_translations.py", "--help")

    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert _mtimes(repo) == before


def test_extract_check_reports_stale_files_without_touching_them(tmp_path):
    repo = _repo(tmp_path)
    source = repo / "custom_components" / "nspanel_haui" / "page.py"
    source.write_text('self.translate("Close")\nself.translate("Open")\n')
    before = _mtimes(repo)

    result = _run(repo, "extract_translations.py", "--check")

    assert result.returncode == 1
    assert all(name in result.stdout for name in ("en.json", "de.json", "translate.json"))
    assert _mtimes(repo) == before

    assert _run(repo, "extract_translations.py").returncode == 0
    before = _mtimes(repo)
    assert _run(repo, "extract_translations.py", "--check").returncode == 0
    assert _mtimes(repo) == before


def test_merge_help_prints_usage_and_writes_nothing(tmp_path):
    repo = _repo(tmp_path)
    before = _mtimes(repo)

    result = _run(repo, "merge_translations.py", "--help")

    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert _mtimes(repo) == before


def test_merge_keeps_non_ascii_text_readable(tmp_path):
    repo = _repo(tmp_path)

    result = _run(repo, "merge_translations.py")

    assert result.returncode == 0, result.stderr
    de = (repo / "custom_components" / "nspanel_haui" / "haui" / "locale" / "de.json").read_text(
        encoding="utf-8"
    )
    assert '"Close": "Schließen"' in de
    assert de.endswith("\n")


def test_extract_finds_a_translate_call_wrapped_by_the_formatter(tmp_path):
    repo = _repo(tmp_path)
    (repo / "custom_components" / "nspanel_haui" / "page.py").write_text(
        "def reason(self):\n"
        "    return self.translate(\n"
        '        "A sentence too long for one line"  # noqa: E501\n'
        "    )\n"
    )

    result = _run(repo, "extract_translations.py")

    assert result.returncode == 0, result.stderr
    locale = repo / "custom_components" / "nspanel_haui" / "haui" / "locale"
    en = json.loads((locale / "en.json").read_text(encoding="utf-8"))["text"]
    assert en["A sentence too long for one line"] == "A sentence too long for one line"


def test_extract_finds_a_marker_call_the_formatter_wrapped(tmp_path):
    """A wrapped descriptor text is the joined literal, not its first line.

    The editor looks the description up by the string the call returns, so a pattern
    that stops at the first line would ship half a key and leave the text English.
    """
    repo = _repo(tmp_path)
    (repo / "custom_components" / "nspanel_haui" / "page.py").write_text(
        "OPTION = PageOption(\n"
        "    description=_(\n"
        '        "First part of the text, long enough to wrap "\n'
        '        "onto a second literal."\n'
        "    ),\n"
        ")\n"
    )

    result = _run(repo, "extract_translations.py")

    assert result.returncode == 0, result.stderr
    locale = repo / "custom_components" / "nspanel_haui" / "haui" / "locale"
    en = json.loads((locale / "en.json").read_text(encoding="utf-8"))["text"]
    joined = "First part of the text, long enough to wrap onto a second literal."
    assert en[joined] == joined
    assert "First part of the text, long enough to wrap " not in en


LOCALE = Path(__file__).parent.parent / "custom_components" / "nspanel_haui" / "haui" / "locale"


def test_the_shipped_locale_directory_holds_only_language_files() -> None:
    """The extractor's scratch template is not a language and must not ship.

    ``get_translations`` resolves ``<lang>.json`` for a two-letter code, so a
    second copy of the merge template (it belongs in ``scripts/translations/``)
    would be dead weight in the installed integration - and two copies drift.
    """
    shipped = sorted(path.name for path in LOCALE.glob("*.json"))
    language_files = [
        name
        for name in shipped
        if (stem := name.removesuffix(".json")) and len(stem) == 2 and stem.isalpha()
    ]

    assert shipped == language_files, f"not a language file: {set(shipped) - set(language_files)}"
    assert "en.json" in shipped
    assert (SCRIPTS / "translate.json").is_file(), "the merge template lives with the scripts"

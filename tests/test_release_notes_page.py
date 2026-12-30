"""The release notes of the documentation: one part per version that opens and closes, nothing lost."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release_notes_hook", ROOT / "website/release_notes_hook.py")
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

NOTES = """# Release Notes

What changed.

## Unreleased

- Bridges.

## 0.4.0 (2026-12-26)

### Added

- Shells.
"""


def test_each_version_opens_and_closes_and_the_newest_is_open():
    page = hook.fold(NOTES)
    assert page.startswith("# Release Notes\n\nWhat changed.\n")
    assert re.findall(r'id="([^"]*)"( open)?', page) == [("unreleased", " open"), ("040-2026-12-26", "")]
    assert "<span>Not released yet</span>" in page
    assert "<span>0.4.0</span> <time>26 December 2026</time>" in page
    assert page.count("</details>") == 2


def test_no_line_of_the_changelog_is_lost():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    page = hook.fold(text)
    assert page.count("<details") == len(re.findall(r"^## ", text, flags=re.MULTILINE))
    assert all(line in page for line in text.splitlines() if not line.startswith("## "))

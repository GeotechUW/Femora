"""Fold the release notes: one line per version that opens on a click, the newest one open.

``CHANGELOG.md`` stays the one place where changes are written; only the page in the documentation is folded.
"""

import re
from datetime import date
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
SNIPPET = '--8<-- "CHANGELOG.md"'


def _line(title):
    """Return the line that stays visible: the version, then its date in words."""
    release = re.fullmatch(r"(\S+) \((\d+)-(\d+)-(\d+)\)", title)
    if release is None:
        return f"<span>{'Not released yet' if title == 'Unreleased' else title}</span>"
    version, year, month, day = release[1], *(int(k) for k in release.groups()[1:])
    return f"<span>{version}</span> <time>{day} {date(year, month, day):%B %Y}</time>"


def fold(text):
    """Put each version of the release notes into a part that opens and closes.

    Args:
        text: The contents of ``CHANGELOG.md``.

    Returns:
        The same Markdown with one ``details`` element per version. Its id is the one the heading had, so
        links to a version still work.
    """
    start, *versions = re.split(r"^## ", text, flags=re.MULTILINE)
    parts = [start]
    for version in versions:
        title, _, body = version.partition("\n")
        title = title.strip()
        anchor = re.sub(r"[\s-]+", "-", re.sub(r"[^\w\s-]", "", title).lower())
        opened = " open" if len(parts) == 1 else ""
        parts.append(
            f'<details class="femora-release" id="{anchor}"{opened} markdown="1">\n'
            f"<summary>{_line(title)}</summary>\n\n{body.strip()}\n\n</details>\n\n"
        )
    return "".join(parts)


def on_page_markdown(markdown, page, **_):
    """Replace the snippet of the release notes by the folded text."""
    if page.file.src_uri != "release-notes.md":
        return None
    return markdown.replace(SNIPPET, fold(CHANGELOG.read_text(encoding="utf-8")))

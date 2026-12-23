"""Read Femora's release notes (CHANGELOG.md) and list what changed since the last release.

``CHANGELOG.md`` at the repository root is the one place where changes are written. Its entries
are written by hand, one for each change a user would notice. The documentation's Release Notes
page includes the file, and the release workflow takes a version's section from it as the text
of the GitHub release. The file has a section per version, newest first: ``## Unreleased`` for
changes on main, then ``## X.Y.Z (YYYY-MM-DD)`` for each release.

Two commands:

- ``section X.Y.Z`` prints the section of version X.Y.Z without its heading. It fails when the
  section is missing or empty, so a release cannot be made without release notes.
- ``commits`` lists the commits since the last version tag, as a reminder of what to write under
  ``## Unreleased``. With ``--solver PATH`` it also lists the commits of the solver's repository
  since the same tag.

Example:
    ```bash
    python scripts/changelog.py section 0.3.0
    python scripts/changelog.py commits --solver ../FemoraX
    ```
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
HEADING = re.compile(r"^## (?P<title>.+?)\s*$")


def section(text: str, version: str) -> str:
    """Return the body of one version's section of the release notes.

    A version's section starts at the heading ``## X.Y.Z`` (with or without a date in
    parentheses) and ends at the next ``## `` heading or at the end of the file.

    Args:
        text: The contents of ``CHANGELOG.md``.
        version: The version without the leading ``v``, for example ``"0.3.0"``, or
            ``"Unreleased"``.

    Returns:
        str: The section's lines between its heading and the next one, without blank lines at
        either end.

    Raises:
        ValueError: The file has no section for the version, or the section is empty.
    """
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        match = HEADING.match(line)
        if match is None:
            continue
        if start is not None:
            body = "\n".join(lines[start:index]).strip()
            break
        title = match.group("title")
        if title == version or title.startswith(version + " "):
            start = index + 1
    else:
        if start is None:
            raise ValueError(f"CHANGELOG.md has no section for {version}")
        body = "\n".join(lines[start:]).strip()
    if not body:
        raise ValueError(f"The section for {version} in CHANGELOG.md is empty")
    return body


def last_tag(repository: Path) -> str:
    """Return the most recent version tag reachable from the current commit.

    Args:
        repository: The root of a git repository.

    Returns:
        str: A tag such as ``"v0.3.0"``.
    """
    return subprocess.check_output(
        ["git", "-C", str(repository), "describe", "--tags", "--abbrev=0", "--match", "v*"],
        text=True,
    ).strip()


def commits_since(repository: Path, tag: str) -> list[str]:
    """Return the commits of a repository since a tag, newest first.

    Args:
        repository: The root of a git repository.
        tag: The tag to start after, for example ``"v0.3.0"``.

    Returns:
        list[str]: One line per commit: its date and subject.
    """
    output = subprocess.check_output(
        ["git", "-C", str(repository), "log", "--format=%cs %s", f"{tag}..HEAD"],
        text=True,
    )
    return output.splitlines()


def main(argv: list[str] | None = None) -> int:
    """Run the command named on the command line.

    Args:
        argv: The command-line arguments, without the program name. Defaults to
            ``sys.argv[1:]``.

    Returns:
        int: The exit status: 0 on success, 1 when the release notes lack the section asked for.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("section", help="print one version's release notes")
    show.add_argument("version", help="the version, with or without a leading v")
    listing = commands.add_parser("commits", help="list the commits since the last version tag")
    listing.add_argument("--solver", type=Path, help="also list the commits of this repository")
    args = parser.parse_args(argv)

    if args.command == "section":
        version = args.version.removeprefix("v")
        try:
            print(section(CHANGELOG.read_text(encoding="utf-8"), version))
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        return 0

    tag = last_tag(ROOT)
    repositories = [("Femora", ROOT)]
    if args.solver is not None:
        repositories.append(("Solver", args.solver))
    for name, repository in repositories:
        lines = commits_since(repository, tag)
        print(f"{name}: {len(lines)} commits since {tag}")
        for line in lines:
            print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

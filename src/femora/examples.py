# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Femora's examples, their input files, and the large datasets some of them use.

The example scripts and their small inputs (ground motions, measured data) are
installed with Femora, so an example runs the same way in a repository checkout,
after ``pip install femora``, in Google Colab, or in a TACC Jupyter session: an
example script finds its inputs with [femora.examples.input][]. Large datasets,
such as the wave fields of DRM examples, are not installed: an example fetches
them with [femora.examples.download][], once, into a data folder.

The same functions run from a terminal:

```bash
femora examples list
femora examples copy soil_structure_interaction/rotated_two_pile_bent
femora examples datasets
femora examples download NAME
```

Note:
    - Downloads go to the folder named by the environment variable
      ``FEMORA_DATA_DIR``, otherwise to Femora's cache folder
      (``~/.cache/femora`` on Linux). On TACC, set ``FEMORA_DATA_DIR`` to a
      folder on ``$WORK``: ``$HOME`` is small, and a research group can share
      one folder.
"""

from __future__ import annotations

import argparse
import ast
import filecmp
import hashlib
import os
import re
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.request import urlopen

from tqdm.auto import tqdm

__all__ = ["list", "copy", "input", "datasets", "download"]

# The installed copy of the repository's examples folder (pyproject.toml maps it).
_INSTALLED = "_example_files"
# Folders that are not examples. Archived examples and drafts are kept out of the
# installed copy as well: keep this set and pyproject.toml's exclude-package-data in step.
_SKIPPED = {"inputs", "PMLVerification", "EEUQ", "experimental", "__pycache__"}
# A script ``name.py`` reads the results of ``name.py`` with ``name_postprocess.py``.
_COMPANION = "_postprocess"
# The folder ``copy()`` fills when it copies every example.
_ALL_FOLDER = "femora_examples"


@dataclass(frozen=True)
class _Dataset:
    """One large file that some examples need, downloaded on request.

    Attributes:
        description: One line saying what the file holds and which example uses it.
        url: Where the file is downloaded from.
        filename: The file's name in the data folder.
        size: The file's size in bytes.
        sha256: The file's SHA-256 checksum, checked after every download.

    Example:
        ```python
        from femora.examples import _Dataset

        dataset = _Dataset(
            description="Free-field wave field of a DRM example",
            url="https://example.org/field.h5drm",
            filename="field.h5drm",
            size=1024,
            sha256="0" * 64,
        )
        print(dataset.filename)
        ```
    """

    description: str
    url: str
    filename: str
    size: int
    sha256: str


# Large datasets by name; an example asks for one with ``download(name)``.
_DATASETS: dict[str, _Dataset] = {}


def list() -> None:
    """Print the examples installed with this version of Femora.

    Each line gives an example's name, which [femora.examples.copy][] takes, and
    its title.

    Returns:
        None. The list is printed to standard output.

    Example:
        ```python
        import femora as fm

        fm.examples.list()
        ```
    """
    scripts = _scripts()
    width = max(len(name) for name in scripts)
    print("Femora's examples; copy one with fm.examples.copy(name):")
    for name, path in scripts.items():
        print(f"  {name:<{width}}  {_title(path)}")


def copy(name: str | None = None, to: str | Path = ".", overwrite: bool = False) -> Path:
    """Copy an example script into a folder, to run or edit it.

    The script comes with the files it needs from its own folder: the modules it
    imports and, when the example has one, its ``_postprocess`` script. With no
    name, every example is copied into a folder ``femora_examples`` inside
    ``to``, keeping the examples' folders. A file that already exists with the
    same content is left as it is.

    Args:
        name: An example's name as [femora.examples.list][] prints it, such as
            ``"soil_structure_interaction/rotated_two_pile_bent"``, or its last
            part alone when only one example has it. ``None`` copies every example.
        to: The folder to copy into; created if missing.
        overwrite: Replace files that exist with other content.

    Returns:
        Path: The copied script, or the ``femora_examples`` folder when ``name``
            is ``None``.

    Raises:
        ValueError: If no example, or more than one, has the name.
        FileExistsError: If a file to copy exists with other content and
            ``overwrite`` is false.

    Example:
        ```python
        import femora as fm

        script = fm.examples.copy("soil_structure_interaction/rotated_two_pile_bent")
        print(script)
        ```
    """
    root = _root()
    destination = Path(to)
    if name is None:
        folder = destination / _ALL_FOLDER
        files = {path for script in _scripts().values() for path in _needed(script)}
        for path in sorted(files):
            _copy_file(path, folder / path.relative_to(root), overwrite)
        return folder
    script = _resolve(name)
    for path in sorted(_needed(script)):
        _copy_file(path, destination / path.name, overwrite)
    return destination / script.name


def input(name: str) -> Path:
    """Return the path of an input file installed with Femora's examples.

    The inputs are the small files the examples read, such as ground motions and
    measured data. An example script calls this function instead of naming a
    path, so it finds its inputs wherever Femora is installed.

    Args:
        name: The file's path inside the inputs folder, with ``/`` between
            folders, such as ``"motions/kobe.acc"``. A folder, such as
            ``"motions"``, is accepted too.

    Returns:
        Path: The installed file or folder.

    Raises:
        FileNotFoundError: If there is no such input; the message lists the inputs.

    Example:
        ```python
        import femora as fm

        motion = fm.examples.input("motions/kobe.acc")
        print(motion.name)
        ```
    """
    inputs = _root() / "inputs"
    path = (inputs / name).resolve()
    if path.is_relative_to(inputs.resolve()) and path.exists():
        return path
    available = sorted(
        item.relative_to(inputs).as_posix()
        for item in inputs.rglob("*")
        if item.is_file() and item.name != "README.md"
    )
    raise FileNotFoundError(
        f"No example input {name!r}. The inputs are:\n  " + "\n  ".join(available)
    )


def datasets() -> None:
    """Print the large datasets that examples download, and which are downloaded.

    Each line gives a dataset's name, which [femora.examples.download][] takes,
    its size, whether it is in the data folder, and what it holds.

    Returns:
        None. The list is printed to standard output.

    Example:
        ```python
        import femora as fm

        fm.examples.datasets()
        ```
    """
    folder = _data_dir()
    print(f"Data folder: {folder} (set FEMORA_DATA_DIR to change it)")
    if not _DATASETS:
        print("No large datasets are registered in this version of Femora.")
        return
    width = max(len(name) for name in _DATASETS)
    for name, dataset in _DATASETS.items():
        target = folder / name / dataset.filename
        state = "downloaded" if _cached(target, dataset) else "not downloaded"
        print(
            f"  {name:<{width}}  {_size(dataset.size):>8}  {state:<14}  "
            f"{dataset.description}"
        )


def download(name: str, force: bool = False) -> Path:
    """Download a large dataset that an example uses, once, and return its path.

    The file goes into the data folder (``FEMORA_DATA_DIR``, otherwise Femora's
    cache folder) and is checked against its SHA-256 checksum. Later calls find
    it there and return at once.

    Args:
        name: The dataset's name as [femora.examples.datasets][] prints it.
        force: Download the file again even when it is in the data folder.

    Returns:
        Path: The downloaded file.

    Raises:
        ValueError: If no dataset has the name, or the downloaded file does not
            match its size or checksum (the incomplete file is removed).

    Example:
        ```python
        import femora as fm

        fm.examples.datasets()
        # A DRM example then reads its wave field with, for example,
        # drm_file = fm.examples.download(NAME)
        ```
    """
    if name not in _DATASETS:
        known = ", ".join(sorted(_DATASETS)) or "none in this version"
        raise ValueError(f"No dataset {name!r}. Datasets: {known}.")
    dataset = _DATASETS[name]
    target = _data_dir() / name / dataset.filename
    if force or not _cached(target, dataset):
        print(f"Downloading {name} ({_size(dataset.size)}) to {target}")
        _fetch(dataset, target, name)
    return target


def _root() -> Path:
    """Return the examples folder: the installed copy, else the repository's.

    Returns:
        Path: ``femora/_example_files`` in an installed Femora, or the
            repository's ``examples`` folder when Femora runs from a checkout.

    Raises:
        FileNotFoundError: If neither folder exists.
    """
    here = Path(__file__).resolve()
    for folder in (here.parent / _INSTALLED, here.parents[2] / "examples"):
        if folder.is_dir():
            return folder
    raise FileNotFoundError(
        "Femora's examples are missing from this installation; reinstall Femora "
        "with pip."
    )


def _scripts() -> dict[str, Path]:
    """Return every example script by name, without helper modules.

    A script is a helper, not an example, when an example of its folder imports
    it (such as ``verification/backends.py``); a ``_postprocess`` script
    importing its own example does not make that example a helper.

    Returns:
        dict[str, Path]: Scripts by name (their path inside the examples folder,
            without ``.py``), in name order.
    """
    root = _root()
    found = sorted(
        path
        for path in root.rglob("*.py")
        if not _SKIPPED.intersection(path.relative_to(root).parts)
    )
    helpers = {
        module
        for script in found
        if not script.stem.endswith(_COMPANION)
        for module in _imports(script)
        if not module.stem.endswith(_COMPANION)
    }
    return {
        path.relative_to(root).with_suffix("").as_posix(): path
        for path in found
        if path not in helpers
    }


def _resolve(name: str) -> Path:
    """Return the script of an example named fully or by its last part.

    Args:
        name: ``"folder/script"``, ``"script"``, either with or without ``.py``.

    Returns:
        Path: The example's script.

    Raises:
        ValueError: If no example, or more than one, has the name.
    """
    scripts = _scripts()
    key = name.removesuffix(".py").replace("\\", "/").strip("/")
    if key in scripts:
        return scripts[key]
    matches = [full for full in scripts if full.rsplit("/", 1)[-1] == key]
    if len(matches) == 1:
        return scripts[matches[0]]
    if matches:
        raise ValueError(
            f"More than one example is called {name!r}; name one of: "
            + ", ".join(matches)
        )
    raise ValueError(f"No example {name!r}; fm.examples.list() prints the examples.")


def _needed(script: Path) -> set[Path]:
    """Return a script with the files of its folder that it needs to run.

    Those are the modules of the same folder it imports (and theirs), and its
    ``_postprocess`` script with that script's imports when it has one.

    Args:
        script: An example script.

    Returns:
        set[Path]: The script and the files it needs.
    """
    needed = {script} | _imports(script)
    companion = script.with_name(f"{script.stem}{_COMPANION}.py")
    if companion.is_file():
        needed |= {companion} | _imports(companion)
    return needed


def _imports(script: Path) -> set[Path]:
    """Return the modules of a script's folder that it imports, and theirs.

    Every import statement counts, including those inside functions or
    branches, so a module is found however the script imports it.

    Args:
        script: An example script.

    Returns:
        set[Path]: The imported modules of the same folder, without the script.
    """
    found: set[Path] = set()
    pending = [script]
    while pending:
        current = pending.pop()
        tree = ast.parse(current.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module] if node.module else [a.name for a in node.names]
            else:
                continue
            for module in modules:
                sibling = current.with_name(f"{module.split('.')[0]}.py")
                if sibling.is_file() and sibling != script and sibling not in found:
                    found.add(sibling)
                    pending.append(sibling)
    return found


def _title(script: Path) -> str:
    """Return an example's title: its first Markdown heading, else its docstring's first line.

    Args:
        script: An example script.

    Returns:
        str: The title, or an empty string when the script has neither.
    """
    text = script.read_text(encoding="utf-8-sig")
    heading = re.search(r"^# # (.+)$", text, re.MULTILINE)
    if heading:
        return heading.group(1).strip()
    docstring = ast.get_docstring(ast.parse(text)) or ""
    return docstring.strip().split("\n", 1)[0].rstrip(".")


def _copy_file(source: Path, target: Path, overwrite: bool) -> None:
    """Copy one file, leaving an identical copy as it is.

    Args:
        source: The installed file.
        target: Where to copy it; its folder is created if missing.
        overwrite: Replace a target with other content.

    Raises:
        FileExistsError: If the target exists with other content and
            ``overwrite`` is false.
    """
    if target.exists():
        if filecmp.cmp(source, target, shallow=False):
            return
        if not overwrite:
            raise FileExistsError(
                f"{target} exists and differs from the example; pass "
                "overwrite=True to replace it."
            )
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _data_dir() -> Path:
    """Return the folder that downloaded datasets go to.

    Returns:
        Path: ``FEMORA_DATA_DIR`` when it is set, otherwise Femora's user cache
            folder.
    """
    configured = os.environ.get("FEMORA_DATA_DIR")
    if configured:
        return Path(configured).expanduser()
    from platformdirs import user_cache_path

    return user_cache_path("femora", appauthor=False)


def _cached(target: Path, dataset: _Dataset) -> bool:
    """Return whether a dataset's file is in the data folder at its full size.

    The checksum is checked when the file is downloaded, not on every call.

    Args:
        target: The file's place in the data folder.
        dataset: The dataset.

    Returns:
        bool: True when the file exists with the dataset's size.
    """
    return target.is_file() and target.stat().st_size == dataset.size


def _fetch(dataset: _Dataset, target: Path, name: str) -> None:
    """Download a dataset's file next to its target, check it, then move it in place.

    Args:
        dataset: The dataset.
        target: The file's place in the data folder.
        name: The dataset's name, shown on the progress bar.

    Raises:
        ValueError: If the downloaded file does not match the dataset's size or
            checksum; the partial file is removed.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".{target.name}.part")
    digest = hashlib.sha256()
    try:
        with urlopen(dataset.url, timeout=60) as response, partial.open("wb") as output, tqdm(
            total=dataset.size, unit="B", unit_scale=True, unit_divisor=1024,
            desc=name, leave=False, dynamic_ncols=True,
        ) as bar:
            for block in iter(lambda: response.read(1024 * 1024), b""):
                output.write(block)
                digest.update(block)
                bar.update(len(block))
        size = partial.stat().st_size
        if size != dataset.size or digest.hexdigest() != dataset.sha256:
            raise ValueError(
                f"The download of {name} does not match its record ({size} of "
                f"{dataset.size} bytes, or another checksum); it was removed. Try "
                "again; if it fails again, the file changed at its source."
            )
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def _size(count: int) -> str:
    """Return a byte count in readable units.

    Args:
        count: A size in bytes.

    Returns:
        str: The size in B, KB, MB or GB.
    """
    value = float(count)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def main(argv: Sequence[str] | None = None, prog: str = "femora examples") -> int:
    """Run ``femora examples`` from a terminal.

    Args:
        argv: The command's arguments; the process's arguments when ``None``.
        prog: The command's name in its help text.

    Returns:
        int: 0 on success, 1 when the request fails (the reason is printed to
            standard error).

    Example:
        ```python
        from femora.examples import main

        main(["list"])
        ```
    """
    parser = argparse.ArgumentParser(
        prog=prog, description="List, copy, and download Femora's examples."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="print the examples")
    copying = commands.add_parser("copy", help="copy an example script into a folder")
    copying.add_argument("name", nargs="?", help="the example; every example when omitted")
    copying.add_argument("--to", default=".", help="the folder to copy into (default: here)")
    copying.add_argument("--overwrite", action="store_true", help="replace files that differ")
    commands.add_parser("datasets", help="print the large datasets and which are downloaded")
    fetching = commands.add_parser("download", help="download a large dataset")
    fetching.add_argument("name")
    fetching.add_argument("--force", action="store_true", help="download it again")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "list":
            list()
        elif args.command == "copy":
            print(copy(args.name, to=args.to, overwrite=args.overwrite))
        elif args.command == "datasets":
            datasets()
        else:
            print(download(args.name, force=args.force))
    except (OSError, ValueError) as error:
        print(f"{prog}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

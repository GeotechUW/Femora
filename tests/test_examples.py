# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Check fm.examples: listing, copying, input files, downloads and the command."""

import ast
import hashlib
from pathlib import Path
import re
from textwrap import dedent

import pytest

import femora as fm
from femora import examples
from femora.cli import main as cli_main
from femora.utils.paths import motions_dir

SOURCE = Path(__file__).resolve().parents[1] / "src/femora/examples.py"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FEMORA_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    source = tmp_path / "source" / "field.h5drm"
    source.parent.mkdir()
    source.write_bytes(b"wave field " * 1000)
    record = examples._Dataset(
        description="A small file standing in for a DRM wave field",
        url=source.as_uri(),
        filename="field.h5drm",
        size=source.stat().st_size,
        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(examples, "_DATASETS", {"test/field": record})
    return source, record


def test_list_prints_examples_without_helpers_or_archives(capsys):
    fm.examples.list()
    printed = capsys.readouterr().out
    assert "soil_structure_interaction/rotated_two_pile_bent" in printed
    assert "Rotated Two-Pile Bent" in printed
    assert "domain_reduction_method/basin " in printed
    for hidden in ("backends", "PMLVerification", "EEUQ", "experimental", "inputs/"):
        assert hidden not in printed


def test_copy_writes_the_script_and_keeps_an_identical_copy(folder):
    script = fm.examples.copy("soil_structure_interaction/rotated_two_pile_bent")
    assert script == Path("rotated_two_pile_bent.py")
    original = examples._scripts()["soil_structure_interaction/rotated_two_pile_bent"]
    assert script.read_bytes() == original.read_bytes()
    assert fm.examples.copy("rotated_two_pile_bent") == script


def test_copy_refuses_to_replace_an_edited_script(folder):
    script = fm.examples.copy("tutorials/elastic_cantilever")
    script.write_text("# my edits\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="overwrite=True"):
        fm.examples.copy("tutorials/elastic_cantilever")
    fm.examples.copy("tutorials/elastic_cantilever", overwrite=True)
    assert script.read_text(encoding="utf-8") != "# my edits\n"


def test_copy_brings_imported_modules_and_postprocess_scripts(folder):
    fm.examples.copy("verification/drm_box", to="verification")
    assert (folder / "verification/backends.py").is_file()
    fm.examples.copy("domain_reduction_method/basin", to="basin")
    assert sorted(path.name for path in (folder / "basin").iterdir()) == [
        "basin.py", "basin_postprocess.py",
    ]


def test_copy_needs_a_unique_name(folder):
    with pytest.raises(ValueError, match="tutorials/drm_box, verification/drm_box"):
        fm.examples.copy("drm_box")
    with pytest.raises(ValueError, match="No example"):
        fm.examples.copy("no_such_example")


def test_copy_all_keeps_the_folders(folder):
    copied = fm.examples.copy(to="all")
    assert copied == Path("all/femora_examples")
    names = set(examples._scripts())
    files = {path.relative_to(copied).with_suffix("").as_posix() for path in copied.rglob("*.py")}
    assert names <= files
    assert "verification/backends" in files


def test_input_returns_installed_files_and_lists_the_inputs():
    motion = fm.examples.input("motions/kobe.acc")
    assert motion.is_file() and motion.parent == motions_dir()
    assert fm.examples.input("motions").is_dir()
    with pytest.raises(FileNotFoundError, match="motions/kobe.time"):
        fm.examples.input("motions/missing.acc")
    with pytest.raises(FileNotFoundError):
        fm.examples.input("../site_response/layered_elastic_soil_column.py")


def test_motions_dir_keeps_its_override(tmp_path, monkeypatch):
    monkeypatch.setenv("FEMORA_MOTIONS_DIR", str(tmp_path))
    assert motions_dir() == tmp_path.resolve()


def test_every_input_an_example_names_exists():
    named = set()
    for script in examples._scripts().values():
        text = script.read_text(encoding="utf-8-sig")
        named.update(re.findall(r"examples\.input\(\s*\"([^\"]+)\"", text))
    assert "validation/rotated_two_pile_bent/selected_experiment_processed.h5" in named
    for name in named:
        assert fm.examples.input(name).exists(), name


def test_datasets_prints_the_data_folder(folder, capsys):
    fm.examples.datasets()
    printed = capsys.readouterr().out
    assert str(folder / "data") in printed
    assert "No large datasets" in printed


def test_download_fetches_once_and_checks_the_file(folder, dataset, monkeypatch, capsys):
    source, record = dataset
    target = fm.examples.download("test/field")
    assert target == folder / "data/test/field/field.h5drm"
    assert target.read_bytes() == source.read_bytes()
    assert "Downloading test/field (10.7 KB)" in capsys.readouterr().out
    fm.examples.datasets()
    assert " downloaded " in capsys.readouterr().out

    attempts = []

    def offline(url, timeout):
        attempts.append(url)
        raise OSError("offline")

    monkeypatch.setattr(examples, "urlopen", offline)
    assert fm.examples.download("test/field") == target
    assert attempts == []
    with pytest.raises(OSError, match="offline"):
        fm.examples.download("test/field", force=True)
    assert attempts == [record.url]
    assert target.is_file()


def test_download_removes_a_file_that_does_not_match(folder, dataset, monkeypatch):
    source, record = dataset
    wrong = examples._Dataset(**{**record.__dict__, "sha256": "0" * 64})
    monkeypatch.setattr(examples, "_DATASETS", {"test/field": wrong})
    with pytest.raises(ValueError, match="does not match"):
        fm.examples.download("test/field")
    assert not any((folder / "data").rglob("*h5drm*"))
    with pytest.raises(ValueError, match="No dataset"):
        fm.examples.download("test/other")


def test_command_line(folder, capsys):
    assert cli_main(["examples", "list"]) == 0
    assert "tutorials/elastic_cantilever" in capsys.readouterr().out
    assert cli_main(["examples", "copy", "tutorials/elastic_cantilever", "--to", "here"]) == 0
    assert (folder / "here/elastic_cantilever.py").is_file()
    assert cli_main(["examples", "copy", "drm_box"]) == 1
    assert "More than one example" in capsys.readouterr().err


def test_skipped_folders_match_the_packaging():
    tomllib = pytest.importorskip("tomllib")
    settings = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["setuptools"]
    assert settings["package-dir"]["femora._example_files"] == "examples"
    excluded = settings["exclude-package-data"]["femora._example_files"]
    folders = {next(part for part in pattern.split("/") if part != "*") for pattern in excluded}
    assert folders == examples._SKIPPED - {"inputs", "__pycache__"}


def test_doc_examples_compile():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8-sig"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            for snippet in re.findall(r"```(?:python|bash)\n(.*?)```", ast.get_docstring(node) or "", re.S):
                if "femora examples" not in snippet:
                    compile(dedent(snippet), str(SOURCE), "exec")

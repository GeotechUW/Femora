"""Every module of the femora package imports on every supported Python version.

Importing a module compiles it, so syntax that a supported Python version does not accept fails
here (an f-string that only Python 3.12 reads failed the EE-UQ components on 3.10 and 3.11), and so
does code that runs at import time and needs something the user has not given, such as a login.
Optional packages are imported inside the functions that use them, so every module imports with
the required packages alone.
"""

import importlib
from pathlib import Path

import pytest

import femora

# The modules are found from the files, without importing them, so that a module that does not
# import fails its own test instead of stopping the collection.
PACKAGE = Path(femora.__file__).parent


def _file(name):
    """Return the file of a module, or of a package's own module."""
    path = PACKAGE.joinpath(*name.split(".")[1:])
    return path / "__init__.py" if path.is_dir() else path.with_suffix(".py")


MODULES = sorted(
    ".".join(("femora",) + path.relative_to(PACKAGE).with_suffix("").parts).removesuffix(".__init__")
    for path in PACKAGE.rglob("*.py")
    if path.name != "__main__.py"
)
# An example runs when it is imported. These are only compiled: examples with waves need the program that computes the
# waves, a graphics card and up to hours; the others need a file of their folder or the results of another example.
NEEDS_MORE = ("import waves", "from backends import", "postprocess")
ONLY_COMPILED = [
    name
    for name in MODULES
    if "_example_files" in name and any(word in name + _file(name).read_text("utf-8") for word in NEEDS_MORE)
]


def test_the_package_has_its_modules():
    assert len(MODULES) > 100
    assert "femora.components.simcenter.eeuq.custom_building" in MODULES


@pytest.mark.parametrize("name", [name for name in MODULES if name not in ONLY_COMPILED])
def test_module_imports(name):
    try:
        importlib.import_module(name)
    except RuntimeError as error:  # an example with parts that the installed solver does not know yet
        if "is newer than this reader" not in str(error):
            raise
        pytest.skip("needs a newer solver than the installed one")


@pytest.mark.parametrize("name", ONLY_COMPILED)
def test_other_examples_compile(name):
    compile(_file(name).read_text("utf-8"), name, "exec")

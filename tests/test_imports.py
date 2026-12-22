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
MODULES = sorted(
    ".".join(("femora",) + path.relative_to(PACKAGE).with_suffix("").parts).removesuffix(".__init__")
    for path in PACKAGE.rglob("*.py")
    if path.name != "__main__.py"
)


def test_the_package_has_its_modules():
    assert len(MODULES) > 100
    assert "femora.components.simcenter.eeuq.custom_building" in MODULES


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name):
    importlib.import_module(name)

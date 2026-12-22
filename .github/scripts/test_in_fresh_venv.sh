#!/usr/bin/env bash
# Femora's tests with the Python on PATH, as on a new computer: Femora and its dependencies are
# installed into a new virtual environment without pip's cache, and afterwards the environment and
# every file the install and the tests left in the checkout are removed, so that the next Python
# version on the same machine starts from the same clean state (.github/workflows/tests.yml, macOS).
set -euo pipefail

venv="$RUNNER_TEMP/femora-venv"
rm -rf "${venv:?}"
trap 'rm -rf "${venv:?}"; git clean -xdfq' EXIT

python -m venv "$venv"
"$venv/bin/python" --version
"$venv/bin/python" -m pip install --no-cache-dir . pytest
"$venv/bin/python" -c "from femora.io.run_model import _executable; print(_executable())"
"$venv/bin/python" -m pytest -q

"""Tests that compute waves need the program: FEMORA_WAVES_PROGRAM names it."""

import os

import pytest

from femora import waves


@pytest.fixture
def simulate(tmp_path):
    """Return ``femora.waves.simulate``, quiet, with its files in the folder of the test."""
    try:
        waves.find_program()
    except FileNotFoundError as error:
        pytest.skip(str(error))
    count = [0]

    def run(*args, **options):
        count[0] += 1
        options = {"output": tmp_path / f"{count[0]}.h5", "threads": min(16, os.cpu_count() or 1), **options}
        return waves.simulate(*args, verbose=False, **options)

    return run

"""The data of the article on earthquakes fit the figures that draw them."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "website/docs/assets/articles/earthquake-simulation"
QUAKES = json.loads((DATA / "earthquakes.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", [f"{magnitude}-{seed}" for magnitude in (6.5, 6.8, 7.1) for seed in (1, 2, 3)])
def test_every_earthquake_is_complete(name):
    run = QUAKES["runs"][name]
    places = len(QUAKES["along"]) * len(QUAKES["across"]) + 1  # the site is the last one
    assert len(run["slip"]) == len(run["times"]) == 12 * run["length"]  # cells of 1 km, from 3 to 15 km depth
    assert len(run["peaks"]) == len(run["spectra"]) == places
    assert {len(s) for s in run["spectra"]} == {len(QUAKES["periods"])}
    assert (DATA / f"velocity-{name}.bin").stat().st_size == 2 * places * 701  # 70 s in steps of 0.1 s


def test_the_curves_of_the_buildings_are_there():
    results = json.loads((DATA / "results.json").read_text(encoding="utf-8"))
    assert {name: len(plot["series"]) for name, plot in results.items()} == {"crust": 2, "ground": 2, "roofs": 2}

"""The data of the article on earthquakes fit the figures that draw them."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "website/docs/assets/articles/earthquake-simulation"
QUAKES = json.loads((DATA / "earthquakes.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", [f"{magnitude}-{seed}" for magnitude in (6.5, 6.8, 7.1) for seed in (1, 2, 3)])
def test_every_earthquake_is_complete(name):
    run = QUAKES["runs"][name]
    places = len(QUAKES["along"]) * len(QUAKES["across"]) + 1  # Alameda is the last one
    assert len(run["slip"]) == len(run["times"]) == 12 * run["length"]  # cells of 1 km, from 3 to 15 km depth
    assert len(run["peaks"]) == len(run["spectra"]) == places
    assert {len(s) for s in run["spectra"]} == {len(QUAKES["periods"])}
    assert (DATA / f"velocity-{name}.bin").stat().st_size == 2 * places * 701  # 70 s in steps of 0.1 s


def test_the_parts_of_the_fault_give_the_whole_motion():
    data = json.loads((DATA / "parts.json").read_text(encoding="utf-8"))
    assert len(data["parts"]) == len(data["starts"]) == QUAKES["runs"]["6.8-1"]["length"] / data["size"]
    peak = max(abs(sum(values)) for values in zip(*data["parts"])) * data["peak"] / 1000
    assert peak == pytest.approx(QUAKES["runs"]["6.8-1"]["peaks"][-1], rel=0.02)


@pytest.mark.parametrize("name", ["programs", "recorded", "periods", "napa", "teams"])
def test_every_record_of_the_verification_has_three_parts(name):
    data = json.loads((DATA.with_name("earthquake-verification") / f"{name}.json").read_text(encoding="utf-8"))
    for case in data["cases"]:
        assert len(case["parts"]) == 3
        for place in case["places"]:
            assert len(place["rows"]) >= 2  # others, and Femora as the last one
            assert {len(row) for row in place["rows"]} == {3}
            assert len({len(part) for row in place["rows"] for part in row}) == 1
            assert max(abs(v) for row in place["rows"] for part in row for v in part) in range(999, 1002)

"""Compute the data of the article "How to Simulate an Earthquake with Femora".

    python scripts/earthquake_article_data.py quakes parts crust

``quakes`` computes nine random earthquakes and their motion at 29 places (two minutes on one graphics card),
``parts`` the motion at one place from every part of the fault alone, and ``crust`` lists the wave speeds. Update the
numbers in the text of ``website/docs/articles/simulate-an-earthquake.md`` when the data change.
"""

import json
import sys
import tempfile
from pathlib import Path

import numpy as np

from femora import waves

DATA = Path(__file__).resolve().parents[1] / "website/docs/assets/articles/earthquake-simulation"
CENTER, DIRECTION, SITE = (37.67, -122.07), 144.0, (37.785, -122.310)
TOP, BOTTOM, FMAX = 3000.0, 15000.0, 2.5
LENGTHS = {6.5: 27, 6.8: 54, 7.1: 108}  # km; the area of the fault fits the magnitude: M = 4 + log10(km²)
ALONG, ACROSS = (-45, -30, -15, 0, 15, 30, 45), (5, 10, 20, 40)  # km from the middle of the fault, to the south-west
CELL = 1000.0  # m, for the picture of the slip


def save(name, content):
    """Write one file with as few characters as possible."""
    text = json.dumps(content, separators=(",", ":"), ensure_ascii=False)
    (DATA / name).write_text(text + "\n", encoding="utf-8")


def rounded(values, digits):
    """Return numbers for a file."""
    return [round(float(v), digits) for v in np.ravel(values)]


def quakes():
    """Compute the earthquakes and their motion around the fault."""
    crust = waves.Crust.bay_area()
    places = waves.Stations([(1e3 * s, -1e3 * d, 0.0) for d in ACROSS for s in ALONG], CENTER, heading=DIRECTION)
    site = waves.Stations([(0.0, 0.0, 0.0)], SITE, heading=DIRECTION)
    periods = np.geomspace(0.5, 8.0, 31)
    runs = {}
    for magnitude, length in LENGTHS.items():
        fault = waves.Fault.straight(CENTER, DIRECTION, 1e3 * length, top=TOP, bottom=BOTTOM)
        for seed in (1, 2, 3):
            quake = waves.Earthquake(fault, waves.RandomSlip(magnitude=magnitude, seed=seed))
            points = quake.points(crust, fmax=FMAX)
            slip, times = points.details["slip"], points.details["times"]
            rows, columns = round((BOTTOM - TOP) / CELL), round(1e3 * length / CELL)
            shape = (rows, slip.shape[0] // rows, columns, slip.shape[1] // columns)
            row, column = np.unravel_index(times.argmin(), times.shape)
            start = points.details["along"][column] / 1e3, (TOP + points.details["down"][row]) / 1e3

            with tempfile.TemporaryDirectory() as folder:
                motions = waves.simulate(
                    crust, quake, [places, site], FMAX, 70.0, Path(folder) / "motion.h5", step=0.05, start=0.0
                )
                velocity = 100 * np.concatenate([m.read("velocity")[:, 1] for m in motions])  # cm/s, across the fault
                spectra = np.concatenate([m.spectrum(periods)[:, 1] for m in motions])
            peaks = np.abs(velocity).max(1)
            name = f"{magnitude}-{seed}"
            whole = np.round(velocity[:, ::2] / peaks[:, None] * 32000).astype("<i2")
            whole.tofile(DATA / f"velocity-{name}.bin")
            runs[name] = {
                "length": length,
                "start": rounded(start, 1),
                "points": len(points.positions),
                "slip": rounded(slip.reshape(shape).mean((1, 3)), 1),
                "times": rounded(times.reshape(shape).mean((1, 3)), 1),
                "peaks": rounded(peaks, 1),
                "spectra": [rounded(s, 2) for s in spectra],
            }
            print(name, "largest velocity at the site:", round(float(peaks[-1]), 1), "cm/s")

    # the site in the frame of the fault: km along its direction and away from it
    turn = np.radians(DIRECTION)
    place = waves.Fault([CENTER, SITE]).line(waves.Place(*CENTER))
    north, east = (place[1] - place[0]) / 1e3
    where = east * np.sin(turn) + north * np.cos(turn), east * np.cos(turn) - north * np.sin(turn)
    save(
        "earthquakes.json",
        {
            "along": ALONG,
            "across": ACROSS,
            "site": rounded(where, 1),
            "step": 0.1,
            "periods": rounded(periods, 3),
            "runs": runs,
        },
    )


def parts(size=6e3):
    """Compute the motion in Alameda from every part of the fault alone, each of a length in m."""
    crust, length = waves.Crust.bay_area(), 1e3 * LENGTHS[6.8]
    fault = waves.Fault.straight(CENTER, DIRECTION, length, top=TOP, bottom=BOTTOM)
    whole = waves.Earthquake(fault, waves.RandomSlip(magnitude=6.8, seed=1)).points(crust, fmax=FMAX)
    turn = np.radians(DIRECTION)
    along = whole.positions[:, 0] * np.cos(turn) + whole.positions[:, 1] * np.sin(turn)
    part = np.floor((along - along.min()) / (np.ptp(along) + 1.0) * length / size).astype(int)
    place = waves.Stations([(0.0, 0.0, 0.0)], SITE, heading=DIRECTION)
    curves, starts = [], []
    for which in [part >= 0] + [part == k for k in range(part.max() + 1)]:
        some = waves.Rupture(
            whole.positions[which],
            whole.moments[which],
            whole.times[which],
            whole.rates,
            whole.rate_step,
            whole.rate_rows[which],
            place=whole.place,
        )
        with tempfile.TemporaryDirectory() as folder:
            motion = waves.simulate(crust, some, place, FMAX, 40.0, Path(folder) / "motion.h5", step=0.05, start=0.0)
            curves.append(100 * motion.read("velocity")[0, 1])  # cm/s, across the fault
        starts.append(some.times.min())
    curves, scale = np.array(curves), np.abs(curves[0]).max()
    print("sum of the parts against the whole:", np.abs(curves[1:].sum(0) - curves[0]).max() / scale)
    save(
        "parts.json",
        {
            "step": 0.05,
            "size": size / 1e3,
            "peak": round(float(scale), 2),
            "starts": rounded(starts[1:], 1),
            "parts": [[int(v) for v in np.round(1000 * c / scale)] for c in curves[1:]],
        },
    )


def crust():
    """List the wave speeds of the crust."""
    table = waves.Crust.bay_area().table
    tops = [0.0, *np.cumsum(table[:-1, 0]) / 1e3]
    ends = [(top, end) for top, end in zip(tops, [*tops[1:], 20.0]) if top < 20.0]
    profiles = []
    for label, column in (("Shear waves", 2), ("Pressure waves", 1)):
        points = [rounded((v, -z), 2) for v, end in zip(table[:, column] / 1e3, ends) for z in end]
        profiles.append({"label": label, "kind": "line", "points": points})
    save("crust.json", {"crust": {"x": "Wave speed (km/s)", "y": "Depth (km)", "series": profiles}})


if __name__ == "__main__":
    tasks = {"quakes": quakes, "parts": parts, "crust": crust}
    if not sys.argv[1:] or not set(sys.argv[1:]) <= set(tasks):
        sys.exit(__doc__)
    for name in sys.argv[1:]:
        tasks[name]()

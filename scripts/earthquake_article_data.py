"""Compute the data of the article "How to Simulate an Earthquake with Femora".

    python scripts/earthquake_article_data.py quakes
    python scripts/earthquake_article_data.py buildings <results of two_buildings_at_alameda.py>

``quakes`` computes nine random earthquakes and their motion at 29 places (two minutes on one graphics card);
``buildings`` reads the finished run of the example with the two buildings. Update the numbers in the text of
``website/docs/articles/simulate-an-earthquake.md`` when the data change.
"""

import json
import sys
import tempfile
from pathlib import Path

import h5py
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
    """Compute the earthquakes of the second and the third figure."""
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


def read(path):
    """Return the times, the places, the displacement and the acceleration of a recorder."""
    with h5py.File(path) as file:
        data = file["VTKHDF"]
        count, times = int(data["NumberOfPoints"][0]), data["Steps/Values"][:]
        fields = [
            data["PointData"][name][: len(times) * count].reshape(len(times), count, -1)[:, :, :3].astype(float)
            for name in ("displacement", "acceleration")
        ]
        return times, data["Points"][:count], *fields


def buildings(folder):
    """Read the curves of the crust, the ground and the two roofs."""
    crust = waves.Crust.bay_area()
    tops = [0.0, *np.cumsum(crust.table[:-1, 0]) / 1e3]
    profiles = []
    for label, column in (("Shear waves", 2), ("Pressure waves", 1)):
        ends = [(top, end) for top, end in zip(tops, [*tops[1:], 20.0]) if top < 20.0]
        speeds = crust.table[: len(ends), column] / 1e3
        points = [rounded((v, -z), 2) for v, end in zip(speeds, ends) for z in end]
        profiles.append({"label": label, "kind": "line", "points": points})

    # the ground 90 m north of the middle, beside the rock without soil, both to the east
    times, places, _, acceleration = read(folder / "ground0.vtkhdf")
    node = np.linalg.norm(places[:, :2] - (0.0, 90.0), axis=1).argmin()
    even = np.arange(0.0, 45.0, 0.01)
    ground = waves.Motion.from_values(0.01, [np.interp(even, times, acceleration[:, node, k]) for k in range(3)])
    with tempfile.TemporaryDirectory() as run:
        fault = waves.Fault.straight(CENTER, DIRECTION, 1e3 * LENGTHS[6.8], top=TOP, bottom=BOTTOM)
        quake = waves.Earthquake(fault, waves.RandomSlip(magnitude=6.8, seed=1))
        station = waves.Stations([(0.0, 0.0, 0.0)], SITE, heading=90.0)
        rock = waves.simulate(crust, quake, station, FMAX, 45.0, Path(run) / "rock.h5")
        periods = np.geomspace(0.5, 6.0, 40)
        spectra = rock.spectrum(periods, points=0)[0], ground.spectrum(periods, points=0)[0]

    roofs = []
    for label, name in (("Five stories, on piles", "five_story0"), ("Three stories, on a slab", "three_story0")):
        times, places, displacement, _ = read(folder / f"{name}.vtkhdf")
        height = places[:, 2]
        roof = displacement[:, height > height.max() - 0.01, 0].mean(1)
        base = displacement[:, np.abs(height) < 0.01, 0].mean(1)
        move = 100 * (roof - base - (roof[0] - base[0]))
        print(label, "largest displacement:", round(float(np.abs(move).max()), 1), "cm")
        points = [rounded((t, u), 3) for t, u in zip(times, move) if t <= 35.0]
        roofs.append({"label": label, "kind": "line", "points": points})

    curves = [
        {"label": label, "kind": "line", "points": [rounded(p, 3) for p in zip(periods, values)]}
        for label, values in zip(("Rock, without soil", "On the mud"), spectra)
    ]
    for period in (0.5, 1.0):
        print("Period", period, "s, rock and mud:", [round(float(np.interp(period, periods, s)), 1) for s in spectra])
    save(
        "results.json",
        {
            "crust": {"x": "Wave speed (km/s)", "y": "Depth (km)", "series": profiles},
            "ground": {"x": "Period (s)", "y": "Spectral acceleration (m/s²)", "series": curves},
            "roofs": {"x": "Time (s)", "y": "Roof (cm)", "series": roofs},
        },
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["quakes"]:
        quakes()
    elif len(sys.argv) == 3 and sys.argv[1] == "buildings":
        buildings(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)

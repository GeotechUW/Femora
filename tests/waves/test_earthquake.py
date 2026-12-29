"""Faults, the ways they break, and earthquakes made of them."""

import numpy as np
import pytest

from femora import waves as fw
from femora.waves.rupture import moment_of, slip_rate

CRUST = fw.Crust(
    [(1000, 3200, 1500, 2280, 600, 300), (4000, 4800, 2780, 2580, 600, 300), (0, 6210, 3400, 2680, 600, 300)]
)
ONE = fw.Crust([(0, 6000, 3400, 2700, 600, 300)])


def test_line_on_the_map():
    """Lengths, the nearest place and a piece; one degree of latitude is 110.996 km near 37.8 N (WGS 84)."""
    fault = fw.Fault([(37.3, -122.0), (37.8, -122.0), (38.3, -122.0)])
    assert np.isclose(fault.length, 110996, rtol=1e-4) and np.isclose(
        fault.nearest(37.8, -121.95), 0.5 * fault.length, rtol=1e-3
    )
    piece = fault.part(20000, 80000)
    assert np.isclose(piece.length, 60000, rtol=1e-4) and len(piece.trace) == 3
    straight = fw.Fault.straight((37.67, -122.07), 144.0, 54000.0)
    north, east = np.diff([fw.Place(37.67, -122.07).north_east(*p) for p in straight.trace], axis=0)[0]
    assert (
        np.isclose(np.hypot(north, east), 54000, rtol=1e-6)
        and np.isclose(np.degrees(np.arctan2(east, north)), 144)
        and np.isclose(straight.length, 54000, rtol=1e-3)
    )


def test_wall_of_a_bent_sloping_fault():
    """The wall is one ruled surface: its area and its direction follow from the points on it."""
    fault = fw.Fault([(0, 0), (20000, 0), (40000, 12000)], dip=50, top=1000, bottom=9000, in_meters=True)
    along = np.linspace(3000, 17000, 5)
    places, strike, dip, area = fault.wall(along, np.full(5, 4000.0))
    whole = np.degrees(np.arctan2(12000, 40000))
    assert np.allclose(strike, 0) and np.allclose(places[:, 2], 1000 + 4000 * np.sin(np.radians(50)))
    top = fault.wall(along, np.zeros(5))[0]
    down, ahead = (places - top) / 4000, np.diff(top, axis=0)[0] / np.linalg.norm(np.diff(top, axis=0)[0])
    normal = np.cross(ahead, down[0])
    assert np.allclose(area, np.linalg.norm(normal)) and np.allclose(
        np.degrees(np.arccos(abs(normal[2]) / np.linalg.norm(normal))), dip
    )
    assert dip[0] > 50 and np.isclose(np.degrees(np.arctan2(down[0, 1], down[0, 0])), whole + 90)
    # The direction of the slip is that of the wall at the place, so a bend spreads the moment tensor.
    quake = fw.Earthquake(fault, fw.SlipTable(1.0), start=(10000, 6000)).points(ONE, fmax=1.0)
    exact = (
        ONE.shear_modulus(0)
        * fault.width
        * (fault.wall(np.linspace(1, 41000, 4000), np.zeros(4000))[3].mean() * fault.length)
    )
    assert np.isclose(quake.moment, exact, rtol=2e-3)


def test_slope_goes_to_the_right_of_the_line():
    fault = fw.Fault(
        [(0, -8000), (0, 8000)], dip=30, top=1000, bottom=6000, type="reverse", in_meters=True
    )  # towards the east
    q = fw.Earthquake(fault, fw.RandomSlip(6.3, 0, variation=0)).points(CRUST, 1.0)
    deep = np.argmax(q.positions[:, 2])
    assert q.positions[deep, 0] < 0 and np.isclose(
        (q.positions[deep, 2] - 1000) / -q.positions[deep, 0], np.tan(np.radians(30))
    )


def test_recipe():
    """Moment, spread of the slip, mean rise time, average speed of the front (Graves and Pitarka 2016)."""
    length, width = 57300.0, 11268.0  # the area that Leonard (2014) gives for magnitude 6.8
    fault, spread = fw.Fault.straight((0, 0), 325, length, bottom=width, in_meters=True), []
    for seed in range(6):
        q = fw.Earthquake(fault, fw.RandomSlip(6.8, seed, front_speed=0.8), start=(0.3 * length, 0.6 * width)).points(
            CRUST, 1.0, spacing=400.0
        )
        assert np.isclose(q.moment, moment_of(6.8), rtol=1e-9)
        d, rise = q.details, q.details["shapes"][0]
        spread.append(d["slip"].std() / d["slip"].mean())
        assert np.isclose(rise.mean(), 1.6e-9 * (1e7 * moment_of(6.8)) ** (1 / 3)) and d["times"].min() == 0
        k = np.unravel_index(np.argmin(d["times"]), d["times"].shape)
        assert np.hypot(d["down"][k[0]] - 0.6 * width, d["along"][k[1]] - 0.3 * length) < 4000
        assert (
            0.6 < np.hypot(0.4 * width, 0.7 * length) / d["times"][-1, -1] / 3400 < 1.0
        )  # below 8 km the front runs at about 0.8 vs
        assert (
            np.corrcoef(
                d["slip"].ravel(), (rise / np.interp(d["down"] / 1e3, [5, 8, 15, 18], [2, 1, 1, 2])[:, None]).ravel()
            )[0, 1]
            > 0.6
        )
        assert np.allclose(q.rates.sum(1) * q.rate_step, 1) and len(q.rates) < 500
    assert 0.65 < np.mean(spread) < 0.9  # 0.85 before negative slip is cut off
    a, b = (fw.Earthquake(fault, fw.RandomSlip(6.8, 5)).points(CRUST, 1.0) for _ in range(2))
    assert np.array_equal(a.moments, b.moments) and np.array_equal(a.times, b.times)
    even = fw.Earthquake(fault, fw.RandomSlip(6.8, 1, variation=0, direction_variation=0)).points(CRUST, 1.0)
    assert np.ptp(even.details["slip"]) < 1e-12 and np.ptp(even.details["rake"]) < 1e-12


def test_table():
    """The values between the numbers, the magnitude, a front that runs, and the numbers' own start times."""
    fault = fw.Fault([(0, 0), (0, 60000)], bottom=12000, in_meters=True)
    numbers = [[1.0, 4.5, 3.0, 0.5, 2.0], [0.5, 3.5, 5.0, 1.0, 1.0], [0.0, 1.0, 2.0, 0.5, 0.0]]
    q = fw.Earthquake(fault, fw.SlipTable(numbers), start=(15000, 6000)).points(ONE, 1.0, spacing=500)
    d = q.details
    i, j = np.argmin(np.abs(d["down"] - 6250)), np.argmin(np.abs(d["along"] - 30250))
    assert np.isclose(d["slip"][i, j], (5.0 + (1 - 5) / 60) + (2 - 5 + (0.5 - 2 + 4) / 60) / 24, rtol=1e-6)
    mean = np.mean(
        [[np.mean([numbers[a + p][b + r] for p in (0, 1) for r in (0, 1)]) for b in range(4)] for a in range(2)]
    )
    assert np.isclose(q.moment, ONE.shear_modulus(0) * 60000 * 12000 * mean, rtol=2e-3)
    speed = 0.8 * 3400  # between 8 km and the start the front runs at this speed; near the ground at 0.6 of it
    assert np.isclose(d["times"][15, 80], np.hypot(d["down"][15] - 6000, d["along"][80] - 15000) / speed, rtol=0.08)
    own = fw.Earthquake(fault, fw.SlipTable(numbers, start_times=[[0, 5, 10, 15, 20]] * 3)).points(
        ONE, 1.0, spacing=500
    )
    assert np.allclose(own.details["times"], own.details["along"] / 3000)
    assert np.isclose(
        fw.Earthquake(fault, fw.SlipTable(numbers, magnitude=7.5, detail_seed=1)).points(ONE, 1.0).magnitude,
        7.5,
        atol=1e-3,
    )


def test_curves_join_slow_and_fast_slip():
    """Slow waves come from the published curve and fast ones from the quick curve, at exactly the same time."""
    table = fw.SlipTable([[1.0, 2.0]], detail_seed=1, detail_above=1.0)
    t0, rise, step = 0.8, 1.5, 0.01
    rates, early = table._curves(np.array([[t0, rise]]), step)
    t = np.arange(rates.shape[1]) * step - early
    f = np.array([0.1, 0.4, 2.5, 4.0])
    joined = np.array([(rates[0] * np.exp(-2j * np.pi * v * t)).sum() * step for v in f])
    slow = 1 / (1 + 2j * np.pi * f * t0) ** 2  # transform of t / t0**2 exp(-t / t0)
    u = np.arange(0, rise, 1e-4)
    fast = np.array([(slip_rate(u, np.array([rise]))[0] * np.exp(-2j * np.pi * v * u)).sum() * 1e-4 for v in f])
    assert np.abs(joined - [slow[0], slow[1], fast[2], fast[3]]).max() < 6e-3 and np.isclose(rates.sum() * step, 1)


def test_detail_only_adds_small_patches():
    fault = fw.Fault([(0, 0), (0, 60000)], bottom=12000, in_meters=True)
    along, down = np.arange(0, 60001, 6000), np.arange(0, 12001, 6000)
    numbers = 3 + np.sin(along / 9000)[None] * np.array([[1.0], [0.8], [0.5]])
    a, b = (
        fw.Earthquake(fault, fw.SlipTable(numbers, along, down, start_times=0 * numbers + along / 2700, detail_seed=s))
        .points(ONE, 1.0, spacing=300)
        .details["slip"]
        for s in (None, 3)
    )
    change = b - a
    assert 0.1 < change.std() / a.mean() < 0.85  # patches larger than 12 km are left out
    slow = np.abs(np.fft.rfft(change.mean(0)))
    assert slow[1:3].max() < 0.35 * slow[5:15].max()


def test_far_cells_are_joined():
    """Four cells beyond 100 km become one: fewer points, the same moment and the same middle."""
    fault = fw.Fault([(0, 0), (0, 300000)], bottom=12000, in_meters=True)
    quake = fw.Earthquake(fault, fw.SlipTable([[1.0, 2.0, 4.0]], start_times=[[0, 50, 100]]))
    a, b = quake.points(CRUST, 1.0, spacing=500), quake.points(CRUST, 1.0, near=[(10000, 0, 0)], spacing=500)
    assert len(b) < 0.55 * len(a) and np.isclose(a.moment, b.moment, rtol=2e-3)
    weight = [np.abs(x.moments[:, 3]) for x in (a, b)]
    assert np.isclose(*[np.average(x.times, weights=w) for x, w in zip((a, b), weight)], rtol=1e-3)


def test_two_earthquakes(simulate):
    """The sum of two earthquakes moves the ground as both runs added up, the second one later."""
    fault = fw.Fault.straight((3000, 2000), 30, 6000, top=2000, bottom=6000, in_meters=True)
    first = fw.Earthquake(fault, fw.RandomSlip(5.4, 1))
    second = fw.Earthquake.point((-4000, 1000, 5000), 5.0, 80, dip=70, type="reverse", rise_time=0.6, in_meters=True)
    points, options = fw.Stations([(0, 0, 0), (900, -500, 0)]), dict(fmax=2.0, duration=20.0, start=0.0, step=0.05)
    first, second = first.delayed(4.0), second.delayed(4.0)  # the waves must not be cut off by the start of the record
    both = simulate(CRUST, first + second.delayed(3.0), points, **options).read("velocity")
    a, b = (simulate(CRUST, x, points, **options).read("velocity") for x in (first, second))
    b = np.concatenate([np.zeros((2, 3, 60)), b[:, :, :-60]], -1)
    assert np.abs(both - a - b).max() < 1e-3 * np.abs(both).max()


def test_map_and_meters_give_the_same_motion(simulate):
    place = fw.Place(37.8, -122.3)
    fault = [(37.75, -122.40), (37.80, -122.36)]
    slip, options = fw.RandomSlip(5.6, 2), dict(fmax=1.5, duration=15.0, start=0.0, step=0.05)
    a = simulate(
        CRUST,
        fw.Earthquake(fw.Fault(fault, bottom=7000), slip),
        fw.Stations([(500, 0, 0)], center=(37.8, -122.3)),
        **options,
    )
    b = simulate(
        CRUST,
        fw.Earthquake(fw.Fault([place.north_east(*p) for p in fault], bottom=7000, in_meters=True), slip),
        fw.Stations([(500, 0, 0)]),
        **options,
    )
    assert np.abs(a.read("velocity") - b.read("velocity")).max() < 2e-3 * np.abs(a.read("velocity")).max()


def test_several_receivers(simulate):
    quake = fw.Earthquake.point((0, 0, 6000), 4.5, 30, in_meters=True)
    sites = [
        fw.Stations([(0, 0, 0)], center=(1000, 0), in_meters=True),
        fw.Stations([(0, 0, 0)], center=(0, 3000), in_meters=True),
    ]
    motions = simulate(CRUST, quake, sites, fmax=1.0, duration=12.0, start=0.0)
    alone = simulate(CRUST, quake, sites[1], fmax=1.0, duration=12.0, start=0.0)
    assert (
        len(motions) == 2
        and motions[0].path.stem.endswith("_1")
        and np.array_equal(motions[1].read("velocity"), alone.read("velocity"))
    )


def test_1906():
    """Size, length and start of the published earthquake, and the detail that is added."""
    smooth, rough = (fw.SanAndreas1906(version=v).points(fw.Crust.bay_area(), 0.3) for v in (None, 1))
    assert 7.6 < smooth.magnitude < 7.9 and 7.6 < rough.magnitude < 7.9
    begins = np.argmin(smooth.times)
    latitude, longitude = smooth.place.latitude_longitude(*smooth.positions[begins, :2])
    assert np.hypot(*fw.Place(37.75, -122.56).north_east(latitude, longitude)) < 6000
    assert smooth.positions[:, 2].max() < 13000 and 80 < smooth.times.max() < 140


def test_wrong_input():
    fault = fw.Fault([(0, 0), (10000, 0)], top=1000, bottom=8000, in_meters=True)
    with pytest.raises(ValueError, match="start on the fault"):
        fw.Earthquake(fault, fw.RandomSlip(6, 1), start=(12000, 5000))
    with pytest.raises(ValueError, match="start on the fault"):
        fw.Earthquake(fault, fw.RandomSlip(6, 1), start=(2000, 500))
    with pytest.raises(ValueError, match="type"):
        fw.Fault([(0, 0), (10000, 0)], type="sideways", in_meters=True)
    with pytest.raises(ValueError, match="latitude and longitude"):
        fw.Fault([(0, 0), (10000, 0)])
    with pytest.raises(ValueError, match="same way"):
        fw.Earthquake(fault, fw.RandomSlip(6, 1)) + fw.SanAndreas1906()
    with pytest.raises(ValueError, match="both"):
        fw.simulate(CRUST, fw.SanAndreas1906(None), fw.Stations([(0, 0, 0)]), fmax=0.1, duration=1.0, output="never.h5")
    with pytest.raises(ValueError, match="bends"):
        fw.Fault([(0, 0), (9000, 0), (-1000, 4000)], dip=45, in_meters=True).wall(np.array([5000.0]), np.zeros(1))
    with pytest.warns(UserWarning, match="usually breaks"):
        fw.Earthquake(fault, fw.RandomSlip(7.5, 1)).points(CRUST, 0.5)
    with pytest.raises(ValueError, match="as many rows"):
        fw.SlipTable([[1, 2]], start_times=[[0, 1, 2]])

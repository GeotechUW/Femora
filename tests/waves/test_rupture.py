"""Earthquakes: the recipe's numbers, the slip curves, SRF files."""

import numpy as np
import pytest

from femora import waves as fw
from femora.waves.rupture import front_times, slip_rate

CRUST = fw.Crust(
    [(1000, 3200, 1500, 2280, 600, 300), (4000, 4800, 2780, 2580, 600, 300), (0, 6210, 3400, 2680, 600, 300)]
)


def test_slip_curves_have_area_one_and_no_jumps():
    t = np.linspace(0, 3, 300001)
    s = slip_rate(t, np.array([0.5, 2.7]))
    assert np.allclose(s.sum(1) * t[1], 1, atol=1e-4) and s.min() >= -1e-12
    assert np.abs(np.diff(s, axis=1)).max() < 1e-3 * s.max()


def test_front_runs_at_its_speed():
    z, x = (np.arange(60) + 0.5) * 250, (np.arange(200) + 0.5) * 250
    exact = np.hypot(z[:, None] - 7000, x[None, :] - 20000) / 2500
    assert np.abs(front_times(np.full((60, 200), 2500.0), 250, 250, 7000, 20000) - exact).max() < 0.01 * exact.max()


def test_srf(tmp_path, simulate):
    """A small file by hand: two pieces, one with slip in two directions, against the same earthquake built directly."""
    place = fw.Place(37.8, -122.2)
    lat, lon = place.latitude_longitude(500.0, -300.0)
    rate = [0.0, 20.0, 60.0, 30.0, 10.0]
    text = ["1.0", "PLANE 1", f"{lon} {lat} 1 2 0.5 0.5", "325 80 0 0 0", "POINTS 2"]
    text += [
        f"{lon} {lat} 4.0 325 80 2.5e9 0.4 0.05",
        "175 6.0 5 3.0 5 0 0",
        " ".join(map(str, rate)),
        " ".join(str(v / 2) for v in rate),
    ]
    text += [f"{lon} {lat} 4.5 325 80 2.5e9 0.9 0.05", "170 12.0 5 0 0 0 0", " ".join(map(str, rate))]
    (tmp_path / "a.srf").write_text("\n".join(text) + "\n")
    q = fw.Rupture.from_srf(tmp_path / "a.srf", place, CRUST)
    same = fw.Earthquake.from_srf(tmp_path / "a.srf").points(CRUST, 2.0)
    assert np.allclose(same.moments, q.moments) and np.allclose(same.positions[0], [0, 0, 4000])
    mu = CRUST.shear_modulus(4000.0)
    assert (
        len(q) == 3
        and np.allclose(q.positions[0], [500, -300, 4000], atol=1e-3)
        and np.allclose(q.times, [0.4, 0.4, 0.9])
    )
    assert np.allclose(q.moments[0], mu * 2.5e5 * 0.06 * fw.moment_tensor(325, 80, 175)) and np.allclose(
        q.moments[1], mu * 2.5e5 * 0.03 * fw.moment_tensor(325, 80, 265)
    )
    assert np.allclose(q.moments[2], CRUST.shear_modulus(4500.0) * 2.5e5 * 0.12 * fw.moment_tensor(325, 80, 170))
    assert np.allclose(q.rates[0][:5], np.array(rate) / sum(rate) / 0.05) and np.allclose(
        q.rates.sum(1) * q.rate_step, 1
    )
    assert np.isfinite(
        simulate(
            CRUST, q, fw.Stations([(0, 0, 0)], center=place.latitude_longitude(3000, 0)), fmax=2.0, duration=10.0
        ).read("velocity")
    ).all()


def test_first_waves():
    """The arrival times: straight in one layer, and along a deeper, faster one far away."""
    one = fw.Crust([(0, 5000, 2800, 2500, 600, 300)])
    assert np.isclose(one.arrival(3000, 4000), 1.0) and np.isclose(one.arrival(3000, 4000, "s"), 5000 / 2800)
    two = fw.Crust([(1000, 2000, 1000, 2000, 100, 50), (0, 6000, 3400, 2700, 600, 300)])
    slow = 2 * 1000 * np.sqrt(1 / 2000**2 - 1 / 6000**2)
    assert np.isclose(two.arrival(20000, 0.0), 20000 / 6000 + slow) and np.isclose(two.arrival(500, 0.0), 0.25)


def test_layers_from_a_formula():
    """A wave needs the same time through the layers as through the formula."""
    rule = lambda z: (3000 + 1.2 * z, 1500 + 0.7 * z, 2400 + 0.1 * z, 200, 100)
    crust = fw.Crust.from_profile(rule, cuts=[0, 300, 1000, 2500], name="formula")
    assert [x.thickness for x in crust.layers] == [300, 700, 1500, 0] and crust.name == "formula"
    assert np.isclose(sum(x.thickness / x.vs for x in crust.layers), np.log(1 + 0.7 * 2500 / 1500) / 0.7)
    assert np.isclose(crust.at(500).density, 2465) and crust.vs(9000) == 1500 + 0.7 * 2500
    with pytest.raises(ValueError, match="rise from 0"):
        fw.Crust.from_profile(rule, cuts=[100, 300])


def test_soil_on_the_crust():
    rock = fw.Crust.bay_area()
    site = rock.with_soil([(4.0, 400.0, 180.0, 1800.0, 20.0, 20.0), (66.0, 1500.0, 300.0, 1900.0, 30.0, 30.0)])
    assert [site.vs(z) for z in (0.0, 5.0, 71.0, 101.0, 20000.0)] == [180.0, 300.0, 800.0, 1500.0, 3980.0]
    np.testing.assert_allclose(site.tops[2:], [70.0, *rock.tops[2:]])
    exact = rock.with_soil([(100.0, 1500.0, 300.0, 1900.0, 30.0, 30.0)])
    np.testing.assert_allclose(exact.tops[1:], rock.tops[2:])

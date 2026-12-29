"""Motions: directions, filters, spectra, and files of real records."""

import numpy as np
import pytest

from femora import waves as fw


def wave(step=0.01, seconds=40.0):
    t = np.arange(0, seconds, step)
    return t, np.exp(-(((t - 12) / 2.5) ** 2)) * np.stack(
        [np.sin(2 * np.pi * 0.7 * t), np.cos(2 * np.pi * 1.1 * t), 0.4 * np.sin(2 * np.pi * 2.0 * t)]
    )


def test_the_three_kinds_belong_together():
    t, v = wave()
    m = fw.Motion.from_values(0.01, v, "velocity")
    again = fw.Motion.from_values(0.01, m.read("acceleration", 0))
    assert (
        np.abs(again.read("velocity", 0) - v).max() < 1e-5
        and np.abs(again.read("displacement") - m.read("displacement")).max() < 1e-5
    )
    ten = np.sin(2 * np.pi * np.arange(400) / 10)  # ten values per wave, as in a computed motion
    w = fw.Motion.from_values(0.1, [ten] * 3, "velocity")
    assert (
        np.abs(w.read("acceleration", 0)[0, 5:-5] - 2 * np.pi * np.cos(2 * np.pi * np.arange(400) / 10)[5:-5]).max()
        < 5e-3
    )
    assert np.isclose(np.ptp(w.read("displacement", 0)[0, 10:-10]), 2 / (2 * np.pi), rtol=5e-3)
    assert m.read("velocity").shape == (1, 3, len(t)) and m.read("velocity", [0, 0]).shape == (2, 3, len(t))
    push = fw.Motion.from_values(0.01, [np.where(t < 1, 2.0, 0.0), 0 * t, 0 * t])
    assert np.isclose(push.read("velocity", 0)[0, -1], 2.0, rtol=0.01) and np.isclose(
        push.read("displacement", 0)[0, 1000], 2 * 10 - 1, rtol=0.01
    )


def test_directions():
    """A motion to the north-east is along x when x points there, and turning back gives the first motion."""
    t, v = wave()
    m = fw.Motion.from_values(0.01, [v[0], v[0], v[2]])  # x east, y north
    r = m.turned(45).read("acceleration", 0)
    assert np.allclose(r[0], np.sqrt(2) * v[0]) and np.abs(r[1]).max() < 1e-12 and np.array_equal(r[2], v[2])
    assert np.allclose(m.turned(354.4).turned(90).read("acceleration", 0), m.read("acceleration", 0))
    west = fw.Motion.from_values(0.01, [0 * t, v[0], 0 * t], heading=0)  # x north, y west
    assert np.allclose(west.turned(90).read("acceleration", 0)[0], -v[0])


def test_computed_motion_knows_its_directions(simulate):
    crust, quake = fw.Crust([(0, 6000, 3400, 2700, 600, 300)]), fw.Earthquake.point(
        (0, 0, 5000), 4.0, 30, in_meters=True
    )
    options = dict(fmax=1.0, duration=8.0, start=0.0)
    a, b = (
        simulate(
            crust,
            quake,
            fw.Stations(
                [(500, 200, 0)] if h == 90 else [(-200, 500, 0)], center=(3000, 1000), heading=h, in_meters=True
            ),
            **options,
        )
        for h in (90, 180)
    )
    assert (a.heading, b.heading, a.fastest) == (90, 180, 1.0)
    # The two stations are different places; the same place in two frames:
    c = simulate(
        crust, quake, fw.Stations([(-200, 500, 0)], center=(3000, 1000), heading=180, in_meters=True), **options
    ).turned(90)
    d = simulate(crust, quake, fw.Stations(c.points, center=(3000, 1000), in_meters=True), **options)
    assert np.abs(c.read("velocity") - d.read("velocity")).max() < 1e-5 * np.abs(d.read("velocity")).max()
    assert "1 place, 8.0 s" in repr(a)


def test_filter():
    """Waves inside the limits stay as they are, others go, half is left at the limit, a permanent slip stays."""
    t = np.arange(0, 200, 0.02)
    one = lambda f: np.exp(-(((t - 100) / 25) ** 2)) * np.sin(2 * np.pi * f * t)
    m = (
        fw.Motion.from_values(0.02, [one(0.05), one(0.5), one(4.0)], "displacement")
        .filtered(fastest=2.0, slowest=8.0)
        .read("displacement", 0)
    )
    assert np.abs(m[0]).max() < 0.03 and np.abs(m[1] - one(0.5)).max() < 1e-4 and np.abs(m[2]).max() < 0.005
    half = fw.Motion.from_values(0.02, [one(1.0), one(0.1), one(1.0)], "displacement")
    assert np.abs(half.filtered(fastest=1.0).read("displacement", 0)[0] - one(1.0) / 2).max() < 0.02
    assert np.abs(half.filtered(slowest=1.0).read("displacement", 0)[2] - one(1.0) / 2).max() < 0.02
    step = 0.5 * (1 + np.tanh((t - 80) / 5))
    slipped = fw.Motion.from_values(0.02, [step, step, step], "displacement").filtered(fastest=1.0)
    assert np.abs(slipped.read("displacement", 0) - step).max() < 1e-3 and (slipped.fastest, slipped.slowest) == (
        1.0,
        None,
    )


def test_scaled_block_goes_into_the_pattern(simulate):
    crust, quake = fw.Crust([(0, 6000, 3400, 2700, 600, 300)]), fw.Earthquake.point(
        (0, 0, 5000), 4.0, 30, in_meters=True
    )
    m = simulate(crust, quake, fw.Block((20, 20, 10), 5), fmax=1.0, duration=8.0)
    twice = m.scaled(1.5).scaled(2.0)
    assert twice.pattern()["factor"] == 3.0 and np.allclose(twice.center("velocity"), 3 * m.center("velocity"))
    assert np.allclose(twice.read("velocity", [0, 5]), 3 * m.read("velocity", [0, 5]))
    with pytest.raises(ValueError, match="as it was computed"):
        m.turned(0).pattern()


def test_spectrum():
    """Against known answers: a push that stays, a long sine wave, a very stiff and a very soft structure."""
    t = np.arange(0, 60, 0.01)
    push = fw.Motion.from_values(0.01, [np.where(t >= 0.01, 1.0, t / 0.01), 0 * t, 0 * t])
    z = 0.05
    assert np.allclose(push.spectrum([1.0, 2.0], z)[0, 0], 1 + np.exp(-z * np.pi / np.sqrt(1 - z**2)), rtol=1e-3)
    sine = fw.Motion.from_values(0.01, [np.sin(2 * np.pi * t)] * 3)
    ratio = lambda T: 1 / np.sqrt((1 - T**2) ** 2 + (2 * z * T) ** 2)  # steady state for a wave of 1 s
    assert np.isclose(sine.spectrum([1.0], z, 0)[0, 0], ratio(1.0), rtol=1e-3) and np.isclose(
        sine.spectrum([0.02], z, 0)[0, 0], 1, rtol=2e-2
    )
    _, v = wave()
    m = fw.Motion.from_values(0.01, v, "displacement")
    soft = m.spectrum([200.0], z, 0)[0, 0] / (2 * np.pi / 200) ** 2
    assert np.isclose(soft, np.abs(v[0]).max(), rtol=0.05)


def smc(path, kind, rate, values, tilt, azimuth, corner):
    """Write a file as the U.S. Geological Survey does."""
    whole, real = [-32768] * 48, [1.7e38] * 50
    whole[12], whole[13], whole[15], whole[16] = tilt, azimuth, 1, len(values)
    real[1], real[32] = rate, corner
    text = (
        [kind.ljust(80)]
        + ["*".ljust(80)] * 10
        + ["".join(f"{v:10d}" for v in whole[i : i + 8]) for i in range(0, 48, 8)]
    )
    text += ["".join(f"{v:15.7g}" for v in real[i : i + 5]) for i in range(0, 50, 5)] + ["| a comment"]
    text += ["".join(f"{v:10.3e}" for v in values[i : i + 8]) for i in range(0, len(values), 8)]
    path.write_text("\n".join(text) + "\n")


def test_records(tmp_path):
    """The same shaking in three kinds of files, with instruments that point in odd directions."""
    t, v = wave(0.02, 24.0)
    east, north, up = 100 * v
    a, b = np.radians(35), np.radians(305)
    one, two = (east * np.sin(x) + north * np.cos(x) for x in (a, b))
    smc(tmp_path / "1.smc", "2 CORRECTED ACCELEROGRAM", 50.0, one, 90, 35, 0.25)
    smc(tmp_path / "2.smc", "2 CORRECTED ACCELEROGRAM", 50.0, two, 90, 305, 0.25)
    smc(tmp_path / "3.smc", "2 CORRECTED ACCELEROGRAM", 50.0, up, 0, -32768, 0.25)
    m = fw.Motion.from_record([tmp_path / f"{i}.smc" for i in (1, 2, 3)])
    assert np.abs(m.read("acceleration", 0) - v).max() < 1e-3 and m.slowest == 4.0 and np.isclose(m.step, 0.02)
    assert abs(m.read("velocity").mean()) < 1e-12
    with pytest.warns(UserWarning, match="no waves slower than 4 s"):
        m.spectrum([1.0, 20.5])
    for name, x, way in (("a.AT2", one, "35"), ("b.at2", two, "305"), ("c.at2", -up, "DWN")):
        rows = "\n".join(" ".join(f"{y / 980.665:.7E}" for y in x[i : i + 5]) for i in range(0, len(x), 5))
        (tmp_path / name).write_text(
            f"PEER\nSomewhere, 1/1/2000, Station, {way}\nACCELERATION TIME SERIES IN UNITS OF G\nNPTS=   {len(x)}, DT=   .0200 SEC\n{rows}\n"
        )
    p = fw.Motion.from_record([tmp_path / n for n in ("a.AT2", "b.at2", "c.at2")])
    assert np.abs(p.read("acceleration", 0) - v).max() < 1e-3 and p.slowest is None
    for i, x in enumerate((one, two)):
        np.savetxt(tmp_path / f"{i}.txt", np.c_[t, x], header="time value")
    q = fw.Motion.from_record(
        [tmp_path / "0.txt", tmp_path / "1.txt"], directions=[35, 305], unit="cm/s2", slowest_wave=5.0
    )
    assert (
        np.abs(q.read("acceleration", 0)[:2] - v[:2]).max() < 1e-3
        and not q.read("acceleration", 0)[2].any()
        and q.slowest == 5.0
    )
    for bad, words in (
        (dict(directions=[35, 305]), "unit"),
        (dict(unit="g"), "direction"),
        (dict(unit="g", directions=[35, 40]), "right angles"),
        (dict(unit="g", directions=[35]), "each file"),
    ):
        with pytest.raises(ValueError, match=words):
            fw.Motion.from_record([tmp_path / "0.txt", tmp_path / "1.txt"], **bad)

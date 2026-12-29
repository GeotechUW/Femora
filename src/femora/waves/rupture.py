# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The earthquake: what moves, where, when and how fast."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np

from femora.waves.crust import Crust
from femora.waves.place import Place


def moment_tensor(strike: np.ndarray, dip: np.ndarray, rake: np.ndarray) -> np.ndarray:
    """Return the moment tensor of slip on a plane, for a moment of 1 (Aki and Richards 2002, box 4.4).

    Args:
        strike: Direction of the plane's upper edge in degrees clockwise from north; the plane falls to its right.
        dip: Slope of the plane in degrees; 90 is vertical.
        rake: Direction of the slip in the plane in degrees: 0 left-lateral, 180 right-lateral, 90 thrust, -90 normal.

    Returns:
        Rows of the components xx, yy, zz, xy, xz, yz with x north, y east and z down.
    """
    s, d, r = (np.radians(np.asarray(v, float)) for v in (strike, dip, rake))
    sd, cd, s2d, c2d = np.sin(d), np.cos(d), np.sin(2 * d), np.cos(2 * d)
    sr, cr, ss, cs, s2s, c2s = np.sin(r), np.cos(r), np.sin(s), np.cos(s), np.sin(2 * s), np.cos(2 * s)
    xx = -(sd * cr * s2s + s2d * sr * ss**2)
    yy = sd * cr * s2s - s2d * sr * cs**2
    zz = s2d * sr
    xy = sd * cr * c2s + 0.5 * s2d * sr * s2s
    xz = -(cd * cr * cs + c2d * sr * ss)
    yz = -(cd * cr * ss - c2d * sr * cs)
    return np.stack(np.broadcast_arrays(xx, yy, zz, xy, xz, yz), -1)


def slip_rate(time: np.ndarray, rise: np.ndarray) -> np.ndarray:
    """Return the speed of slip over time: a quick start and a slow end (Liu, Archuleta and Hartzell 2006).

    Args:
        time: Times after the start of the slip in s.
        rise: Time over which each piece slips in s.

    Returns:
        One row per rise time, one column per time; the area under each curve is 1.
    """
    t, rise = np.asarray(time, float)[None, :], np.asarray(rise, float)[:, None]
    a = 0.13 * rise
    b = rise - a
    scale = np.pi / (1.4 * np.pi * a + 1.2 * a + 0.3 * np.pi * b)
    first = 0.7 - 0.7 * np.cos(np.pi * t / a) + 0.6 * np.sin(0.5 * np.pi * t / a)
    second = 1.0 - 0.7 * np.cos(np.pi * t / a) + 0.3 * np.cos(np.pi * (t - a) / b)
    third = 0.3 + 0.3 * np.cos(np.pi * (t - a) / b)
    return scale * np.select(
        [(t >= 0) & (t < a), (t >= a) & (t < 2 * a), (t >= 2 * a) & (t < rise)], [first, second, third], 0.0
    )


def magnitude_of(moment: float) -> float:
    """Return the moment magnitude of a seismic moment in N m."""
    return (np.log10(moment) - 9.05) / 1.5


def moment_of(magnitude: float) -> float:
    """Return the seismic moment in N m of a moment magnitude."""
    return 10 ** (1.5 * magnitude + 9.05)


class Rupture:
    """An earthquake as many small pieces of a fault, each with its place, its slip and its time.

    All earthquakes end up in this form (``Earthquake.points``). Use it directly for a
    source that comes from another program.

    Attributes:
        positions: North, east and depth of every piece, in m.
        moments: Moment tensor of every piece: xx, yy, zz, xy, xz, yz in N m, with x north, y east, z down.
        times: Time at which every piece starts to slip, in s.
        rates: Curves of the speed of slip over time; the area under each is 1.
        rate_step: Time between two values of a curve, in s.
        rate_rows: Which curve every piece follows.
        details: Slip, start times and grid of the fault, when known.
        place: Zero point of north and east on the map; none when they are counted from any point.

    Example:
        ```python
        from femora.waves import Rupture

        quake = Rupture.point(position=(0.0, 0.0, 8000.0), magnitude=4.0, strike=325.0, dip=90.0, rake=180.0, rise=0.2)
        print(round(quake.magnitude, 2))
        ```
    """

    def __init__(
        self,
        positions: np.ndarray,
        moments: np.ndarray,
        times: np.ndarray,
        rates: np.ndarray,
        rate_step: float,
        rate_rows: np.ndarray | None = None,
        details: dict | None = None,
        place: Place | None = None,
    ):
        """Create a rupture from its pieces.

        Args:
            positions: North, east and depth of every piece, in m.
            moments: Moment tensor of every piece as six numbers, in N m.
            times: Start of every piece in s.
            rates: One curve, or one curve per row.
            rate_step: Time between two values of a curve in s.
            rate_rows: Which curve every piece follows; one curve per piece, or one for all, when left out.
            details: Further information for plots.
            place: Zero point of north and east on the map.

        Raises:
            ValueError: If the numbers of pieces do not match.
        """
        self.positions = np.atleast_2d(np.asarray(positions, float))
        self.moments = np.atleast_2d(np.asarray(moments, float))
        self.times = np.atleast_1d(np.asarray(times, float))
        self.rates = np.atleast_2d(np.asarray(rates, float))
        self.rate_step = float(rate_step)
        n = len(self.positions)
        if rate_rows is None:
            rate_rows = np.arange(n) if len(self.rates) == n else np.zeros(n)
        self.rate_rows = np.asarray(rate_rows, np.int32)
        self.details, self.place = details or {}, place
        if (
            self.positions.shape != (n, 3)
            or self.moments.shape != (n, 6)
            or self.times.shape != (n,)
            or self.rate_rows.shape != (n,)
        ):
            raise ValueError("Every piece needs a position, six moments, a time and a curve.")

    def __len__(self) -> int:
        """Return the number of pieces."""
        return len(self.positions)

    def delayed(self, seconds: float) -> "Rupture":
        """Return the same pieces at a later time.

        Args:
            seconds: How much later, in s.

        Returns:
            A new rupture; this one does not change.
        """
        return Rupture(
            self.positions,
            self.moments,
            self.times + float(seconds),
            self.rates,
            self.rate_step,
            self.rate_rows,
            self.details,
            self.place,
        )

    def __add__(self, other: "Rupture") -> "Rupture":
        """Return the pieces of both, with curves on the finer one of the two time steps."""
        if not isinstance(other, Rupture):
            return NotImplemented
        step = min(self.rate_step, other.rate_step)
        length = max(int(np.ceil((x.rates.shape[1] - 1) * x.rate_step / step - 1e-9)) + 1 for x in (self, other))
        t, curves = np.arange(length) * step, []
        for x in (self, other):
            own = np.arange(x.rates.shape[1]) * x.rate_step
            new = np.array([np.interp(t, own, r, right=0.0) for r in x.rates])
            curves.append(new / (new.sum(1, keepdims=True) * step))
        rows = np.concatenate([self.rate_rows, other.rate_rows + len(self.rates)])
        both = [np.concatenate([getattr(self, k), getattr(other, k)]) for k in ("positions", "moments", "times")]
        return Rupture(*both, np.concatenate(curves), step, rows, place=self.place)

    @property
    def moment(self) -> float:
        """Return the seismic moment of all pieces, in N m."""
        xx, yy, zz, xy, xz, yz = self.moments.T
        return float(np.sqrt((xx**2 + yy**2 + zz**2) / 2 + xy**2 + xz**2 + yz**2).sum())

    @property
    def magnitude(self) -> float:
        """Return the moment magnitude."""
        return magnitude_of(self.moment)

    @property
    def duration(self) -> float:
        """Return the time until the last piece has stopped, in s."""
        return float(self.times.max() + self.rates.shape[1] * self.rate_step)

    @classmethod
    def point(
        cls,
        position: Sequence[float],
        magnitude: float,
        strike: float,
        dip: float,
        rake: float,
        rise: float,
        shape: str = "liu",
    ) -> "Rupture":
        """Create an earthquake at a single point, for small magnitudes or distances much larger than the fault.

        Args:
            position: North, east and depth in m.
            magnitude: Moment magnitude.
            strike: Direction of the fault in degrees clockwise from north.
            dip: Slope of the fault in degrees.
            rake: Direction of the slip in degrees.
            rise: Time over which the point slips in s.
            shape: ``"liu"`` for the usual quick start and slow end, ``"triangle"`` or ``"gauss"`` for smooth tests.

        Returns:
            The rupture.

        Raises:
            ValueError: If the shape is not known.
        """
        n = 200
        step = rise / n
        t = np.arange(n + 1) * step
        if shape == "liu":
            rate = slip_rate(t, np.array([rise]))[0]
        elif shape == "triangle":
            rate = np.interp(t, [0, rise / 2, rise], [0, 1, 0])
        elif shape == "gauss":
            rate = np.exp(-0.5 * ((t - rise / 2) / (rise / 10)) ** 2)
        else:
            raise ValueError("The shape must be 'liu', 'triangle' or 'gauss'.")
        moments = moment_of(magnitude) * moment_tensor(strike, dip, rake)
        return cls([position], moments, [0.0], rate / (rate.sum() * step), step)

    @classmethod
    def from_srf(
        cls, path: str | Path, place: Place, crust: Crust | None = None, rate_step: float | None = None
    ) -> "Rupture":
        """Read a rupture in the Standard Rupture Format (SRF), versions 1 and 2.

        The format is the common one of the Southern California Earthquake Center's programs.

        Args:
            path: The SRF file.
            place: Zero point of north and east on the map.
            crust: The crust, for the stiffness at every piece. Version 2 files bring their own when it is left out.
            rate_step: Time step of the curves in s; the file's smallest one when left out.

        Returns:
            The rupture.

        Raises:
            ValueError: If the file has no points, or a version 1 file is read without a crust.
        """
        words = Path(path).read_text().split("\n")
        version = float(words[0].split()[0])
        pieces, i = [], 1
        while i < len(words):
            head = words[i].split()
            i += 1
            if not head or head[0].startswith("#"):
                continue
            if head[0] == "PLANE":
                i += 2 * int(head[1])
                continue
            if head[0] != "POINTS":
                raise ValueError(f"{path}: line {i} should start with PLANE or POINTS.")
            for _ in range(int(head[1])):
                a, b = [float(v) for v in words[i].split()], [float(v) for v in words[i + 1].split()]
                i += 2
                counts = [int(b[2]), int(b[4]), int(b[6])]
                values: list[float] = []
                while len(values) < sum(counts):
                    values += [float(v) for v in words[i].split()]
                    i += 1
                pieces.append((a, b, np.split(np.array(values), np.cumsum(counts)[:2])))
        if not pieces:
            raise ValueError(f"{path}: the file has no points.")
        if crust is None and version < 2:
            raise ValueError(f"{path}: version {version:g} has no stiffness; give the crust.")
        step = rate_step or min(a[7] for a, _, _ in pieces)
        longest = max(max(len(r) for r in rates) * a[7] for a, _, rates in pieces)
        time = np.arange(int(np.ceil(longest / step)) + 2) * step
        positions, moments, times, curves = [], [], [], []
        for a, b, rates in pieces:
            lon, lat, depth, strike, dip, area, start, dt = a[:8]
            depth *= 1000.0
            stiffness = crust.shear_modulus(depth) if crust is not None else a[9] * 1000.0 * (a[8] / 100.0) ** 2
            for turn, slip, rate in ((0.0, b[1], rates[0]), (90.0, b[3], rates[1])):
                if slip == 0 or len(rate) == 0:
                    continue
                curve = np.interp(time, np.arange(len(rate)) * dt, rate, right=0.0)
                size = curve.sum() * step
                if size <= 0:
                    continue
                north, east = place.north_east(lat, lon)
                positions.append((north, east, depth))
                moments.append(stiffness * area * 1e-4 * slip * 0.01 * moment_tensor(strike, dip, b[0] + turn))
                times.append(start)
                curves.append(curve / size)
        return cls(np.array(positions), np.array(moments), np.array(times), np.array(curves), step, place=place)

    def __repr__(self) -> str:
        """Return the size of the earthquake in one line."""
        return f"Rupture of magnitude {self.magnitude:.2f}: {len(self)} pieces, {self.duration:.1f} s"


def front_times(speed: np.ndarray, dz: float, dx: float, z: float, x: float) -> np.ndarray:
    """Return when a front that starts at one point reaches every cell of a plane (fast sweeping, Zhao 2005).

    Args:
        speed: Speed of the front in every cell in m/s: rows down, columns along.
        dz: Height of a cell in m.
        dx: Length of a cell in m.
        z: Start, measured down from the upper edge, in m.
        x: Start, measured from the first column's outer edge, in m.

    Returns:
        The times in s, in the shape of ``speed``.
    """
    n, m = speed.shape
    zc, xc = (np.arange(n) + 0.5) * dz, (np.arange(m) + 0.5) * dx
    far = np.hypot(zc[:, None] - z, xc[None, :] - x)
    i0, j0 = min(n - 1, int(z / dz)), min(m - 1, int(x / dx))
    near = far <= 3 * max(dz, dx)
    t = np.full((n + 2, m + 2), np.inf)
    t[1:-1, 1:-1][near] = (far / speed[i0, j0])[near]
    slow = 1 / speed
    i, j = np.meshgrid(np.arange(n), np.arange(m), indexing="ij")
    diagonals = [np.nonzero((i + j) == d) for d in range(n + m - 1)]
    for _ in range(50):
        before = t.copy()
        for flip_z, flip_x in ((False, False), (True, False), (False, True), (True, True)):
            for a, b in diagonals:
                p, q = (n - 1 - a if flip_z else a), (m - 1 - b if flip_x else b)
                u = np.minimum(t[p, q + 1], t[p + 2, q + 1])
                v = np.minimum(t[p + 1, q], t[p + 1, q + 2])
                s = slow[p, q]
                one = np.minimum(u + dz * s, v + dx * s)
                with np.errstate(invalid="ignore"):
                    root = (1 / dz**2 + 1 / dx**2) * s**2 - ((u - v) / (dz * dx)) ** 2
                    both = (u / dz**2 + v / dx**2 + np.sqrt(np.maximum(root, 0))) / (1 / dz**2 + 1 / dx**2)
                good = np.isfinite(both) & (root > 0) & (both >= np.maximum(u, v))
                t[p + 1, q + 1] = np.minimum(t[p + 1, q + 1], np.where(good, both, one))
        done = np.isfinite(t) & np.isfinite(before)
        if done[1:-1, 1:-1].all() and np.abs(t[1:-1, 1:-1] - before[1:-1, 1:-1]).max() < 1e-9 * t[1:-1, 1:-1].max():
            break
    return t[1:-1, 1:-1]

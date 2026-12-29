# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The shaking of the ground over time: computed, recorded, or made up."""

from __future__ import annotations

import re
import warnings
from pathlib import Path
from typing import Callable, Sequence

import h5py
import numpy as np

_NAMES = ("displacement", "velocity", "acceleration")
_UNITS = {
    "g": (9.80665, 2),
    "cm/s2": (0.01, 2),
    "m/s2": (1.0, 2),
    "cm/s": (0.01, 1),
    "m/s": (1.0, 1),
    "cm": (0.01, 0),
    "m": (1.0, 0),
}  # fmt: skip
_UP = {"up": 1.0, "u": 1.0, "down": -1.0, "dwn": -1.0, "dn": -1.0}


class Motion:
    """The shaking of the ground at one or many places.

    A computed motion, a real record and a made-up one are the same kind of object, so everything that takes a motion
    works with all of them. ``Motion(file)`` opens a result of ``simulate``; ``Motion.from_record``
    reads a real record; ``Motion.from_values`` takes your own numbers.

    The three directions are x, y and z. z points up, and ``heading`` is the compass direction of x: with 90, x points
    east and y north.

    Note:
        - Results of a run stay in their file and are read piece by piece, because the motion around a block can be
          many gigabytes. ``turned``, ``filtered`` and ``scaled`` return a new motion and change no file.
        - For a ``Block`` the file is an H5DRM file, ready for Femora's DRM pattern.

    Attributes:
        time: The times in s.
        step: Time between two values in s.
        points: The places: x, y, z in m, one row each.
        heading: Compass direction of x in degrees.
        fastest: Fastest wave that the motion holds, in waves per second, when known.
        slowest: Slowest wave that the motion holds, in s, when known.

    Example:
        ```python
        import numpy as np
        from femora.waves import Motion

        time = np.arange(0.0, 10.0, 0.01)
        pulse = np.exp(-((time - 3.0) ** 2)) * np.sin(6.0 * time)
        motion = Motion.from_values(0.01, [pulse, 0.5 * pulse, 0.0 * pulse])
        print(abs(motion.scaled(2.0).read("velocity")).max())
        ```
    """

    def __init__(self, path: str | Path):
        """Open a result file.

        Args:
            path: File written by ``simulate``.
        """
        self.path: Path | None = Path(path)
        self._values: dict[str, np.ndarray] = {}
        self._changes: tuple[Callable[[np.ndarray], np.ndarray], ...] = ()
        self._factor, self._only_scaled = 1.0, True
        with h5py.File(self.path) as f:
            self.is_block = "DRM_Data" in f
            self._group = "DRM_Data" if self.is_block else "Stations"
            meta = f["DRM_Metadata" if self.is_block else "Metadata"]
            self.step, start = float(meta["dt"][()]), float(meta["tstart"][()])
            self.points = f[self._group]["xyz"][:]
            self.time = start + np.arange(f[self._group]["displacement"].shape[1]) * self.step
            self.after_rupture = float(meta["start_after_rupture"][()])
            self.inner = f[self._group]["internal"][:].astype(bool) if self.is_block else None
            north, east = meta["axes"][0, :2] if "axes" in meta else (0.0, 1.0)
            self.heading = float(np.degrees(np.arctan2(east, north)) % 360)
            self.fastest: float | None = float(meta.attrs["fmax"]) if "fmax" in meta.attrs else None
            self.slowest: float | None = None

    @classmethod
    def from_values(
        cls,
        step: float,
        values: Sequence,
        name: str = "acceleration",
        heading: float = 90.0,
        points: Sequence[Sequence[float]] | None = None,
    ) -> "Motion":
        """Create a motion from numbers. The ground is at rest before the first one.

        Args:
            step: Time between two values in s.
            values: Three rows x, y, z over time for one place; or places, then x, y, z, then time.
            name: What the values are: ``"acceleration"`` (m/s²), ``"velocity"`` (m/s) or ``"displacement"`` (m). The
                other two are computed from them.
            heading: Compass direction of x in degrees.
            points: The places: x, y, z in m, one row each; one place at zero when left out.

        Returns:
            The motion.

        Raises:
            ValueError: If the name is not known or the values do not have three directions.
        """
        v = np.asarray(values, float)
        v = v[None] if v.ndim == 2 else v
        if name not in _NAMES or v.ndim != 3 or v.shape[1] != 3 or v.shape[2] < 3:
            raise ValueError(f"Give three rows x, y, z over time, and one of the names {', '.join(_NAMES)}.")
        where = np.zeros((1, 3)) if points is None else np.atleast_2d(np.asarray(points, float))
        if len(where) != len(v):
            raise ValueError("There must be as many places as motions.")
        self = cls.__new__(cls)
        self.path, self._changes, self._factor, self._only_scaled = None, (), 1.0, True
        self.is_block, self.inner, self.after_rupture = False, None, 0.0
        self.step, self.time, self.points, self.heading = (
            float(step),
            np.arange(v.shape[2]) * float(step),
            where,
            float(heading) % 360,
        )
        self.fastest, self.slowest = None, None
        self._values, i = {name: v}, _NAMES.index(name)
        for k in range(i, 2):
            self._values[_NAMES[k + 1]] = _slope(self._values[_NAMES[k]], self.step)
        for k in range(i, 0, -1):
            self._values[_NAMES[k - 1]] = _sum(self._values[_NAMES[k]], self.step)
        return self

    @classmethod
    def from_record(
        cls,
        files: Sequence[str | Path],
        directions: Sequence[float | str | None] | None = None,
        unit: str | None = None,
        slowest_wave: float | None = None,
    ) -> "Motion":
        """Read a real record, one file for each instrument direction.

        It reads the files of the U.S. Geological Survey (``.smc``), of the PEER ground motion database (``.at2``), and
        text files with two columns: time in s and value.

        Args:
            files: The files: two horizontal ones in any two directions, and one for the vertical motion or none.
            directions: Which way each instrument pointed: compass degrees, ``"up"`` or ``"down"``; from the file when
                it says so.
            unit: ``"g"``, ``"cm/s2"``, ``"m/s2"``, ``"cm/s"``, ``"m/s"``, ``"cm"`` or ``"m"``; from the file when it
                says so.
            slowest_wave: The slowest wave that the record holds, in s: slower ones were cut off when it was cleaned.
                From the file when it says so.

        Returns:
            The motion, with x to the east and y to the north; ``turned`` gives other directions. Velocity and
            displacement are computed so that nothing moves for ever, as in every cleaned record.

        Raises:
            ValueError: If something is not in the files and not given, or the files do not fit each other.
        """
        given = [None] * len(files) if directions is None else list(directions)
        if len(given) != len(files):
            raise ValueError("Give one direction for each file.")
        parts = []
        for path, direction in zip(files, given):
            step, values, own_unit, own_direction, own_slowest = _read(Path(path))
            use, way = unit or own_unit, own_direction if direction is None else direction
            if use not in _UNITS or way is None:
                raise ValueError(
                    f"{Path(path).name} does not say its {'unit' if use not in _UNITS else 'direction'}: give it."
                )
            if isinstance(way, str) and way.lower() not in _UP:
                raise ValueError(f"The direction {way!r} is not a number of degrees, 'up' or 'down'.")
            factor, level = _UNITS[use]
            parts.append((step, values * factor, level, way, own_slowest))
        if len({p[2] for p in parts}) > 1 or not np.allclose([p[0] for p in parts], parts[0][0], rtol=1e-6):
            raise ValueError("The files must all hold the same quantity with the same time step.")
        n = min(len(p[1]) for p in parts)
        flat = [(np.radians(float(p[3])), p[1][:n]) for p in parts if not isinstance(p[3], str)]
        upright = [_UP[p[3].lower()] * p[1][:n] for p in parts if isinstance(p[3], str)]
        if len(flat) != 2 or len(upright) > 1 or abs(np.sin(flat[0][0] - flat[1][0])) < 0.5:
            raise ValueError(
                "A record needs two horizontal directions, about at right angles, and at most one vertical one."
            )
        ways = np.array([[np.sin(a), np.cos(a)] for a, _ in flat])  # east and north of each instrument
        level = parts[0][2]
        rows = np.vstack(
            [np.linalg.solve(ways, np.stack([v for _, v in flat])), upright[0] if upright else np.zeros(n)]
        )
        motion = cls.from_values(parts[0][0], rows, _NAMES[level])
        if level == 2:
            speed = motion._values["velocity"]
            motion._values["velocity"] = speed - speed.mean(-1, keepdims=True)
            motion._values["displacement"] = _sum(motion._values["velocity"], motion.step)
        known = [p[4] for p in parts if p[4]]
        motion.slowest = slowest_wave if slowest_wave else min(known) if known else None
        return motion

    def _changed(self, change: Callable[[np.ndarray], np.ndarray], **values) -> "Motion":
        """Return a copy with one more change of its numbers and other attributes."""
        new = object.__new__(Motion)
        new.__dict__.update(self.__dict__, _changes=(*self._changes, change), **values)
        return new

    def turned(self, heading: float) -> "Motion":
        """Return the same shaking in other directions.

        Args:
            heading: Compass direction of the new x axis in degrees; y points to its left.

        Returns:
            A new motion. The places are turned too.
        """
        a = np.radians(self.heading - heading)
        turn = np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
        return self._changed(
            lambda v: np.einsum("ij,...jt->...it", turn, v),
            heading=float(heading) % 360,
            points=self.points @ turn.T,
            _only_scaled=False,
        )

    def scaled(self, factor: float) -> "Motion":
        """Return the motion with all values times a factor.

        Args:
            factor: The factor.

        Returns:
            A new motion.
        """
        return self._changed(lambda v: factor * v, _factor=self._factor * float(factor))

    def filtered(self, fastest: float | None = None, slowest: float | None = None) -> "Motion":
        """Return only some of the waves. No wave is moved in time.

        Args:
            fastest: Keep waves up to this frequency, in waves per second.
            slowest: Keep waves up to this length, in s for one wave.

        Returns:
            A new motion. At the two limits half of the wave is left.

        Raises:
            ValueError: If a limit is not positive.
        """
        if any(v is not None and v <= 0 for v in (fastest, slowest)):
            raise ValueError("The limits must be positive.")

        def change(v: np.ndarray) -> np.ndarray:
            return _filter(v, self.step, fastest, slowest)

        f, s = (
            x if y is None else y if x is None else min(x, y)
            for x, y in ((self.fastest, fastest), (self.slowest, slowest))
        )
        return self._changed(change, fastest=f, slowest=s, _only_scaled=False)

    def read(self, name: str, points: int | slice | Sequence[int] | None = None) -> np.ndarray:
        """Read the motion of some places.

        Args:
            name: ``"displacement"`` (m), ``"velocity"`` (m/s) or ``"acceleration"`` (m/s²).
            points: Number of a place, several numbers, a slice, or all places when left out.

        Returns:
            Places, then x, y, z, then time; without the first part for a single place.
        """
        if self.path is None:
            v = self._values[name][slice(None) if points is None else points]
        else:
            v = self._from_file(name, points)
        for change in self._changes:
            v = change(v)
        return v

    def _from_file(self, name: str, points: int | slice | Sequence[int] | None) -> np.ndarray:
        """Read rows of the file."""
        with h5py.File(self.path) as f:
            if name not in f[self._group]:
                raise KeyError(f"{self.path} has no {name}.")
            data, n = f[self._group][name], len(self.points)
            if points is None or isinstance(points, slice):
                a, b, c = (points or slice(None)).indices(n)
                return data[3 * a : 3 * b].reshape(-1, 3, data.shape[1])[:: c or 1]
            if np.ndim(points) == 0:
                i = int(points) % n
                return data[3 * i : 3 * i + 3]
            return np.stack([data[3 * (int(i) % n) : 3 * (int(i) % n) + 3] for i in points])

    def spectrum(
        self, periods: Sequence[float], damping: float = 0.05, points: int | slice | Sequence[int] | None = None
    ) -> np.ndarray:
        """Return how hard the motion pushes structures that swing with different periods.

        A structure is a mass on a spring here. The value is the largest force in the spring over the mass (the
        response spectrum of pseudo-acceleration).

        Args:
            periods: Swing times of the structures, in s.
            damping: Damping ratio of the structures.
            points: The places, as in ``read``.

        Returns:
            Values in m/s²: places, then x, y, z, then periods; without the first part for a single place.
        """
        t = np.atleast_1d(np.asarray(periods, float))
        if self.slowest and t.max() > 1.001 * self.slowest:
            warnings.warn(
                f"This motion holds no waves slower than {self.slowest:g} s, so it cannot move a structure that "
                f"swings in {t.max():g} s.",
                stacklevel=2,
            )
        a = self.read("acceleration", points).astype(float)
        # Exact for a motion of straight lines between its values (Nigam and Jennings 1969); more values for quick
        # structures.
        parts = max(1, int(np.ceil(20 * self.step / t.min())))
        n = a.shape[-1]
        fine = (
            np.apply_along_axis(lambda r: np.interp(np.arange((n - 1) * parts + 1) / parts, np.arange(n), r), -1, a)
            if parts > 1
            else a
        )
        h, w = self.step / parts, 2 * np.pi / t
        p = np.sqrt(1 - damping**2) * w
        e, s, c = np.exp(-damping * w * h), np.sin(p * h), np.cos(p * h)
        u = v = np.zeros((*a.shape[:-1], len(t)))
        most = np.zeros_like(u)
        for i in range(fine.shape[-1] - 1):
            g, k = -fine[..., i, None], -(fine[..., i + 1, None] - fine[..., i, None]) / h
            # u = still + slope * time + decaying swing
            slope = k / w**2
            still = g / w**2 - 2 * damping * k / w**3
            x = u - still
            y = (v - slope + damping * w * x) / p
            u = still + slope * h + e * (x * c + y * s)
            v = slope + e * ((y * p - damping * w * x) * c - (x * p + damping * w * y) * s)
            most = np.maximum(most, np.abs(u))
        return most * w**2

    def center(self, name: str) -> np.ndarray:
        """Read the motion at the middle of a block's surface, where there is no point of the block itself.

        Args:
            name: ``"displacement"``, ``"velocity"`` or ``"acceleration"``.

        Returns:
            Rows x, y, z over time.

        Raises:
            ValueError: If the run was not made for a block.
        """
        if not self.is_block:
            raise ValueError("Only the results of a block have a middle.")
        with h5py.File(self.path) as f:
            v = f["DRM_QA_Data"][name][:]
        for change in self._changes:
            v = change(v)
        return v

    def pattern(self) -> dict:
        """Return the arguments of Femora's ``model.pattern.h5drm`` for a local model in the block's own frame.

        Returns:
            The keyword arguments.

        Raises:
            ValueError: If this is not the motion of a block, or it was turned or filtered: the pattern reads the file.
        """
        if not self.is_block or not self._only_scaled:
            raise ValueError("Only the motion of a block as it was computed, or scaled, can go into the pattern.")
        assert self.path is not None
        return dict(
            filepath=str(self.path.resolve()),
            factor=self._factor,
            crd_scale=1.0,
            distance_tolerance=0.01,
            do_coordinate_transformation=0,
            transform_matrix=[1, 0, 0, 0, 1, 0, 0, 0, 1],
            origin=[0, 0, 0],
        )

    def __repr__(self) -> str:
        """Return the size of the motion in one line."""
        limits = [f"up to {self.fastest:g} waves per second"] if self.fastest else []
        limits += [f"no waves slower than {self.slowest:g} s"] if self.slowest else []
        return ", ".join(
            [
                f"Motion of {len(self.points)} place{'s' if len(self.points) > 1 else ''}",
                f"{self.time[-1] - self.time[0]:.1f} s in steps of {self.step:g} s",
                f"x to {self.heading:g} degrees",
                *limits,
            ]
        )


def _slope(v: np.ndarray, step: float) -> np.ndarray:
    """Return the derivative over time: within 0.05 % for ten values per wave (central differences of sixth order)."""
    d = np.gradient(v, step, axis=-1)
    if v.shape[-1] > 6:
        at = lambda k: v[..., 3 + k : v.shape[-1] - 3 + k]
        d[..., 3:-3] = (45 * (at(1) - at(-1)) - 9 * (at(2) - at(-2)) + at(3) - at(-3)) / (60 * step)
    return d


def _sum(v: np.ndarray, step: float) -> np.ndarray:
    """Return the integral over time, 0 at the start (trapezoids with their first correction, Euler and Maclaurin)."""
    area = np.concatenate([np.zeros((*v.shape[:-1], 1)), np.cumsum(0.5 * step * (v[..., 1:] + v[..., :-1]), -1)], -1)
    slope = _slope(v, step)
    return area - step**2 / 12 * (slope - slope[..., :1])


def _filter(v: np.ndarray, step: float, fastest: float | None, slowest: float | None) -> np.ndarray:
    """Return a record with only some of its waves, each at its own time.

    The straight line from the first to the last value is slower than every wave: it passes the fast limit and not the
    slow one. The rest starts and ends at 0, so it can be continued with zeros.
    """
    n = v.shape[-1]
    line = v[..., :1] + (v[..., -1:] - v[..., :1]) * np.arange(n) / (n - 1)
    room = int(np.ceil(4 * max(1 / fastest if fastest else 0, slowest or 0) / step))
    m = int(2 ** np.ceil(np.log2(n + room)))
    f = np.fft.rfftfreq(m, step)
    share = np.ones(len(f))
    if fastest:
        share /= 1 + (f / fastest) ** 8
    if slowest:
        share *= (f * slowest) ** 8 / (1 + (f * slowest) ** 8)
    rest = np.fft.irfft(np.fft.rfft(v - line, m) * share, m)[..., :n]
    return rest if slowest else rest + line


def _read(path: Path) -> tuple[float, np.ndarray, str | None, float | str | None, float | None]:
    """Read one file of a record.

    Args:
        path: The file.

    Returns:
        Time step, values, unit, direction and slowest wave, the last three when the file says so.
    """
    lines = path.read_text(encoding="latin-1").splitlines()
    if path.suffix.lower() == ".smc":  # U.S. Geological Survey, https://pubs.usgs.gov/of/2005/1391
        kinds = {"1": "cm/s2", "2": "cm/s2", "3": "cm/s", "4": "cm"}
        whole = [int(r[i : i + 10]) for r in lines[11:17] for i in range(0, 80, 10)]
        real = [float(r[i : i + 15]) for r in lines[17:27] for i in range(0, 75, 15)]
        text = "".join(r.ljust(80)[:80] for r in lines[27 + max(whole[15], 0) :])
        values = np.array([float(text[10 * i : 10 * i + 10]) for i in range(whole[16])])
        direction = (
            "up"
            if whole[12] == 0
            else "down" if whole[12] == 180 else float(whole[13]) if whole[13] != -32768 else None
        )
        return 1 / real[1], values, kinds.get(lines[0][:1]), direction, 1 / real[32] if 0 < real[32] < 1e3 else None
    if path.suffix.lower() == ".at2":  # PEER ground motion database
        last = lines[1].split(",")[-1].strip()
        size = re.search(r"DT\s*=\s*([0-9.E+-]+)", lines[3], re.IGNORECASE)
        if size is None:
            raise ValueError(f"{path.name} has no time step in its fourth line.")
        values = np.array([float(x) for r in lines[4:] for x in r.split()])
        direction = float(last) if re.fullmatch(r"\d+(\.\d+)?", last) else last if last.lower() in _UP else None
        return float(size.group(1)), values, "g", direction, None
    rows = [r.replace(",", " ").split() for r in lines if r.strip() and not r.lstrip().startswith("#")]
    try:
        table = np.array([[float(x) for x in r[:2]] for r in rows])
        steps = np.diff(table[:, 0])
    except (ValueError, IndexError):
        raise ValueError(f"{path.name} is not an .smc or .at2 file and has no two columns of numbers.") from None
    if len(steps) < 2 or steps.min() <= 0 or np.ptp(steps) > 0.02 * steps.mean():
        raise ValueError(f"The first column of {path.name} must be times in equal steps.")
    return float(steps.mean()), table[:, 1], None, None, None

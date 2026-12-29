# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The earthquake: faults, how they break and where the break starts."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, Sequence

import numpy as np

from femora.waves.crust import Crust
from femora.waves.fault import _TYPES, Fault
from femora.waves.place import Place
from femora.waves.rupture import Rupture, moment_tensor
from femora.waves.slip import Sheet, Slip

_FAR = 100e3  # m: farther from every point of the motion, four cells of a fault become one


class WayToSlip(Protocol):
    """What an ``Earthquake`` needs to know about the slip.

    ``RandomSlip`` and ``SlipTable`` are ways to slip. Any class with this
    one function is another one.

    Example:
        ```python
        import numpy as np
        from femora.waves import Earthquake, Fault
        from femora.waves.rupture import slip_rate
        from femora.waves.slip import Slip

        class Even:
            def on(self, sheet, start):
                one = np.ones((sheet.rows, sheet.columns))
                curves = lambda shapes, step: (slip_rate(np.arange(0.0, 1.2, step), shapes[:, 0]), 0.0)
                return Slip(one, sheet.front(0.8, (0.0, 0.0)), 180.0 * one, (one,), curves)

        quake = Earthquake(Fault([(0.0, 0.0), (10000.0, 0.0)], in_meters=True), Even())
        ```
    """

    def on(self, sheet: Sheet, start: Sequence[float] | None) -> Slip:
        """Return what happens in every cell of a fault.

        Args:
            sheet: The cells.
            start: Where the break starts: m along the line and m deep, or nothing when the user did not say.

        Returns:
            Slip, start times, directions and curves.
        """
        ...


class _Break:
    """A fault that breaks: a part of an earthquake."""

    def __init__(self, fault: Fault, slip: WayToSlip, start: Sequence[float] | None):
        """Keep the parts, and check that the break starts on the fault."""
        self.fault, self.slip, self.start, self.on_map = fault, slip, start, not fault.in_meters
        if start is not None:
            if len(start) != 2:
                raise ValueError("The start is two lengths in m: how far along the fault, and how deep.")
            if not (0 <= start[0] <= fault.length and fault.top <= start[1] <= fault.bottom):
                raise ValueError(
                    f"The break must start on the fault: 0 to {fault.length:.0f} m along it and {fault.top:.0f} "
                    f"to {fault.bottom:.0f} m deep."
                )

    def points(
        self, crust: Crust, fmax: float, place: Place | None, near: np.ndarray | None, spacing: float | None
    ) -> Rupture:
        """Cut the fault into cells and let every cell slip."""
        fault = self.fault
        if spacing is None:
            spacing = min(_spacing(fault, crust, fmax), 0.5 * fault.length, 0.5 * fault.width)
        columns, rows = (max(2, int(np.ceil(v / spacing - 1e-9))) for v in (fault.length, fault.width))
        if near is not None:
            columns, rows = columns + columns % 2, rows + rows % 2
        probe = Sheet.cut(fault, crust, rows, columns)
        stretch = fault.wall(probe.along, np.zeros(columns), place)[3]
        sheet = Sheet.cut(fault, crust, rows, columns, stretch)
        out = self.slip.on(sheet, self.start)
        fields = [
            np.broadcast_to(v, (rows, columns))
            for v in (
                np.repeat(sheet.along[None], rows, 0),
                np.repeat(sheet.down[:, None], columns, 1),
                sheet.area,
                out.slip,
                out.times,
                out.rake,
                *out.shapes,
            )
        ]

        far = np.zeros((rows, columns), bool)
        if near is not None:
            middle = fault.wall(
                0.5 * (sheet.along[::2] + sheet.along[1::2]), np.full(columns // 2, 0.5 * fault.width), place
            )[0]
            away = np.min([np.linalg.norm(middle - x, axis=1) for x in near], 0) > _FAR
            far[:] = np.repeat(away, 2)
            joined = [v.reshape(rows // 2, 2, columns // 2, 2).mean((1, 3))[:, away].ravel() for v in fields]
            joined[2] = 4 * joined[2]
            fields = [np.concatenate([v[~far], w]) for v, w in zip(fields, joined)]
        along, down, area, slip, times, rake, *shapes = (np.ravel(v) for v in fields)
        keep = slip > 0
        along, down, area, slip, times, rake, *shapes = (
            v[keep] for v in (along, down, area, slip, times, rake, *shapes)
        )

        positions, strike, dip, _ = fault.wall(along, down, place)
        depths, row = np.unique(positions[:, 2].round(3), return_inverse=True)
        stiffness = np.array([crust.shear_modulus(z) for z in depths])[row]
        moments = (stiffness * area * slip)[:, None] * moment_tensor(strike, dip, rake)
        step = min(0.1 / fmax, min(float(v.min()) for v in shapes) / 10)
        kinds, rows_of = _kinds(np.stack(shapes, 1))
        rates, early = out.curves(kinds, step)
        details = dict(
            slip=out.slip,
            times=out.times,
            rake=out.rake,
            shapes=out.shapes,
            along=sheet.along,
            down=sheet.down,
            fault=fault,
        )
        return Rupture(positions, moments, times - early, rates, step, rows_of, details)


class _Point:
    """An earthquake at a single point: a part of an earthquake."""

    def __init__(self, place: Sequence[float], in_meters: bool, options: dict):
        """Keep the place and the arguments of ``Rupture.point``."""
        self.place, self.on_map, self.options = tuple(map(float, place)), not in_meters, options

    def points(
        self, crust: Crust, fmax: float, place: Place | None, near: np.ndarray | None, spacing: float | None
    ) -> Rupture:
        """Return the one point."""
        north, east = place.north_east(*self.place[:2]) if self.on_map and place else self.place[:2]
        return Rupture.point((north, east, self.place[2]), **self.options)


class _File:
    """An earthquake from an SRF file: a part of an earthquake."""

    on_map = True

    def __init__(self, path: str | Path):
        """Keep the path."""
        self.path = path

    def points(
        self, crust: Crust, fmax: float, place: Place | None, near: np.ndarray | None, spacing: float | None
    ) -> Rupture:
        """Read the file."""
        assert place is not None
        return Rupture.from_srf(self.path, place, crust)


class Earthquake:
    """An earthquake: a fault, the way it breaks, and the place on the fault where the break starts.

    Earthquakes can be added, and one can start later than another: ``first + second.delayed(8.0)`` is one earthquake
    with two faults.

    ``simulate`` takes an earthquake as it is. It cuts the faults into points by itself, as small
    as the wanted waves need. ``points`` shows them.

    Example:
        ```python
        from femora.waves import Crust, Earthquake, Fault, RandomSlip

        fault = Fault.straight(center=(37.67, -122.07), direction=144.0, length=54000.0, top=3000.0)
        first = Earthquake(fault, RandomSlip(magnitude=6.8, seed=1), start=(13500.0, 10000.0))
        second = Earthquake.point((37.80, -122.20, 8000.0), magnitude=5.0, direction=144.0, rise_time=0.4)
        both = first + second.delayed(8.0)
        print(both.points(Crust.bay_area(), fmax=0.5))
        ```
    """

    def __init__(self, fault: Fault, slip: WayToSlip, start: Sequence[float] | None = None):
        """Join a fault and the way it breaks.

        Args:
            fault: Where the ground breaks.
            slip: How it breaks: ``RandomSlip`` or ``SlipTable``.
            start: Where on the fault the break starts, called hypocenter: how far along the fault from its first
                point, and how deep, in m. When left out, a random slip chooses the place by its seed, and a table
                without start times starts in the middle of the fault, two thirds down.

        Raises:
            ValueError: If the start does not lie on the fault.
        """
        self._parts: list[tuple[_Break | _Point | _File, float]] = [(_Break(fault, slip, start), 0.0)]

    @classmethod
    def _of(cls, parts: list) -> "Earthquake":
        """Return an earthquake made of parts and their delays."""
        quake = cls.__new__(cls)
        quake._parts = parts
        if len({p.on_map for p, _ in parts}) > 1:
            raise ValueError("One earthquake is on the map and another one is in m. Give both in the same way.")
        return quake

    @classmethod
    def point(
        cls,
        place: Sequence[float],
        magnitude: float,
        direction: float,
        dip: float = 90.0,
        type: str | float = "right-lateral",
        rise_time: float = 0.5,
        in_meters: bool = False,
    ) -> "Earthquake":
        """Create an earthquake at a single point, for small magnitudes or distances much larger than the fault.

        Args:
            place: Latitude, longitude and depth in m; or north, east and depth in m with ``in_meters=True``.
            magnitude: Moment magnitude.
            direction: Compass direction of the fault in degrees.
            dip: Slope of the fault in degrees; it falls to the right of its direction.
            type: How the two sides move, as in ``Fault``.
            rise_time: How long the point slips, in s.
            in_meters: Whether the place is given in m.

        Returns:
            The earthquake.
        """
        if isinstance(type, str) and type not in _TYPES:
            raise ValueError(f"The type must be one of {', '.join(map(repr, _TYPES))}, or an angle in degrees.")
        options = dict(
            magnitude=magnitude,
            strike=direction,
            dip=dip,
            rake=_TYPES[type] if isinstance(type, str) else float(type),
            rise=rise_time,
        )
        return cls._of([(_Point(place, in_meters, options), 0.0)])

    @classmethod
    def from_srf(cls, path: str | Path) -> "Earthquake":
        """Read an earthquake in the Standard Rupture Format (SRF) of other programs.

        Args:
            path: The file, version 1 or 2.

        Returns:
            The earthquake.
        """
        return cls._of([(_File(path), 0.0)])

    def delayed(self, seconds: float) -> "Earthquake":
        """Return the same earthquake at a later time.

        Args:
            seconds: How much later, in s.

        Returns:
            A new earthquake; this one does not change.
        """
        return self._of([(p, t + float(seconds)) for p, t in self._parts])

    def __add__(self, other: "Earthquake") -> "Earthquake":
        """Return both earthquakes as one."""
        if not isinstance(other, Earthquake):
            return NotImplemented
        return self._of(self._parts + other._parts)

    @property
    def on_map(self) -> bool:
        """Return whether the earthquake is given by latitude and longitude, and not in m."""
        return self._parts[0][0].on_map

    def points(
        self,
        crust: Crust,
        fmax: float,
        near: Sequence[Sequence[float]] | np.ndarray | None = None,
        spacing: float | None = None,
        place: Place | None = None,
    ) -> Rupture:
        """Cut the earthquake into points that send out waves.

        Args:
            crust: The rock, for the stiffness and the wave speed at the fault.
            fmax: Highest frequency in Hz; the points lie closer for higher ones.
            near: Points of the motion: north, east and depth in m. A fault farther than 100 km from all of them is cut
                into cells twice as long and high. Without them all cells have the same size.
            spacing: Size of a cell in m; from ``fmax`` and the rock when left out.
            place: Zero point of north and east on the map; the first point of the first fault when left out.

        Returns:
            The points, with north and east counted from ``place``.
        """
        near = None if near is None else np.atleast_2d(np.asarray(near, float))
        if place is None and self.on_map:
            first = self._parts[0][0]
            place = (
                Place(*first.fault.trace[0])
                if isinstance(first, _Break)
                else Place(*first.place[:2]) if isinstance(first, _Point) else Place(*_first_of(first.path))
            )
        made = [p.points(crust, fmax, place if self.on_map else None, near, spacing).delayed(t) for p, t in self._parts]
        total = made[0]
        for x in made[1:]:
            total = total + x
        total.place = place if self.on_map else None
        return total

    def __repr__(self) -> str:
        """Return the parts, one per line."""
        lines = []
        for p, t in self._parts:
            what = (
                f"{p.fault}; {p.slip}"
                if isinstance(p, _Break)
                else f"point, magnitude {p.options['magnitude']:g}" if isinstance(p, _Point) else f"file {p.path}"
            )
            lines.append(what + (f"; {t:g} s later" if t else ""))
        return "Earthquake: " + "\n            ".join(lines)


def _spacing(fault: Fault, crust: Crust, fmax: float) -> float:
    """Return a size of the cells that is small enough for a frequency.

    The front of the break runs over the cells; when it needs longer than half a period for one, the steps from cell to
    cell can be heard as a tone of their own. The slowest twentieth of the wall is left out: it is a thin layer near the
    ground that would make all cells small.
    """
    speed = np.sort([crust.vs(z) for z in np.linspace(fault.top, fault.bottom, 401)])[20]
    return 0.5 * 0.45 * float(speed) / fmax


def _kinds(shapes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the different kinds of curves, and which kind every cell has.

    Values that differ by less than 1 % (one value per curve) or 3 % (two values) share a curve, so that an earthquake
    with many points has only a few hundred or thousand curves.
    """
    width = 0.01 if shapes.shape[1] == 1 else 0.03
    kinds, rows = np.unique(np.rint(np.log(shapes) / width).astype(np.int64), axis=0, return_inverse=True)
    return np.exp(kinds * width), rows.ravel()


def _first_of(path: str | Path) -> tuple[float, float]:
    """Return latitude and longitude of the first point of an SRF file."""
    lines = Path(path).read_text().split("\n")
    i = next(k for k, x in enumerate(lines) if x.split()[:1] == ["POINTS"])
    longitude, latitude = map(float, lines[i + 1].split()[:2])
    return latitude, longitude

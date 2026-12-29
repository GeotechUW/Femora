# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The fault: where the ground can break."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from femora.waves.place import Place

_TYPES = {"right-lateral": 180.0, "left-lateral": 0.0, "reverse": 90.0, "normal": -90.0}
# the direction of the fault at a place is that of the line between the places so far (m) before and after it
_STRAIGHT = 1500.0


class Fault:
    """A fault: a line on the map and a wall below it.

    The fault is only a shape. It has no magnitude, because the same fault can break in a small earthquake today and in
    a large one later. How it breaks is a part of its own (``RandomSlip`` or
    ``SlipTable``), and ``Earthquake`` joins the two.

    The wall goes down from the line in one direction, also where the line bends. With a ``dip`` below 90 degrees it
    goes down to the right of a person who walks from the first point of the line to the last one.

    Tip:
        - Places on a fault are two lengths in m: how far along the line, counted from its first point, and how deep.
          ``nearest`` finds the first one for a place on the map.
        - Write the points of the line in the opposite order to let the wall fall to the other side.

    Example:
        ```python
        from femora.waves import Fault

        fault = Fault(trace=[(38.05, -122.80), (37.75, -122.56), (37.20, -122.03)], bottom=13000.0)
        print(round(fault.length / 1000), "km")
        print(round(fault.nearest(37.75, -122.56) / 1000), "km from the first point to the bend")
        ```
    """

    def __init__(
        self,
        trace: Sequence[Sequence[float]],
        dip: float = 90.0,
        top: float = 0.0,
        bottom: float = 15000.0,
        type: str | float = "right-lateral",
        name: str = "",
        in_meters: bool = False,
    ):
        """Create a fault from its line on the map.

        Args:
            trace: Points of the line, each with latitude and longitude in degrees. Two points give a straight fault,
                more points give bends.
            dip: Slope of the wall in degrees; 90 is vertical.
            top: Depth of the upper edge in m; 0 when the fault reaches the ground.
            bottom: Depth of the lower edge in m. Below 10 to 15 km most rock is too hot to break.
            type: How the two sides move: ``"right-lateral"`` (the far side moves to the right), ``"left-lateral"``,
                ``"reverse"`` (the side above the wall is pushed up) or ``"normal"`` (it sinks); or the angle in degrees
                that geologists call rake: 0 left-lateral, 180 right-lateral, 90 reverse, -90 normal.
            name: Name for messages.
            in_meters: Whether the points are m north and east of a zero point, and not latitude and longitude.

        Raises:
            ValueError: If there are fewer than two points, or a depth, the dip or the type makes no sense.
        """
        self.trace = np.atleast_2d(np.asarray(trace, float))
        if self.trace.ndim != 2 or self.trace.shape[1] != 2 or len(self.trace) < 2:
            raise ValueError("The trace needs at least two points, each with two numbers.")
        if not 0 < dip <= 90 or not 0 <= top < bottom:
            raise ValueError(
                "The dip must lie in (0, 90], and the bottom must lie below the top, which must not lie above "
                "the ground."
            )
        if isinstance(type, str) and type not in _TYPES:
            raise ValueError(f"The type must be one of {', '.join(map(repr, _TYPES))}, or an angle in degrees.")
        if not in_meters and np.abs(self.trace[:, 0]).max() > 90:
            raise ValueError(
                "The points of the trace must be latitude and longitude. Give in_meters=True for m north and east."
            )
        self.dip, self.top, self.bottom = float(dip), float(top), float(bottom)
        self.rake = _TYPES[type] if isinstance(type, str) else float(type)
        self.name, self.in_meters = name, bool(in_meters)
        steps = (
            np.hypot(*np.diff(self.trace, axis=0).T)
            if in_meters
            else [np.hypot(*Place(*a).north_east(*b)) for a, b in zip(self.trace, self.trace[1:])]
        )
        if np.min(steps) <= 0:
            raise ValueError("Two neighbouring points of the trace are the same.")
        self.distances = np.concatenate([[0.0], np.cumsum(steps)])

    @classmethod
    def straight(cls, center: Sequence[float], direction: float, length: float, **options) -> "Fault":
        """Create a straight fault from its middle, its direction and its length.

        Args:
            center: Latitude and longitude of the middle of the line, or m north and east with ``in_meters=True``.
            direction: Compass direction from the first point to the last, in degrees: 0 north, 90 east.
            length: Length in m.
            **options: Further arguments of the constructor, such as ``dip``, ``top`` and ``bottom``.

        Returns:
            The fault.

        Example:
            ```python
            from femora.waves import Fault

            fault = Fault.straight(center=(37.67, -122.07), direction=144.0, length=54000.0, top=3000.0)
            print(fault)
            ```
        """
        a = np.radians(direction)
        half = 0.5 * length * np.array([np.cos(a), np.sin(a)])
        if options.get("in_meters"):
            ends = [np.asarray(center, float) - half, np.asarray(center, float) + half]
        else:
            place = Place(*center)
            ends = [place.latitude_longitude(*-half), place.latitude_longitude(*half)]
        return cls(ends, **options)

    @property
    def length(self) -> float:
        """Return the length of the line in m."""
        return float(self.distances[-1])

    @property
    def width(self) -> float:
        """Return the height of the wall, measured down its slope, in m."""
        return (self.bottom - self.top) / float(np.sin(np.radians(self.dip)))

    def nearest(self, latitude: float, longitude: float) -> float:
        """Return how far along the line the point nearest to a place lies.

        Args:
            latitude: Latitude of the place in degrees, or m north for a fault in m.
            longitude: Longitude of the place in degrees, or m east for a fault in m.

        Returns:
            Length from the first point of the line in m.
        """
        place = None if self.in_meters else Place(latitude, longitude)
        line = self.line(place) - ([latitude, longitude] if self.in_meters else 0.0)
        a, d = line[:-1], np.diff(line, axis=0)
        share = np.clip(-(a * d).sum(1) / (d * d).sum(1), 0, 1)
        i = int(np.argmin(np.hypot(*(a + share[:, None] * d).T)))
        return float(self.distances[i] + share[i] * (self.distances[i + 1] - self.distances[i]))

    def part(self, start: float, end: float) -> "Fault":
        """Return a piece of the fault, for an earthquake that breaks only that piece.

        Args:
            start: Where the piece begins, in m along the line.
            end: Where it ends, in m along the line.

        Returns:
            The piece, a fault of its own: places on it are counted from its own first point.

        Raises:
            ValueError: If the piece does not lie on the fault.
        """
        if not 0 <= start < end <= self.length * (1 + 1e-9):
            raise ValueError(f"The piece must lie between 0 and {self.length:.0f} m.")
        between = (self.distances > start) & (self.distances < end)
        ends = [[np.interp(v, self.distances, self.trace[:, k]) for k in (0, 1)] for v in (start, end)]
        return Fault(
            [ends[0], *self.trace[between], ends[1]],
            self.dip,
            self.top,
            self.bottom,
            self.rake,
            self.name,
            self.in_meters,
        )

    def line(self, place: Place | None = None) -> np.ndarray:
        """Return the points of the line in m north and east.

        Args:
            place: Zero point on the map; not used for a fault in m.

        Returns:
            One row per point.

        Raises:
            ValueError: If the fault is on the map and the zero point is missing.
        """
        if self.in_meters:
            return self.trace
        if place is None:
            raise ValueError(
                "The fault is on the map (latitude and longitude), but the points of the motion are in m. Give "
                "both in the same way."
            )
        return np.array([place.north_east(*p) for p in self.trace])

    def wall(
        self, along: np.ndarray, down: np.ndarray, place: Place | None = None
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return places on the wall and the wall's direction there.

        Args:
            along: Lengths along the line in m.
            down: Lengths down the slope in m.
            place: Zero point on the map; not used for a fault in m.

        Returns:
            North, east and depth in m, one row per place; the direction and the slope of the wall there in degrees; and
            the area of the wall per m along and m down, which is below 1 where a sloping wall turns away.

        Raises:
            ValueError: If a sloping wall bends so much that it no longer falls to the right of its line.
        """
        line, s = self.line(place), self.distances

        def at(v: np.ndarray) -> np.ndarray:
            return np.stack([np.interp(v, s, line[:, k]) for k in (0, 1)], -1)

        dip, whole = np.radians(self.dip), line[-1] - line[0]
        falls = np.array([-whole[1], whole[0]]) / np.hypot(*whole)
        ahead = at(along + _STRAIGHT) - at(along - _STRAIGHT)
        ahead /= np.hypot(*ahead.T)[:, None]
        across = np.cos(dip) * (falls @ np.stack([-ahead[:, 1], ahead[:, 0]]))
        if self.dip < 90 and across.min() <= 0:
            raise ValueError(
                "The fault bends by more than 90 degrees. Make a sloping fault of several straighter ones."
            )
        flat = at(along) + (np.cos(dip) * down)[:, None] * falls
        places = np.column_stack([flat, self.top + np.sin(dip) * down])
        slope = np.full(len(along), 90.0) if self.dip == 90 else np.degrees(np.arctan2(np.sin(dip), across))
        area = np.ones(len(along)) if self.dip == 90 else np.hypot(np.sin(dip), across)
        return places, np.degrees(np.arctan2(ahead[:, 1], ahead[:, 0])), slope, area

    def __repr__(self) -> str:
        """Return the size of the fault in one line."""
        return (
            f"Fault {self.name}".rstrip()
            + f": {self.length / 1000:.1f} km long, {self.top / 1000:g} to {self.bottom / 1000:g} km deep, dip "
            f"{self.dip:g}, rake {self.rake:g}"
        )

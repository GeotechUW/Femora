# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The surface of the ground and what lies under it."""

from __future__ import annotations

import math
from typing import Any, Callable, Optional, Sequence, Tuple, Union

import numpy as np

HeightRule = Callable[[np.ndarray, np.ndarray], np.ndarray]
_AXIS, _FLATTENING = 6378137.0, 1.0 / 298.257223563  # of the earth, m


def to_utm(latitude: np.ndarray, longitude: np.ndarray, zone: int) -> Tuple[np.ndarray, np.ndarray]:
    """Turn latitude and longitude into meters on a flat map.

    Args:
        latitude: Latitudes in degrees.
        longitude: Longitudes in degrees.
        zone: Zone of the UTM map, 1 to 60.

    Returns:
        Meters east and north on the map of the northern half of the earth.
    """
    n = _FLATTENING / (2.0 - _FLATTENING)
    radius = _AXIS / (1.0 + n) * (1.0 + n**2 / 4.0 + n**4 / 64.0)
    series = (
        n / 2.0 - 2.0 * n**2 / 3.0 + 5.0 * n**3 / 16.0,
        13.0 * n**2 / 48.0 - 3.0 * n**3 / 5.0,
        61.0 * n**3 / 240.0,
    )
    sine = np.sin(np.radians(latitude))
    away = np.radians(np.asarray(longitude, dtype=float) - (6.0 * zone - 183.0))
    e = 2.0 * math.sqrt(n) / (1.0 + n)
    t = np.sinh(np.arctanh(sine) - e * np.arctanh(e * sine))
    north, east = np.arctan2(t, np.cos(away)), np.arctanh(np.sin(away) / np.sqrt(1.0 + t**2))
    y = north + sum(a * np.sin(2 * k * north) * np.cosh(2 * k * east) for k, a in enumerate(series, 1))
    x = east + sum(a * np.cos(2 * k * north) * np.sinh(2 * k * east) for k, a in enumerate(series, 1))
    return 500000.0 + 0.9996 * radius * x, 0.9996 * radius * y


class HeightMap:
    """The heights of the ground, from a map file or from numbers.

    A map file in the format GeoTIFF knows its own place on the earth, so the
    site finds its heights by the latitude and longitude of its center.

    Note:
        - Between the points of the map the height changes evenly.
        - Outside the map the height of its edge goes on.
        - Heights of the sea floor are negative in the usual maps, so a site
          in the water needs nothing special.

    Example:
        ```python
        from femora.tools.sites import HeightMap

        slope = HeightMap(x=[0, 100], y=[0, 100], heights=[[0, 5], [2, 8]])
        print(slope.height(50.0, 50.0))
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__", "height", "placed"]}

    def __init__(
        self,
        file: Optional[str] = None,
        *,
        x: Optional[Sequence[float]] = None,
        y: Optional[Sequence[float]] = None,
        heights: Optional[Sequence[Sequence[float]]] = None,
        zone: Optional[int] = None,
    ) -> None:
        """Read a map file, or take the heights as numbers.

        Args:
            file: GeoTIFF file with heights in m, in latitude and longitude or
                in meters of a UTM map.
            x: Places of the rows of ``heights`` along x of the site, in m.
            y: Places of the columns of ``heights`` along y of the site, in m.
            heights: Heights in m, one row for every x.
            zone: Zone of the UTM map if x and y are meters to the east and
                to the north on it. None if they are those of the site.

        Raises:
            ValueError: If neither a file nor numbers are given, if the
                numbers do not fit together, or if the file has no place on
                the earth.
        """
        # zone of the map; 0 for latitude and longitude, None for the site's own x and y
        self._utm: Optional[int] = None if zone is None else int(zone)
        if file is not None:
            if x is not None or y is not None or heights is not None:
                raise ValueError("Give either a file, or x, y and heights")
            self._read(file)
            return
        if x is None or y is None or heights is None:
            raise ValueError("Give a file, or x, y and heights")
        self._x, self._y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        self._heights = np.asarray(heights, dtype=float)
        if self._heights.shape != (len(self._x), len(self._y)) or min(self._heights.shape) < 2:
            raise ValueError("heights needs one row for every x and one column for every y, two of each at least")
        if (np.diff(self._x) <= 0).any() or (np.diff(self._y) <= 0).any():
            raise ValueError("x and y must rise")

    def _read(self, file: str) -> None:
        """Read a GeoTIFF file.

        Args:
            file: Name of the file.

        Raises:
            ValueError: If the file does not say where it lies on the earth.
        """
        from PIL import Image

        limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None  # maps are larger than photos
        try:
            with Image.open(file) as image:
                tags, table = dict(image.tag_v2), np.asarray(image, dtype=float)
        finally:
            Image.MAX_IMAGE_PIXELS = limit
        if 33550 not in tags or 33922 not in tags or 34735 not in tags:
            raise ValueError(f"{file} does not say where it lies on the earth")
        (step_x, step_y, *_), (column, row, _, east, north, *_) = tags[33550], tags[33922]
        keys = {tags[34735][k]: tags[34735][k + 3] for k in range(4, len(tags[34735]), 4)}
        code = keys.get(3072, 0)
        if keys.get(1024) == 2:
            self._utm = 0
        elif 32601 <= code <= 32660 or 26901 <= code <= 26923:
            self._utm = code % 100
        elif code in (3717, 3718, 6339, 6340):  # NAD83 in its later versions, zones 10 and 11
            self._utm = {3717: 10, 3718: 11, 6339: 10, 6340: 11}[code]
        else:
            raise ValueError(f"{file} uses the map number {code}; use latitude and longitude, or a UTM map")
        middle = 0.5 if keys.get(1025, 1) == 1 else 0.0  # a value belongs to the middle of its cell, or to its corner
        nothing = str(tags.get(42113, "")).strip("\x00 ")
        if nothing:
            table[np.isclose(table, float(nothing), rtol=1e-6)] = np.nan
        self._x = east + (np.arange(table.shape[1]) + middle - column) * step_x
        self._y = north - (np.arange(table.shape[0])[::-1] + middle - row) * step_y
        self._heights = table[::-1].T

    def height(self, x: Any, y: Any) -> np.ndarray:
        """Return heights by the map's own x and y.

        Args:
            x: Places along x. For a file, longitudes or meters to the east.
            y: Places along y. For a file, latitudes or meters to the north.

        Returns:
            Heights in m.

        Raises:
            ValueError: If the map has a hole at one of the places.
        """
        x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        x, y = np.clip(x, self._x[0], self._x[-1]), np.clip(y, self._y[0], self._y[-1])
        i = np.clip(np.searchsorted(self._x, x, side="right") - 1, 0, len(self._x) - 2)
        j = np.clip(np.searchsorted(self._y, y, side="right") - 1, 0, len(self._y) - 2)
        f = (x - self._x[i]) / (self._x[i + 1] - self._x[i])
        g = (y - self._y[j]) / (self._y[j + 1] - self._y[j])
        h = self._heights
        out = (1 - f) * ((1 - g) * h[i, j] + g * h[i, j + 1]) + f * ((1 - g) * h[i + 1, j] + g * h[i + 1, j + 1])
        if np.isnan(out).any():
            raise ValueError("the map has no height at some places of the site")
        return out

    def placed(self, center: Optional[Sequence[float]], heading: float) -> HeightRule:
        """Return the heights by x and y of a site.

        Args:
            center: Latitude and longitude of the site's middle.
            heading: Compass direction of the site's x axis, in degrees.

        Returns:
            Function of x and y in m that returns heights in m.

        Raises:
            ValueError: If the map comes from a file and the site has no
                place on the earth.
        """
        if self._utm is None:
            return self.height
        if center is None:
            raise ValueError("a site with a map file needs its center, as latitude and longitude")
        latitude, longitude = float(center[0]), float(center[1])
        zone = self._utm or int((longitude + 180.0) // 6.0) + 1
        middle = np.array(to_utm(latitude, longitude, zone))
        # the north of the map is not quite the north of the compass
        ahead = np.array(to_utm(latitude + 1e-4, longitude, zone)) - middle
        scale = float(np.linalg.norm(ahead)) / self.meters_north(latitude, 1e-4)
        angle = math.atan2(ahead[0], ahead[1]) + math.radians(heading)
        along = scale * np.array([math.sin(angle), math.cos(angle)])
        across = scale * np.array([-math.cos(angle), math.sin(angle)])

        def rule(x: np.ndarray, y: np.ndarray) -> np.ndarray:
            """Return the heights at places of the site.

            Args:
                x: Places along x in m.
                y: Places along y in m.

            Returns:
                Heights in m.
            """
            x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
            east = middle[0] + along[0] * x + across[0] * y
            north = middle[1] + along[1] * x + across[1] * y
            if self._utm:
                return self.height(east, north)
            return self.height(*self._to_degrees(east, north, zone, latitude, longitude))

        return rule

    @staticmethod
    def meters_north(latitude: float, degrees: float) -> float:
        """Return the length of a short way to the north.

        Args:
            latitude: Latitude of its start.
            degrees: Its length in degrees.

        Returns:
            Length in m.
        """
        e2 = _FLATTENING * (2.0 - _FLATTENING)
        sine = math.sin(math.radians(latitude + 0.5 * degrees))
        return math.radians(degrees) * _AXIS * (1.0 - e2) / (1.0 - e2 * sine**2) ** 1.5

    @staticmethod
    def _to_degrees(
        east: np.ndarray, north: np.ndarray, zone: int, latitude: float, longitude: float
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Turn meters on a UTM map near a place into longitude and latitude.

        Args:
            east: Meters to the east.
            north: Meters to the north.
            zone: Zone of the map.
            latitude: Latitude near the places.
            longitude: Longitude near the places.

        Returns:
            Longitudes and latitudes in degrees.
        """
        lat, lon = np.full_like(east, latitude), np.full_like(east, longitude)
        d = 1e-4
        for _ in range(4):  # Newton's method; the map is nearly even over a site
            x, y = to_utm(lat, lon, zone)
            x1, y1 = to_utm(lat + d, lon, zone)
            x2, y2 = to_utm(lat, lon + d, zone)
            a, b, c, e = (x1 - x) / d, (x2 - x) / d, (y1 - y) / d, (y2 - y) / d
            dx, dy, det = east - x, north - y, a * e - b * c
            lat, lon = lat + (dx * e - b * dy) / det, lon + (a * dy - dx * c) / det
        return lon, lat


class Layers:
    """Layers of soil and rock on top of each other.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import Layers

        ground = Layers([(12, "mud"), (40, "clay"), (0, "rock")])
        print(ground.names(np.zeros(3), np.zeros(3), np.array([-1.0, -20.0, -80.0]), np.zeros(3)))
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__", "names"]}

    def __init__(self, layers: Sequence[Tuple[float, str]], follow_surface: bool = True) -> None:
        """Take the layers from the top down.

        Args:
            layers: Thickness in m and name of the material of each layer. The
                last one goes to the bottom, whatever its thickness.
            follow_surface: Whether the layers go up and down with the hills.
                If False they lie flat, counted from height 0, and what rises
                above it belongs to the first layer.

        Raises:
            ValueError: If there is no layer, or a thickness is not positive.
        """
        self.layers = [(float(thickness), str(name)) for thickness, name in layers]
        if not self.layers or any(thickness <= 0.0 for thickness, _ in self.layers[:-1]):
            raise ValueError("Layers needs at least one layer, and a positive thickness for all but the last")
        self.follow_surface = bool(follow_surface)

    @property
    def depths(self) -> np.ndarray:
        """Depths in m at which one layer ends and the next one begins."""
        return np.cumsum([thickness for thickness, _ in self.layers[:-1]])

    def names(self, x: np.ndarray, y: np.ndarray, z: np.ndarray, top: np.ndarray) -> np.ndarray:
        """Return the material at many places.

        Args:
            x: Places along x in m. Not used: layers are the same everywhere.
            y: Places along y in m. Not used.
            z: Heights of the places in m.
            top: Heights of the ground above the places in m.

        Returns:
            Names of the materials.
        """
        depth = np.asarray(top) - z if self.follow_surface else -np.asarray(z)
        return np.array([name for _, name in self.layers])[np.searchsorted(self.depths, depth, side="right")]


GroundRule = Union[Layers, Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]]

__all__ = ["HeightMap", "Layers", "to_utm"]

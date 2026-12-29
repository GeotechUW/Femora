# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""From the map to metres."""

from __future__ import annotations

import numpy as np


class Place:
    """A point on the map that serves as the zero of north and east.

    Faults, stations and blocks live in metres north and east of one place. This class turns latitude and longitude
    into these metres and back, with the Earth's curvature at the place. Within 100 km the error stays below about
    100 m, far less than what is known about a fault.

    Example:
        ```python
        from femora.waves import Place

        berkeley = Place(latitude=37.8716, longitude=-122.2727)
        print(berkeley.north_east(37.7652, -122.2416))
        ```
    """

    def __init__(self, latitude: float, longitude: float):
        """Choose the place.

        Args:
            latitude: Degrees north.
            longitude: Degrees east; negative in America.
        """
        self.latitude, self.longitude = float(latitude), float(longitude)

    def _scale(self, latitude: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return metres per degree of latitude and of longitude halfway to a latitude (WGS 84)."""
        a, e2 = 6378137.0, 0.00669437999014
        p = np.radians(0.5 * (np.asarray(latitude, float) + self.latitude))
        w = 1 - e2 * np.sin(p) ** 2
        return np.radians(a * (1 - e2) / w**1.5), np.radians(a * np.cos(p) / np.sqrt(w))

    def north_east(self, latitude: float, longitude: float) -> tuple[float, float]:
        """Return metres north and east of the place.

        Args:
            latitude: Degrees north.
            longitude: Degrees east.

        Returns:
            North and east in m.
        """
        per_lat, per_lon = self._scale(latitude)
        return (latitude - self.latitude) * per_lat, (longitude - self.longitude) * per_lon

    def latitude_longitude(self, north: float, east: float) -> tuple[float, float]:
        """Return the point on the map that lies so many metres north and east.

        Args:
            north: Metres north.
            east: Metres east.

        Returns:
            Latitude and longitude in degrees.
        """
        latitude = self.latitude + north / self._scale(self.latitude)[0]
        for _ in range(3):
            latitude = self.latitude + north / self._scale(latitude)[0]
        return latitude, self.longitude + east / self._scale(latitude)[1]

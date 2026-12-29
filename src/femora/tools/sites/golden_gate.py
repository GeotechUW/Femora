# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The ground under the Golden Gate Bridge."""

from __future__ import annotations

from importlib.resources import as_file, files
from typing import Any, Dict, Optional, Tuple, Union

import numpy as np
from matplotlib.path import Path

from femora.tools.sites.bricks import BrickSize
from femora.tools.sites.edges import Edges
from femora.tools.sites.ground import HeightMap, HeightRule
from femora.tools.sites.materials import Rock
from femora.tools.sites.site import Site

CENTER, HEADING = (37.8194614, -122.4785272), 354.7027  # station 950 m of the bridge; the bridge going north
MIDDLE = 950.0  # station of the site's zero point
ROCKS: Dict[str, Tuple[float, float, float]] = {  # shear wave speed in m/s, Poisson's ratio, density in kg/m3
    "serpentine": (1200.0, 0.30, 2500.0),  # measured, about 1,200
    "greenstone": (1950.0, 0.25, 2700.0),  # middle of the measured 1,500 to 2,400
    "chert": (1950.0, 0.25, 2600.0),  # the same range is printed for chert
    "franciscan": (1950.0, 0.25, 2650.0),  # assumed
    "sandstone": (1500.0, 0.25, 2600.0),  # assumed: the low end of that range
    "deposits": (400.0, 0.45, 2000.0),  # assumed; nothing stands on them
}

# The section of 1990 (T. Y. Lin International, Fig. 3.1): stations and elevations in m, read to about 5 m.
# fmt: off
_SURFACE = (  # ground and sea floor, with the pits of the foundations (Plate I of the report of 1937)
    (-420, 56), (-341, 50), (-307, 43), (-267, 36), (-223, 25), (-222.5, 5), (-208, -10), (-180, -10.7), (-168, 4.5),
    (-158, 12), (-135, 11), (-126, 3), (-13, 2), (0, 0), (40, -4), (100, -7), (160, -10), (200, -12), (260, -14),
    (310, -18), (375, -28), (420, -41), (480, -53), (520, -66), (560, -73), (600, -86), (620, -93), (645, -100),
    (680, -105), (720, -106), (760, -107), (820, -104), (900, -101), (1000, -99), (1060, -97), (1100, -94),
    (1140, -91), (1200, -83), (1260, -73), (1300, -66), (1340, -55), (1360, -49), (1400, -43), (1440, -37),
    (1480, -31), (1500, -25), (1540, -19), (1580, -10), (1600, -6), (1609, -3), (1640, -2), (1649, 3), (1668, 28),
    (1682, 55), (1700, 56), (1815, 53), (1825, 50), (1840, 42), (1860, 41), (1900, 45), (1935, 47), (1955, 51),
    (1980, 44), (1995, 46), (2003, 44), (2004, 37), (2025, 37), (2037, 23), (2083, 22), (2095, 22), (2110, 18),
    (2130, 11), (2170, 8), (2210, 9), (2240, 13), (2270, 15), (2290, 22), (2330, 35), (2360, 45), (2390, 58),
    (2420, 60),
)
_BASEMENT = (  # top of the Franciscan basement
    (-420, -188), (-200, -188), (-100, -197), (0, -206), (100, -215), (200, -226), (300, -240), (400, -253),
    (500, -271), (600, -294), (700, -314), (800, -333), (900, -345), (1150, -346), (1210, -340), (1240, -322),
    (1280, -275), (1330, -255), (1390, -250), (1430, -265), (1480, -300), (1530, -326), (1560, -318), (1620, -298),
    (1680, -281), (1720, -290), (1770, -307), (1820, -338), (1870, -335), (1940, -318), (1990, -332), (2030, -365),
    (2070, -385), (2110, -378), (2160, -352), (2230, -347), (2290, -365), (2390, -410), (2420, -415),
)
_YOUNG = (  # bottom of the young deposits in the channel
    (795, -105), (850, -124), (900, -152), (950, -168), (985, -177), (1020, -165), (1050, -146), (1075, -125),
    (1100, -94),
)
_SOUTH_SAND = (  # sandstone behind the south anchorage
    (-275, 38), (-272, -20), (-262, -50), (-240, -75), (-228, -84), (-220, -55), (-214, -10), (-213, -5), (-222.5, 5),
    (-223, 25),
)
_SERPENTINE = (  # greenstone lies on serpentine here
    (985, -177), (1070, -203), (1130, -223), (1200, -250), (1270, -275),
)
_GREEN_CHERT = (  # greenstone above, chert below
    (1280, -275), (1340, -235), (1400, -195), (1470, -150), (1520, -115), (1565, -85), (1600, -62), (1620, -42),
    (1640, -15), (1646, -1),
)
_SAND_GREEN = (  # sandstone above
    (1823, -207), (1900, -145), (2000, -55), (2070, 8), (2086, 22),
)
_CHERT_NORTH = (  # greenstone above, chert below
    (1995, -335), (2080, -235), (2150, -150), (2230, -50), (2280, 8), (2291, 22),
)
# fmt: on
_FAULT = 1823.0


def _at(line: Tuple[Tuple[float, float], ...], station: np.ndarray) -> np.ndarray:
    """Return the elevation of a line of the section.

    Args:
        line: Stations and elevations.
        station: Stations.

    Returns:
        Elevations.
    """
    return np.interp(station, *np.array(line, dtype=float).T)


def rock_at(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Return the name of the rock at places of the site.

    The section holds across the whole site. Where the real ground is higher
    than on the section, the rock at its surface goes on.

    Args:
        x: Places along the bridge, from the site's middle.
        y: Places across the bridge.
        z: Elevations.

    Returns:
        Names of the rocks.
    """
    s = np.asarray(x, dtype=float) + MIDDLE
    z = np.minimum(z, _at(_SURFACE, s) - 0.01)
    out = np.full(s.shape, "chert", dtype="U10")
    out[(s < 1280.0) & ((s < 985.0) | (z < _at(_SERPENTINE, s)))] = "serpentine"
    out[(s >= 985.0) & (s < 1280.0) & (z >= _at(_SERPENTINE, s))] = "greenstone"
    out[(s >= 1280.0) & (s < 1646.0) & (z > _at(_GREEN_CHERT, s))] = "greenstone"
    north, sand = s >= _FAULT, (s < 2086.0) & (z > _at(_SAND_GREEN, s))
    out[north & (s <= 2291.0) & ((s < 1995.0) | (z > _at(_CHERT_NORTH, s)))] = "greenstone"
    out[north & sand] = "sandstone"
    out[(s >= 795.0) & (s <= 1100.0) & (z > _at(_YOUNG, s))] = "deposits"
    pocket = Path(_SOUTH_SAND).contains_points(np.c_[s.ravel(), z.ravel()]).reshape(s.shape)
    out[pocket] = "sandstone"
    out[z < _at(_BASEMENT, s)] = "franciscan"
    return out


def natural_ground() -> HeightRule:
    """Return the height of the land and of the sea floor.

    The measured map shows the two anchorages. Here the slope between both
    sides runs through their place, because the bridge brings them.

    Returns:
        Function of x and y in m that returns elevations in m.
    """
    with as_file(files("femora.tools.sites") / "data" / "golden_gate.npz") as path, np.load(path) as data:
        heights = np.cumsum(data["height_cm"], axis=1, dtype=np.int32) / 100.0
        east = float(data["x0"]) + float(data["step"]) * np.arange(heights.shape[0])
        north = float(data["y0"]) + float(data["step"]) * np.arange(heights.shape[1])
    land = HeightMap(x=east, y=north, heights=heights, zone=10).placed(CENTER, HEADING)
    anchorages = ((-228.0, -112.0, -26.0, 26.0), (1976.0, 2080.0, -27.0, 30.0))

    def height(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Return the elevation of the ground.

        Args:
            x: Places along the bridge.
            y: Places across it.

        Returns:
            Elevations in m.
        """
        x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        z = np.array(land(x, y))
        for low, high, right, left in anchorages:
            inside = (x > low - MIDDLE) & (x < high - MIDDLE) & (y > right) & (y < left)
            if inside.any():
                share, line = (y[inside] - right) / (left - right), x[inside]
                sides = [land(line, np.full(line.shape, side)) for side in (right, left)]
                z[inside] = (1.0 - share) * sides[0] + share * sides[1]
        return z

    return height


class GoldenGateSite(Site):
    """The ground under the Golden Gate Bridge, with its land, sea floor and rocks.

    x runs north along the bridge from the middle of the site, which is
    station 950 m of the bridge, and y runs west. Elevations are those of the
    drawings of the bridge.

    Note:
        - Land and sea floor: NOAA NCEI, 1/9 arc-second topobathymetric tile
          n38x00_w122x50 (2022), here one height every 2 m.
        - Rocks: the section of 1990 along the bridge, taken for the whole
          width. Its lines are read to about 5 m.
        - Assumed: the properties of the Franciscan basement, the sandstone
          and the young deposits in the channel.
        - The place of the bridge comes from the towers in OpenStreetMap
          (c) OpenStreetMap contributors.
        - The water is not in the model.

    Example:
        ```python
        from femora.tools.bridges import GoldenGateBridge
        from femora.tools.sites import GoldenGateSite

        site = GoldenGateSite()
        site.add(GoldenGateBridge())
        print(site.height(0.0, 0.0).round())
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "add", "build", "shake", "view", "mesh", "height", "wave_points"],
    }

    def __init__(
        self,
        size: Tuple[float, float] = (2700.0, 400.0),
        bottom: float = -360.0,
        brick_size: Union[None, float, BrickSize] = None,
        fmax: float = 5.0,
        edges: Optional[Edges] = None,
        crust: Any = None,
        *,
        smooth_surface: bool = True,
        units: str = "kN",
        name: str = "golden_gate",
    ) -> None:
        """Prepare the ground. Nothing has to be given.

        Args:
            size: Length along the bridge and across it in m.
            bottom: Elevation of the lowest bricks in m.
            brick_size: Size of the bricks. None takes 2.5 m next to the
                foundations and 12 m far away.
            fmax: Fastest wave that the ground must carry in Hz.
            edges: What happens at the sides and the bottom. None takes
                absorbing layers.
            crust: Rock between the fault and this site, for waves that are
                computed for the whole site.
            smooth_surface: Whether the top bricks are cut along the real
                surface.
            units: Unit of force of the model, ``"kN"`` or ``"N"``.
            name: Start of the names of all parts.
        """
        super().__init__(
            size=size,
            bottom=bottom,
            ground=rock_at,
            materials={key: Rock(vs, density, poisson) for key, (vs, poisson, density) in ROCKS.items()},
            surface=natural_ground(),
            smooth_surface=smooth_surface,
            center=CENTER,
            heading=HEADING,
            brick_size=BrickSize(near=2.5, far=12.0) if brick_size is None else brick_size,
            fmax=fmax,
            edges=edges,
            crust=crust,
            units=units,
            name=name,
        )


__all__ = ["GoldenGateSite", "natural_ground", "rock_at"]

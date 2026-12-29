# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Where the motion is wanted: single stations, or the block of a local model."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from femora.waves.place import Place


def axes_from_heading(heading: float) -> np.ndarray:
    """Return the directions of a model's x, y and z axes in north, east, down.

    Args:
        heading: Direction of the model's x axis, in degrees clockwise from north. 90 is east, so that y points north.

    Returns:
        A 3 by 3 array: one row per axis; z points up.
    """
    a = np.radians(heading)
    c, s = np.round([np.cos(a), np.sin(a)], 15)
    return np.array([[c, s, 0.0], [s, -c, 0.0], [0.0, 0.0, -1.0]])


class Receivers:
    """Points with a frame of their own: x and y are horizontal, z points up, zero lies at ``center`` on the ground.

    This is the common part of ``Stations`` and ``Block``. All results are given along x, y and z of this frame.

    Example:
        ```python
        from femora.waves import Stations

        stations = Stations([(0.0, 0.0, 0.0), (100.0, 0.0, -20.0)], center=(37.8199, -122.4783), heading=90.0)
        print(stations.from_place(stations.place))
        ```
    """

    def __init__(self, points: np.ndarray, center: Sequence[float] | None, heading: float, in_meters: bool):
        """Place points in the crust.

        Args:
            points: Rows of x, y, z in m; z is 0 at the ground and negative below.
            center: Latitude and longitude of the frame's zero point, or m north and east with ``in_meters``. When left
                out, the zero point of a source in m.
            heading: Direction of the x axis in degrees clockwise from north.
            in_meters: Whether the center is given in m north and east.

        Raises:
            ValueError: If a point lies above the ground.
        """
        self.points = np.atleast_2d(np.asarray(points, float))
        self.place = None if center is None or in_meters else Place(*center)
        self.center = np.zeros(3) if center is None or not in_meters else np.array([center[0], center[1], 0.0], float)
        self.heading = float(heading)
        self.axes = axes_from_heading(heading)
        if self.points.shape[1] != 3 or self.points[:, 2].max() > 1e-6:
            raise ValueError("Points need x, y and z, and z must not lie above the ground (z = 0).")

    def zero(self, place: Place | None) -> np.ndarray:
        """Return the frame's zero point: north, east, down in m.

        Args:
            place: Zero point of north and east on the map; none for a source in m.

        Returns:
            Three numbers.

        Raises:
            ValueError: If only one of the two is on the map.
        """
        if (place is None) != (self.place is None):
            raise ValueError(
                "The earthquake and the points of the motion must both be on the map (latitude and longitude), "
                "or both in m."
            )
        if place is None or self.place is None or place is self.place:
            return self.center
        return np.array([*place.north_east(self.place.latitude, self.place.longitude), 0.0])

    def from_place(self, place: Place | None) -> np.ndarray:
        """Return the points as north, east, down in m.

        Args:
            place: Zero point of north and east on the map; none for a source in m.

        Returns:
            One row per point.
        """
        x = self.points @ self.axes + self.zero(place)
        x[:, 2] = np.maximum(x[:, 2], 0.0)
        return x

    def __len__(self) -> int:
        """Return the number of points."""
        return len(self.points)


class Stations(Receivers):
    """Single points, like seismometers.

    Example:
        ```python
        from femora.waves import Stations

        line = Stations([(x, 0.0, 0.0) for x in range(0, 5000, 500)], center=(37.8199, -122.4783))
        print(len(line))
        ```
    """

    def __init__(
        self,
        points: Sequence[Sequence[float]],
        center: Sequence[float] | None = None,
        heading: float = 90.0,
        in_meters: bool = False,
    ):
        """Create stations.

        Args:
            points: Rows of x, y, z in m; z is 0 at the ground and negative below.
            center: Latitude and longitude of the place where x, y and z are zero; m north and east with
                ``in_meters=True``. When left out, the zero point of an earthquake in m.
            heading: Direction of the x axis in degrees clockwise from north; 90 makes x east and y north.
            in_meters: Whether the center is given in m and not on the map.
        """
        super().__init__(np.asarray(points, float), center, heading, in_meters)


class Block(Receivers):
    """The two outer layers of nodes of a local model: the input of the Domain Reduction Method (DRM).

    A local model of the ground gets its earthquake through one layer of elements along its sides and bottom. The motion
    is needed at the nodes on both sides of that layer: the outer nodes on the block's faces, and the inner nodes one
    element further in.

    Tip:
        - ``spacing`` must be the element size of the local mesh along each axis, and ``size`` a whole number of
          elements.
        - For a mesh with uneven elements, give its nodes with ``Block.from_nodes``.

    Example:
        ```python
        from femora.waves import Block

        block = Block(size=(128.0, 128.0, 48.0), spacing=4.0, center=(37.785, -122.310), heading=90.0)
        print(len(block), block.inner.sum())
        ```
    """

    def __init__(
        self,
        size: Sequence[float],
        spacing: float | Sequence[float],
        center: Sequence[float] | None = None,
        heading: float = 90.0,
        in_meters: bool = False,
    ):
        """Create the points of a regular block.

        Args:
            size: Length along x, length along y, and depth, in m.
            spacing: Element size, one number or one per axis, in m.
            center: Latitude and longitude of the middle of the block's surface; m north and east with
                ``in_meters=True``. When left out, the zero point of an earthquake in m.
            heading: Direction of the x axis in degrees clockwise from north; 90 makes x east and y north.
            in_meters: Whether the center is given in m and not on the map.

        Raises:
            ValueError: If the size is not a whole number of elements, or fewer than three elements fit.
        """
        size = np.asarray(size, float)
        h = np.broadcast_to(np.asarray(spacing, float), 3).copy()
        n = np.rint(size / h).astype(int)
        if np.abs(n * h - size).max() > 1e-6 * size.max() or n[:2].min() < 3 or n[2] < 2:
            raise ValueError(
                "The block's size must be a whole number of elements: at least 3 along x and y, and 2 deep."
            )
        lines = [
            np.arange(n[0] + 1) * h[0] - size[0] / 2,
            np.arange(n[1] + 1) * h[1] - size[1] / 2,
            np.arange(n[2] + 1) * h[2] - size[2],
        ]
        self._set(lines, h, center, heading, in_meters)

    def _set(
        self,
        lines: list[np.ndarray],
        spacing: np.ndarray,
        center: Sequence[float] | None,
        heading: float,
        in_meters: bool,
    ) -> None:
        """Take the outer two layers of a grid.

        Args:
            lines: The grid's x, y and z values, rising.
            spacing: Element sizes, written into the result file.
            center: Place of the zero point.
            heading: Direction of the x axis.
            in_meters: Whether the center is given in m.
        """
        nx, ny, nz = (len(v) - 1 for v in lines)
        i, j, k = np.meshgrid(np.arange(nx + 1), np.arange(ny + 1), np.arange(nz + 1), indexing="ij")
        ring = np.minimum(np.minimum(np.minimum(i, nx - i), np.minimum(j, ny - j)), k)
        keep = ring <= 1
        points = np.stack([lines[0][i[keep]], lines[1][j[keep]], lines[2][k[keep]]], -1)
        super().__init__(points, center, heading, in_meters)
        self.inner = ring[keep] == 1
        self.spacing = np.asarray(spacing, float)

    @classmethod
    def from_lines(
        cls,
        x: Sequence[float],
        y: Sequence[float],
        z: Sequence[float],
        center: Sequence[float] | None = None,
        heading: float = 90.0,
        in_meters: bool = False,
    ) -> "Block":
        """Create the points of a block whose elements have different sizes.

        Args:
            x: Rising x values of the mesh's grid lines, in m.
            y: Rising y values.
            z: Rising z values; the last one is 0, the ground.
            center: Latitude and longitude of the zero point; m north and east with ``in_meters=True``.
            heading: Direction of the x axis in degrees clockwise from north.
            in_meters: Whether the center is given in m and not on the map.

        Returns:
            The block.
        """
        block = cls.__new__(cls)
        lines = [np.asarray(v, float) for v in (x, y, z)]
        if (
            any(len(v) < 4 or np.diff(v).min() <= 0 for v in lines[:2])
            or len(lines[2]) < 3
            or np.diff(lines[2]).min() <= 0
        ):
            raise ValueError("Grid lines must rise: at least 4 along x and y, and 3 along z.")
        block._set(lines, np.array([np.diff(v).min() for v in lines]), center, heading, in_meters)
        return block

    @classmethod
    def from_nodes(
        cls,
        points: Sequence[Sequence[float]],
        inner: Sequence[bool],
        center: Sequence[float] | None = None,
        heading: float = 90.0,
        in_meters: bool = False,
    ) -> "Block":
        """Create a block from the nodes of any mesh.

        Args:
            points: Rows of x, y, z of the nodes on both sides of the DRM layer, in m.
            inner: Whether each node lies on the inner side of the layer.
            center: Latitude and longitude of the zero point; m north and east with ``in_meters=True``.
            heading: Direction of the x axis in degrees clockwise from north.
            in_meters: Whether the center is given in m and not on the map.

        Returns:
            The block.

        Raises:
            ValueError: If the two lists have different lengths or one side has no node.
        """
        block = cls.__new__(cls)
        Receivers.__init__(block, np.asarray(points, float), center, heading, in_meters)
        block.inner = np.asarray(inner, bool)
        block.spacing = np.zeros(3)
        if len(block.inner) != len(block.points) or not block.inner.any() or block.inner.all():
            raise ValueError("Every node needs its side of the layer, and both sides need nodes.")
        return block

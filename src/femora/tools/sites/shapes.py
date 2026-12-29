# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Solid and empty shapes in the ground."""

from __future__ import annotations

import math
from typing import Any, Callable, Optional, Sequence, Tuple

import numpy as np
import pyvista as pv

from femora.tools.sites.materials import Rock

Bounds = Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]


class Shape:
    """A closed shape, given by a function that tells what lies inside it.

    The bricks whose middle lies inside the shape belong to it. Use ``Box``
    and ``Cylinder`` for the usual shapes, and this class for shapes that a
    formula describes.

    Attributes:
        bounds: Lowest and highest x, y and z.
        lines: Places along x, y and z where the bricks should have an edge,
            so that the shape gets its exact size.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import Shape

        ball = Shape(lambda p: np.linalg.norm(p, axis=1) < 5.0, bounds=((-5, 5), (-5, 5), (-5, 5)))
        print(ball.contains(np.array([[0.0, 0.0, 0.0], [6.0, 0.0, 0.0]])))
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__", "contains", "moved"]}

    def __init__(
        self,
        contains: Callable[[np.ndarray], np.ndarray],
        bounds: Sequence[Sequence[float]],
        lines: Sequence[Sequence[float]] = ((), (), ()),
    ) -> None:
        """Describe a shape by a function.

        Args:
            contains: Function that gets places of shape ``[N, 3]`` and
                returns for each one whether it lies inside.
            bounds: Lowest and highest x, y and z that the shape reaches.
            lines: Places along x, y and z where the bricks should have an
                edge.

        Raises:
            ValueError: If the bounds are not three rising pairs of numbers.
        """
        pairs = np.asarray(bounds, dtype=float)
        if pairs.shape != (3, 2) or not np.isfinite(pairs).all() or (pairs[:, 1] <= pairs[:, 0]).any():
            raise ValueError("bounds must be a lowest and a highest value for x, y and z")
        self._contains = contains
        self.bounds: Bounds = tuple((float(a), float(b)) for a, b in pairs)  # type: ignore[assignment]
        self.lines = tuple(tuple(float(v) for v in axis) for axis in lines)

    def contains(self, points: np.ndarray) -> np.ndarray:
        """Tell which places lie inside the shape.

        Args:
            points: Places of shape ``[N, 3]``.

        Returns:
            True for every place inside.
        """
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        low, high = np.array(self.bounds).T
        inside = ((points >= low - 1e-9) & (points <= high + 1e-9)).all(1)
        if inside.any():
            inside[inside] = np.asarray(self._contains(points[inside]), dtype=bool)
        return inside

    def moved(self, by: Sequence[float], turn: float = 0.0) -> Shape:
        """Return the shape at another place.

        Args:
            by: How far to move it along x, y and z.
            turn: Angle about the vertical axis through x = y = 0, before the
                move, in degrees, against the clock seen from above.

        Returns:
            Moved shape.
        """
        shift, quarter = np.asarray(by, dtype=float), turn % 360.0
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        if quarter % 90.0 == 0.0:
            c, s = float(round(c)), float(round(s))
        rotation = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        corners = np.array([[x, y, z] for x in self.bounds[0] for y in self.bounds[1] for z in self.bounds[2]])
        corners = corners @ rotation.T + shift
        lines: list = [[], [], [v + shift[2] for v in self.lines[2]]]
        if quarter % 90.0 == 0.0:
            along, across = np.array(self.lines[0]), np.array(self.lines[1])
            first, second = (along * c, across * c) if s == 0.0 else (across * -s, along * s)
            lines[:2] = [(first + shift[0]).tolist(), (second + shift[1]).tolist()]
        return Shape(
            lambda points: self.contains((points - shift) @ rotation), np.c_[corners.min(0), corners.max(0)], lines
        )

    @staticmethod
    def of(shape: Any) -> Shape:
        """Return a shape made of what a user may give for one.

        Args:
            shape: ``Shape``, closed PyVista surface, or a name of a file with
                one.

        Returns:
            The shape.

        Raises:
            TypeError: If it is none of these.
            ValueError: If the surface has holes.
        """
        if isinstance(shape, Shape):
            return shape
        if isinstance(shape, str):
            shape = pv.read(shape)
        if not isinstance(shape, pv.DataSet):
            raise TypeError("a shape is a Box, a Cylinder, a Shape, or a closed PyVista surface")
        surface = shape if isinstance(shape, pv.PolyData) else shape.extract_surface(algorithm="dataset_surface")
        surface = surface.triangulate().clean()
        if surface.n_open_edges:
            raise ValueError("the surface of the shape has holes, so it has no inside")

        def contains(points: np.ndarray) -> np.ndarray:
            """Tell which places lie inside the surface.

            Args:
                points: Places of shape ``[N, 3]``.

            Returns:
                True for every place inside.
            """
            return np.asarray(pv.PolyData(points).select_interior_points(surface)["selected_points"], dtype=bool)

        return Shape(contains, np.reshape(surface.bounds, (3, 2)))


class Box(Shape):
    """A box with sides along x, y and z.

    Example:
        ```python
        from femora.tools.sites import Box

        pier = Box(x=(-24, 24), y=(-46, 46), z=(-30, 13))
        print(pier.bounds[2])
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(self, x: Sequence[float], y: Sequence[float], z: Sequence[float]) -> None:
        """Give a box by its sides.

        Args:
            x: Lowest and highest x in m.
            y: Lowest and highest y in m.
            z: Lowest and highest z in m.

        Raises:
            ValueError: If the box has no volume.
        """
        super().__init__(lambda points: np.ones(len(points), dtype=bool), (x, y, z), (x, y, z))


class Cylinder(Shape):
    """A round bar or a round hole between two places.

    Example:
        ```python
        from femora.tools.sites import Cylinder

        tunnel = Cylinder(start=(0, -100, -25), end=(0, 100, -25), radius=5)
        print(tunnel.bounds[0])
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(self, start: Sequence[float], end: Sequence[float], radius: float) -> None:
        """Give a cylinder by its axis and its radius.

        Args:
            start: Middle of one end, as x, y and z in m.
            end: Middle of the other end.
            radius: Radius in m.

        Raises:
            ValueError: If the cylinder has no volume.
        """
        a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        length = float(np.linalg.norm(b - a))
        if a.shape != (3,) or b.shape != (3,) or not (length > 0.0 and radius > 0.0):
            raise ValueError("a cylinder needs two different places and a positive radius")
        axis = (b - a) / length
        reach = radius * np.sqrt(np.clip(1.0 - axis**2, 0.0, None))

        def contains(points: np.ndarray) -> np.ndarray:
            """Tell which places lie inside the cylinder.

            Args:
                points: Places of shape ``[N, 3]``.

            Returns:
                True for every place inside.
            """
            along = (points - a) @ axis
            away = np.linalg.norm(points - a - along[:, None] * axis, axis=1)
            return (along >= -1e-9) & (along <= length + 1e-9) & (away <= radius)

        super().__init__(contains, np.c_[np.minimum(a, b) - reach, np.maximum(a, b) + reach])


class Body:
    """A solid or an empty space in the ground.

    Use it for things that are not a usual foundation: a pier, a wall, a
    tunnel. The bricks of the ground inside the shape take the material of the
    body, or are taken out when it has none. A body may also reach out of the
    ground.

    Note:
        A body shares the corner points of the ground around it, so both move
        together. ``Site.add`` can also let it slide and lift off.

    Attributes:
        shape: Shape of the body.
        material: Material, or None for an empty space.
        name: Name for messages and results.

    Example:
        ```python
        from femora.tools.sites import CONCRETE, Body, Box, Cylinder

        pier = Body(Box(x=(-24, 24), y=(-46, 46), z=(-30, 13)), CONCRETE, name="pier")
        tunnel = Body(Cylinder(start=(0, -100, -25), end=(0, 100, -25), radius=5), None)
        print(pier.name, tunnel.material)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(self, shape: Any, material: Optional[Rock], name: Optional[str] = None) -> None:
        """Describe a body.

        Args:
            shape: ``Box``, ``Cylinder``, ``Shape``, or a closed surface from a
                drawing program as a PyVista mesh or a file.
            material: What it is made of, such as ``CONCRETE``. None makes an
                empty space.
            name: Name for messages and results.
        """
        self.shape, self.material, self.name = Shape.of(shape), material, name

    def moved(self, by: Sequence[float], turn: float = 0.0) -> Body:
        """Return the body at another place.

        Args:
            by: How far to move it along x, y and z.
            turn: Angle about the vertical axis through x = y = 0, before the
                move, in degrees.

        Returns:
            Moved body.
        """
        return Body(self.shape.moved(by, turn), self.material, self.name)


__all__ = ["Body", "Box", "Cylinder", "Shape"]

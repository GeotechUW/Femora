# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from typing import Optional

import numpy as np
import pyvista as pv
from numpy.typing import ArrayLike

from femora.components.element.three_node_shell import ThreeNodeShellElement
from femora.components.mesh._cells import unstructured_grid
from femora.core.element_base import Element
from femora.core.meshpart_base import MeshPart
from femora.core.region_base import RegionBase


class _SurfaceMesh(MeshPart):
    """Common behavior of the surface mesh parts.

    A concrete part describes its surface as a grid of points; the cells are
    quads, or two triangles per quad for a 3-node shell.
    """

    _compatible_elements = ["FourNodeShell", "ThreeNodeShell"]

    def __init__(
        self, mesh_type: str, user_name: str, element: Element, region: Optional[RegionBase]
    ) -> None:
        """Create the part and check its element.

        Args:
            mesh_type: Name of the surface's kind.
            user_name: Unique user-defined name for this mesh part.
            element: Shell element definition.
            region: Region where this mesh part is added.

        Raises:
            ValueError: If the element is not a shell element.
        """
        if not self.is_elemnt_compatible(element.element_type):
            raise ValueError(
                f"Surface mesh parts need a shell element from model.element.shell, not {element.element_type}"
            )
        super().__init__(
            category="surface mesh",
            mesh_type=mesh_type,
            user_name=user_name,
            element=element,
            region=region,
        )

    def _grid(self, points: np.ndarray, closed: bool = False) -> pv.UnstructuredGrid:
        """Return the cells between the points of a grid on the surface.

        Args:
            points: Coordinates ``[i, j, 3]`` of the grid's points. The normal
                of the cells is the direction of growing ``i`` crossed with
                that of growing ``j``.
            closed: Whether the last row in ``i`` is joined to the first one.

        Returns:
            pyvista.UnstructuredGrid: Quads, or triangles for a 3-node shell,
            cut along alternating diagonals.
        """
        rows, columns = points.shape[:2]
        i, j = np.meshgrid(np.arange(rows if closed else rows - 1), np.arange(columns - 1), indexing="ij")
        i, j = i.ravel(), j.ravel()
        after = (i + 1) % rows
        quads = np.column_stack(
            [i * columns + j, after * columns + j, after * columns + j + 1, i * columns + j + 1]
        )
        points = points.reshape(-1, 3)
        if not isinstance(self.element, ThreeNodeShellElement):
            return unstructured_grid(points, quads, pv.CellType.QUAD)
        first = np.where(((i + j) % 2 == 0)[:, None], quads[:, [0, 1, 2]], quads[:, [0, 1, 3]])
        second = np.where(((i + j) % 2 == 0)[:, None], quads[:, [0, 2, 3]], quads[:, [1, 2, 3]])
        triangles = np.stack([first, second], axis=1).reshape(-1, 3)
        return unstructured_grid(points, triangles, pv.CellType.TRIANGLE)


class RectangularSurface(_SurfaceMesh):
    """Flat wall or slab between two edge vectors, meshed with shells.

    The surface starts at a corner and spans two edges, so it can be a slab, a
    wall in any direction or an inclined plate; edges that are not square to
    each other give a parallelogram. Openings are cut with ``remove_cells``.

    Note:
        - The shell's normal, from the section's bottom face to its top face,
          is ``edge_1`` crossed with ``edge_2``.
        - Walls and slabs of one assembly section share the nodes that lie at
          the same place; give their meshes matching divisions along common
          lines.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        section = model.section.shell.elastic_membrane_plate(
            user_name="wall", E=3.0e7, nu=0.2, h=0.25, rho=2.4
        )
        shell = model.element.shell.four_node(ndof=6, section=section)

        # A wall 6 m long and 3 m high in the x-z plane, with a door of 1 x 2 m.
        wall = model.meshpart.surface.rectangle(
            user_name="wall",
            element=shell,
            origin=[0.0, 0.0, 0.0],
            edge_1=[6.0, 0.0, 0.0],
            edge_2=[0.0, 0.0, 3.0],
            n_1=12,
            n_2=6,
        )
        centers = wall.mesh.cell_centers().points
        wall.remove_cells((abs(centers[:, 0] - 2.5) < 0.5) & (centers[:, 2] < 2.0))
        print(wall.mesh.n_cells)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "generate_mesh"],
    }

    def __init__(
        self,
        user_name: str,
        element: Element,
        region: Optional[RegionBase] = None,
        *,
        origin: ArrayLike,
        edge_1: ArrayLike,
        edge_2: ArrayLike,
        n_1: int,
        n_2: int,
    ) -> None:
        """Create a flat surface mesh part.

        Args:
            user_name: Unique user-defined name for this mesh part.
            element: Shell element definition.
            region: Region where this mesh part is added.
            origin: Corner ``[x, y, z]`` where both edges start.
            edge_1: Vector ``[x, y, z]`` along the first edge, as long as it.
            edge_2: Vector ``[x, y, z]`` along the second edge, as long as it.
            n_1: Number of elements along the first edge.
            n_2: Number of elements along the second edge.

        Raises:
            ValueError: If the element is not a shell element, if a vector does
                not have three finite components, if the edges are parallel, or
                if a number of elements is not positive.
        """
        super().__init__("Rectangular Surface", user_name, element, region)
        self.origin = _vector("origin", origin)
        self.edge_1 = _vector("edge_1", edge_1)
        self.edge_2 = _vector("edge_2", edge_2)
        self.n_1 = _count("n_1", n_1)
        self.n_2 = _count("n_2", n_2)
        sides = np.linalg.norm(self.edge_1) * np.linalg.norm(self.edge_2)
        if not np.linalg.norm(np.cross(self.edge_1, self.edge_2)) > 1.0e-9 * sides:
            raise ValueError("edge_1 and edge_2 must span a surface")

        self.generate_mesh()

    def generate_mesh(self) -> pv.UnstructuredGrid:
        """Mesh the surface between its two edges.

        Returns:
            pyvista.UnstructuredGrid: Quads or triangles, after the element.
        """
        s = np.linspace(0.0, 1.0, self.n_1 + 1)[:, None, None]
        t = np.linspace(0.0, 1.0, self.n_2 + 1)[None, :, None]
        self.mesh = self._grid(self.origin + s * self.edge_1 + t * self.edge_2)
        return self.mesh


class CylindricalSurface(_SurfaceMesh):
    """Round wall, tank or tunnel lining, meshed with shells.

    The surface is a cylinder, or a part of one, around an axis of any
    direction.

    Note:
        - The shell's normal, from the section's bottom face to its top face,
          points away from the axis.
        - Angles start at the global x axis, or at the global y axis for a
          cylinder along x, and turn around ``axis`` by the right-hand rule.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        section = model.section.shell.elastic_membrane_plate(
            user_name="lining", E=3.0e7, nu=0.2, h=0.3, rho=2.4
        )
        shell = model.element.shell.four_node(ndof=6, section=section)

        # A tunnel lining of 3 m radius and 20 m length along y, 12 m deep.
        lining = model.meshpart.surface.cylinder(
            user_name="lining",
            element=shell,
            base=[0.0, 0.0, -12.0],
            axis=[0.0, 20.0, 0.0],
            radius=3.0,
            n_around=24,
            n_along=20,
        )
        print(lining.mesh.n_cells)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "generate_mesh"],
    }

    def __init__(
        self,
        user_name: str,
        element: Element,
        region: Optional[RegionBase] = None,
        *,
        base: ArrayLike,
        axis: ArrayLike,
        radius: float,
        n_around: int,
        n_along: int,
        start_angle: float = 0.0,
        end_angle: float = 360.0,
    ) -> None:
        """Create a cylindrical surface mesh part.

        Args:
            user_name: Unique user-defined name for this mesh part.
            element: Shell element definition.
            region: Region where this mesh part is added.
            base: Center ``[x, y, z]`` of the cylinder's first end.
            axis: Vector ``[x, y, z]`` from the first end to the other, as long
                as the cylinder.
            radius: Radius of the shell's middle surface.
            n_around: Number of elements around the axis, at least 3 for a
                whole turn.
            n_along: Number of elements along the axis.
            start_angle: Angle in degrees where the surface starts.
            end_angle: Angle in degrees where it ends, at most a whole turn
                after ``start_angle``.

        Raises:
            ValueError: If the element is not a shell element, if a vector does
                not have three finite components, if the axis has no length, or
                if the radius, the angles or a number of elements is out of
                range.
        """
        super().__init__("Cylindrical Surface", user_name, element, region)
        self.base = _vector("base", base)
        self.axis = _vector("axis", axis)
        self.radius = float(radius)
        self.n_around = _count("n_around", n_around)
        self.n_along = _count("n_along", n_along)
        self.start_angle = float(start_angle)
        self.end_angle = float(end_angle)
        if not np.linalg.norm(self.axis) > 0.0:
            raise ValueError("axis must have a length")
        if not (np.isfinite(self.radius) and self.radius > 0.0):
            raise ValueError("radius must be positive")
        if not 0.0 < self.end_angle - self.start_angle <= 360.0:
            raise ValueError("end_angle must be after start_angle, by at most 360 degrees")
        if self.end_angle - self.start_angle == 360.0 and self.n_around < 3:
            raise ValueError("n_around must be at least 3 for a whole turn")

        self.generate_mesh()

    def generate_mesh(self) -> pv.UnstructuredGrid:
        """Mesh the cylinder; a whole turn is closed without a seam.

        Returns:
            pyvista.UnstructuredGrid: Quads or triangles, after the element.
        """
        along = self.axis / np.linalg.norm(self.axis)
        start = np.array([1.0, 0.0, 0.0]) if abs(along[0]) < 1.0 - 1.0e-9 else np.array([0.0, 1.0, 0.0])
        start -= (start @ along) * along
        start /= np.linalg.norm(start)
        side = np.cross(along, start)
        closed = self.end_angle - self.start_angle == 360.0
        angles = np.radians(np.linspace(self.start_angle, self.end_angle, self.n_around + 1))
        if closed:
            angles = angles[:-1]
        around = np.cos(angles)[:, None] * start + np.sin(angles)[:, None] * side
        t = np.linspace(0.0, 1.0, self.n_along + 1)[None, :, None]
        self.mesh = self._grid(self.base + self.radius * around[:, None, :] + t * self.axis, closed)
        return self.mesh


def _vector(name: str, value: ArrayLike) -> np.ndarray:
    """Return three finite components.

    Args:
        name: Parameter name for the error message.
        value: Components to convert.

    Returns:
        numpy.ndarray: The components as floats.

    Raises:
        ValueError: If there are not three finite components.
    """
    vector = np.asarray(value, dtype=float)
    if vector.shape != (3,) or not np.isfinite(vector).all():
        raise ValueError(f"{name} must have three finite components")
    return vector


def _count(name: str, value: int) -> int:
    """Return a positive number of elements.

    Args:
        name: Parameter name for the error message.
        value: Number to convert.

    Returns:
        int: The number.

    Raises:
        ValueError: If the number is not a positive integer.
    """
    if int(value) != value or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return int(value)

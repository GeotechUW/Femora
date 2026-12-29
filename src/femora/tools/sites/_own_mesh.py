# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""A site whose bricks come from the user's own mesh."""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Tuple

import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from femora.tools.sites._block import Kind
from femora.tools.sites._grid import FEWEST_PER_WAVE, Grid, Surroundings
from femora.tools.sites._mesh import EMPTY, GroundMesh, _heavier, _volumes, middles
from femora.tools.sites._waves import Column

if TYPE_CHECKING:
    from femora.tools.sites.site import Site

_BRICK, _TETRAHEDRON = int(pv.CellType.HEXAHEDRON), int(pv.CellType.TETRA)
_SAMPLES = 2000  # heights at which the layers under a place are looked up
_OTHER_WAY = [4, 5, 6, 7, 0, 1, 2, 3]  # a brick whose lower and upper side were exchanged


class OwnGrid(Grid):
    """The outermost bricks of the user's mesh, in rows and columns.

    Only the bricks at the sides and at the bottom are known here. That is all
    that the absorbing layers and the incoming wave need.

    Attributes:
        solid: Material number of every brick, ``EMPTY`` where the mesh ends
            and inside.
        own: The whole mesh.
    """

    solid: np.ndarray
    own: OwnMesh

    def _solid(self) -> np.ndarray:
        """Return the material number of every brick.

        Returns:
            Numbers.
        """
        return self.solid

    def column(self, x: float, y: float) -> Column:
        """Return the layers of ground under a place.

        Args:
            x: Place along x.
            y: Place along y.

        Returns:
            Layers from the surface down.
        """
        top = float(self.own.height(np.array([x]), np.array([y]))[0])
        lines = np.linspace(self.own.bottom, top, _SAMPLES + 1)
        names = self.own.names_at(np.full(_SAMPLES, x), np.full(_SAMPLES, y), middles(lines))
        change = np.flatnonzero(names[1:] != names[:-1]) + 1
        rocks = {kind.name: kind.rock for kind in self.kinds}
        first = np.concatenate([[0], change])
        return Column.from_bricks(np.append(lines[first], top), [rocks[str(name)] for name in names[first]])


class OwnMesh:
    """Bricks and tetrahedra that the user made, checked and put in order.

    Attributes:
        size: Length along x and y.
        bottom: Height of the lowest nodes.
        names: Names of the materials.

    Example:
        ```python
        import pyvista as pv

        from femora.tools.sites._own_mesh import OwnMesh

        box = pv.ImageData(dimensions=(9, 9, 5), spacing=(5, 5, 5), origin=(0, 0, -20)).cast_to_unstructured_grid()
        box.cell_data["material"] = ["rock"] * box.n_cells
        print(OwnMesh(box, ["rock"]).size)
        ```
    """

    def __init__(self, mesh: Any, names: Sequence[str]) -> None:
        """Read the mesh.

        Args:
            mesh: PyVista mesh of bricks and tetrahedra, with the material of
                every cell in its cell data ``material``.
            names: Names of all materials that are known.

        Raises:
            ValueError: If the mesh has other cells, no materials, or an
                outside that is not a box of straight bricks.
        """
        mesh = pv.wrap(mesh).cast_to_unstructured_grid()
        other = set(np.unique(mesh.celltypes).tolist()) - {_BRICK, _TETRAHEDRON}
        if other:
            raise ValueError("the mesh may only have bricks with 8 nodes and tetrahedra with 4 nodes")
        self.names = list(names)
        points = np.array(mesh.points, dtype=float)
        low, high = points.min(0), points.max(0)
        points[:, :2] -= 0.5 * (low + high)[:2]
        self.points = points.round(6)
        self.size, self.bottom = tuple(float(v) for v in (high - low)[:2].round(6)), float(low[2].round(6))
        kind = self._kinds(mesh)
        by_type = mesh.cells_dict
        self.bricks = np.asarray(by_type.get(_BRICK, np.zeros((0, 8), dtype=int)), dtype=np.int64)
        self.tetrahedra = np.asarray(by_type.get(_TETRAHEDRON, np.zeros((0, 4), dtype=int)), dtype=np.int64)
        self.brick_kind = kind[mesh.celltypes == _BRICK]
        self.tetrahedron_kind = kind[mesh.celltypes == _TETRAHEDRON]
        self._right_way_round()
        self._outside()
        self._top = self._surface()

    def _kinds(self, mesh: pv.UnstructuredGrid) -> np.ndarray:
        """Return the number of the material of every cell.

        Args:
            mesh: The user's mesh.

        Returns:
            Numbers from 1.

        Raises:
            ValueError: If a cell has no known material.
        """
        if "material" not in mesh.cell_data:
            raise ValueError("the mesh needs the name of a material for every cell, in its cell data 'material'")
        values = np.asarray(mesh.cell_data["material"])
        if values.dtype.kind in "iuf" and "names" in mesh.field_data:  # as Site.mesh gives it
            listed = np.array(["", *map(str, mesh.field_data["names"])])
            values = listed[values.astype(int)]
        found, which = np.unique(values.astype(str), return_inverse=True)
        missing = [name for name in found if name not in self.names]
        if missing:
            raise ValueError(f"materials has no {', '.join(missing)}")
        return np.array([self.names.index(name) + 1 for name in found], dtype=np.int32)[which]

    def _right_way_round(self) -> None:
        """Turn cells whose nodes are numbered inside out.

        Raises:
            ValueError: If a cell has no volume or a brick is folded.
        """
        volume = _volumes(self.points, self.tetrahedra)
        self.tetrahedra = np.where((volume < 0.0)[:, None], self.tetrahedra[:, [0, 2, 1, 3]], self.tetrahedra)
        corners = np.array([(0, 1, 3, 4), (1, 2, 0, 5), (2, 3, 1, 6), (3, 0, 2, 7)])
        corners = np.concatenate([corners, [(4, 7, 5, 0), (5, 4, 6, 1), (6, 5, 7, 2), (7, 6, 4, 3)]])
        at_corners = _volumes(self.points, self.bricks[:, corners].reshape(-1, 4)).reshape(-1, 8)
        turned = (at_corners < 0.0).all(1)
        self.bricks = np.where(turned[:, None], self.bricks[:, _OTHER_WAY], self.bricks)
        at_corners[turned] *= -1.0
        if (volume == 0.0).any() or (at_corners <= 0.0).any():
            raise ValueError("the mesh has cells without a volume, or bricks that are folded")

    def _outside(self) -> None:
        """Put the outermost bricks into rows and columns.

        Raises:
            ValueError: If they are not straight bricks in straight rows.
        """
        places = self.points[self.bricks]
        low, high = places.min(1), places.max(1)
        half = 0.5 * np.array(self.size)
        near = low[:, 2] < self.bottom + 1e-5
        for k in (0, 1):
            near |= (low[:, k] < -half[k] + 1e-5) | (high[:, k] > half[k] - 1e-5)
        straight = ((np.abs(places - low[:, None]) < 1e-5) | (np.abs(places - high[:, None]) < 1e-5)).all((1, 2))
        four = self.points[self.tetrahedra]
        touching = four[..., 2].min(1) < self.bottom + 1e-5 if len(four) else np.zeros(0, dtype=bool)
        for k in (0, 1):
            touching = touching | (np.abs(four[..., k]).max(1) > half[k] - 1e-5) if len(four) else touching
        if touching.any() or not straight[near].all():
            raise ValueError("the outermost row of the mesh, at the sides and at the bottom, must be straight bricks")
        low, high, kind = low[near], high[near], self.brick_kind[near]
        self.axes = [np.unique(np.concatenate([low[:, k], high[:, k]]).round(5)) for k in range(3)]
        shape = tuple(len(axis) - 1 for axis in self.axes)
        first = np.stack([np.searchsorted(self.axes[k], low[:, k] - 1e-4) for k in range(3)], 1)
        last = np.stack([np.searchsorted(self.axes[k], high[:, k] - 1e-4) for k in range(3)], 1)
        ring = np.zeros(shape, dtype=bool)
        ring[[0, -1]] = ring[:, [0, -1]] = ring[:, :, 0] = True
        self.solid = np.zeros(shape, dtype=np.int32)
        self.solid[tuple(first.T)] = kind
        level = self.solid.astype(bool) | ~ring
        rows = (last - first == 1).all() and len(np.unique(first, axis=0)) == len(first)
        whole = (np.diff(level.astype(np.int8), axis=2) <= 0).all() and level[:, :, 0].all()
        if not rows or not whole or not level[ring].any():
            raise ValueError("the outermost bricks of the mesh must stand in straight rows, without a gap")

    def _surface(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return the top of the mesh as triangles.

        Returns:
            Corners of the triangles, and the inverse of the matrix that gives
            the shares of the corners in a place.
        """
        cells = {pv.CellType.HEXAHEDRON: self.bricks}
        if len(self.tetrahedra):
            cells[pv.CellType.TETRA] = self.tetrahedra
        skin = pv.UnstructuredGrid(cells, self.points).extract_surface(algorithm="dataset_surface").triangulate()
        corners = np.asarray(skin.points, dtype=float)[skin.regular_faces]
        up = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        corners = corners[np.abs(up[:, 2]) > 1e-9 * np.linalg.norm(up, axis=1).max()]
        flat = np.concatenate([np.ones((len(corners), 1, 3)), corners[..., :2].transpose(0, 2, 1)], 1)
        return corners, np.linalg.inv(flat)

    def height(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Return the height of the top of the mesh.

        Args:
            x: Places along x.
            y: Places along y.

        Returns:
            Heights.
        """
        x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        corners, inverse = self._top
        middle = corners[..., :2].mean(1)
        reach = float(np.linalg.norm(corners[..., :2] - middle[:, None], axis=2).max()) + 1e-6
        half = 0.5 * np.array(self.size)
        places = np.clip(np.stack([x.ravel(), y.ravel()], 1), -half, half)
        out = np.zeros(len(places))
        for k, near in enumerate(cKDTree(middle).query_ball_point(places, reach)):
            shares = inverse[near] @ np.array([1.0, *places[k]])
            inside = (shares > -1e-6).all(1)
            out[k] = (shares * corners[near][..., 2]).sum(1)[inside].max() if inside.any() else np.nan
        return out.reshape(x.shape)

    def names_at(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Return the name of the material at places.

        Args:
            x: Places along x.
            y: Places along y.
            z: Heights.

        Returns:
            Names; places outside get that of the nearest cell.
        """
        x, y, z = np.broadcast_arrays(x, y, z)
        places = np.stack([x.ravel(), y.ravel(), z.ravel()], 1).astype(float)
        middles_of = np.concatenate([self.points[self.bricks].mean(1), self.points[self.tetrahedra].mean(1)])
        kinds = np.concatenate([self.brick_kind, self.tetrahedron_kind])
        near = kinds[cKDTree(middles_of).query(places)[1]]
        cells = {pv.CellType.HEXAHEDRON: self.bricks}
        if len(self.tetrahedra):
            cells[pv.CellType.TETRA] = self.tetrahedra
        inside = np.asarray(pv.UnstructuredGrid(cells, self.points).find_containing_cell(places))
        found = np.where(inside >= 0, kinds[inside], near)
        return np.array(self.names)[found - 1].reshape(x.shape)

    def _around(self) -> Surroundings:
        """Return the even ground at the edges.

        Returns:
            Flat ground, or ground that changes along one axis only.

        Raises:
            ValueError: If the ground at the sides is neither.
        """
        solid, (x, y, z) = self.solid, self.axes
        columns = np.concatenate([solid[0], solid[-1], solid[:, 0], solid[:, -1]])
        if (columns == columns[0]).all():
            along, line = 0, np.repeat(solid[:1, 0], len(x) - 1, 0)
            shape = "flat"
        else:
            shape = "section"
            for along, own in ((0, solid), (1, solid.transpose(1, 0, 2))):
                even = all((own[end] == own[end][0]).all() for end in (0, -1)) and (own[:, 0] == own[:, -1]).all()
                if even:
                    line = own[:, 0]
                    break
            else:
                raise ValueError(
                    "the ground at the sides of the mesh must be flat with the same layers, or change along x or "
                    "along y only: let the real ground turn into such a shape before the mesh ends"
                )
        axis, total = middles((x, y)[along]), (line != EMPTY).sum(1)
        filled = line.copy()
        for row, top in zip(filled, total):
            row[top:] = row[top - 1]
        level = middles(z)

        def height(s: np.ndarray) -> np.ndarray:
            """Return the height of the even ground.

            Args:
                s: Places along the axis.

            Returns:
                Heights.
            """
            return z[total[np.abs(np.asarray(s, dtype=float)[..., None] - axis).argmin(-1)]]

        def numbers(s: np.ndarray, up: np.ndarray) -> np.ndarray:
            """Return the material numbers of the even ground.

            Args:
                s: Places along the axis.
                up: Heights.

            Returns:
                Numbers of shape ``[len(s), len(up)]``.
            """
            here = np.abs(np.asarray(s, dtype=float)[:, None] - axis).argmin(1)
            return filled[here][:, np.abs(np.asarray(up, dtype=float)[:, None] - level).argmin(1)]

        return Surroundings(shape, along, 0.0, 0.0, height, numbers)

    def mesh(self, kinds: Sequence[Kind]) -> GroundMesh:
        """Return the bricks and tetrahedra as a site needs them.

        Args:
            kinds: Material of every number.

        Returns:
            Mesh.
        """
        out = GroundMesh(self.points, self.bricks, self.brick_kind, self.tetrahedra, self.tetrahedron_kind, np.zeros(0))
        out.heavier = _heavier(out, [kind.rock for kind in kinds])
        return out

    def grid(self, site: Site) -> OwnGrid:
        """Return the outermost bricks, and what the site needs to know about them.

        Args:
            site: Site that was made from this mesh.

        Returns:
            Grid.

        Raises:
            ValueError: If something with concrete parts was added.
        """
        for placed in site.placed:
            if any(plan.bodies for _, plan in placed.plans):
                raise ValueError(
                    f"{placed.name} brings solid parts, which cannot be cut out of your own mesh: give these cells a "
                    "material of their own in the mesh, and add the structure without a foundation"
                )
        kinds = [Kind(name, rock, site.materials[name]) for name, rock in site.named_rocks.items()]
        if any(kinds[k - 1].yields for k in np.unique(np.concatenate([self.brick_kind, self.tetrahedron_kind]))):
            for kind in kinds:
                kind.weighs = True
        self._warn(site)
        brick = site.edges.brick or float(max(np.diff(axis).max() for axis in self.axes[:2]))
        around = self._around()
        full = np.broadcast_to(np.maximum(self.solid[:1, :1, :1], 1), self.solid.shape).copy()
        out = OwnGrid(self.axes, full, np.zeros_like(full), kinds, site.height, around, False, brick)
        out.solid, out.own = self.solid, self
        out.ground = np.where(self.solid != EMPTY, self.solid, full)
        return out

    def _warn(self, site: Site) -> None:
        """Say when a wave gets too few bricks.

        Args:
            site: Site with its fastest wave.
        """
        speed = np.array([0.0] + [rock.vs for rock in site.rocks])
        worst: Optional[Tuple[float, float]] = None
        parts: List[Tuple[np.ndarray, np.ndarray]] = [
            (self.bricks, self.brick_kind),
            (self.tetrahedra, self.tetrahedron_kind),
        ]
        for cells, kind in parts:
            if len(cells):
                size = np.ptp(self.points[cells], axis=1).max(1)
                most = speed[kind] / size / site.fmax
                if most.min() < FEWEST_PER_WAVE and (worst is None or most.min() < worst[0]):
                    worst = float(most.min()), float(size[most.argmin()])
        if worst is not None:
            warnings.warn(
                f"The mesh has cells of {worst[1]:.3g} m that give the fastest wave only {worst[0]:.2g} cells; it "
                f"should have about ten.",
                stacklevel=4,
            )


__all__ = ["OwnGrid", "OwnMesh"]

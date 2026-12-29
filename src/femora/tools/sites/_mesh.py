# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The bricks and tetrahedra of the ground.

The site is cut into bricks in straight rows. At the surface the top nodes are moved to the real height, and the bricks
that the surface cuts are filled with tetrahedra: every column of nodes ends at a level of the grid, and a brick between
columns that end at different levels loses one to three of its upright edges.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

import numpy as np

from femora.tools.sites.ground import HeightRule
from femora.tools.sites.materials import Rock

CORNERS = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])
_FACES = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
_KEEP = 0.65  # a brick at the surface keeps at least this part of its height
_HEAVIER = (1.0, 1.5, 2.0, 3.0, 5.0, 9.0, 20.0, 50.0, 120.0, 300.0)

EMPTY = 0  # number of a brick that is not there; the materials count from 1


@dataclass
class GroundMesh:
    """Bricks and tetrahedra with the number of their material.

    Attributes:
        points: Coordinates of the nodes.
        bricks: Eight nodes of every brick.
        brick_kind: Number of the material of every brick.
        tetrahedra: Four nodes of every tetrahedron.
        tetrahedron_kind: Number of the material of every tetrahedron.
        heavier: Factor on the mass of every tetrahedron.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._mesh import whole_bricks

        mesh = whole_bricks([np.arange(3.0)] * 3, np.ones((2, 2, 2), dtype=int))
        print(len(mesh.points), len(mesh.bricks))
        ```
    """

    points: np.ndarray
    bricks: np.ndarray
    brick_kind: np.ndarray
    tetrahedra: np.ndarray
    tetrahedron_kind: np.ndarray
    heavier: np.ndarray


def node_ids(cells: Sequence[np.ndarray], shape: Sequence[int]) -> np.ndarray:
    """Return the eight nodes of bricks of a grid.

    Args:
        cells: Row, column and level of every brick.
        shape: Number of bricks along each axis.

    Returns:
        Numbers of the nodes in the grid, of shape ``[N, 8]``.
    """
    i, j, k = (np.asarray(axis, dtype=np.int64) for axis in cells)
    across, up = shape[1] + 1, shape[2] + 1
    return np.stack([((i + a) * across + j + b) * up + k + c for a, b, c in CORNERS], 1)


def node_places(axes: Sequence[np.ndarray], ids: np.ndarray) -> np.ndarray:
    """Return the coordinates of nodes of a grid.

    Args:
        axes: Places of the grid lines along each axis.
        ids: Numbers of the nodes.

    Returns:
        Coordinates of shape ``[N, 3]``.
    """
    i, rest = np.divmod(ids, len(axes[1]) * len(axes[2]))
    j, k = np.divmod(rest, len(axes[2]))
    return np.stack([axes[0][i], axes[1][j], axes[2][k]], 1)


def middles(axis: np.ndarray) -> np.ndarray:
    """Return the middles between grid lines.

    Args:
        axis: Places of the lines.

    Returns:
        Middles.
    """
    return 0.5 * (axis[1:] + axis[:-1])


def whole_bricks(axes: Sequence[np.ndarray], kind: np.ndarray) -> GroundMesh:
    """Return the bricks of a grid as they are.

    Args:
        axes: Places of the grid lines.
        kind: Material number of every brick, ``EMPTY`` for none.

    Returns:
        Mesh without tetrahedra.
    """
    cells = np.nonzero(kind)
    used, local = np.unique(node_ids(cells, kind.shape), return_inverse=True)
    none = np.zeros(0, dtype=int)
    return GroundMesh(
        node_places(axes, used), local.reshape(-1, 8), kind[cells], none.reshape(0, 4), none, none.astype(float)
    )


def heights_at_nodes(height: HeightRule, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Return the height of the ground at the nodes, averaged over the bricks around each.

    Args:
        height: Height of the ground.
        x: Grid lines along x.
        y: Grid lines along y.

    Returns:
        Heights of shape ``[len(x), len(y)]``.
    """

    def width(axis: np.ndarray) -> np.ndarray:
        """Return how wide the bricks around each line are.

        Args:
            axis: Places of the lines.

        Returns:
            Widths.
        """
        d = np.diff(axis)
        return np.concatenate([d[:1], 0.5 * (d[1:] + d[:-1]), d[-1:]])

    here_x, here_y = np.meshgrid(x, y, indexing="ij")
    wide_x, wide_y = width(x)[:, None], width(y)[None, :]
    total = np.zeros(here_x.shape)
    for a in (-0.25, 0.0, 0.25):
        for b in (-0.25, 0.0, 0.25):
            total += height(np.clip(here_x + a * wide_x, x[0], x[-1]), np.clip(here_y + b * wide_y, y[0], y[-1]))
    return total / 9.0


def _split(cells: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Cut bricks that lost some of their upright edges into tetrahedra.

    A face is cut from its lowest node, so neighbors agree on it.

    Args:
        cells: Eight nodes of every brick, some of them the same.

    Returns:
        Nodes of the tetrahedra and the brick that each one comes from.
    """
    out: List[Tuple[int, int, int, int]] = []
    source: List[int] = []
    for number, nodes in enumerate(cells.tolist()):
        apex = min(nodes)
        for face in _FACES:
            ring: List[int] = []
            for corner in face:
                if nodes[corner] not in ring:
                    ring.append(nodes[corner])
            if len(ring) < 3 or apex in ring:
                continue
            first = ring.index(min(ring))
            ring = ring[first:] + ring[:first]
            for a, b in zip(ring[1:], ring[2:]):
                out.append((apex, ring[0], a, b))
                source.append(number)
    return np.array(out, dtype=int).reshape(-1, 4), np.array(source, dtype=int)


def smooth_mesh(
    axes: Sequence[np.ndarray],
    kind: np.ndarray,
    body: np.ndarray,
    height: HeightRule,
    materials: Sequence[Rock],
    edge: int = 2,
) -> GroundMesh:
    """Return the ground with its top nodes on the real surface.

    Around bodies that reach the surface, and in the outer rows, the columns
    keep the heights of the grid.

    Args:
        axes: Places of the grid lines.
        kind: Material number of the ground in every brick, also above the
            surface.
        body: Material number of the body in every brick, -1 for an empty
            space, and 0 for the ground.
        height: Height of the ground.
        materials: Material of every number, from 1.
        edge: Number of outer rows of whole bricks.

    Returns:
        Mesh of bricks and tetrahedra.
    """
    x, y, z = axes
    nx, ny, nz = kind.shape
    real = heights_at_nodes(height, x, y)
    levels = np.arange(nz)
    lift = np.diff(z)
    level = np.searchsorted(z[:-1] + _KEEP * lift, real, side="right")
    nearest = np.abs(z[None, None, :] - real[:, :, None]).argmin(2)
    # columns beside a body that comes near the surface, and the outer rows, keep the heights of the grid
    top_cell = np.maximum.reduce([level[a : nx + a, b : ny + b] for a, b, _ in CORNERS[:4]])
    hard = ((body != 0) & (levels[None, None, :] >= top_cell[:, :, None] - 2)).any(2)
    straight = np.zeros((nx + 1, ny + 1), dtype=bool)
    for a, b, _ in CORNERS[:4]:
        straight[a : nx + a, b : ny + b] |= hard
    straight[: edge + 1] = straight[-edge - 1 :] = True
    straight[:, : edge + 1] = straight[:, -edge - 1 :] = True
    level = np.where(straight, nearest, level).clip(1, nz)
    top = np.where(straight, z[level], real)

    corner = np.stack([level[a : nx + a, b : ny + b] for a, b, _ in CORNERS[:4]], -1)
    side = np.zeros((nx, ny), dtype=bool)
    side[:edge] = side[-edge:] = True
    side[:, :edge] = side[:, -edge:] = True
    standing = corner[:, :, None, :] > levels[None, None, :, None]
    some, every = standing.any(-1), standing.all(-1)
    outer = middles(z)[None, None, :] < height(*np.meshgrid(middles(x), middles(y), indexing="ij"))[:, :, None]
    solid, empty = body > 0, body < 0
    full = (np.where(side[:, :, None], outer, every) & ~empty) | solid
    cut = some & ~every & ~solid & ~empty & ~side[:, :, None]
    named = np.where(solid, body, kind)

    def corners(cells: Sequence[np.ndarray], joined: bool) -> np.ndarray:
        """Return the nodes of bricks.

        Args:
            cells: Row, column and level of every brick.
            joined: Whether nodes above the top of their column fall together
                with its top.

        Returns:
            Numbers of the nodes.
        """
        i, j, k = cells
        ids = []
        for a, b, c in CORNERS:
            up = np.minimum(k + c, level[i + a, j + b]) if joined else k + c
            ids.append(((i + a) * (ny + 1) + j + b) * (nz + 1) + up)
        return np.stack(ids, 1)

    whole, parted = np.nonzero(full), np.nonzero(cut)
    bricks = corners(whole, False)
    tetrahedra, source = _split(corners(parted, True))
    used, local = np.unique(np.concatenate([bricks.ravel(), tetrahedra.ravel()]), return_inverse=True)
    bricks = local[: bricks.size].reshape(-1, 8)
    tetrahedra = local[bricks.size :].reshape(-1, 4)
    points = node_places(axes, used)
    i, rest = np.divmod(used, (ny + 1) * (nz + 1))
    j, k = np.divmod(rest, nz + 1)
    moved = (level[i, j] == k) & ~straight[i, j]
    points[moved, 2] = top[i[moved], j[moved]]
    turned = _volumes(points, tetrahedra) < 0.0
    tetrahedra[turned] = tetrahedra[turned][:, [0, 2, 1, 3]]
    mesh = GroundMesh(
        points, bricks, named[whole], tetrahedra, named[parted][source], np.ones(len(tetrahedra), dtype=float)
    )
    mesh.heavier = _heavier(mesh, materials)
    return mesh


def _volumes(points: np.ndarray, tetrahedra: np.ndarray) -> np.ndarray:
    """Return the volumes of tetrahedra, negative for those turned inside out.

    Args:
        points: Coordinates of the nodes.
        tetrahedra: Nodes of the tetrahedra.

    Returns:
        Volumes.
    """
    p = points[tetrahedra]
    return np.einsum("ij,ij->i", np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), p[:, 3] - p[:, 0]) / 6.0


def brick_steps(points: np.ndarray, bricks: np.ndarray, vp: np.ndarray) -> np.ndarray:
    """Return about the longest time step that each upright brick allows.

    Args:
        points: Coordinates of the nodes.
        bricks: Nodes of the bricks.
        vp: Speed of pressure waves in every brick.

    Returns:
        Time steps in s.
    """
    size = points[bricks[:, 6]] - points[bricks[:, 0]]
    return 1.0 / (vp * np.sqrt((1.0 / size**2).sum(1)))


def tetrahedron_steps(points: np.ndarray, tetrahedra: np.ndarray, vs: np.ndarray, poisson: np.ndarray) -> np.ndarray:
    """Return the longest time step that each tetrahedron allows on its own.

    Args:
        points: Coordinates of the nodes.
        tetrahedra: Nodes of the tetrahedra.
        vs: Speed of shear waves in every tetrahedron.
        poisson: Poisson's ratio of every tetrahedron.

    Returns:
        Time steps in s.
    """
    steps = np.zeros(len(tetrahedra))
    for start in range(0, len(tetrahedra), 20000):
        part = slice(start, start + 20000)
        shear = vs[part] ** 2
        volume = 2.0 * shear * poisson[part] / (1.0 - 2.0 * poisson[part])
        places = points[tetrahedra[part]]
        matrix = np.concatenate([np.ones((len(places), 4, 1)), places], 2)
        slope = np.linalg.inv(matrix)[:, 1:, :].transpose(0, 2, 1)
        stiffness = volume[:, None, None, None, None] * np.einsum("nai,nbj->naibj", slope, slope)
        stiffness = stiffness + shear[:, None, None, None, None] * (
            np.einsum("naj,nbi->naibj", slope, slope) + np.einsum("nak,nbk,ij->naibj", slope, slope, np.eye(3))
        )
        steps[part] = 1.0 / np.sqrt(np.linalg.eigvalsh(stiffness.reshape(-1, 12, 12))[:, -1])
    return steps


def _heavier(mesh: GroundMesh, materials: Sequence[Rock]) -> np.ndarray:
    """Return how much heavier small tetrahedra have to be.

    Thin tetrahedra on steep spots would need a very short time step. They get
    more mass, so that they need no shorter one than the bricks.

    Args:
        mesh: Bricks and tetrahedra.
        materials: Material of every number, from 1.

    Returns:
        Factor on the mass of every tetrahedron.
    """
    if len(mesh.tetrahedra) == 0:
        return np.zeros(0)
    vs, vp, poisson = (np.array([0.0] + [getattr(m, name) for m in materials]) for name in ("vs", "vp", "poisson"))
    wanted = brick_steps(mesh.points, mesh.bricks, vp[mesh.brick_kind]).min()
    own = tetrahedron_steps(mesh.points, mesh.tetrahedra, vs[mesh.tetrahedron_kind], poisson[mesh.tetrahedron_kind])
    need = (wanted / own) ** 2
    return np.array(_HEAVIER)[np.searchsorted(_HEAVIER, need).clip(0, len(_HEAVIER) - 1)]

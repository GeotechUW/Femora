# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Joints between structures, foundations and the ground."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from femora.tools.sites._mesh import GroundMesh

if TYPE_CHECKING:
    from femora.core.model import Model

_PIECES = np.array([(0, 1, 2, 5), (0, 2, 3, 7), (0, 5, 2, 7), (0, 4, 5, 7), (2, 5, 6, 7)])  # a brick as tetrahedra


def append_cells(model: Model, name: str, cells: np.ndarray, cell_type: pv.CellType, elements: Sequence[int]) -> None:
    """Add cells between nodes that are already in the assembled model.

    Args:
        model: Assembled model.
        name: Name of the joint.
        cells: Point numbers of every cell, of shape ``[N, nodes]``.
        cell_type: Kind of cell.
        elements: Tag of the element of every cell.
    """
    mesh = model.assembled_mesh
    count = len(cells)
    if not count:
        return
    rows = np.concatenate([np.full((count, 1), cells.shape[1]), cells], 1).ravel()
    out = pv.UnstructuredGrid(
        np.concatenate([mesh.cells, rows]),
        np.concatenate([mesh.celltypes, np.full(count, int(cell_type), dtype=mesh.celltypes.dtype)]),
        np.asarray(mesh.points),
    )
    part = model._register_femora_part(kind="interface", name=name)
    own = {"ElementTag": np.asarray(elements), "FemoraPartTag": part.tag, "FemoraPartKind": part.kind_id}
    for key in mesh.cell_data.keys():
        old = np.asarray(mesh.cell_data[key])
        new = np.zeros((count, *old.shape[1:]), dtype=old.dtype)
        new[...] = own.get(key, 0)
        out.cell_data[key] = np.concatenate([old, new])
    for key in mesh.point_data.keys():
        out.point_data[key] = np.asarray(mesh.point_data[key])
    model.assembled_mesh = out


def cell_table(mesh: pv.UnstructuredGrid) -> Tuple[np.ndarray, np.ndarray]:
    """Return where the points of every cell start, and the points of all cells.

    Args:
        mesh: Mesh.

    Returns:
        Starts of length ``cells + 1``, and point numbers.
    """
    starts = mesh.cell_offsets if hasattr(mesh, "cell_offsets") else mesh.offset
    return np.asarray(starts), np.asarray(mesh.cell_connectivity)


def part_nodes(model: Model, names: Sequence[str]) -> np.ndarray:
    """Return the points of some mesh parts in the assembled model.

    Args:
        model: Assembled model.
        names: Names of the mesh parts.

    Returns:
        Point numbers.
    """
    mesh = model.assembled_mesh
    tags = [model.meshpart.get(name).tag for name in names]
    cells = np.flatnonzero(np.isin(np.asarray(mesh.cell_data["MeshPartTag_celldata"]), tags))
    offsets, connectivity = cell_table(mesh)
    lengths = offsets[cells + 1] - offsets[cells]
    first = np.repeat(offsets[cells] - np.concatenate([[0], np.cumsum(lengths)[:-1]]), lengths)
    return np.unique(connectivity[first + np.arange(lengths.sum())])


def _weights(points: np.ndarray, place: np.ndarray) -> np.ndarray:
    """Return the shares of the corners of tetrahedra in a place.

    Args:
        points: Corners of the tetrahedra, of shape ``[N, 4, 3]``.
        place: The place.

    Returns:
        Shares of shape ``[N, 4]``, all from 0 to 1 when the place lies
        inside.
    """
    matrix = np.concatenate([np.ones((len(points), 4, 1)), points], 2).transpose(0, 2, 1)
    return np.linalg.solve(matrix, np.broadcast_to(np.r_[1.0, place], (len(points), 4))[..., None])[..., 0]


class Finder:
    """Finds the brick or tetrahedron in which a place lies.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._joints import Finder
        from femora.tools.sites._mesh import whole_bricks

        finder = Finder(whole_bricks([np.arange(3.0)] * 3, np.ones((2, 2, 2), dtype=int)))
        print(finder.corners(np.array([0.5, 0.5, 2.0])) is not None)
        ```
    """

    def __init__(self, mesh: GroundMesh) -> None:
        """Keep the cells of the ground.

        Args:
            mesh: Bricks and tetrahedra of the ground.
        """
        self.mesh = mesh
        self._origin = mesh.points.min(0) - 1.0
        self._shelves = [self._sort(cells) if len(cells) else None for cells in (mesh.bricks, mesh.tetrahedra)]

    def _sort(self, cells: np.ndarray) -> Tuple[np.ndarray, ...]:
        """Put cells into boxes that are as large as the largest cell.

        A cell that holds a place then starts in the place's box or in one of
        the seven boxes before it.

        Args:
            cells: Nodes of the cells.

        Returns:
            Lowest and highest corner of every cell, the size of a box, the
            number of boxes, the cells in the order of their boxes, and the
            box of each in that order.
        """
        low, high = self.mesh.points[cells].min(1), self.mesh.points[cells].max(1)
        size = (high - low).max(0) + 1e-3
        box = np.floor((low - self._origin) / size).astype(np.int64)
        count = box.max(0) + 2
        key = np.ravel_multi_index(tuple(box.T), count)
        order = np.argsort(key, kind="stable")
        return low, high, size, count, order, key[order]

    def _around(self, shelf: Tuple[np.ndarray, ...], place: np.ndarray) -> np.ndarray:
        """Return the cells whose box from corner to corner holds a place.

        Args:
            shelf: Result of ``_sort``.
            place: The place.

        Returns:
            Numbers of the cells in rising order.
        """
        low, high, size, count, order, key = shelf
        last = np.floor((place + 1e-6 - self._origin) / size).astype(np.int64)
        boxes = last - np.stack(np.meshgrid(*[(0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3)
        boxes = boxes[((boxes >= 0) & (boxes < count)).all(1)]
        if not len(boxes):
            return np.empty(0, dtype=np.int64)
        wanted = np.ravel_multi_index(tuple(boxes.T), count)
        starts, ends = np.searchsorted(key, wanted, "left"), np.searchsorted(key, wanted, "right")
        near = np.sort(np.concatenate([order[a:b] for a, b in zip(starts, ends)]))
        return near[((low[near] <= place + 1e-6) & (high[near] >= place - 1e-6)).all(1)]

    def corners(self, place: np.ndarray, kinds: Optional[Sequence[int]] = None) -> Optional[np.ndarray]:
        """Return four nodes around a place.

        Args:
            place: The place.
            kinds: Numbers of the materials to look in. None looks in all.

        Returns:
            Numbers of the nodes in the ground's mesh, or None if the place
            lies in no cell.
        """
        best, least = None, -1e-6
        for cells, own, shelf in zip(
            (self.mesh.bricks, self.mesh.tetrahedra),
            (self.mesh.brick_kind, self.mesh.tetrahedron_kind),
            self._shelves,
        ):
            if shelf is None:
                continue
            here = self._around(shelf, np.asarray(place, dtype=float))
            if kinds is not None:
                here = here[np.isin(own[here], kinds)]
            found = cells[here]
            if not len(found):
                continue
            pieces = found[:, _PIECES].reshape(-1, 4) if cells.shape[1] == 8 else found
            shares = _weights(self.mesh.points[pieces], place).min(1)
            if shares.max() > least:
                best, least = pieces[int(shares.argmax())], float(shares.max())
        return best

    def seat(
        self, place: np.ndarray, tolerance: float, kinds: Optional[Sequence[int]] = None
    ) -> Tuple[Optional[np.ndarray], float]:
        """Return the four nodes around the nearest solid place above or below.

        Args:
            place: The place.
            tolerance: How far up or down to look in m.
            kinds: Numbers of the materials to look in.

        Returns:
            Numbers of the nodes, or None if nothing solid is near, and how
            far the place has to move up.
        """
        for k in range(21):
            for up in {-k * tolerance / 20.0, k * tolerance / 20.0}:
                found = self.corners(place + (0.0, 0.0, up), kinds)
                if found is not None:
                    return found, up
        return None, 0.0


def tie_points(model: Model, name: str, points: np.ndarray, corners: np.ndarray, turning: bool = True) -> None:
    """Tie nodes to the bricks they stand in.

    Args:
        model: Assembled model.
        name: Name of the joint.
        points: Point numbers of the nodes.
        corners: Point numbers of four nodes of the brick around each.
        turning: Whether the nodes also turn with the bricks.
    """
    if len(points):
        tie = model.element.special.asd_embedded_node(ndof=3, rot=turning)
        append_cells(model, name, np.c_[points, corners], pv.CellType.POLY_VERTEX, [tie.tag] * len(points))


def add_contact(
    model: Model, name: str, foundation: np.ndarray, ground: np.ndarray, faces: pv.PolyData, friction: float
) -> int:
    """Let a foundation slide on the ground and lift off.

    Every node of the foundation meets the node of the ground at the same
    place. Nodes of its lower face push up and down, those of its sides push
    sideways.

    Args:
        model: Assembled model.
        name: Name of the joint.
        foundation: Points of the foundation.
        ground: Points of the ground.
        faces: Outer surface of the foundation.
        friction: Friction coefficient.

    Returns:
        Number of pairs of nodes.
    """
    places = np.asarray(model.assembled_mesh.points)
    away, found = cKDTree(places[ground]).query(places[foundation], distance_upper_bound=1e-4)
    on = np.isfinite(away)
    own, other = foundation[on], ground[found[on]]
    faces = faces.compute_normals(cell_normals=True, point_normals=False, auto_orient_normals=True)
    normals = np.asarray(faces.cell_data["Normals"], dtype=float)
    away, corner = cKDTree(places[own]).query(np.asarray(faces.points), distance_upper_bound=1e-4)
    inward = np.zeros((len(own), 3))
    lower = np.zeros(len(own), dtype=bool)
    table = np.asarray(faces.regular_faces)
    known = np.isfinite(away)
    for k in range(table.shape[1]):
        use = known[table].all(1) & known[table[:, k]]  # faces that touch the ground with all their corners
        np.add.at(inward, corner[table[use, k]], -normals[use])
        lower[corner[table[use & (normals[:, 2] < -0.9), k]]] = True
    inward[lower] = (0.0, 0.0, 1.0)
    length = np.linalg.norm(inward, axis=1)
    use = length > 1e-9
    own, other, inward = own[use], other[use], (inward[use] / length[use][:, None]).round(6)
    directions, which = np.unique(inward, axis=0, return_inverse=True)
    elements = [
        model.element.special.node_contact(3, mu=friction, normal=direction.tolist(), gap=0.0)
        for direction in directions
    ]
    tags = [elements[k].tag for k in np.ravel(which)]
    append_cells(model, name, np.c_[other, own], pv.CellType.LINE, tags)
    return len(own)


def damp(model: Model, names: Sequence[str], ratio: float, slowest: float, fastest: float) -> None:
    """Give the beams and plates of a structure damping.

    Elements that have damping already keep it. Cables, links and contacts
    cannot have it.

    Args:
        model: Assembled model.
        names: Names of the mesh parts.
        ratio: Damping ratio.
        slowest: Slowest swing in Hz.
        fastest: Fastest swing in Hz.
    """
    mesh = model.assembled_mesh
    tags = [model.meshpart.get(name).tag for name in names]
    elements, regions = np.asarray(mesh.cell_data["ElementTag"]), np.array(mesh.cell_data["Region"])
    use = np.isin(np.asarray(mesh.cell_data["MeshPartTag_celldata"]), tags) & (elements > 0)
    for tag in np.unique(elements[use]):
        kind = type(model.element.get(int(tag))).__name__
        if any(word in kind for word in ("Cable", "Link", "Contact")):
            use &= elements != tag
    left = use.copy()
    for tag in np.unique(regions[use]):
        region, cells = model.region.get(int(tag)), (regions == tag) & (elements > 0)
        if region.damping is not None:
            left &= regions != tag
        elif tag != 0 and use[cells].all():
            region.set_damping(model.damping.uniform(dampingRatio=ratio, freql=slowest, freq2=fastest))
            left &= regions != tag
    if left.any():
        damping = model.damping.uniform(dampingRatio=ratio, freql=slowest, freq2=fastest)
        regions[left] = model.region.element(damping=damping).tag
        mesh.cell_data["Region"] = regions


def own_regions(model: Model, names: Sequence[str]) -> List[int]:
    """Return the regions of some mesh parts, for a recorder.

    Cells that belong to no region get one.

    Args:
        model: Assembled model.
        names: Names of the mesh parts.

    Returns:
        Tags of regions that hold these parts only.
    """
    mesh = model.assembled_mesh
    tags = [model.meshpart.get(name).tag for name in names]
    own = np.isin(np.asarray(mesh.cell_data["MeshPartTag_celldata"]), tags)
    regions = np.array(mesh.cell_data["Region"])
    if (own & (regions == 0)).any():
        regions[own & (regions == 0)] = model.region.element().tag
        mesh.cell_data["Region"] = regions
    return [int(tag) for tag in np.unique(regions[own])]


def mass_of(model: Model, names: Sequence[str]) -> np.ndarray:
    """Return the mass at every point that some beams and plates carry.

    Args:
        model: Assembled model.
        names: Names of the mesh parts.

    Returns:
        Masses, those that were put on the nodes included.
    """
    mesh = model.assembled_mesh
    out = np.zeros(mesh.n_points)
    nodes = part_nodes(model, names)
    if "Mass" in mesh.point_data:
        out[nodes] = np.asarray(mesh.point_data["Mass"])[nodes, 2]
    tags = [model.meshpart.get(name).tag for name in names]
    points, elements = np.asarray(mesh.points), np.asarray(mesh.cell_data["ElementTag"])
    starts, connectivity = cell_table(mesh)
    for cell in np.flatnonzero(np.isin(np.asarray(mesh.cell_data["MeshPartTag_celldata"]), tags)):
        ids = connectivity[starts[cell] : starts[cell + 1]]
        element = model.element.get(int(elements[cell]))
        if len(ids) == 2:
            density = float(getattr(element, "massDens", 0.0) or 0.0)
            out[ids] += 0.5 * density * np.linalg.norm(points[ids[1]] - points[ids[0]])
        elif len(ids) in (3, 4):
            section = getattr(element, "_section", None)
            density = float(getattr(section, "rho", 0.0) or 0.0) * float(getattr(section, "h", 0.0) or 0.0)
            p = points[ids]
            area = 0.5 * np.linalg.norm(np.cross(p[2] - p[0], p[-1] - p[1] if len(ids) == 4 else p[1] - p[0]))
            out[ids] += density * area / len(ids)
    return out


def weight_pattern(model: Model, loads: np.ndarray) -> Any:
    """Return a load pattern that pulls points down.

    Args:
        model: Assembled model.
        loads: Weight at every point of the model, 0 for none.

    Returns:
        Load pattern with a constant time series.
    """
    pattern = model.pattern.plain(time_series=model.time_series.constant(factor=1.0), factor=1.0)
    values = np.asarray(model.assembled_mesh.point_data["ndf"]) % 1000
    rounded = np.array([float(f"{load:.9g}") for load in loads])
    order = np.lexsort((values, rounded))
    order = order[rounded[order] > 0.0]
    if not len(order):
        return pattern
    cuts = np.flatnonzero(np.diff(rounded[order]) + np.abs(np.diff(values[order].astype(int)))) + 1
    for group in np.split(order, cuts):
        force = [0.0] * int(values[group[0]])
        force[2] = -float(rounded[group[0]])
        if len(group) > 20:
            pattern.add_load.node(node_mask=model.mask.nodes.by_ids(group.tolist()), values=force)
            continue
        for point in group.tolist():
            pattern.add_load.node(node_tag=point + model.get_start_node_tag(), values=force)
    return pattern


class OwnView:
    """Shows the assembled model in the coordinates of one structure.

    A structure finds its nodes by the coordinates it was built with. While
    this view is open, the model has these coordinates.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._joints import OwnView

        view = OwnView(None, np.eye(3), np.array([40.0, 0.0, 0.0]))
        print(view.shift[0])
        ```
    """

    def __init__(self, model: Any, rotation: np.ndarray, shift: np.ndarray) -> None:
        """Prepare the view.

        Args:
            model: Assembled model.
            rotation: Turn of the structure, as a matrix.
            shift: Move of the structure after the turn.
        """
        self.model, self.rotation, self.shift = model, rotation, shift
        self._kept: Dict[str, np.ndarray] = {}

    def __enter__(self) -> OwnView:
        """Move the model into the structure's coordinates.

        Returns:
            The view.
        """
        mesh = self.model.assembled_mesh
        self._kept["points"] = np.array(mesh.points)
        mesh.points = (self._kept["points"] - self.shift) @ self.rotation
        return self

    def __exit__(self, *_: Any) -> None:
        """Move the model back.

        Args:
            *_: Error that ended the view, if any.
        """
        self.model.assembled_mesh.points = self._kept.pop("points")


def turn_parts(model: Model, parts: Sequence[Any], rotation: np.ndarray, shift: np.ndarray) -> None:
    """Turn and move the mesh parts of a structure.

    Args:
        model: Femora model.
        parts: Mesh parts.
        rotation: Turn as a matrix.
        shift: Move after the turn.
    """
    turned = set()
    for part in parts:
        part.mesh.points = np.asarray(part.mesh.points, dtype=float) @ rotation.T + shift
        if np.allclose(rotation, np.eye(3)):
            continue
        tags = np.unique(np.asarray(part.mesh.cell_data["ElementTag"])) if "ElementTag" in part.mesh.cell_data else []
        elements = [part.element] if part.element is not None else [model.element.get(int(tag)) for tag in tags]
        for element in elements:
            axis = getattr(element, "_transformation", None)
            if axis is None or id(axis) in turned or not hasattr(axis, "vecxz_x"):
                continue
            turned.add(id(axis))
            axis.vecxz_x, axis.vecxz_y, axis.vecxz_z = map(float, rotation @ (axis.vecxz_x, axis.vecxz_y, axis.vecxz_z))


__all__ = [
    "Finder",
    "OwnView",
    "add_contact",
    "append_cells",
    "cell_table",
    "damp",
    "mass_of",
    "own_regions",
    "part_nodes",
    "tie_points",
    "turn_parts",
    "weight_pattern",
]

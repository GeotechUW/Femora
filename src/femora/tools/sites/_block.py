# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The ground of a site as parts of a Femora model, with its edges."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

import h5py
import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from femora.tools.sites._joints import part_nodes
from femora.tools.sites._mesh import EMPTY, GroundMesh, node_ids, node_places
from femora.tools.sites.materials import Rock

if TYPE_CHECKING:
    from femora.core.model import Model

GRAVITY = 9.81  # m/s2


@dataclass
class Kind:
    """One material of the ground, or one body in it.

    Attributes:
        name: Name of the material or the body.
        rock: Its speeds, density and damping.
        source: What the user gave: a ``Rock`` or a Femora material.
        weighs: Whether its weight is put on.
        owner: Number of the thing it belongs to, or None for the ground.
        slides: Whether it can slide on the ground and lift off.

    Example:
        ```python
        from femora.tools.sites import Rock
        from femora.tools.sites._block import Kind

        kind = Kind("rock", Rock(vs=800, density=2200))
        print(kind.yields)
        ```
    """

    name: str
    rock: Rock
    source: Any = None
    weighs: bool = False
    owner: Optional[int] = None
    slides: bool = False

    @property
    def yields(self) -> bool:
        """Whether the material can give way."""
        if self.source is None or isinstance(self.source, Rock):
            return (self.source or self.rock).yields
        return self.source.material_name != "ElasticIsotropic"


def as_rock(material: Any, force: float) -> Rock:
    """Return the wave speeds of a material of a model.

    Args:
        material: ``Rock``, or a Femora material.
        force: Newtons in the model's unit of force.

    Returns:
        Elastic rock with the same speeds and density.

    Raises:
        TypeError: If the stiffness of the material is not known.
    """
    if isinstance(material, Rock):
        return material
    values = dict(getattr(material, "params", None) or {})
    density = values.get("rho", 0.0)
    if "E" in values:
        nu = values.get("nu", 0.25)
        shear, bulk = values["E"] / (2.0 * (1.0 + nu)), values["E"] / (3.0 * (1.0 - 2.0 * nu))
    elif "refShearModul" in values:
        shear, bulk = values["refShearModul"], values["refBulkModul"]
    else:
        shear, bulk = values.get("G", values.get("shear_modulus")), values.get("K", values.get("bulk_modulus"))
    if not (density and shear and bulk):
        raise TypeError(f"the wave speeds of {material!r} are not known; use Rock or Soil in its place")
    return Rock(
        (shear / density) ** 0.5, density * force, damping=0.0, vp=((bulk + 4.0 * shear / 3.0) / density) ** 0.5
    )


def solid_mesh(points: np.ndarray, cells: np.ndarray) -> pv.UnstructuredGrid:
    """Return bricks or tetrahedra with only the nodes they use.

    Args:
        points: Coordinates of the nodes.
        cells: Nodes of the cells, eight or four each.

    Returns:
        PyVista mesh.
    """
    used, local = np.unique(cells, return_inverse=True)
    cell_type = pv.CellType.HEXAHEDRON if cells.shape[1] == 8 else pv.CellType.TETRA
    return pv.UnstructuredGrid({cell_type: local.reshape(cells.shape)}, points[used])


class Edge:
    """The grid of a block of ground with absorbing layers around it.

    Attributes:
        axes: Places of the grid lines, absorbing layers included.
        kind: Material number of every brick, ``EMPTY`` for none.
        inside: Bricks that are ground, not absorbing layers.
        thickness: Thickness of the absorbing layers in m.
        sides: Axes that have absorbing layers at both ends.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._block import Edge

        line = np.arange(0.0, 41.0, 10.0)
        edge = Edge([line, line, line - 40.0], np.ones((4, 4, 4), dtype=int), brick=10.0, layers=2)
        print(edge.kind.shape, len(edge.ring()[0]))
        ```
    """

    def __init__(
        self, axes: Sequence[np.ndarray], kind: np.ndarray, brick: float, layers: int, sides: Sequence[int] = (0, 1)
    ) -> None:
        """Put absorbing layers around a block of ground.

        Every layer goes on with the ground of the outermost bricks.

        Args:
            axes: Places of the grid lines of the block.
            kind: Material number of every brick of the block.
            brick: Thickness of one absorbing layer in m.
            layers: Number of layers.
            sides: Axes that get layers at both ends; the bottom always does.
        """
        self.sides, self.thickness = tuple(sides), brick * layers
        self._layers = layers
        grow = brick * np.arange(1, layers + 1)
        self.axes = [
            np.concatenate([a[0] - grow[::-1], a, a[-1] + grow]) if k in self.sides else np.asarray(a, dtype=float)
            for k, a in enumerate(axes[:2])
        ]
        self.axes.append(np.concatenate([axes[2][0] - grow[::-1], axes[2]]))
        pads = [(layers, layers) if k in self.sides else (0, 0) for k in (0, 1)] + [(layers, 0)]
        self.kind = np.pad(kind, pads, mode="edge")
        self.inside = np.pad(np.ones(kind.shape, dtype=bool), pads)
        self.low = np.array([a[0] for a in axes])
        self.high = np.array([a[-1] for a in axes])

    def ring(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return the nodes of the outermost bricks, where the wave is put in.

        Returns:
            Coordinates, and whether each node lies on the inner side.
        """
        solid = self.inside & (self.kind != EMPTY)
        near = np.roll(~self.inside, 1, 2)
        for axis in self.sides:
            near |= np.roll(~self.inside, 1, axis) | np.roll(~self.inside, -1, axis)
        ids = np.unique(node_ids(np.nonzero(solid & near), solid.shape))
        points = node_places(self.axes, ids)
        outer = points[:, 2] < self.low[2] + 1e-3
        for axis in self.sides:
            outer |= (points[:, axis] < self.low[axis] + 1e-3) | (points[:, axis] > self.high[axis] - 1e-3)
        return points, ~outer


class Block:
    """The parts of the ground in a model, and its ties and holds after the assembly.

    Attributes:
        model: Femora model.
        parts: Names of the mesh parts of bricks that hold to each other.
        layers: Names of the mesh parts of the absorbing layers.
        weights: Elements that have weight.
        owners: Number of the thing that each mesh part belongs to.
        layer_density: Density of the ground in each absorbing part.
        loose: Names of the mesh parts of every foundation that can slide.

    Example:
        ```python
        import numpy as np

        from femora import Model
        from femora.tools.sites import Rock
        from femora.tools.sites._block import Block, Edge, Kind
        from femora.tools.sites._mesh import whole_bricks

        line = np.arange(0.0, 41.0, 10.0)
        axes, kind = [line, line, line - 40.0], np.ones((4, 4, 4), dtype=int)
        block = Block(Model(), "rock_block", [Kind("rock", Rock(vs=800, density=2200))], force=1000.0, fastest=5.0)
        block.add_ground(whole_bricks(axes, kind))
        block.add_layers(Edge(axes, kind, brick=10.0, layers=2))
        print(block.parts)
        ```
    """

    def __init__(self, model: Model, name: str, kinds: Sequence[Kind], force: float, fastest: float) -> None:
        """Prepare the materials of the ground.

        Args:
            model: Femora model.
            name: Start of the names of all parts.
            kinds: Material of every number, from 1.
            force: Newtons in the model's unit of force.
            fastest: Fastest wave in Hz, for the damping.
        """
        self.model, self.name, self.kinds, self.force = model, name, list(kinds), force
        self._band = max(2.0, 1.25 * fastest)
        self.parts: List[str] = []
        self.layers: List[str] = []
        self.weights: List[Any] = []
        self.owners: Dict[str, Optional[int]] = {}
        self.layer_density: Dict[str, float] = {}
        self.loose: Dict[int, List[str]] = {}
        self.edge: Optional[Edge] = None
        self._regions: Dict[int, Any] = {}

    def _region(self, number: int) -> Any:
        """Return the region that damps a material.

        The damping keeps the wave speeds of the material at 1 Hz.

        Args:
            number: Number of the material.

        Returns:
            Region, or None for a material without damping.
        """
        ratio = self.kinds[number - 1].rock.damping
        if ratio <= 0.0:
            return None
        if number not in self._regions:
            name = f"{self.name}_{self.kinds[number - 1].name}_damping"
            damping = self.model.damping.uniform(
                dampingRatio=ratio, freql=1.0 / self._band, freq2=self._band, user_name=name
            )
            self._regions[number] = self.model.region.element(damping=damping)
        return self._regions[number]

    def _material(self, number: int, name: str, elastic: bool, heavier: float = 1.0) -> Any:
        """Create the material of a part.

        Args:
            number: Number of the material.
            name: Name of the part.
            elastic: Whether it has to spring back.
            heavier: Factor on its density.

        Returns:
            Material of the model.
        """
        kind = self.kinds[number - 1]
        if heavier != 1.0 or (elastic and kind.yields):
            r = kind.rock
            rock = Rock(r.vs / heavier**0.5, r.density * heavier, r.poisson)
            return rock.create(self.model, name, self.force)
        if kind.source is None or isinstance(kind.source, Rock):
            return (kind.source or kind.rock).create(self.model, name, self.force)
        return kind.source

    def add_ground(self, mesh: GroundMesh, elastic: Optional[np.ndarray] = None) -> None:
        """Add the bricks and tetrahedra of the ground.

        Args:
            mesh: Bricks and tetrahedra.
            elastic: Bricks that have to spring back, as those where the wave
                is put in.
        """
        model = self.model
        elastic = np.zeros(len(mesh.bricks), dtype=bool) if elastic is None else elastic
        for number in np.unique(np.concatenate([mesh.brick_kind, mesh.tetrahedron_kind])):
            kind = self.kinds[number - 1]
            weight = -GRAVITY * kind.rock.density / self.force if kind.weighs else 0.0
            for border in (False, True):
                cells = mesh.bricks[(mesh.brick_kind == number) & (elastic == border)]
                if not len(cells):
                    continue
                name = f"{self.name}_{kind.name}" + ("_edge" if border else "")
                brick = model.element.brick.ssp(ndof=3, material=self._material(number, name, border), b3=weight)
                self.weights.extend([brick] if weight else [])
                self._add(name, brick, solid_mesh(mesh.points, cells), number)
            for factor in np.unique(mesh.heavier):
                cells = mesh.tetrahedra[(mesh.tetrahedron_kind == number) & (mesh.heavier == factor)]
                if not len(cells):
                    continue
                name = f"{self.name}_{kind.name}_surface" + (f"_x{factor:g}".replace(".", "p") if factor > 1.0 else "")
                material = self._material(number, name, factor != 1.0, float(factor))
                piece = model.element.tetrahedron.four_node(ndof=3, material=material, b3=weight)
                self.weights.extend([piece] if weight else [])
                self._add(name, piece, solid_mesh(mesh.points, cells), number)

    def _add(self, name: str, element: Any, mesh: pv.UnstructuredGrid, number: int) -> None:
        """Add a mesh part of the ground.

        Args:
            name: Name of the part.
            element: Element of the part.
            mesh: Its cells.
            number: Number of its material.
        """
        self.model.meshpart.general.external_mesh(
            user_name=name, element=element, region=self._region(number), mesh=mesh
        )
        kind = self.kinds[number - 1]
        self.owners[name] = kind.owner
        (self.loose.setdefault(kind.owner, []) if kind.slides else self.parts).append(name)

    def add_layers(self, edge: Edge) -> None:
        """Add the absorbing layers.

        All of them swallow the waves at the same rate. With a rate of its own
        for every material, as the element would choose it, the layers of the
        ground no longer fit together there, and the motion grows without end.

        Args:
            edge: Grid of the block with its layers.
        """
        self.edge = edge
        fastest = max(self.kinds[number - 1].rock.vp for number in np.unique(edge.kind[edge.kind != EMPTY]))
        low, high = edge.low, edge.high
        size = high - low
        wide = size[1] if 1 in edge.sides else 1.0e6
        box = [0.5 * (low[0] + high[0]), 0.5 * (low[1] + high[1]), high[2], size[0], wide, size[2]]
        for number in np.unique(edge.kind[edge.kind != EMPTY]):
            cells = np.nonzero((edge.kind == number) & ~edge.inside)
            if not len(cells[0]):
                continue
            name = f"{self.name}_{self.kinds[number - 1].name}_absorbing"
            rock = self.kinds[number - 1].rock.create(self.model, name, self.force, elastic=True)
            layer = self.model.element.brick.pml3d(
                ndof=9,
                material=rock,
                PML_Thickness=edge.thickness,
                meshType="box",
                meshTypeParameters=box,
                Cp=fastest,
            )
            ids = node_ids(cells, edge.kind.shape)
            used, local = np.unique(ids, return_inverse=True)
            mesh = solid_mesh(node_places(edge.axes, used), local.reshape(ids.shape))
            self.model.meshpart.general.external_mesh(user_name=name, element=layer, mesh=mesh)
            self.layers.append(name)
            self.layer_density[name] = self.kinds[number - 1].rock.density

    def nodes(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return the nodes of the assembled model.

        Returns:
            Coordinates, and the number of values at every node: 3 for the
            ground, 6 for structures and 9 for absorbing layers.
        """
        mesh = self.model.assembled_mesh
        return np.asarray(mesh.points), np.asarray(mesh.point_data["ndf"])

    def hold(self, kind: str, axes: Sequence[np.ndarray]) -> None:
        """Hold the edges of the ground after the assembly.

        Args:
            kind: ``"absorbing"``, ``"laminar"`` or ``"fixed"``.
            axes: Places of the brick edges of the ground.
        """
        if kind == "absorbing":
            self.hold_layers()
            return
        points, values = self.nodes()
        first = self.model.get_start_node_tag()
        ground = np.intersect1d(np.flatnonzero(values == 3), part_nodes(self.model, self.parts))
        here = points[ground]
        held = here[:, 2] < axes[2][0] + 1e-3
        side = np.zeros(len(here), dtype=bool)
        for k in (0, 1):
            side |= (here[:, k] < axes[k][0] + 1e-3) | (here[:, k] > axes[k][-1] - 1e-3)
        if kind == "fixed":
            held |= side
        for node in ground[held]:
            self.model.constraint.sp.fix(int(node) + first, [1, 1, 1])
        if kind == "laminar":
            ring, level = ground[side & ~held], here[side & ~held][:, 2].round(4)
            for height in np.unique(level):
                nodes = (ring[level == height] + first).tolist()
                self.model.constraint.mp.equal_dof(nodes[0], nodes[1:], [1, 2, 3])

    def hold_layers(self, across: Optional[str] = None) -> int:
        """Tie the absorbing layers to the ground and hold their outer faces.

        Args:
            across: For a slice of ground one brick thick: ``"in"`` if it
                moves in its own plane, ``"out"`` if it moves across it.

        Returns:
            Number of nodes tied.
        """
        edge = self.edge
        points, values = self.nodes()
        first = self.model.get_start_node_tag()
        ground, layer = np.flatnonzero(values == 3), np.flatnonzero(values == 9)
        away, found = cKDTree(points[ground]).query(points[layer], distance_upper_bound=1e-3)
        on = np.isfinite(away)
        for a, b in zip(layer[on], ground[found[on]]):
            self.model.constraint.mp.equal_dof(int(b) + first, [int(a) + first], [1, 2, 3])
        here = points[layer]
        outer = here[:, 2] < edge.axes[2][0] + 1e-3
        for axis in edge.sides:
            line = edge.axes[axis]
            outer |= (here[:, axis] < line[0] + 1e-3) | (here[:, axis] > line[-1] - 1e-3)
        held = np.zeros((len(points), 9), dtype=int)
        held[layer[outer]] = 1
        if across is not None:
            held[:, [1] if across == "in" else [0, 2]] = 1
        held[layer[on], :3] = 0  # these follow the ground
        for node in np.flatnonzero(held.any(1)):
            self.model.constraint.sp.fix(int(node) + first, held[node, : values[node]].tolist())
        return int(on.sum())


def write_waves(
    path: str, points: np.ndarray, inner: np.ndarray, row: np.ndarray, motions: Sequence[np.ndarray], step: float
) -> None:
    """Write the motion of the outermost bricks as an H5DRM file.

    Args:
        path: Name of the file.
        points: Coordinates of the nodes.
        inner: Whether each node lies on the inner side.
        row: Which motion each node follows.
        motions: Displacement and acceleration of shape
            ``[motions, 3, times]``.
        step: Seconds between two values.
    """
    count, _, times = motions[0].shape
    with h5py.File(path, "w") as file:
        data = file.create_group("DRM_Data")
        data["xyz"] = np.asarray(points, dtype=float)
        data.create_dataset("internal", data=np.asarray(inner, dtype=np.int8))
        data["data_location"] = (3 * np.asarray(row)).astype(np.int32)
        for name, values in zip(("displacement", "acceleration"), motions):
            data.create_dataset(
                name,
                data=np.asarray(values, dtype="f4").reshape(3 * count, times),
                chunks=(min(3 * count, 1536), min(times, 64)),
            )
        about = file.create_group("DRM_Metadata")
        about["dt"], about["tstart"], about["tend"] = step, 0.0, step * (times - 1)
        about["drmbox_x0"] = np.zeros(3)
        for axis, low, high in zip("xyz", points.min(0), points.max(0)):
            about[f"drmbox_{axis}min"], about[f"drmbox_{axis}max"] = low, high


__all__ = ["Block", "Edge", "Kind", "as_rock", "solid_mesh", "write_waves"]

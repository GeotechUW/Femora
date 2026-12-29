# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Things that stand on a site: their place, their foundation and their joints."""

from __future__ import annotations

import copy
import inspect
import math
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from femora.tools.sites import _joints as joints
from femora.tools.sites._block import GRAVITY, Block
from femora.tools.sites._grid import Grid
from femora.tools.sites._mesh import GroundMesh
from femora.tools.sites.foundations import Foundation, FoundationPlan, Frame, Pile
from femora.tools.sites.materials import STEEL
from femora.tools.sites.shapes import Body, Box

if TYPE_CHECKING:
    from femora.core.model import Model
    from femora.tools.sites.site import Site


SLOWEST_SWING = 0.05  # Hz; long bridges swing in 20 s


class Placed:
    """Something that was added to a site.

    Attributes:
        thing: Structure or body.
        name: Name for messages and parts.
        joined: ``"tied"`` or ``"contact"``.
        plans: Foundations at their place, with the names of their supports.
        parts: Names of the mesh parts of the structure and its piles.
        frame: Where the structure stands.

    Example:
        ```python
        from femora.tools.sites import Body, Box, Rock, Site

        site = Site(size=(60, 60), bottom=-30, ground=lambda x, y, z: "rock", materials={"rock": Rock(800, 2200)})
        hole = site.add(Body(Box(x=(-5, 5), y=(-5, 5), z=(-5, 0)), None, name="hole"))
        print(hole.name, hole.joined)
        ```
    """

    def __init__(
        self,
        thing: Any,
        name: str,
        at: Optional[Tuple[float, float]],
        turn: float,
        foundation: Union[None, Foundation, Mapping[str, Foundation]],
        joined: str,
        friction: float,
        tolerance: float,
        damping: Optional[float],
    ) -> None:
        """Keep what the user gave.

        Args:
            thing: Structure or body.
            name: Name for messages and parts.
            at: Place of its middle, or None if it knows its place.
            turn: Turn in degrees.
            foundation: Foundation, or one for each support name.
            joined: ``"tied"`` or ``"contact"``.
            friction: Friction coefficient of a contact.
            tolerance: Largest distance in m between a support and the ground.
            damping: Damping ratio of the structure, or None.
        """
        self.thing, self.name, self.at, self.turn = thing, name, at, float(turn)
        self.foundation, self.joined, self.friction = foundation, joined, float(friction)
        self.tolerance, self.damping = float(tolerance), damping
        self.plans: List[Tuple[Tuple[str, ...], FoundationPlan]] = []
        self.parts: List[str] = []
        self.contacts: List[int] = []  # tags of the elements between a loose foundation and the ground
        self._rotation, self._shift = np.eye(3), np.zeros(3)
        self.frame = Frame(self._rotation, self._shift)
        self._settled = False
        self._pile_loads: Dict[str, float] = {}
        self._extra: List[str] = []  # walls and plates of the foundation

    def supports(self) -> Dict[str, np.ndarray]:
        """Return the places of the supports in the structure's coordinates.

        Returns:
            Places of shape ``[N, 3]`` by the name of the support.
        """
        found = getattr(self.thing, "supports", None) or {}
        return {str(name): np.asarray(places, dtype=float).reshape(-1, 3) for name, places in found.items()}

    def feet(self) -> Dict[str, np.ndarray]:
        """Return the places of the supports in the site.

        Returns:
            Places of shape ``[N, 3]`` by the name of the support.
        """
        return {name: places @ self._rotation.T + self._shift for name, places in self.supports().items()}

    def _foundations(self) -> List[Foundation]:
        """Return the foundations it was given.

        Returns:
            Foundations, none if there are none.
        """
        if isinstance(self.foundation, Mapping):
            return list(self.foundation.values())
        return [] if self.foundation is None else [self.foundation]

    # ------------------------------------------------------------------ place

    def settle(self, site: Site) -> None:
        """Find where it stands and plan its foundation.

        Args:
            site: Site.

        Raises:
            ValueError: If its place or its supports are not known.
        """
        if self._settled:
            return
        self._settled = True
        at, angle = self.at, self.turn
        supports = self.supports()
        places = np.concatenate(list(supports.values())) if supports else np.zeros((1, 3))
        middle = np.zeros(3)
        if at is not None:
            middle[:2] = 0.5 * (places[:, :2].min(0) + places[:, :2].max(0))
            if isinstance(self.thing, Body):
                middle[:2] = [0.5 * (low + high) for low, high in self.thing.shape.bounds[:2]]
        elif getattr(self.thing, "location", None) is not None and site.center is not None:
            at, turn = site.on_map(self.thing.location, self.thing.compass)
            angle += turn
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        self._rotation = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]).round(15)
        self._shift = np.array([*(at or (0.0, 0.0)), 0.0]) - self._rotation @ middle
        if isinstance(self.thing, Body):
            body = self.thing.moved(self._shift, angle)
            side = min(high - low for low, high in body.shape.bounds)
            near = side / (4.0 if isinstance(self.thing.shape, Box) else 6.0)  # round shapes need smaller bricks
            self.plans = [((), FoundationPlan([body], [], 0.0, near))]
            return
        seats = self._plan_foundations(site, supports, middle, angle)
        if self.at is not None and supports:
            if seats:
                self._shift[2] = seats[0]
            else:
                here = places @ self._rotation.T + self._shift
                self._shift[2] = float((site.height(here[:, 0], here[:, 1]) - places[:, 2]).mean())
        self.frame = Frame(self._rotation, self._shift)
        if callable(getattr(self.thing, "place", None)):
            self.thing.place(self._shift, angle)
            self._rotation, self._shift = np.eye(3), np.zeros(3)

    def _plan_foundations(
        self, site: Site, supports: Dict[str, np.ndarray], middle: np.ndarray, angle: float
    ) -> List[float]:
        """Plan the foundations at their place in the site.

        Args:
            site: Site.
            supports: Places of the supports in the structure's coordinates.
            middle: Middle of the structure, which stands at its place.
            angle: Turn in degrees.

        Returns:
            How far up the structure has to move, for every foundation.

        Raises:
            ValueError: If the structure has no supports, or the piles stand
                under a contact.
        """
        chosen, groups = self.foundation, []
        if isinstance(chosen, Mapping):
            groups = [((str(key),), value) for key, value in chosen.items()]
        elif chosen is not None:
            groups = [(tuple(supports), chosen)]
        seats = []
        for names, foundation in groups:
            if not names:
                raise ValueError(f"{self.name} tells no supports, so it cannot stand on a foundation")
            places = np.concatenate([supports[key] for key in names])
            here = places @ self._rotation.T + self._shift
            level = float(site.height(*here[:, :2].mean(0)))
            if foundation.own_place:
                plan = foundation.plan(places, level)
                bodies = [body.moved(self._shift, angle) for body in plan.bodies]
                self.plans.append((names, FoundationPlan(bodies, [], plan.seat, plan.near)))
                seats.append(plan.seat)
                continue
            plan = foundation.plan(places - middle, level)
            center = self._rotation @ middle + self._shift
            by = np.array([center[0], center[1], 0.0])
            piles = [
                Pile(self._rotation @ p.top + by, self._rotation @ p.tip + by, p.radius, p.wall, p.piece, p.material)
                for p in plan.piles
            ]
            if piles and self.joined == "contact":
                raise ValueError(f"{self.name}: piles are tied to the soil, so they cannot stand on a contact")
            bodies = [body.moved(by, angle) for body in plan.bodies]
            self.plans.append((names, FoundationPlan(bodies, piles, plan.seat, plan.near)))
            seats.append(plan.seat - float(places[:, 2].min()))
        return seats

    # ------------------------------------------------------------------ build

    def build(self, model: Model, site: Site, grid: Grid, bricks: Sequence[str]) -> None:
        """Create the mesh parts of the structure and its piles.

        Args:
            model: Femora model.
            site: Site.
            grid: Bricks of the site.
            bricks: Names of the mesh parts of whole bricks.
        """
        number = 0
        for _, plan in self.plans:
            for pile in plan.piles:
                number += 1
                self._add_pile(model, site, grid, bricks, pile, f"{self.name}_pile_{number}")
        if isinstance(self.thing, Body):
            return
        for foundation in self._foundations():
            self._extra.extend(foundation.build(model, self.name, self.frame, grid.axes, site.newtons))
        self.parts.extend(self._extra)
        before = set(model.meshpart.get_all())
        self.thing.build(model, **self._options(model, site))
        own = {name: part for name, part in model.meshpart.get_all().items() if name not in before}
        if not own:
            raise ValueError(f"{self.name}: build(model) made no mesh part")
        joints.turn_parts(model, list(own.values()), self._rotation, self._shift)
        self.parts.extend(own)

    def _add_pile(self, model: Model, site: Site, grid: Grid, bricks: Sequence[str], pile: Pile, name: str) -> None:
        """Create one pile as a line of beams, tied to the bricks around it.

        Args:
            model: Femora model.
            site: Site.
            grid: Bricks of the site.
            bricks: Names of the mesh parts of whole bricks.
            pile: The pile.
            name: Name of its mesh part.
        """
        rock, force, (area, inertia) = pile.material, site.newtons, pile.section
        shear = rock.density * rock.vs**2 / force
        section = model.section.beam.elastic(
            user_name=name,
            E=2.0 * shear * (1.0 + rock.poisson),
            A=area,
            Iz=inertia,
            Iy=inertia,
            G=shear,
            J=2.0 * inertia,
        )
        axis = model.transformation.transformation3d("Linear", 1, 0, 0)
        length = float(np.linalg.norm(pile.tip - pile.top))
        if pile.piece is None:  # shorter pieces than the bricks make the bending jump up and down
            z = grid.axes[2]
            pieces = max(2, round(0.8 * (np.count_nonzero((z > pile.tip[2]) & (z < pile.top[2])) + 1)))
        else:
            pieces = max(1, round(length / pile.piece))
        mass = rock.density * area / force
        beam = model.element.beam.disp(6, section=section, transformation=axis, numIntgrPts=3, massDens=mass)
        ends = dict(zip(("x0", "y0", "z0", "x1", "y1", "z1"), map(float, (*pile.top, *pile.tip))))
        model.meshpart.line.single_line(user_name=name, element=beam, number_of_lines=pieces, **ends)
        model.interface.beam_solid_interface(
            name=f"{name}_soil", beam_part=name, solid_parts=list(bricks), radius=pile.radius
        )
        self.parts.append(name)
        self._pile_loads[name] = mass * length / pieces * GRAVITY

    def meshes(self, site: Site) -> List[pv.DataSet]:
        """Return the structure and its piles for a picture.

        Args:
            site: Site.

        Returns:
            Meshes at their place in the site.
        """
        from femora.core.model import Model

        self.settle(site)
        lines = [pv.Line(pile.top, pile.tip) for _, plan in self.plans for pile in plan.piles]
        if isinstance(self.thing, Body):
            return lines
        if self.parts:
            return lines  # built already: the model shows it
        model = Model()
        copy.deepcopy(self.thing).build(model, **self._options(model, site))
        parts = [part.mesh.copy() for part in model.meshpart.get_all().values()]
        for mesh in parts:
            mesh.points = np.asarray(mesh.points) @ self._rotation.T + self._shift
        return lines + parts

    def _options(self, model: Model, site: Site) -> Dict[str, Any]:
        """Return the steel for a building that asks for a material.

        Args:
            model: Femora model.
            site: Site.

        Returns:
            Arguments of the structure's ``build``.
        """
        wanted = inspect.signature(self.thing.build).parameters
        if "material" not in wanted or wanted["material"].default is not inspect.Parameter.empty:
            return {}
        force = site.newtons
        steel = model.material.nd.elastic_isotropic(
            user_name=f"{self.name}_steel", E=STEEL.E / force, nu=STEEL.poisson, rho=STEEL.density / force
        )
        if "material_density" in wanted:
            return {"material": steel, "material_density": STEEL.density / force}
        return {"material": steel}

    # ------------------------------------------------------------------- join

    def join(self, model: Model, number: int, grid: Grid, mesh: GroundMesh, block: Block, fastest: float) -> None:
        """Join the structure to its foundation or to the ground, after the assembly.

        Args:
            model: Assembled model.
            number: Number of this thing.
            grid: Bricks of the site.
            mesh: Mesh of the ground.
            block: Mesh parts of the ground.
            fastest: Fastest swing in Hz, for the damping.

        Raises:
            ValueError: If a support hangs in the air or has no node.
        """
        if self.damping and self.parts:
            joints.damp(model, self.parts, self.damping, SLOWEST_SWING, fastest)
        if number in block.loose:
            self._join_loose(model, block.loose[number], block)
        done = [
            foundation.join(model, self.thing, self.name, self.frame, mesh, block.parts)
            for foundation in self._foundations()
        ]
        supports = {} if isinstance(self.thing, Body) or any(done) else self.feet()
        if supports:
            self._join_feet(model, number, grid, mesh, block, supports)
        if callable(getattr(self.thing, "create_rigid_diaphragms", None)):
            with joints.OwnView(model, self._rotation, self._shift):
                self.thing.create_rigid_diaphragms(model, verbose=False)

    def _join_loose(self, model: Model, parts: Sequence[str], block: Block) -> None:
        """Put a contact between a foundation and the ground.

        Args:
            model: Assembled model.
            parts: Mesh parts of the foundation.
            block: Mesh parts of the ground.

        Raises:
            ValueError: If the two do not touch.
        """
        solid = [model.meshpart.get(name).mesh for name in parts]
        whole = solid[0].merge(solid[1:], merge_points=True) if len(solid) > 1 else solid[0]
        before = model.assembled_mesh.n_cells
        count = joints.add_contact(
            model,
            f"{self.name}_contact",
            joints.part_nodes(model, parts),
            joints.part_nodes(model, block.parts),
            whole.extract_surface(algorithm="dataset_surface"),
            self.friction,
        )
        if not count:
            raise ValueError(f"the foundation of {self.name} does not touch the ground")
        self.contacts = list(range(before, model.assembled_mesh.n_cells))

    def _join_feet(
        self,
        model: Model,
        number: int,
        grid: Grid,
        mesh: GroundMesh,
        block: Block,
        supports: Dict[str, np.ndarray],
    ) -> None:
        """Tie every column foot to the brick it stands in.

        Args:
            model: Assembled model.
            number: Number of this thing.
            grid: Bricks of the site.
            mesh: Mesh of the ground.
            block: Mesh parts of the ground.
            supports: Places of the feet by the name of the support.

        Raises:
            ValueError: If a foot hangs in the air or has no node.
        """
        structure = [name for name in self.parts if name not in self._pile_loads]
        nodes = joints.part_nodes(model, structure)
        solid = np.concatenate([joints.part_nodes(model, block.parts), *self._loose_nodes(model, block, number)])
        points, values = np.array(model.assembled_mesh.points), np.asarray(model.assembled_mesh.point_data["ndf"])
        solid = solid[values[solid] == 3]
        to_node, to_solid = cKDTree(points[nodes]), cKDTree(points[solid])
        finder = joints.Finder(mesh)
        mine = [k for k, kind in enumerate(grid.kinds, 1) if kind.owner == number]
        rest = [k for k, kind in enumerate(grid.kinds, 1) if not kind.slides]
        founded = {name for names, _ in self.plans for name in names}
        found: Dict[int, List[Tuple[int, np.ndarray]]] = {}
        for name, places in supports.items():
            for place in places:
                away, k = to_node.query(place)
                if away > 1e-2:
                    raise ValueError(f"{self.name} has no node at its support {name}, at {place.round(2).tolist()}")
                corners, up = finder.seat(place, self.tolerance, mine if name in founded else rest)
                if corners is None:
                    raise ValueError(
                        f"the support {name} of {self.name} at {place.round(2).tolist()} is farther than "
                        f"{self.tolerance:g} m from the ground or its foundation"
                    )
                foot = int(nodes[k])
                points[foot, 2] = place[2] + up
                around = solid[to_solid.query(mesh.points[corners])[1]]
                found.setdefault(int(values[foot]), []).append((foot, around))
        model.assembled_mesh.points = points
        for ndf, ties in found.items():
            feet, corners = np.array([foot for foot, _ in ties]), np.array([around for _, around in ties])
            joints.tie_points(model, f"{self.name}_feet_{ndf}", feet, corners, turning=ndf >= 6)

    @staticmethod
    def _loose_nodes(model: Model, block: Block, number: int) -> List[np.ndarray]:
        """Return the nodes of this thing's foundation if it is loose.

        Args:
            model: Assembled model.
            block: Mesh parts of the ground.
            number: Number of this thing.

        Returns:
            List with one array, or an empty list.
        """
        return [joints.part_nodes(model, block.loose[number])] if number in block.loose else []

    # ----------------------------------------------------------------- weight

    def weights(self, model: Model) -> List[Any]:
        """Return load patterns with the weight of the structure and its piles.

        Args:
            model: Assembled model.

        Returns:
            Load patterns.
        """
        out = []
        if callable(getattr(self.thing, "create_gravity_pattern", None)):
            with joints.OwnView(model, self._rotation, self._shift):
                out.append(self.thing.create_gravity_pattern(model, g=GRAVITY))
        elif callable(getattr(self.thing, "create_dead_load", None)):
            out.append(self.thing.create_dead_load(model))
        if not isinstance(self.thing, Body):  # the parts whose weight the structure does not know
            structure = [name for name in (self._extra if out else self.parts) if name not in self._pile_loads]
            loads = joints.mass_of(model, structure) * GRAVITY
            if loads.any():
                out.append(joints.weight_pattern(model, loads))
        if self._pile_loads:
            loads = np.zeros(model.assembled_mesh.n_points)
            for name, weight in self._pile_loads.items():
                nodes = joints.part_nodes(model, [name])
                loads[nodes] += weight
                height = np.asarray(model.assembled_mesh.points)[nodes, 2]
                loads[nodes[[height.argmin(), height.argmax()]]] -= 0.5 * weight
            out.append(joints.weight_pattern(model, loads))
        return out


__all__ = ["Placed"]

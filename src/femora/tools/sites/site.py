# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""A site: a box of ground with everything that stands on it."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pyvista as pv

from femora.tools.sites._block import Block, as_rock
from femora.tools.sites._grid import Grid, plan_grid
from femora.tools.sites._mesh import GroundMesh
from femora.tools.sites._own_mesh import OwnMesh
from femora.tools.sites._placed import Placed
from femora.tools.sites.bricks import BrickSize
from femora.tools.sites.edges import Edges
from femora.tools.sites.foundations import Foundation
from femora.tools.sites.ground import GroundRule, HeightMap, HeightRule, Layers, to_utm
from femora.tools.sites.materials import Rock
from femora.tools.sites.shapes import Body

if TYPE_CHECKING:
    from femora.core.model import Model

_FORCES = {"kN": 1000.0, "N": 1.0}  # newtons in the unit of force of a model


class Site:
    """A box of ground, cut out of the earth, with what stands on it.

    A site needs a size, a depth, and what the ground is made of. Structures,
    foundations and tunnels come in with ``add``. ``build`` puts everything
    into a Femora model, and ``shake`` sends an earthquake into it.

    The software makes the ground of bricks. It puts edges of bricks along
    everything that was added, moves the top of the bricks to the real
    surface, and puts layers around the ground that swallow the waves.

    Note:
        - x and y are counted in m from the middle of the site, and z points
          up. The height 0 is the zero of ``surface`` and ``bottom``.
        - ``Rock``, ``Soil`` and all sizes are in m, kg, N and s. ``units``
          says which unit of force the model has: with kN, masses are in
          tonnes. A Femora material keeps the units it was made in.

    Attributes:
        size: Length along x and along y.
        center: Latitude and longitude of the middle, or None.
        heading: Compass direction of x in degrees.
        fmax: Fastest wave that the ground carries, in Hz.
        lead: Seconds from the start of the shaking to the start of the
            motion that was given to ``shake``.
        recorders: Recorders that ``shake`` made, by the name of the
            structure, and ``"ground"`` for the surface.
        placed: Everything that was added.
        newtons: Newtons in the model's unit of force.
        named_rocks: Wave speeds, density and damping of every material.

    Example:
        ```python
        from femora import Model
        from femora.tools.sites import CONCRETE, Body, Box, Layers, Rock, Site, Soil

        site = Site(
            size=(80, 80),
            bottom=-24,
            ground=Layers([(8, "clay"), (0, "rock")]),
            materials={"clay": Soil(vs=200, density=1900), "rock": Rock(vs=800, density=2200)},
            fmax=2.5,
        )
        site.add(Body(Box(x=(-6, 6), y=(-6, 6), z=(-4, 2)), CONCRETE, name="block"))
        model = Model()
        site.build(model)
        print(model.assembled_mesh.n_cells > 0)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "from_mesh", "add", "build", "shake", "view", "mesh", "height", "wave_points"],
    }

    def __init__(
        self,
        size: Tuple[float, float],
        bottom: float,
        ground: GroundRule,
        materials: Mapping[str, Any],
        surface: Union[float, HeightMap, HeightRule] = 0.0,
        smooth_surface: bool = True,
        center: Optional[Tuple[float, float]] = None,
        heading: float = 90.0,
        brick_size: Union[None, float, BrickSize] = None,
        fmax: float = 5.0,
        edges: Optional[Edges] = None,
        crust: Any = None,
        *,
        units: str = "kN",
        name: str = "site",
    ) -> None:
        """Describe the ground.

        Args:
            size: Length along x and along y in m.
            bottom: Height of the lowest bricks in m, with the same zero as
                the surface.
            ground: Which material is where: ``Layers``, or a function that
                gets x, y and z of many places and returns the name of the
                material at each.
            materials: For each name in ``ground``, a ``Rock``, a ``Soil`` or
                a Femora material.
            surface: Height of the ground in m: one number, a ``HeightMap``,
                or a function of x and y.
            smooth_surface: Whether the top bricks are cut along the real
                surface. False leaves steps like those of stairs.
            center: Latitude and longitude of the middle of the site.
            heading: Compass direction of the x axis in degrees. y is 90
                degrees to the left of it.
            brick_size: Nothing for the software's choice, one number for all
                bricks in m, or ``BrickSize``.
            fmax: Fastest wave that the ground must carry in Hz. It sets the
                size of the bricks if you do not, and faster waves are taken
                out of the motion.
            edges: What happens at the sides and the bottom. None takes
                absorbing layers.
            crust: Rock between the fault and this site, for waves that are
                computed for the whole site. None takes the one given there.
            units: Unit of force of the model, ``"kN"`` or ``"N"``.
            name: Start of the names of all parts.

        Raises:
            ValueError: If a value makes no sense.
        """
        self.size = (float(size[0]), float(size[1]))
        self.bottom, self.fmax = float(bottom), float(fmax)
        if min(self.size) <= 0.0 or self.fmax <= 0.0:
            raise ValueError("size and fmax must be positive")
        if units not in _FORCES:
            raise ValueError("units must be 'kN' or 'N'")
        self.ground, self.materials = ground, dict(materials)
        self.surface, self.smooth_surface = surface, bool(smooth_surface)
        self.center = None if center is None else (float(center[0]), float(center[1]))
        self.heading = float(heading) % 360.0
        self.brick_size, self.edges, self.crust = BrickSize.of(brick_size), edges or Edges(), crust
        self.units, self.name, self.lead = units, str(name), 0.0
        self.recorders: Dict[str, Any] = {}
        self.newtons = _FORCES[units]
        self.named_rocks = {str(key): self.as_rock(material) for key, material in self.materials.items()}
        self.materials = {str(key): material for key, material in self.materials.items()}
        if not self.named_rocks:
            raise ValueError("materials is empty")
        if isinstance(ground, Layers):
            missing = {key for _, key in ground.layers} - set(self.named_rocks)
            if missing:
                raise ValueError(f"materials has no {', '.join(sorted(missing))}")
        self._real = self._surface_rule()
        self._own: Optional[OwnMesh] = None
        self.placed: List[Placed] = []
        self._plan: Optional[Grid] = None
        self._mesh: Optional[GroundMesh] = None
        self._block: Optional[Block] = None

    @classmethod
    def from_mesh(
        cls,
        mesh: Any,
        materials: Mapping[str, Any],
        center: Optional[Tuple[float, float]] = None,
        heading: float = 90.0,
        fmax: float = 5.0,
        edges: Optional[Edges] = None,
        crust: Any = None,
        *,
        units: str = "kN",
        name: str = "site",
    ) -> Site:
        """Make a site from your own mesh, for shapes that straight rows of bricks cannot make.

        The inside may have any shape, with holes and tunnels. The outermost
        row of cells, at the four sides and at the bottom, must be straight
        bricks, because the wave comes in there and the absorbing layers stand
        against them. The ground at the sides must be flat, or change along x
        or along y only.

        Note:
            - Solid foundations have to be in the mesh, with a material of
              their own. Structures stand on it with their feet.
            - The site gets as many absorbing layers as ``edges`` says, but no
              strip: the mesh brings it.

        Args:
            mesh: PyVista mesh, or anything that PyVista can wrap, with bricks
                of 8 nodes and tetrahedra of 4 nodes. Its cell data
                ``material`` holds the name of the material of every cell.
                Lengths are in m and z goes up. The middle of the mesh becomes
                x = 0 and y = 0.
            materials: For each name, a ``Rock``, a ``Soil`` or a Femora
                material.
            center: Latitude and longitude of the middle of the mesh.
            heading: Compass direction of the x axis in degrees.
            fmax: Fastest wave that the ground must carry in Hz.
            edges: What happens at the sides and the bottom. None takes
                absorbing layers.
            crust: Rock between the fault and this site.
            units: Unit of force of the model, ``"kN"`` or ``"N"``.
            name: Start of the names of all parts.

        Returns:
            Site, used like every other one.

        Raises:
            ValueError: If the mesh does not fit these rules.

        Example:
            ```python
            import pyvista as pv

            from femora.tools.sites import Rock, Site

            box = pv.ImageData(dimensions=(21, 21, 9), spacing=(5, 5, 5), origin=(0, 0, -40))
            box = box.cast_to_unstructured_grid()
            box.cell_data["material"] = ["rock"] * box.n_cells
            site = Site.from_mesh(box, {"rock": Rock(vs=800, density=2200)})
            print(site.size, site.bottom)
            ```
        """
        own = OwnMesh(mesh, [str(key) for key in materials])
        site = Site(
            own.size,
            own.bottom,
            own.names_at,
            materials,
            surface=own.height,
            center=center,
            heading=heading,
            fmax=fmax,
            edges=edges,
            crust=crust,
            units=units,
            name=name,
        )
        site._own = own
        return site

    def _surface_rule(self) -> HeightRule:
        """Return the height of the real ground as a function of x and y.

        Returns:
            Function that takes and returns arrays.
        """
        surface = self.surface
        if isinstance(surface, HeightMap):
            return surface.placed(self.center, self.heading)
        if callable(surface):
            rule = surface
            return lambda x, y: np.broadcast_to(np.asarray(rule(x, y), dtype=float), np.shape(x))
        level = float(surface)
        return lambda x, y: np.full(np.shape(x), level)

    def height(self, x: Any, y: Any) -> np.ndarray:
        """Return the height of the real ground.

        Args:
            x: Places along x in m.
            y: Places along y in m.

        Returns:
            Heights in m.
        """
        x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        return np.asarray(self._real(x, y), dtype=float)

    @property
    def rocks(self) -> List[Rock]:
        """Wave speeds, density and damping of the materials, in the order of ``materials``."""
        return list(self.named_rocks.values())

    def as_rock(self, material: Any) -> Rock:
        """Return the wave speeds, density and damping of a material.

        Args:
            material: ``Rock``, ``Soil`` or a Femora material.

        Returns:
            Rock with the same speeds.
        """
        return as_rock(material, self.newtons)

    def numbers(self, x: np.ndarray, y: np.ndarray, z: np.ndarray, top: np.ndarray) -> np.ndarray:
        """Return which material of ``materials`` lies at many places.

        Args:
            x: Places along x.
            y: Places along y.
            z: Heights.
            top: Height of the ground above each place. A place above the
                ground gets the material at the surface.

        Returns:
            Numbers from 1, in the shape of ``z``.

        Raises:
            ValueError: If the rule gives a name that ``materials`` lacks.
        """
        x, y, z, top = np.broadcast_arrays(x, y, z, top)
        if isinstance(self.ground, Layers):
            found = self.ground.names(x, y, z, top)
        else:
            found = np.broadcast_to(np.asarray(self.ground(x, y, np.minimum(z, top - 0.01))), z.shape)
        names, which = np.unique(found, return_inverse=True)
        known = {name: k for k, name in enumerate(self.named_rocks, 1)}
        missing = [str(name) for name in names if str(name) not in known]
        if missing:
            raise ValueError(f"materials has no {', '.join(missing)}")
        return np.array([known[str(name)] for name in names], dtype=np.int32)[which.reshape(z.shape)]

    def on_map(self, location: Sequence[float], compass: float) -> Tuple[Tuple[float, float], float]:
        """Return where a place on the earth lies in the site.

        Args:
            location: Latitude and longitude.
            compass: Compass direction in degrees.

        Returns:
            The place as x and y, and the angle from the site's x axis to the
            direction, in degrees against the clock.

        Raises:
            ValueError: If the site has no place on the earth.
        """
        if self.center is None:
            raise ValueError("the site needs its center, as latitude and longitude")
        latitude, longitude = self.center
        zone = int((longitude + 180.0) // 6.0) + 1
        middle = np.array(to_utm(latitude, longitude, zone))
        ahead = np.array(to_utm(latitude + 1e-4, longitude, zone)) - middle
        scale = float(np.linalg.norm(ahead)) / HeightMap.meters_north(latitude, 1e-4)
        away = (np.array(to_utm(location[0], location[1], zone)) - middle) / scale
        angle = math.atan2(ahead[0], ahead[1]) + math.radians(self.heading)
        x = float(away @ (math.sin(angle), math.cos(angle)))
        y = float(away @ (-math.cos(angle), math.sin(angle)))
        turn = (self.heading - float(compass) + 180.0) % 360.0 - 180.0
        return (round(x, 2), round(y, 2)), 0.0 if abs(turn) < 0.05 else turn

    # ------------------------------------------------------ what stands on it

    def add(
        self,
        thing: Any,
        at: Optional[Tuple[float, float]] = None,
        turn: float = 0.0,
        foundation: Union[None, Foundation, Mapping[str, Foundation]] = None,
        joined: str = "tied",
        friction: float = 0.6,
        tolerance: float = 0.5,
        damping: Optional[float] = 0.02,
        name: Optional[str] = None,
    ) -> Placed:
        """Put a structure, a foundation or a tunnel on or in the ground.

        Thick things, such as slabs, footings, piers and basements, become
        bricks that take the place of the ground. Piles become beams that are
        tied to the bricks around them. A column foot without a foundation is
        tied to the brick it stands in.

        A structure of your own needs a ``build(model)`` function that creates
        its mesh parts, and ``supports``: a dictionary with a name and the
        places of shape ``[N, 3]`` of every support. A structure that hangs
        softly, such as a suspension bridge, can ask for a better balance of
        its weight before the shaking with ``rest_tolerance`` (see
        ``model.analysis.gravity``).

        Args:
            thing: Structure or ``Body``.
            at: Place of its middle as x and y in m. The structure is then
                put on the foundation or on the ground. None leaves it where
                it says itself.
            turn: Turn in degrees, seen from above and against the clock.
            foundation: ``Mat``, ``Footings`` or ``Piles``, or a dictionary
                with one for each support name. None takes the one that the
                structure brings.
            joined: ``"tied"`` if the foundation and the soil move together,
                ``"contact"`` if it can slide and lift off.
            friction: Only for contact: the largest sideways force as a share
                of the force that presses the two together.
            tolerance: How far a support may be from the ground or the
                foundation in m. Its foot is moved over this distance.
            damping: Damping ratio of the structure's beams, plates and piles.
                Parts that have damping already keep it. None adds none.
            name: Name for messages and results.

        Returns:
            What was added.

        Raises:
            ValueError: If the site is already built, or a value makes no
                sense.
            TypeError: If the thing cannot be built.
        """
        if self._block is not None:
            raise ValueError("The site is already built; add everything before build")
        if joined not in ("tied", "contact"):
            raise ValueError("joined must be 'tied' or 'contact'")
        if not isinstance(thing, Body) and not callable(getattr(thing, "build", None)):
            raise TypeError("a structure needs a build(model) function")
        base = str(name or getattr(thing, "name", None) or getattr(thing, "name_prefix", None) or type(thing).__name__)
        own, number = base, 2
        while own in {placed.name for placed in self.placed}:
            own, number = f"{base}_{number}", number + 1
        if foundation is None:
            foundation = getattr(thing, "foundation", None)
        placed = Placed(thing, own, at, turn, foundation, joined, friction, tolerance, damping)
        if isinstance(foundation, Mapping):
            unknown = set(map(str, foundation)) - set(placed.supports())
            if unknown:
                raise ValueError(f"{own} has no support named {', '.join(sorted(unknown))}")
        self.placed.append(placed)
        self._plan = self._mesh = None
        return placed

    # ------------------------------------------------------------------ build

    def grid(self) -> Grid:
        """Return the bricks of the site, planned once.

        Returns:
            Bricks.
        """
        if self._plan is None:
            for placed in self.placed:
                placed.settle(self)
            self._plan = plan_grid(self) if self._own is None else self._own.grid(self)
        return self._plan

    def _ground_mesh(self) -> GroundMesh:
        """Return the mesh of the ground, made once.

        Returns:
            Bricks and tetrahedra.
        """
        if self._mesh is None:
            grid = self.grid()
            self._mesh = grid.mesh() if self._own is None else self._own.mesh(grid.kinds)
        return self._mesh

    def mesh(self) -> pv.UnstructuredGrid:
        """Return the ground and the foundations as a PyVista mesh.

        Returns:
            Mesh with the array ``material``, whose numbers count the names in
            its field data ``names``.
        """
        ground, grid = self._ground_mesh(), self.grid()
        cells = {pv.CellType.HEXAHEDRON: ground.bricks}
        if len(ground.tetrahedra):
            cells[pv.CellType.TETRA] = ground.tetrahedra
        out = pv.UnstructuredGrid(cells, ground.points)
        out.cell_data["material"] = np.concatenate([ground.brick_kind, ground.tetrahedron_kind])
        out.field_data["names"] = [kind.name for kind in grid.kinds]
        return out

    def view(self, **options: Any) -> None:
        """Show the ground, the foundations and the structures in 3D.

        Args:
            **options: Options of the PyVista plotter, such as
                ``off_screen=True``.
        """
        plotter = pv.Plotter(**options)
        ground = self.mesh()
        names = [str(name) for name in ground.field_data["names"]]
        plotter.add_mesh(
            ground,
            scalars="material",
            cmap=_GROUND_COLORS[: len(names)] if len(names) <= len(_GROUND_COLORS) else "tab20",
            clim=(0.5, len(names) + 0.5),
            n_colors=len(names),
            annotations={k: name for k, name in enumerate(names, 1)},
            show_edges=True,
        )
        for placed in self.placed:
            for part in placed.meshes(self):
                plotter.add_mesh(part, color="#c0362c", line_width=4)
        plotter.show()

    def build(self, model: Model) -> None:
        """Put the ground, everything on it and all joints into a model.

        This also assembles the model. Add what belongs to it but not to the
        site, such as recorders, afterwards.

        Args:
            model: Femora model.

        Raises:
            ValueError: If the site is already built, or something does not
                fit together.
        """
        if self._block is not None:
            raise ValueError("The site is already built; create another one for another model")
        grid, ground = self.grid(), self._ground_mesh()
        block = Block(model, self.name, grid.kinds, self.newtons, self.fmax)
        block.add_ground(ground, grid.outermost(ground) if self.edges.kind == "absorbing" else None)
        if self.edges.kind == "absorbing":
            block.add_layers(grid.edge(self.edges.layers))
        whole = [name for name in block.parts if not name.endswith("_surface") and "_surface_x" not in name]
        for placed in self.placed:
            placed.build(model, self, grid, whole)
        sections = model.assembler
        sections.create_section(meshparts=block.parts + block.layers, num_partitions=1)
        for parts in block.loose.values():
            sections.create_section(meshparts=parts, num_partitions=1, merge_in_final=False)
        for placed in self.placed:
            if placed.parts:
                sections.create_section(meshparts=placed.parts, num_partitions=1)
        sections.assemble(merge_points=True)
        block.hold(self.edges.kind, grid.axes)
        for number, placed in enumerate(self.placed):
            placed.join(model, number, grid, ground, block, self.fmax)
        self._block = block

    def wave_points(self) -> Tuple[np.ndarray, np.ndarray, List[Tuple[float, ...]]]:
        """Return the places at the edges where a simulation has to give the motion.

        ``femora.waves.simulate`` calls this when it gets a site. Call it
        yourself to use another program.

        Returns:
            Places of shape ``[N, 3]`` as x, y and z in m, where z is zero at
            the ground and negative below, whether each place lies on the
            inner side, and the ground down to the bottom of the site as rows
            of thickness, vp, vs, density, Qp and Qs.
        """
        from femora.tools.sites._sides import wave_points

        return wave_points(self)

    def shake(
        self,
        model: Model,
        motion: Any,
        way: Optional[str] = None,
        measured_at: Tuple[float, float] = (0.0, 0.0),
        duration: Optional[float] = None,
        gravity: bool = True,
        record: Optional[float] = 0.05,
    ) -> None:
        """Put the weight of everything on, then send the earthquake into the ground.

        This adds the steps to the process of the model; ``model.run()`` runs
        them.

        Note:
            - The wave needs time to come up from the bottom. So the motion
              starts ``lead`` seconds after the start of the shaking.
            - With absorbing edges the recorded motion is that of the ground.
              With the other edges it is the motion against the bottom of the
              model.
            - The incoming wave is computed for ground that springs back.
              Where strong shaking makes soft ground give way, the site then
              moves less than the ground outside it. Keep such ground some
              distance away from what you want to study.

        Args:
            model: Model in which the site was built.
            motion: Motion of one place, computed or recorded, or the motion
                that was computed for this site.
            way: ``"from_below"``: one motion, and all waves come straight up.
                ``"all_sides"``: a motion for every point of the sides and the
                bottom. None takes what fits the motion.
            measured_at: Only from below: place of the motion as x and y in m.
                The software finds the wave from below that gives this motion
                there on top of the layers under the place.
            duration: Seconds of shaking from the start of the motion. None
                takes the length of the motion.
            gravity: Whether the weight of the structures, and of ground that
                can give way, is put on first.
            record: Seconds between two recorded pictures of the structures
                and of the surface of the ground. None records nothing.

        Raises:
            ValueError: If the site is not built in this model, or the motion
                does not fit.
        """
        from femora.tools.sites import _shake

        if self._block is None or self._block.model is not model:
            raise ValueError("build the site in this model first")
        _shake.shake(self, self._block, motion, way, measured_at, duration, gravity, record)


_GROUND_COLORS = ["#c9a26d", "#9e6c50", "#d8c7a0", "#8a8f98", "#b9bec6", "#6f7a5a", "#a8b18c", "#55606b"]

__all__ = ["Site"]

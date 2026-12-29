# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The concrete under the Golden Gate Bridge: piers, anchorages and pylons, and how the steel stands on them."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Sequence

import numpy as np
import pyvista as pv
from matplotlib.path import Path
from scipy.spatial import cKDTree

from femora.tools.sites import _joints as joints
from femora.tools.sites.foundations import Foundation, FoundationPlan, Frame
from femora.tools.sites.materials import CONCRETE, Solid
from femora.tools.sites.shapes import Body, Box, Shape

if TYPE_CHECKING:
    from femora.core.model import Model
    from femora.tools.sites._mesh import GroundMesh

FT = 0.3048
SOUTH_TOWER, NORTH_TOWER, SOUTH_PYLON, NORTH_PYLON = 343.02, 1623.18, 0.0, 1966.21  # stations in m
CABLE = 13.716  # half the distance between the cables
WALL = (4.572, 5.182)  # half distances between the middles of a pylon shaft's walls, along and across the bridge
LINKS, SHAFT_TOP, PYLON_TOP = 49.67, 57.0, 73.0  # slab under the links, first stage of a shaft (187 ft), top (Plate I)
FOOTINGS = {SOUTH_PYLON: -6.1, NORTH_PYLON: 33.0}  # lower face, near the pits of Plate I and 5 m in the ground at least
FOOTING = 5.0  # thickness, assumed
PIER_TOP = 44.0 * FT
PIER = Solid(E=25.0e9, density=2323.0, poisson=0.20, damping=CONCRETE.damping)  # cores above 4,000 psi; 145 lb/ft3
# outline of an anchorage: station and elevation in feet
ANCHORAGE = [(472.5, 52), (531, 52), (531, 91), (602.5, 91), (602.5, 52), (621, 52), (621, 17)] + [
    (601.5, -18),
    (594, -26),
    (582.7, -26),
    (573.5, -35),
    (481.5, -35),
    (442, 15),
    (472.5, 20),
]
NORTH_LIFT = 116.0 * FT  # the north anchorage stands this much higher than the south one


def _well(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Return where the hollow middle of the south pier is, all in feet.

    Args:
        x: Distances from the middle along the bridge.
        y: Distances across.
        z: Elevations.

    Returns:
        True inside.
    """
    return (x <= 18.0) & (y <= 23.0) & (z > -45.0) & (z < 32.0)


def _south_pier(points: np.ndarray) -> np.ndarray:
    """Return which places lie in the pier of the south tower or in its fender.

    Args:
        points: Stations, distances across and elevations in m.

    Returns:
        True inside.
    """
    x, y, z = np.abs(points[:, 0] - SOUTH_TOWER) / FT, np.abs(points[:, 1]) / FT, points[:, 2] / FT

    def half(width: np.ndarray, length: np.ndarray) -> np.ndarray:
        """Return the half width of a rounded outline at every y.

        Args:
            width: Half width in the middle.
            length: Half length.

        Returns:
            Half widths, 0 beyond the ends.
        """
        nose = np.clip((y - 48.0) / (length - 48.0), 0.0, 1.0)
        return np.where(y <= 48.0, width, width * (1.0 - nose**2.67)) * (y <= length)

    wall = np.interp(z, [-35.0, -18.0, 4.0, 15.0], [27.5, 27.5, 11.5, 10.0])
    outer, inner = x <= half(77.5, 149.7), x <= half(77.5 - wall, 149.7 - wall)
    shaft = (x <= np.interp(z, [-35.0, 0.0, 44.0], [45.0, 36.0, 32.5])) & (
        y <= np.interp(z, [-35.0, 0.0, 44.0], [92.5, 73.0, 67.0])
    )
    well = _well(x, y, z)
    base = (z <= -35.0) & outer & ~well
    fender = (z > -35.0) & (z <= 15.0) & outer & ~inner
    return base | fender | ((z > -35.0) & shaft & ~well)


def _anchorage(mirrored: bool) -> Shape:
    """Return the two blocks of an anchorage.

    Args:
        mirrored: Whether it is the north one, which is assumed to be the
            south one mirrored, on its reported elevation.

    Returns:
        Shape in the bridge's coordinates.
    """
    outline = Path(ANCHORAGE)

    def station(x: np.ndarray) -> np.ndarray:
        """Return the place on the drawing of the south anchorage.

        Args:
            x: Stations in m.

        Returns:
            Stations of the drawing in feet.
        """
        south = -177.7 - (x - 2031.74) if mirrored else x
        return -south / FT - 109.48

    lift = NORTH_LIFT if mirrored else 0.0

    def contains(points: np.ndarray) -> np.ndarray:
        """Return which places lie in the blocks.

        Args:
            points: Stations, distances across and elevations in m.

        Returns:
            True inside.
        """
        inside = np.abs(np.abs(points[:, 1]) / FT - 45.0) <= 30.0
        return inside & outline.contains_points(np.c_[station(points[:, 0]), (points[:, 2] - lift) / FT])

    ends = [-(442.0 + 109.48) * FT, -(621.0 + 109.48) * FT]
    ends = sorted(1854.04 - x if mirrored else x for x in ends)
    heights = (-35.0 * FT + lift, 91.0 * FT + lift)
    sides = tuple(side * FT for side in (-75.0, -15.0, 15.0, 75.0))
    return Shape(contains, (tuple(ends), (sides[0], sides[-1]), heights), (tuple(ends), sides, (heights[0],)))


def _faces(lines: Sequence[np.ndarray], level: float) -> List[List[tuple]]:
    """Return a flat plate as quads.

    Args:
        lines: Places along and across the bridge.
        level: Elevation.

    Returns:
        Corners of every quad.
    """
    xs, ys = lines
    return [
        [(p, r, level), (q, r, level), (q, s, level), (p, s, level)]
        for p, q in zip(xs, xs[1:])
        for r, s in zip(ys, ys[1:])
    ]


def _walls(xs: np.ndarray, ys: np.ndarray, zs: np.ndarray) -> List[List[tuple]]:
    """Return the four walls of a shaft as quads.

    Args:
        xs: Places along the bridge.
        ys: Places across.
        zs: Elevations.

    Returns:
        Corners of every quad.
    """
    out = []
    for a, b in zip(zs, zs[1:]):
        for y in (ys[0], ys[-1]):
            out += [[(p, y, a), (q, y, a), (q, y, b), (p, y, b)] for p, q in zip(xs, xs[1:])]
        for x in (xs[0], xs[-1]):
            out += [[(x, p, a), (x, q, a), (x, q, b), (x, p, b)] for p, q in zip(ys, ys[1:])]
    return out


class GoldenGateFoundation(Foundation):
    """The piers, anchorages and pylons of the Golden Gate Bridge.

    The piers and the anchorages are solid concrete in the ground. The pylons
    are hollow shafts of concrete walls on footings, which hold the ends of
    the deck and the links.

    Note:
        - Sizes: Report of the Chief Engineer (1937), Plates I to III and pages
          85 to 133.
        - Assumed: the north anchorage is the south one mirrored on its
          reported elevation; the thickness of the pylon footings; walls of
          two feet.
        - The bridge must stand along the x or the y axis of the site.

    Example:
        ```python
        from femora.tools.bridges import GoldenGateBridge

        plan = GoldenGateBridge().foundation.plan(None, 0.0)
        print(sorted({body.name for body in plan.bodies}))
        ```
    """

    own_place = True

    def plan(self, supports: np.ndarray, ground: float) -> FoundationPlan:
        """Return the concrete in the ground.

        Args:
            supports: Not used: the drawings say where everything stands.
            ground: Not used.

        Returns:
            Solid parts and hollow shafts, in the bridge's coordinates.
        """
        across = [side * (CABLE + k * WALL[1]) for side in (-1.0, 1.0) for k in (-1.0, 0.0, 1.0)]
        end, width = 149.7 * FT, 77.5 * FT
        south = Shape(
            _south_pier,
            ((SOUTH_TOWER - width, SOUTH_TOWER + width), (-end, end), (-100.0 * FT, PIER_TOP)),
            (
                (SOUTH_TOWER - width, SOUTH_TOWER, SOUTH_TOWER + width),
                (-end, *across, end),
                (-100.0 * FT, -35.0 * FT, 15.0 * FT, PIER_TOP),
            ),
        )
        bodies = [Body(south, PIER, "south_pier")]
        for along, side, low, high in ((40.0, 80.0, -20.0, -10.0), (33.5, 70.0, -10.0, 44.0)):
            x, y = (NORTH_TOWER - along * FT, NORTH_TOWER + along * FT), (-side * FT, side * FT)
            lines = ((x[0], NORTH_TOWER, x[1]) if low == -20.0 else (NORTH_TOWER,), across, (low * FT, high * FT))
            solid = Shape(lambda points: np.ones(len(points), dtype=bool), (x, y, (low * FT, high * FT)), lines)
            bodies.append(Body(solid, PIER, "north_pier"))
        bodies.append(Body(_anchorage(False), PIER, "south_anchorage"))
        bodies.append(Body(_anchorage(True), PIER, "north_anchorage"))
        for station, low in FOOTINGS.items():
            for side in (-1.0, 1.0):
                x = (station - WALL[0], station + WALL[0])
                y = (side * CABLE - WALL[1], side * CABLE + WALL[1])
                bodies.append(Body(Box(x, y, (low, low + FOOTING)), PIER, "pylon_footings"))
                bodies.append(Body(Box(x, y, (low + FOOTING, SHAFT_TOP)), None, "pylon_shafts"))
        return FoundationPlan(bodies, [], 0.0, 2.5)

    def build(self, model: Model, name: str, frame: Frame, axes: Sequence[np.ndarray], force: float) -> List[str]:
        """Create the walls of the pylons and the base plates of the towers.

        Args:
            model: Femora model.
            name: Name of the bridge.
            frame: Where it stands.
            axes: Places of the brick edges of the site.
            force: Newtons in the model's unit of force.

        Returns:
            Names of the two mesh parts.
        """
        x, y, z = frame.lines(axes)

        def between(line: np.ndarray, low: float, high: float) -> np.ndarray:
            """Return the brick edges of one stretch.

            Args:
                line: Brick edges along an axis.
                low: Start.
                high: End.

            Returns:
                Edges from start to end.
            """
            return line[(line > low - 1e-3) & (line < high + 1e-3)]

        walls = []
        for station, low in FOOTINGS.items():
            for side in (-1.0, 1.0):
                xs = between(x, station - WALL[0], station + WALL[0])
                ys = between(y, side * CABLE - WALL[1], side * CABLE + WALL[1])
                zs = np.unique(np.append(between(z, low, SHAFT_TOP), SHAFT_TOP).round(6))
                gaps = [np.linspace(a, b, max(1, round((b - a) / 2.5)) + 1) for a, b in zip(zs, zs[1:])]
                zs = np.unique(np.concatenate(gaps).round(6))
                zs[np.abs(zs - LINKS).argmin()] = LINKS
                walls += _walls(xs, ys, zs) + _faces((xs, ys), LINKS) + _faces((xs, ys), SHAFT_TOP)
                outer = ys[-2:] if side > 0.0 else ys[:2]
                walls += _walls(xs, outer, np.linspace(SHAFT_TOP, PYLON_TOP, 7)) + _faces((xs, outer), PYLON_TOP)
        plates = []
        for station in (SOUTH_TOWER, NORTH_TOWER):
            for side in (-1.0, 1.0):
                xs, ys = between(x, station - 8.4, station + 8.4), between(
                    y, side * CABLE - WALL[1], side * CABLE + WALL[1]
                )
                plates += _faces((xs, ys), PIER_TOP)
        names = [f"{name}_pylons", f"{name}_tower_feet"]
        for part, faces, thickness in zip(names, (walls, plates), (2.0 * FT, 5.0 * FT / 12.0)):
            corners = frame.to_site(np.array(faces, dtype=float).reshape(-1, 3)).round(6)
            points, local = np.unique(corners, axis=0, return_inverse=True)
            mesh = pv.UnstructuredGrid({pv.CellType.QUAD: local.reshape(-1, 4)}, points)
            section = model.section.shell.elastic_membrane_plate(
                user_name=part, E=PIER.E / force, nu=PIER.poisson, h=thickness, rho=PIER.density / force
            )
            shell = model.element.shell.four_node(ndof=6, section=section)
            model.meshpart.general.external_mesh(user_name=part, element=shell, mesh=mesh)
        return names

    def join(
        self, model: Model, thing: Any, name: str, frame: Frame, ground: GroundMesh, bricks: Sequence[str]
    ) -> bool:
        """Join the bridge to the concrete.

        Args:
            model: Assembled model.
            thing: The bridge.
            name: Its name.
            frame: Where it stands.
            ground: Bricks and tetrahedra of the site.
            bricks: Names of the mesh parts of the site.

        Returns:
            True.

        Raises:
            ValueError: If the bricks do not fit the drawings.
        """
        mesh, first = model.assembled_mesh, model.get_start_node_tag()
        points = np.asarray(mesh.points)
        solid = joints.part_nodes(model, bricks)
        tree = cKDTree(points[solid])
        walls, plates = (joints.part_nodes(model, [f"{name}_{part}"]) for part in ("pylons", "tower_feet"))
        link, equal = model.constraint.mp.rigid_link, model.constraint.mp.equal_dof

        # the towers: every leg is bolted to its plate, and the plate lies on the pier
        away, below = tree.query(points[plates])
        if away.max() > 1e-3:
            raise ValueError(f"the base plates of {name} do not lie on the piers: its bricks need an edge at their top")
        for support in ("south_tower", "north_tower"):
            for leg in thing.support_nodes(support):
                under = np.flatnonzero(np.linalg.norm(points[plates] - points[leg - first], axis=1) < 12.0)
                link("beam", leg, (plates[under] + first).tolist())
                for k in under:
                    link("bar", int(plates[k]) + first, [int(solid[below[k]]) + first])

        # the cables: their ends are cast into the anchorages; a point of a cable has nothing that resists turning
        for support in ("south_anchorage", "north_anchorage"):
            own = joints.part_nodes(model, [part for part in bricks if part.endswith(f"{name}_{support}")])
            for end in thing.support_nodes(support):
                grip = own[np.linalg.norm(points[own] - points[end - first], axis=1) < 5.5]
                if not len(grip):
                    raise ValueError(f"an end of a cable of {name} lies outside the {support}")
                link("bar", end, (grip + first).tolist())
                model.constraint.sp.fix(end, [0, 0, 0, 1, 1, 1])

        # the ends of the deck: bolted to the walls of the pylons, which also hold the pin along the bridge
        along = int(np.abs(frame.rotation[:, 0]).argmax()) + 1
        taken = []
        for support, station in (("south_pylon", SOUTH_PYLON), ("north_pylon", NORTH_PYLON)):
            pin, *ends = thing.support_nodes(support)
            for node in ends:
                k = int(np.linalg.norm(points[walls] - points[node - first], axis=1).argmin())
                taken.append(int(walls[k]))
                if walls[k] + first != node:
                    equal(node, [int(walls[k]) + first], [1, 2, 3, 4, 5, 6])
            place = frame.to_site(np.array([[station, CABLE - WALL[1], SHAFT_TOP]]))[0]
            place = place + (points[pin - first] - place) * np.eye(3)[along - 1]
            k = int(np.linalg.norm(points[walls] - place, axis=1).argmin())
            taken.append(int(walls[k]))
            equal(pin, [int(walls[k]) + first], [along])

        # the walls stand in the ground and on their footings
        finder, tied = joints.Finder(ground), []
        for node in np.setdiff1d(walls, taken):
            corners = finder.corners(points[node])
            if corners is not None:
                tied.append((node, solid[tree.query(ground.points[corners])[1]]))
        if not tied:
            raise ValueError(f"the pylons of {name} do not reach the ground")
        nodes, corners = np.array([node for node, _ in tied]), np.array([around for _, around in tied])
        joints.tie_points(model, f"{name}_pylons_in_the_ground", nodes, corners, turning=False)
        return True


__all__ = ["GoldenGateFoundation"]

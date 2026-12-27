# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Nodes, members and joints of a bridge, drawn before they become a mesh."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List, Sequence, Tuple

import numpy as np
import pyvista as pv

from femora.tools.bridges.members import BeamSection

if TYPE_CHECKING:
    from femora.components.mesh.general_meshparts import CompositeMesh
    from femora.core.element_base import Element
    from femora.core.model import Model
    from femora.core.region_base import RegionBase
    from femora.tools.bridges.bridge import Bridge


@dataclass
class Member:
    """One element of a bridge.

    Attributes:
        part: Mesh part of the element, such as ``"deck"``.
        group: Kind of member, such as ``"floor_beams"``.
        kind: ``"beam"``, ``"cable"``, ``"shell"`` or ``"stop"``.
        nodes: Indices of its nodes in the layout.
        values: What defines the element, for example its section.
        mass: Mass per unit length, or per unit area of a shell.
    """

    part: str
    group: str
    kind: str
    nodes: Tuple[int, ...]
    values: tuple
    mass: float = 0.0


@dataclass(frozen=True)
class Joint:
    """A connection between two nodes that the assembled model needs.

    Attributes:
        kind: ``"rigid"`` for a rigid arm or ``"equal"`` for equal motion.
        master: Index of the node that leads.
        slave: Index of the node that follows.
        directions: Directions of an ``"equal"`` joint.
    """

    kind: str
    master: int
    slave: int
    directions: Tuple[str, ...] = ()


class BridgeLayout:
    """Nodes, members and joints of a bridge in its own directions.

    A bridge class draws itself here with stations along the bridge, distances
    across it and elevations. Two calls of
    [node][femora.tools.bridges._layout.BridgeLayout.node] at one place return
    the same node, so members meet by position. When the drawing is complete,
    [create_parts][femora.tools.bridges._layout.BridgeLayout.create_parts]
    makes one mesh part per part of the bridge.

    Attributes:
        nodes: Station, distance across and elevation of every node.
        members: Elements in drawing order.
        joints: Connections made when the model is assembled.
        supports: Nodes and their fixed directions, by support name.
        deck_line: Nodes along the center line of the deck.
        openings: The two nodes of each expansion joint, by name, the one at
            the lower station first.
        tower_tops: Nodes at the top of each tower, by name.
    """

    def __init__(self) -> None:
        """Create an empty drawing."""
        self.nodes: List[Tuple[float, float, float]] = []
        self.members: List[Member] = []
        self.joints: List[Joint] = []
        self.supports: Dict[str, List[Tuple[int, Tuple[str, ...]]]] = {}
        self.deck_line: List[int] = []
        self.openings: Dict[str, Tuple[int, int]] = {}
        self.tower_tops: Dict[str, List[int]] = {}
        self._index: Dict[Tuple[int, int, int], int] = {}

    def node(self, station: float, across: float, elevation: float, *, new: bool = False) -> int:
        """Return the node at a place, and create it when there is none.

        Args:
            station: Distance along the bridge.
            across: Distance from the center line.
            elevation: Height.
            new: Whether the place must be empty, for a node that shall not
                join what is already drawn there.

        Returns:
            Index of the node.

        Raises:
            ValueError: If ``new`` is set and the place is taken.
        """
        place = (float(station), float(across), float(elevation))
        key = tuple(round(value * 1.0e4) for value in place)
        if new and key in self._index:
            raise ValueError(
                f"Two parts of the bridge meet at station {station:g}, {across:g} across, elevation {elevation:g}: "
                "move one of them"
            )
        if key not in self._index:
            self._index[key] = len(self.nodes)
            self.nodes.append(place)
        return self._index[key]

    def length(self, i: int, j: int) -> float:
        """Return the distance between two nodes.

        Args:
            i: Index of the first node.
            j: Index of the second node.

        Returns:
            Distance.
        """
        return float(np.linalg.norm(np.subtract(self.nodes[j], self.nodes[i])))

    def beam(
        self, part: str, group: str, section: BeamSection, mass: float, nodes: Sequence[int], *, p_delta: bool = False
    ) -> None:
        """Draw a beam through a row of nodes, one element between each two.

        Args:
            part: Mesh part of the beam.
            group: Kind of member.
            section: Cross section.
            mass: Mass per unit length.
            nodes: Indices of the nodes, in order.
            p_delta: Whether the axial force acts on the displaced beam.
        """
        for i, j in zip(nodes[:-1], nodes[1:]):
            self.members.append(Member(part, group, "beam", (i, j), (section, bool(p_delta)), mass))

    def cable(
        self,
        part: str,
        group: str,
        stiffness: float,
        mass: float,
        nodes: Tuple[int, int],
        *,
        tension: float = 0.0,
        compression: bool = False,
    ) -> None:
        """Draw one straight piece of cable, or a pinned bar.

        Args:
            part: Mesh part of the piece.
            group: Kind of member.
            stiffness: Axial stiffness ``EA`` of the unstressed piece.
            mass: Mass per unit length.
            nodes: Indices of its two nodes.
            tension: Force in the drawn geometry.
            compression: ``True`` for a bar that carries compression too.
        """
        values = (float(stiffness), float(f"{tension:.9g}"), bool(compression))
        self.members.append(Member(part, group, "cable", tuple(nodes), values, mass))

    def shell(
        self, part: str, group: str, plate: Tuple[float, float, float], mass: float, nodes: Tuple[int, int, int, int]
    ) -> None:
        """Draw one four-node plate.

        Args:
            part: Mesh part of the plate.
            group: Kind of member.
            plate: Young's modulus, Poisson's ratio and thickness.
            mass: Mass per unit area.
            nodes: Indices of its corners, in order around the plate.
        """
        self.members.append(Member(part, group, "shell", tuple(nodes), tuple(plate), mass))

    def stop(self, part: str, group: str, nodes: Tuple[int, int], direction: float, gap: float) -> None:
        """Draw a gap along the bridge that carries force once it has closed.

        Args:
            part: Mesh part of the stop.
            group: Kind of member.
            nodes: Indices of the node that moves and of the one it meets.
            direction: ``1.0`` when the first node closes the gap by moving
                toward higher stations, ``-1.0`` for lower stations.
            gap: Width of the gap.
        """
        self.members.append(Member(part, group, "stop", tuple(nodes), (float(direction), float(gap))))

    def rigid_arm(self, master: int, slave: int) -> None:
        """Let a node follow another one as if a rigid arm joined them.

        Args:
            master: Index of the node that leads.
            slave: Index of the node that follows.
        """
        if master != slave:
            self.joints.append(Joint("rigid", master, slave))

    def tie(self, master: int, slave: int, *directions: str) -> None:
        """Give two nodes the same motion in some directions.

        Args:
            master: Index of the node that leads.
            slave: Index of the node that follows.
            *directions: ``"longitudinal"``, ``"transverse"`` or ``"vertical"``.
        """
        self.joints.append(Joint("equal", master, slave, directions))

    def support(self, name: str, node: int, *directions: str) -> None:
        """Mark a node as part of a support.

        Args:
            name: Name of the support.
            node: Index of the node.
            *directions: Directions that
                [fix_supports][femora.tools.bridges.bridge.Bridge.fix_supports]
                holds, or ``"roll"`` for the rotation about the bridge's axis.
                Without any, every displacement and rotation.
        """
        self.supports.setdefault(name, []).append((node, directions))

    def scale_mass(self, groups: Sequence[str], total: float, start: float, end: float) -> float:
        """Multiply the masses of some members so that they add up to a total.

        Args:
            groups: Kinds of member to change.
            total: Mass that they shall have together.
            start: Only members whose middle lies above this station.
            end: Only members whose middle lies below this station.

        Returns:
            The multiplier.

        Raises:
            ValueError: If no such member has mass.
        """
        chosen = [m for m in self.members if m.group in groups and start <= self._middle(m) <= end]
        present = sum(self.member_mass(member) for member in chosen)
        if present <= 0.0:
            raise ValueError(f"No member of {', '.join(groups)} has mass between stations {start} and {end}")
        for member in chosen:
            member.mass *= total / present
        return total / present

    def _middle(self, member: Member) -> float:
        """Return the station of a member's middle.

        Args:
            member: Element of the layout.

        Returns:
            Mean station of its nodes.
        """
        return sum(self.nodes[node][0] for node in member.nodes) / len(member.nodes)

    def member_mass(self, member: Member) -> float:
        """Return the mass of one element.

        Args:
            member: Element of the layout.

        Returns:
            Mass per unit length or area times the element's size.
        """
        if member.kind == "shell":
            corners = np.array([self.nodes[node] for node in member.nodes])
            area = 0.5 * np.linalg.norm(np.cross(corners[2] - corners[0], corners[3] - corners[1]))
            return member.mass * float(area)
        return member.mass * self.length(*member.nodes)

    def nodal_masses(self) -> np.ndarray:
        """Return the mass that the elements bring to each node.

        Returns:
            One mass per node.
        """
        masses = np.zeros(len(self.nodes))
        for member in self.members:
            np.add.at(masses, list(member.nodes), self.member_mass(member) / len(member.nodes))
        return masses

    def loose_rotations(self) -> List[int]:
        """Return the nodes that nothing keeps from rotating.

        Nodes that only cables, pinned bars and stops meet have no stiffness
        against rotation.

        Returns:
            Indices of those nodes, without the ones that a rigid arm moves or
            a support holds.
        """
        stiff = {node for member in self.members if member.kind in ("beam", "shell") for node in member.nodes}
        held = {joint.slave for joint in self.joints if joint.kind == "rigid"}
        held |= {node for nodes in self.supports.values() for node, directions in nodes if not directions}
        used = {node for member in self.members for node in member.nodes}
        return sorted(used - stiff - held)

    def create_parts(self, bridge: Bridge, model: Model, region: RegionBase) -> Dict[str, CompositeMesh]:
        """Make the mesh parts of the bridge in a model.

        Args:
            bridge: Bridge that owns the drawing.
            model: Femora model to add the parts to.
            region: Region of every part.

        Returns:
            One mesh part per part name.
        """
        points = bridge.to_global(np.array(self.nodes))
        definitions: Dict[tuple, Element] = {}
        sections: Dict[tuple, object] = {}
        cells: Dict[str, List[Tuple[Tuple[int, ...], int]]] = defaultdict(list)
        for member in self.members:
            direction = np.subtract(self.nodes[member.nodes[1]], self.nodes[member.nodes[0]])
            upright = abs(direction[2]) > 0.999 * np.linalg.norm(direction)
            mass = float(f"{member.mass:.9g}")
            key = (member.kind, member.group, member.values, mass, member.kind == "beam" and upright)
            if key not in definitions:
                definitions[key] = self._element(bridge, model, key, sections)
            cells[member.part].append((member.nodes, definitions[key].tag))
        return {
            part: model.meshpart.general.composite(
                user_name=f"{bridge.name}_{part}", mesh=self._grid(points, elements), region=region
            )
            for part, elements in cells.items()
        }

    @staticmethod
    def _grid(points: np.ndarray, elements: List[Tuple[Tuple[int, ...], int]]) -> pv.UnstructuredGrid:
        """Return the mesh of one part.

        Args:
            points: Coordinates of every node of the bridge.
            elements: Nodes and element tag of each cell.

        Returns:
            Grid of lines and quadrilaterals with its own points only.
        """
        used, inverse = np.unique(np.concatenate([nodes for nodes, _ in elements]), return_inverse=True)
        sizes = np.array([len(nodes) for nodes, _ in elements])
        cells = np.insert(inverse.ravel(), np.concatenate([[0], np.cumsum(sizes)[:-1]]), sizes)
        types = np.where(sizes == 2, pv.CellType.LINE, pv.CellType.QUAD).astype(np.uint8)
        grid = pv.UnstructuredGrid(cells, types, points[used])
        grid.cell_data["ElementTag"] = np.array([tag for _, tag in elements], dtype=np.uint16)
        grid.point_data["ndf"] = np.full(grid.n_points, 6, dtype=np.uint16)
        return grid

    def _element(self, bridge: Bridge, model: Model, key: tuple, sections: Dict[tuple, object]) -> Element:
        """Create the element definition of members that are alike.

        Args:
            bridge: Bridge that owns the drawing.
            model: Femora model to add the element to.
            key: Kind, group, values and mass of the members, and whether
                they stand upright.
            sections: Sections made so far.

        Returns:
            Registered element definition.
        """
        kind, group, values, mass, upright = key
        if kind == "cable":
            stiffness, tension, compression = values
            return model.element.beam.cable(6, stiffness, mass, tension=tension, compression=compression)
        if kind == "stop":
            direction, gap = values
            return model.element.special.node_contact(6, normal=(direction * bridge.axes[0]).tolist(), gap=gap)
        if kind == "shell":
            E, nu, thickness = values
            section = model.section.shell.elastic_membrane_plate(
                f"{bridge.name}_{group}_{len(sections) + 1}", E=E, nu=nu, h=thickness, rho=mass / thickness
            )
            sections[key] = section
            return model.element.shell.four_node(6, section)
        section, p_delta = values
        if section not in sections:
            sections[section] = model.section.beam.elastic(
                f"{bridge.name}_{group}_{len(sections) + 1}",
                E=bridge.E, G=bridge.G, A=section.area, Iy=section.Iy, Iz=section.Iz, J=section.J,
            )
        plane = bridge.axes[0] if upright else bridge.axes[2]
        transformation = model.transformation.transformation3d("PDelta" if p_delta else "Linear", *plane.tolist())
        return model.element.beam.disp(
            ndof=6, section=sections[section], transformation=transformation, numIntgrPts=2, massDens=mass
        )


__all__ = ["BridgeLayout", "Joint", "Member"]

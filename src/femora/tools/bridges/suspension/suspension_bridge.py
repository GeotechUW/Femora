# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Suspension bridges with two towers."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np

from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.bridge import Bridge
from femora.tools.bridges.suspension._cable import CableShape, cable_elevations, tension_when_moved
from femora.tools.bridges.suspension.decks import GirderDeck, TrussDeck
from femora.tools.bridges.suspension.towers import FrameTower


class SuspensionBridge(Bridge):
    """Suspension bridge with two towers, given by its main dimensions.

    The bridge is drawn as it stands under its own weight. From the sag and
    the weight of the deck the class finds the shape and the tension of the
    cables that keep every part in balance, so a ``gravity`` stage under
    ``create_dead_load`` leaves the bridge where it was drawn. The towers are
    drawn a little taller than that, by the length that the cables press them
    down.

    Every piece of cable and every hanger is an element of its own. They carry
    tension only and move without limit, so the bridge has its stiffness
    against swaying from the tension of its cables.

    Station 0 is the start of the deck, called the south end. Elevation 0 is
    the base of the towers.

    Note:
        - The parts are ``"deck"``, ``"towers"``, ``"cables"`` and
          ``"hangers"``.
        - The supports are ``"south_abutment"``, ``"south_tower"``,
          ``"south_anchorage"`` and the three of the north end.
        - The deck moves freely along the bridge. The towers hold it sideways.
        - Values are in one consistent set of units. The defaults of the
          steel are in kN, m, tonnes and s.

    Attributes:
        main_span: Distance between the towers.
        side_spans: Lengths of the south and north side spans.
        sag: Depth of the cables below the tower tops at mid-span.
        cable_spacing: Distance between the two main cables.
        tower_height: Elevation of the cables at the towers.
        deck_elevation: Elevation of the deck.
        cable_area: Steel area of one main cable.
        hanger_area: Steel area of one hanger.
        deck: Girder or trusses of the deck.
        towers: Both towers.
        rest_tolerance: How well the weight must be in balance before the
            bridge shakes: the largest force left over, as a share of the
            largest load. The deck hangs softly, so it needs a small value.

    Example:
        ```python
        from femora.core.model import Model
        from femora.tools.bridges import BeamSection, FrameTower, GirderDeck, SuspensionBridge

        model = Model()
        bridge = SuspensionBridge(
            main_span=1000.0, side_spans=(300.0, 300.0), sag=100.0, hanger_spacing=20.0,
            cable_spacing=28.0, tower_height=165.0, deck_elevation=60.0,
            cable_area=0.30, hanger_area=0.004,
            deck=GirderDeck(BeamSection(area=1.1, Iy=1.9, Iz=90.0, J=4.8), width=28.0, mass=14.0),
            towers=FrameTower(
                leg=BeamSection(area=1.0, Iy=6.0, Iz=4.0, J=5.0),
                cross_beam=BeamSection(area=0.4, Iy=1.5, Iz=0.5, J=0.5),
                cross_beam_elevations=(58.0, 112.0, 160.0),
            ),
        )
        parts = bridge.build(model)
        model.assembler.create_section(meshparts=[part.user_name for part in parts.values()], num_partitions=1)
        model.assembler.assemble(merge_points=True)
        bridge.fix_supports(model)
        model.process.add_step(bridge.create_dead_load(model), "Weight of the bridge")
        model.process.add_step(model.analysis.gravity(), "Bring the bridge to rest")
        print(round(bridge.cable_force()["pull"]))
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": [
            "__init__", "cable_profile", "cable_force", "hanger_lengths", "spans",
            "length", "deck_width", "supports", "build", "fix_supports",
            "support_nodes", "create_dead_load", "get_modes", "get_recorders", "get_results",
        ],
    }

    rest_tolerance = 1.0e-6

    def __init__(
        self,
        name: str = "suspension_bridge",
        *,
        main_span: float,
        side_spans: Sequence[float],
        sag: float,
        cable_spacing: float,
        hanger_spacing: float,
        tower_height: float,
        deck_elevation: float,
        cable_area: float,
        hanger_area: float,
        deck: Union[GirderDeck, TrussDeck],
        towers: FrameTower,
        anchorages: Optional[Sequence[Tuple[float, float]]] = None,
        cable_E: float = 1.95e8,
        hanger_E: Optional[float] = None,
        origin: Sequence[float] = (0.0, 0.0, 0.0),
        heading: float = 0.0,
        E: float = 2.0e8,
        G: float = 7.7e7,
        density: float = 7.85,
        gravity: float = 9.81,
    ) -> None:
        """Define the bridge by its main dimensions.

        Args:
            name: Prefix of the names of the bridge's mesh parts.
            main_span: Distance between the towers.
            side_spans: Lengths of the south and north side spans.
            sag: Depth of the cables below the tower tops at mid-span, under
                the dead load.
            cable_spacing: Distance between the two main cables, which is also
                that between the legs of a tower.
            hanger_spacing: Distance between hangers along the bridge. Each
                span takes the nearest spacing that divides it evenly.
            tower_height: Elevation of the cables at the towers.
            deck_elevation: Elevation of the deck, where the hangers end.
            cable_area: Steel area of one main cable.
            hanger_area: Steel area of one hanger.
            deck: Girder or trusses of the deck.
            towers: Both towers.
            anchorages: Distance beyond the end of the deck and elevation of
                the south and of the north anchorage. If None, they lie at the
                elevation of the deck, one hanger spacing beyond its ends.
            cable_E: Young's modulus of the main cables.
            hanger_E: Young's modulus of the hangers. If None, that of the
                main cables.
            origin: Coordinates ``[x, y, z]`` of station 0 on the center line,
                at the elevation of the tower bases.
            heading: Angle from the global x axis to the bridge, in degrees,
                a multiple of 90.
            E: Young's modulus of the steel.
            G: Shear modulus of the steel.
            density: Mass density of the steel.
            gravity: Acceleration of gravity.

        Raises:
            ValueError: If a dimension is not a positive finite number, if
                there are not two side spans and two anchorages, or if the
                cables come down to the deck.
        """
        super().__init__(name, origin=origin, heading=heading, E=E, G=G, density=density, gravity=gravity)
        self.main_span, self.sag = float(main_span), float(sag)
        self.side_spans = tuple(float(value) for value in side_spans)
        self.cable_spacing, self.hanger_spacing = float(cable_spacing), float(hanger_spacing)
        self.tower_height, self.deck_elevation = float(tower_height), float(deck_elevation)
        self.cable_area, self.hanger_area = float(cable_area), float(hanger_area)
        self.cable_E, self.hanger_E = float(cable_E), float(cable_E if hanger_E is None else hanger_E)
        if len(self.side_spans) != 2:
            raise ValueError("side_spans must be two lengths")
        for label in ("main_span", "sag", "cable_spacing", "hanger_spacing", "tower_height", "deck_elevation",
                      "cable_area", "hanger_area", "cable_E", "hanger_E"):
            self._check_positive(label, getattr(self, label))
        for value in self.side_spans:
            self._check_positive("side_spans", value)
        self.anchorages = tuple(
            (float(distance), float(elevation))
            for distance, elevation in (anchorages or [(self.hanger_spacing, self.deck_elevation)] * 2)
        )
        if len(self.anchorages) != 2 or not all(math.isfinite(v) and d >= 0.0 for d, v in self.anchorages):
            raise ValueError("anchorages must be two pairs of a distance beyond the deck and an elevation")
        self.deck, self.towers = deck, towers
        self.cable_mass, self.hanger_mass = self.cable_area * self.density, self.hanger_area * self.density
        self._cable: Optional[CableShape] = None
        if self.hanger_lengths()[:, 1].min() <= 0.0:
            raise ValueError("The cables come down to the deck: raise tower_height or the anchorages, or reduce sag")

    @property
    def spans(self) -> Tuple[float, ...]:
        """Lengths of the south side span, the main span and the north side span."""
        return (self.side_spans[0], self.main_span, self.side_spans[1])

    @property
    def deck_width(self) -> float:
        """Width of the deck."""
        return self.deck.width if isinstance(self.deck, GirderDeck) else self.cable_spacing

    def _tower_stations(self) -> Tuple[float, float]:
        """Return the stations of the towers.

        Returns:
            Stations of the south and north towers.
        """
        return self.side_spans[0], self.side_spans[0] + self.main_span

    def _hanger_stations(self) -> List[np.ndarray]:
        """Return the stations of the hangers.

        Returns:
            Stations in the south side span, main span and north side span.
        """
        starts = np.concatenate([[0.0], np.cumsum(self.spans)])
        stations = []
        for start, end in zip(starts[:-1], starts[1:]):
            count = max(2, round((end - start) / self.hanger_spacing))
            stations.append(np.linspace(start, end, count + 1)[1:-1])
        return stations

    def _hanger_loads(self) -> List[np.ndarray]:
        """Return the weight of deck that each hanger carries.

        Returns:
            Forces in the south side span, main span and north side span.
        """
        spans = self._hanger_stations()
        stations = np.concatenate([[0.0], *spans, [self.length]])
        loads = 0.5 * self.deck.mass * self.gravity * 0.5 * (stations[2:] - stations[:-2])
        return np.split(loads, np.cumsum([len(span) for span in spans])[:-1])

    def _foot_elevation(self, station: float) -> float:
        """Return the elevation where the hangers end.

        Args:
            station: Station of a hanger.

        Returns:
            Elevation.
        """
        return self.deck_elevation

    def _cable_ends(self) -> List[List[Tuple[float, float]]]:
        """Return the points of the cables beyond the side spans.

        Returns:
            Stations and elevations going outward, for the south and the north
            end. The first point ends the side span and the last one is the
            anchorage.
        """
        (south, south_z), (north, north_z) = self.anchorages
        return [[(-south, south_z)], [(self.length + north, north_z)]]

    @property
    def cable(self) -> CableShape:
        """Shape and force of the main cables under the dead load."""
        if self._cable is None:
            self._cable = self._balance()
        return self._cable

    def _balance(self) -> CableShape:
        """Find the shape in which the cables carry the dead load.

        Returns:
            Shape of the cables.
        """
        towers, top = self._tower_stations(), self.tower_height
        weight = self.cable_mass * self.gravity
        hangers, loads = self._hanger_stations(), self._hanger_loads()
        rope = self.hanger_mass * self.gravity
        middle = 0.5 * sum(towers)
        pull = 0.0
        lengths = [np.zeros(len(span)) for span in hangers]
        ends = self._cable_ends()
        for _ in range(20):
            total = [load + rope * length for load, length in zip(loads, lengths)]
            stations = np.concatenate([[towers[0]], hangers[1], [towers[1]]])
            main, updated = cable_elevations(
                stations, np.concatenate([[0.0], total[1], [0.0]]), weight, (top, top), lowest=(middle, top - self.sag)
            )
            pieces = {1: (stations, main)}
            for side, tower in ((0, towers[0]), (2, towers[1])):
                end = ends[side // 2][0]
                order = 1 if side == 0 else -1
                points = np.concatenate([[end[0]], hangers[side][::order], [tower]])[::order]
                levels = (end[1], top)[::order]
                pieces[side] = (points, cable_elevations(
                    points, np.concatenate([[0.0], total[side], [0.0]]), weight, levels, pull=updated)[0])
            lengths = [
                pieces[side][1][1:-1] - np.array([self._foot_elevation(station) for station in hangers[side]])
                for side in range(3)
            ]
            if abs(updated - pull) < 1.0e-13 * updated:
                break
            pull = updated
        chain = [*self._backstay(ends[0], pull, weight)[::-1], *zip(*(values[:-1] for values in pieces[0])),
                 *zip(*pieces[1]), *zip(*(values[1:] for values in pieces[2])), *self._backstay(ends[1], pull, weight)]
        points = np.array(chain)
        where = np.searchsorted(points[:, 0], np.concatenate(hangers) - 1.0e-6)
        return CableShape(
            stations=points[:, 0], elevations=points[:, 1], pull=pull, hangers=where,
            towers=np.searchsorted(points[:, 0], np.array(towers) - 1.0e-6), hanger_loads=np.concatenate(loads),
            weight=weight,
        )

    def _backstay(self, ends: List[Tuple[float, float]], pull: float, weight: float) -> List[Tuple[float, float]]:
        """Return the cable's nodes between its last support and the anchorage.

        Args:
            ends: Points beyond the side span, going outward.
            pull: Horizontal force in the cable.
            weight: Weight of the cable per unit length.

        Returns:
            Stations and elevations going outward, without the first point.
        """
        nodes: List[Tuple[float, float]] = []
        for (start, high), (end, low) in zip(ends[:-1], ends[1:]):
            stations = np.linspace(start, end, max(1, round(abs(end - start) / self.hanger_spacing)) + 1)
            order = 1 if end > start else -1
            elevations, _ = cable_elevations(
                stations[::order], np.zeros(len(stations)), weight, (high, low)[::order], pull=pull
            )
            nodes += list(zip(stations.tolist(), elevations[::order].tolist()))[1:]
        return nodes

    def cable_profile(self) -> np.ndarray:
        """Return the shape of the main cables under the dead load.

        Returns:
            Station and elevation of each node from the south to the north
            anchorage, of shape ``[N, 2]``.
        """
        return np.column_stack([self.cable.stations, self.cable.elevations])

    def cable_force(self) -> Dict[str, float]:
        """Return the forces of one main cable under the dead load.

        Returns:
            ``"pull"``, the horizontal force along the whole cable;
            ``"largest_tension"``, beside a tower; and ``"tower_load"``, the
            weight that the cable puts on a tower.
        """
        return {
            "pull": self.cable.pull,
            "largest_tension": float(self.cable.tensions.max()),
            "tower_load": self.cable.load_on(int(self.cable.towers[0])),
        }

    def hanger_lengths(self) -> np.ndarray:
        """Return the lengths of the hangers.

        Returns:
            Station and length of each hanger, of shape ``[N, 2]``.
        """
        stations = self.cable.stations[self.cable.hangers]
        feet = np.array([self._foot_elevation(station) for station in stations])
        return np.column_stack([stations, self.cable.elevations[self.cable.hangers] - feet])

    def _draw_towers(self, layout: BridgeLayout) -> Dict[Tuple[int, int], int]:
        """Draw both towers.

        Args:
            layout: Drawing of the bridge.

        Returns:
            Node under each cable, by tower (0 and 1) and side.
        """
        tops = {}
        for tower, (name, station) in enumerate(zip(("south_tower", "north_tower"), self._tower_stations())):
            drawn = self.towers.draw(
                layout, name, station, self.tower_height, self.cable_spacing,
                self.cable.load_on(int(self.cable.towers[tower])), self.E, self.density, self.gravity,
            )
            tops.update({(tower, side): node for side, node in drawn.items()})
        return tops

    def _draw_deck(self, layout: BridgeLayout) -> Dict[Tuple[float, int], int]:
        """Draw the deck and what holds it at the towers.

        Args:
            layout: Drawing of the bridge.

        Returns:
            Node at the foot of each hanger, by station and side.
        """
        hangers = np.concatenate(self._hanger_stations()).tolist()
        towers = self._tower_stations()
        stations = sorted({0.0, *hangers, *towers, self.length})
        feet = self.deck.draw(layout, self.density, stations, hangers, self.deck_elevation, self.cable_spacing)
        beams = [m.nodes for m in layout.members if m.group == "cross_beams"]
        for station in towers:
            middles = {node for nodes in beams for node in nodes
                       if layout.nodes[node][0] == station and layout.nodes[node][1] == 0.0}
            nearest = min(middles, key=lambda node: abs(layout.nodes[node][2] - self.deck_elevation))
            layout.tie(layout.node(station, 0.0, self.deck_elevation), nearest, "transverse")
        return feet

    def _draw_cables(
        self, layout: BridgeLayout, tops: Dict[Tuple[int, int], int], feet: Dict[Tuple[float, int], int]
    ) -> None:
        """Draw the main cables and the hangers with their tensions.

        Args:
            layout: Drawing of the bridge.
            tops: Node under each cable on the towers.
            feet: Node at the foot of each hanger.
        """
        shape = self.cable
        stiffness, rope = self.cable_E * self.cable_area, self.hanger_E * self.hanger_area
        towers = {int(node): tower for tower, node in enumerate(shape.towers)}
        lengths = np.hypot(np.diff(shape.stations), np.diff(shape.elevations))
        for side in (-1, 1):
            nodes = [
                tops[(towers[k], side)] if k in towers else layout.node(station, 0.5 * side * self.cable_spacing, z)
                for k, (station, z) in enumerate(zip(shape.stations, shape.elevations))
            ]
            for k, tension in enumerate(shape.tensions):
                drawn = layout.length(nodes[k], nodes[k + 1])
                layout.cable(
                    "cables", "main_cables", stiffness, self.cable_mass, (nodes[k], nodes[k + 1]),
                    tension=tension_when_moved(stiffness, tension, lengths[k], drawn),
                )
            for k, load in zip(shape.hangers, shape.hanger_loads):
                place = min((key for key in feet if key[1] == side), key=lambda key: abs(key[0] - shape.stations[k]))
                foot = feet[place]
                weight = self.hanger_mass * self.gravity * layout.length(foot, nodes[k])
                layout.cable(
                    "hangers", "hangers", rope, self.hanger_mass, (foot, nodes[k]), tension=load + 0.5 * weight
                )
            layout.support("south_anchorage", nodes[0])
            layout.support("north_anchorage", nodes[-1])
            self._draw_cable_ends(layout, side, nodes)

    def _draw_cable_ends(self, layout: BridgeLayout, side: int, nodes: List[int]) -> None:
        """Draw what holds a cable between a side span and its anchorage.

        Args:
            layout: Drawing of the bridge.
            side: -1 or 1.
            nodes: Nodes of the cable, from south to north.
        """

    def _draw(self, layout: BridgeLayout) -> None:
        """Draw the towers, the deck and the cables.

        Args:
            layout: Empty drawing to fill.
        """
        tops = self._draw_towers(layout)
        feet = self._draw_deck(layout)
        self._draw_cables(layout, tops, feet)


__all__ = ["SuspensionBridge"]

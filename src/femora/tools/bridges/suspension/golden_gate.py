# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The Golden Gate Bridge, from its published drawings and reports."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.members import BeamSection
from femora.tools.bridges.suspension import _golden_gate_data as data
from femora.tools.bridges.suspension._cable import CableShape
from femora.tools.bridges.suspension.suspension_bridge import SuspensionBridge
from femora.tools.bridges.suspension.towers import shaft_shortening


class GoldenGateBridge(SuspensionBridge):
    """The Golden Gate Bridge between its anchorages, member by member.

    Nothing has to be given: the dimensions are those of the drawings of 1937
    and of later reports. The model holds every member of the stiffening
    trusses, the floor beams, the bracing, the roadway, both towers with their
    struts, the main cables, every hanger, the tie-downs, the links that carry
    the ends of the trusses, and the sliding joints and stops at the towers.

    The bridge is drawn as in 1937, with the cable forces of that time. Its
    deck is lighter today, so a ``gravity`` stage lifts the current bridge by
    up to 0.4 m at mid-span.

    Station 0 is the south end of the suspended deck at the San Francisco
    pylon. Elevations are those of the drawings, so elevation 0 is their sea
    level and the towers stand at 13.6 m.

    Note:
        - Units are m, kN, tonnes and s.
        - The parts are ``"deck"``, ``"towers"``, ``"cables"``, ``"hangers"``
          and ``"joints"``.
        - The supports are ``"south_anchorage"``, ``"south_pylon"``,
          ``"south_tower"`` and the three of the north end. The concrete
          pylons are supports, not members.
        - The approach viaducts and the arch over Fort Point are left out,
          because no member sizes of them are published.
        - ``assumptions`` lists every value that is not in the sources.

    Tip:
        The stops at the towers are contacts. Use ``stops=False`` for modes
        and for implicit analyses, which cannot take them.

    Attributes:
        condition: ``"current"`` or ``"1937"``.
        stops: Whether the stops at the towers are in the model.

    Example:
        ```python
        from femora.core.model import Model
        from femora.tools.bridges import GoldenGateBridge

        model = Model()
        bridge = GoldenGateBridge()
        parts = bridge.build(model)
        model.assembler.create_section(meshparts=[part.user_name for part in parts.values()], num_partitions=1)
        model.assembler.assemble(merge_points=True)
        bridge.fix_supports(model)
        model.process.add_step(bridge.create_dead_load(model), "Weight of the bridge")
        model.process.add_step(model.analysis.gravity(), "Bring the bridge to rest")
        print(round(bridge.main_span, 1), len(bridge.supports))
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "assumptions", *SuspensionBridge.__doc_controls__["members"][1:]],
    }

    def __init__(
        self,
        name: str = "golden_gate_bridge",
        *,
        condition: str = "current",
        stops: bool = True,
        origin: Sequence[float] = (0.0, 0.0, 0.0),
        heading: float = 0.0,
    ) -> None:
        """Take the bridge in one of its two conditions.

        Args:
            name: Prefix of the names of the bridge's mesh parts.
            condition: ``"current"`` for the bridge with the bottom bracing of
                1954 and the steel deck of 1985, or ``"1937"`` for the bridge
                as it was opened, with a concrete deck and no bottom bracing.
            stops: Whether to model the stops that limit how far the main span
                slides at the towers. They act in ``gravity`` stages and in
                explicit ``dynamic`` stages.
            origin: Coordinates ``[x, y, z]`` of station 0 on the center line,
                at elevation 0 of the drawings.
            heading: Angle from the global x axis to the bridge going north,
                in degrees, a multiple of 90.

        Raises:
            ValueError: If ``condition`` has another name, or if ``origin`` or
                ``heading`` is not valid.
        """
        if condition not in ("current", "1937"):
            raise ValueError("condition must be 'current' or '1937'")
        self.condition, self.stops = condition, bool(stops)
        self._reactions: Optional[List[np.ndarray]] = None
        super().__init__(
            name,
            main_span=data.MAIN_SPAN,
            side_spans=(data.SIDE_SPAN, data.SIDE_SPAN),
            sag=data.CABLE_AT_TOWER - data.CABLE_AT_MIDSPAN,
            cable_spacing=data.CABLE_SPACING,
            hanger_spacing=2.0 * data.PANEL,
            tower_height=data.CABLE_AT_TOWER,
            deck_elevation=data.ROAD_AT_MIDSPAN,
            cable_area=data.CABLE_AREA,
            hanger_area=data.HANGER_AREA,
            deck=None,
            towers=None,
            anchorages=data.ANCHORAGES,
            hanger_E=data.ROPE_E,
            origin=origin,
            heading=heading,
        )

    @property
    def deck_width(self) -> float:
        """Distance between the trusses, which is the width of the deck."""
        return data.CABLE_SPACING

    @property
    def assumptions(self) -> Tuple[str, ...]:
        """Values that the published sources do not give, and what stands for them."""
        return (
            "Chords: the sizes of single panels are not published. The areas change in steps along each span, from "
            "the sizes on Plate XI and the truss properties of the 1990 evaluation.",
            "Top bracing: sizes near the towers follow from the sideways shear stiffness of the 1990 evaluation.",
            "Tower shafts: the elevations where the sections change lie at the tops of the struts. Sections B, C, D "
            "and E have the thickness of their webs on Plate VI without local reinforcement.",
            "Tower struts: some plate thicknesses are hard to read on Plates VII to IX and may be off by 1/8 in.",
            "Masses: the members of each kind are made heavier than their plates so that their weight is the published "
            "one, with rivets, gussets and lacing. Rails, sidewalks and conduits are masses on the ends of the floor "
            "beams.",
            "Roadway: each deck unit is fixed to its middle floor beam and slides on the other ones, at the height of "
            "their axes.",
            "Main cables have a Young's modulus of 195 GPa, hangers and tie-downs one of 138 GPa.",
            "Anchorages: the elevation of the north strand shoes follows from the cable's angle at the anchorage.",
            "Rocker links have an area of 80 in2, and the bracing that holds the sliding joints at the towers has "
            "150 in2 per member.",
            "Friction in the sliding joints, the retrofit of the towers and approaches, and the dampers planned for "
            "the main span are not included.",
        )

    # ---------------------------------------------------------------- geometry

    def _points(self) -> List[np.ndarray]:
        """Return the stations of the floor beams of the three trusses.

        Returns:
            Stations of the south, main and north trusses.
        """
        side = data.PANEL * np.arange(data.SIDE_PANELS + 1)
        first = self.side_spans[0] + data.FIRST_PANEL
        main = np.linspace(first, self.length - first, data.MAIN_PANELS + 1)
        return [side, main, (self.length - side)[::-1]]

    def _road(self, station: float) -> float:
        """Return the elevation of the roadway.

        Args:
            station: Station.

        Returns:
            Elevation of the crown.
        """
        half = 0.5 * self.length
        return data.ROAD_AT_MIDSPAN - (data.ROAD_AT_MIDSPAN - data.ROAD_AT_PYLON) * ((station - half) / half) ** 2

    def _foot_elevation(self, station: float) -> float:
        """Return the elevation of the top chords, where the hangers end.

        Args:
            station: Station.

        Returns:
            Elevation of the axis of the top chords.
        """
        south, north = self._tower_stations()
        return self._road(station) - data.ROAD_TO_CHORD["main" if south < station < north else "side"]

    def _hanger_stations(self) -> List[np.ndarray]:
        """Return the stations of the hangers, at every second floor beam.

        Returns:
            Stations in the south side span, main span and north side span.
        """
        return [points[1::2] for points in self._points()]

    def _deck_reactions(self) -> List[np.ndarray]:
        """Return the weight that each side of a span put on what held it in 1937.

        Every floor beam rests on the hangers beside it, and the outermost
        ones on the links at the ends of the truss.

        Returns:
            Forces on the first link, the hangers and the last link, for the
            south, main and north spans.
        """
        if self._reactions is None:
            layout = BridgeLayout()
            self._draw_spans(layout, "1937")
            stations, weights = np.array(layout.nodes)[:, 0], 0.5 * layout.nodal_masses() * self.gravity
            self._reactions = []
            for points in self._points():
                held = np.concatenate([points[:1], points[1::2], points[-1:]])
                here = (stations > points[0] - 0.1) & (stations < points[-1] + 0.1)
                place = np.clip(stations[here], points[0], points[-1])
                right = np.clip(np.searchsorted(held, place), 1, len(held) - 1)
                share = (place - held[right - 1]) / (held[right] - held[right - 1])
                self._reactions.append(
                    np.bincount(right, weights[here] * share, len(held))
                    + np.bincount(right - 1, weights[here] * (1.0 - share), len(held))
                )
        return self._reactions

    def _hanger_loads(self) -> List[np.ndarray]:
        """Return the weight of deck that each hanger carried in 1937.

        Returns:
            Forces in the south side span, main span and north side span.
        """
        return [forces[1:-1] for forces in self._deck_reactions()]

    def _cable_ends(self) -> List[List[Tuple[float, float]]]:
        """Return the tie-downs and anchorages of the cables.

        Returns:
            Stations and elevations going outward, for the south and the north
            end.
        """
        ends = []
        for (distance, elevation), start, sign in zip(self.anchorages, (0.0, self.length), (-1.0, 1.0)):
            ends.append([(start + sign * data.TIE_DOWN[0], data.TIE_DOWN[1]), (start + sign * distance, elevation)])
        return ends

    def _balance(self) -> CableShape:
        """Find the shape in which the cables carried the bridge of 1937.

        Returns:
            Shape of the cables.
        """
        self.cable_mass = data.CABLE_MASS
        return super()._balance()

    # ------------------------------------------------------------------ towers

    def _draw_towers(self, layout: BridgeLayout) -> Dict[Tuple[int, int], int]:
        """Draw both towers.

        Args:
            layout: Drawing of the bridge.

        Returns:
            Node under each cable, by tower (0 and 1) and side.
        """
        tops = {}
        for tower, (name, station) in enumerate(zip(("south_tower", "north_tower"), self._tower_stations())):
            legs = self._draw_shafts(layout, name, station, self.cable.load_on(int(self.cable.towers[tower])))
            for section, low, high, panels in data.PORTAL_STRUTS:
                members = data.STRUTS["large" if section in ("D", "E") else "small"]
                face = 0.5 * self.cable_spacing - data.shaft_width(section)
                across = np.linspace(-face, face, panels + 1)
                bottom, top = (self._strut_line(layout, legs, station, level, across) for level in (low, high))
                self._steel(layout, "towers", "tower_struts", members["chord"], bottom)
                self._steel(layout, "towers", "tower_struts", members["chord"], top)
                for k in range(panels):
                    self._steel(layout, "towers", "tower_struts", members["diagonal"], [bottom[k], top[k + 1]])
                    self._steel(layout, "towers", "tower_struts", members["diagonal"], [top[k], bottom[k + 1]])
                for k in range(1, panels):
                    self._steel(layout, "towers", "tower_struts", members["post"], [bottom[k], top[k]])
            across = np.array([-data.LOWER_WORK_POINT, data.LOWER_WORK_POINT])
            rows = [self._strut_line(layout, legs, station, level, across) for level in data.LOWER_STRUTS]
            for row in rows:
                self._steel(layout, "towers", "tower_struts", data.LOWER_STRUT, row)
            for below, above in zip(rows[:-1], rows[1:]):
                self._steel(layout, "towers", "tower_struts", data.LOWER_STRUT, [below[0], above[1]])
                self._steel(layout, "towers", "tower_struts", data.LOWER_STRUT, [below[1], above[0]])
            layout.scale_mass(
                ["tower_shafts", "tower_struts"], data.TOWER_MASS, station - data.PANEL, station + data.PANEL
            )
            tops.update({(tower, side): legs[side][data.CABLE_AT_TOWER] for side in (-1, 1)})
            self._legs[tower] = legs
        return tops

    def _draw_shafts(self, layout: BridgeLayout, name: str, station: float, load: float) -> Dict[int, Dict[float, int]]:
        """Draw the two shafts of a tower, as tall as before the cables came.

        Args:
            layout: Drawing of the bridge.
            name: Name of the tower.
            station: Station of the tower.
            load: Weight that a cable puts on a shaft.

        Returns:
            Nodes of the shaft on each side, by their elevation on the
            finished bridge.
        """
        levels = {data.TOWER_BASE, *data.LOWER_STRUTS, *data.BETWEEN_STRUTS, self._link_foot()}
        levels |= {top for _, top in data.SHAFTS} | {level for strut in data.PORTAL_STRUTS for level in strut[1:3]}
        levels = np.array(sorted(levels))
        shafts = {letter: data.shaft(letter) for letter, _ in data.SHAFTS}
        sections = [shafts[next(letter for letter, top in data.SHAFTS if level < top)] for level in levels[:-1]]
        areas = np.array([section.area for section in sections])
        masses = areas * 0.5 * data.TOWER_MASS / float(np.sum(areas * np.diff(levels)))
        elevations = levels + shaft_shortening(levels, areas, masses, load, self.E, self.gravity)
        legs = {}
        for side in (-1, 1):
            nodes = [layout.node(station, 0.5 * side * self.cable_spacing, elevation) for elevation in elevations]
            for section, ends in zip(sections, zip(nodes[:-1], nodes[1:])):
                layout.beam("towers", "tower_shafts", section, section.area * self.density, ends, p_delta=True)
            layout.support(name, nodes[0])
            legs[side] = dict(zip(levels.tolist(), nodes))
        layout.tower_tops[name] = [legs[side][data.CABLE_AT_TOWER] for side in (-1, 1)]
        return legs

    def _strut_line(
        self, layout: BridgeLayout, legs: Dict[int, Dict[float, int]], station: float, level: float, across: np.ndarray
    ) -> List[int]:
        """Return the nodes of a strut's chord, its ends fast to the shafts.

        Args:
            layout: Drawing of the bridge.
            legs: Nodes of the shafts.
            station: Station of the tower.
            level: Elevation of the chord.
            across: Places of the nodes across the bridge.

        Returns:
            Nodes from one shaft to the other.
        """
        height = layout.nodes[legs[1][level]][2]
        nodes = [layout.node(station, place, height) for place in across]
        layout.rigid_arm(legs[-1][level], nodes[0])
        layout.rigid_arm(legs[1][level], nodes[-1])
        return nodes

    def _link_foot(self) -> float:
        """Return the elevation of the lower pins of the links at the towers.

        Returns:
            Elevation, one link below the bottom chords of the main span.
        """
        end = self._foot_elevation(self.side_spans[0] + data.FIRST_PANEL)
        return round(end - data.TRUSS_DEPTH - data.LINK_LENGTH, 3)

    def _steel(self, layout: BridgeLayout, part: str, group: str, section: BeamSection, nodes: Sequence[int]) -> None:
        """Draw a steel member with the weight of its plates.

        Args:
            layout: Drawing of the bridge.
            part: Mesh part of the member.
            group: Kind of member.
            section: Cross section.
            nodes: Indices of its nodes, in order.
        """
        layout.beam(part, group, section, section.area * self.density, nodes)

    # -------------------------------------------------------------------- deck

    def _draw_deck(self, layout: BridgeLayout) -> Dict[Tuple[float, int], int]:
        """Draw the three trusses with their floor and joints.

        Args:
            layout: Drawing of the bridge.

        Returns:
            Node at the foot of each hanger, by station and side.
        """
        feet, ends = self._draw_spans(layout, self.condition)
        self._draw_joints(layout, ends)
        return feet

    def _draw_spans(
        self, layout: BridgeLayout, condition: str
    ) -> Tuple[Dict[Tuple[float, int], int], List[Tuple[Dict[int, List[int]], List[int]]]]:
        """Draw the trusses, floor and bracing of the three spans.

        Args:
            layout: Drawing of the bridge.
            condition: ``"current"`` or ``"1937"``.

        Returns:
            Node at the foot of each hanger, by station and side, and for each
            span the nodes of its bottom chords and the middles of its floor
            beams.
        """
        half = [2, *range(5, data.MAIN_PANELS // 2, 4)]
        main = [*half, *(data.MAIN_PANELS - edge for edge in reversed(half))]
        top_edges = {"side": list(range(2, 43, 4)), "main": main}  # where the bracing meets the trusses
        bottom_edges = {"side": list(range(3, 40, 4)), "main": main}
        feet: Dict[Tuple[float, int], int] = {}
        ends = []
        for points, span in zip(self._points(), ("side", "main", "side")):
            top, bottom, center = self._draw_truss(layout, points, span)
            self._draw_top_bracing(layout, span, top, center, top_edges[span])
            if condition == "current":
                self._draw_bottom_bracing(layout, points, span, bottom, bottom_edges[span])
            self._draw_roadway(layout, points, data.ROAD_NOW if condition == "current" else data.ROAD_1937)
            self._set_weights(layout, points, span, condition)
            layout.deck_line += center
            feet.update({(points[k], side): top[side][k] for k in range(1, len(points), 2) for side in (-1, 1)})
            ends.append((bottom, center))
        return feet, ends

    def _draw_truss(
        self, layout: BridgeLayout, points: np.ndarray, span: str
    ) -> Tuple[Dict[int, List[int]], Dict[int, List[int]], List[int]]:
        """Draw both trusses of a span with its floor beams.

        Args:
            layout: Drawing of the bridge.
            points: Stations of the floor beams.
            span: ``"main"`` or ``"side"``.

        Returns:
            Nodes of the top and bottom chords on each side and the middles of
            the floor beams.
        """
        last = len(points) - 1
        height = np.array([self._foot_elevation(station) for station in points])
        rows = [[layout.node(points[k], place, height[k]) for place in data.FLOOR_POINTS] for k in range(last + 1)]
        top = {-1: [row[0] for row in rows], 1: [row[-1] for row in rows]}
        bottom = {
            side: [
                layout.node(points[k], 0.5 * side * self.cable_spacing, height[k] - data.TRUSS_DEPTH)
                for k in range(last + 1)
            ]
            for side in (-1, 1)
        }
        for side in (-1, 1):
            for k in range(last):
                place = min(k + 0.5, last - k - 0.5) / last
                _, upper, lower = next(zone for zone in data.CHORDS[span] if place <= zone[0])
                depth = data.CHORD_DEPTH[span]
                self._steel(layout, "deck", "top_chords", data.chord(upper, depth), top[side][k : k + 2])
                self._steel(layout, "deck", "bottom_chords", data.chord(lower, depth), bottom[side][k : k + 2])
            for k in range(last + 1):
                post = data.POST_AT_HANGER if k % 2 else data.POST
                self._steel(layout, "deck", "truss_posts", post, [bottom[side][k], top[side][k]])
            for k in range(1, last, 2):
                self._steel(layout, "deck", "truss_diagonals", data.DIAGONAL, [bottom[side][k - 1], top[side][k]])
                self._steel(layout, "deck", "truss_diagonals", data.DIAGONAL, [top[side][k], bottom[side][k + 1]])
        for k, row in enumerate(rows):
            self._steel(layout, "deck", "floor_beams", data.FLOOR_BEAM, row[1:-1])
            for side, beam, end in ((-1, row[1], row[0]), (1, row[-2], row[-1])):
                self._steel(layout, "deck", "floor_beam_ends", data.FLOOR_BEAM_END, [end, beam])
                knee = layout.node(points[k], side * data.KNEE, height[k] - data.KNEE_DEPTH)
                layout.rigid_arm(beam, knee)
                self._steel(layout, "deck", "knee_braces", data.KNEE_BRACE, [bottom[side][k], knee])
        return top, bottom, [row[3] for row in rows]

    def _draw_top_bracing(
        self, layout: BridgeLayout, span: str, top: Dict[int, List[int]], center: List[int], edges: List[int]
    ) -> None:
        """Draw the bracing between the top chords.

        Its diagonals cross on the center line, at a floor beam where two
        crossings are four panels apart.

        Args:
            layout: Drawing of the bridge.
            span: ``"main"`` or ``"side"``.
            top: Nodes of the top chords.
            center: Middles of the floor beams.
            edges: Floor beams where the bracing meets the trusses.
        """
        last = len(center) - 1
        heavy, light = data.TOP_BRACING[span]
        for side in (-1, 1):
            pairs = [(center[0], top[side][edges[0]]), (top[side][0], center[edges[0]])]
            pairs += [(center[last], top[side][edges[-1]]), (top[side][last], center[edges[-1]])]
            for pair in pairs:
                self._steel(layout, "deck", "top_bracing", heavy, pair)
            for start, end in zip(edges[:-1], edges[1:]):
                section = light if last < 2 * (start + end) < 3 * last else heavy
                if end - start == 4:
                    self._steel(layout, "deck", "top_bracing", section, [top[side][start], center[start + 2]])
                    self._steel(layout, "deck", "top_bracing", section, [center[start + 2], top[side][end]])
                else:
                    self._steel(layout, "deck", "top_bracing", section, [top[side][start], top[-side][end]])
        struts = {k for start in range(2 if span == "side" else 3, last // 2, 2) for k in (start, last - start - 1)}
        for k in sorted(struts | {0, 1, last - 2, last - 1}):
            self._steel(layout, "deck", "center_struts", data.CENTER_STRUT, center[k : k + 2])

    def _draw_bottom_bracing(
        self, layout: BridgeLayout, points: np.ndarray, span: str, bottom: Dict[int, List[int]], edges: List[int]
    ) -> None:
        """Draw the bracing between the bottom chords that was added in 1954.

        Args:
            layout: Drawing of the bridge.
            points: Stations of the floor beams.
            span: ``"main"`` or ``"side"``.
            bottom: Nodes of the bottom chords.
            edges: Floor beams where the bracing meets the trusses.
        """
        last = len(points) - 1
        rows = {}
        for k in range(2, last - 1):
            level = layout.nodes[bottom[1][k]][2]
            places = (-data.KNEE, -data.TRACK, 0.0, data.TRACK, data.KNEE)
            rows[k] = [bottom[-1][k], *(layout.node(points[k], place, level) for place in places), bottom[1][k]]
            self._steel(layout, "deck", "bottom_struts", data.BOTTOM_STRUT, rows[k])
            for side, place in ((-1, 1), (1, 5)):
                knee = layout.node(points[k], side * data.KNEE, self._foot_elevation(points[k]) - data.KNEE_DEPTH)
                self._steel(layout, "deck", "track_hangers", data.TRACK_HANGER, [rows[k][place], knee])
        for k in range(2, last - 2):
            for place in (2, 4):
                self._steel(layout, "deck", "track_girders", data.TRACK_GIRDER, [rows[k][place], rows[k + 1][place]])
        crossings = [(start, start + 2, end) for start, end in zip(edges[:-1], edges[1:]) if end - start == 4]
        halves = [(edge, middle) for start, middle, end in crossings for edge in (start, end)]
        if span == "side":
            halves += [(edges[0], 2), (edges[-1], edges[-1] + 2), (last - 2, edges[-1] + 2)]
        for side, chord, track in ((-1, 0, 2), (1, 6, 4)):
            for edge, middle in halves:
                path = [rows[edge][chord], rows[middle][3]]
                if abs(edge - middle) == 2:
                    path.insert(1, rows[(edge + middle) // 2][track])
                self._steel(layout, "deck", "bottom_bracing", data.BOTTOM_BRACING, path)
            for start, end in zip(edges[:-1], edges[1:]):
                if end - start != 4:
                    pair = [rows[start][chord], rows[end][6 - chord]]
                    self._steel(layout, "deck", "bottom_bracing", data.BOTTOM_BRACING, pair)
            for k in (2, last - 2):
                beam = layout.node(points[k], side * data.KNEE, self._foot_elevation(points[k]))
                self._steel(layout, "deck", "cross_frames", data.CROSS_FRAME, [rows[k][3], beam])

    def _draw_roadway(self, layout: BridgeLayout, points: np.ndarray, road: tuple) -> None:
        """Draw the roadway in units that end over every second floor beam.

        A unit is fixed to its middle floor beam and slides along the bridge on
        the others. It moves up, down and sideways with the axes of all of
        them.

        Args:
            layout: Drawing of the bridge.
            points: Stations of the floor beams.
            road: Half-width, plate, mass per area, rib and number of ribs.
        """
        edge, plate, plate_mass, rib, count = road
        last = len(points) - 1
        beams, middle = data.FLOOR_POINTS[1:-1], data.FLOOR_POINTS[4]
        lines = (-edge, -middle, 0.0, middle, edge)
        shares = np.array([edge - middle, edge, 2.0 * middle, edge, edge - middle]) / (4.0 * edge) * count
        joints = [0, *range(3, last - 2, 2), last]
        for start, end in zip(joints[:-1], joints[1:]):
            fixed = last - 2 if end == last else start + 1 if start else 2
            rows = []
            for k in range(start, end + 1):
                station = points[k] + 0.5 * data.DECK_JOINT * ((k == start) - (k == end))
                height = self._road(points[k]) - data.ROAD_ABOVE_BEAMS
                rows.append([layout.node(station, line, height, new=True) for line in lines])
                for place, node in zip(beams, rows[-1]):
                    if place == 0.0 and k in (0, last):
                        continue  # the sliding joint at the end of the truss holds this node
                    beam = layout.node(points[k], place, self._foot_elevation(points[k]))
                    layout.tie(beam, node, *(["longitudinal"] if k == fixed else []), "transverse", "vertical")
            for before, after in zip(rows[:-1], rows[1:]):
                for line, share in enumerate(shares):
                    section = rib.scaled(share)
                    self._steel(layout, "deck", "roadway_ribs", section, [before[line], after[line]])
                for line in range(4):
                    corners = (before[line], after[line], after[line + 1], before[line + 1])
                    layout.shell("deck", "roadway", plate, plate_mass, corners)

    def _set_weights(self, layout: BridgeLayout, points: np.ndarray, span: str, condition: str) -> None:
        """Give the members of a span their published weights.

        Args:
            layout: Drawing of the bridge.
            points: Stations of the floor beams.
            span: ``"main"`` or ``"side"``.
            condition: ``"current"`` or ``"1937"``.
        """
        start, end, length = points[0] - 0.1, points[-1] + 0.1, points[-1] - points[0]
        weights = [
            (["top_chords", "bottom_chords", "truss_posts", "truss_diagonals"], data.TRUSS_LOAD),
            (["top_bracing", "center_struts", "knee_braces"], data.TOP_BRACING_LOAD),
            (["floor_beams", "floor_beam_ends"], data.FLOOR_BEAM_LOAD),
        ]
        if condition == "current":
            groups = ["bottom_struts", "bottom_bracing", "track_girders", "track_hangers", "cross_frames"]
            weights.append((groups, data.BOTTOM_BRACING_LOAD))
        for groups, load in weights:
            layout.scale_mass(groups, load * length, start, end)
        members = [m for m in layout.members if m.part == "deck" and start < layout.nodes[m.nodes[0]][0] < end]
        drawn = sum(layout.member_mass(member) for member in members)
        ends = sum(layout.member_mass(member) for member in members if member.group == "floor_beam_ends")
        total = (data.LOAD_NOW if condition == "current" else data.LOAD_1937)[span] * length
        layout.scale_mass(["floor_beam_ends"], ends + total - drawn, start, end)

    # ------------------------------------------------------------------ joints

    def _draw_joints(self, layout: BridgeLayout, ends: List[Tuple[Dict[int, List[int]], List[int]]]) -> None:
        """Draw what holds the ends of the trusses.

        Args:
            layout: Drawing of the bridge.
            ends: Nodes of the bottom chords and middles of the floor beams of
                the three trusses.
        """
        south, main, north = ends
        links = self._deck_reactions()
        for name, (chords, center), k, load in (
            ("south_pylon", south, 0, links[0][0]), ("north_pylon", north, -1, links[2][-1])
        ):
            station, _, level = layout.nodes[center[k]]
            pin = layout.node(station + (data.FT if k else -data.FT), 0.0, level)
            layout.support(name, pin)
            layout.tie(pin, center[k], "transverse")
            layout.openings[name] = (center[k], pin) if k else (pin, center[k])
            for side in (-1, 1):
                foot = layout.node(station, 0.5 * side * self.cable_spacing, data.LINK_FOOT_AT_PYLON)
                layout.support(name, foot)
                self._steel(layout, "joints", "windlock_braces", data.WINDLOCK_BRACE, [foot, pin])
                self._draw_link(layout, foot, chords[side][k], load)
        for tower, name in enumerate(("south_tower", "north_tower")):
            inward = 1.0 - 2.0 * tower  # from the tower to mid-span
            outer, inner = (-1, 0) if tower == 0 else (0, -1)
            side_span = south if tower == 0 else north
            pin, deck = self._draw_windlock(layout, tower, side_span, outer, -inward, links[2 * tower][outer])
            layout.tie(pin, deck, "longitudinal", "transverse")
            pin, deck = self._draw_windlock(layout, tower, main, inner, inward, links[1][inner])
            layout.tie(pin, deck, "transverse")
            layout.openings[name] = (deck, pin) if tower else (pin, deck)
            if self.stops:
                closing, opening = data.STOP_GAPS
                layout.stop("joints", "stops", (deck, pin), -inward, closing)
                layout.stop("joints", "stops", (deck, pin), inward, opening)

    def _draw_windlock(
        self,
        layout: BridgeLayout,
        tower: int,
        span: Tuple[Dict[int, List[int]], List[int]],
        end: int,
        away: float,
        load: float,
    ) -> Tuple[int, int]:
        """Draw the links and the pin that hold the end of a truss at a tower.

        Args:
            layout: Drawing of the bridge.
            tower: 0 for the south tower, 1 for the north tower.
            span: Nodes of the bottom chords and middles of the floor beams.
            end: 0 for the first floor beam of the span, -1 for its last.
            away: 1.0 when the span lies north of the tower, -1.0 when south.
            load: Weight that each link carried in 1937.

        Returns:
            Node of the pin on the tower and middle of the floor beam.
        """
        chords, center = span
        station, _, level = layout.nodes[center[end]]
        pin = layout.node(station - away * 1.5 * data.FT, 0.0, level)
        for side in (-1, 1):
            leg = self._legs[tower][side]
            self._steel(layout, "joints", "windlock_braces", data.WINDLOCK_BRACE, [leg[data.LOWER_STRUTS[-1]], pin])
            shaft = leg[self._link_foot()]
            foot = layout.node(station, 0.5 * side * self.cable_spacing, layout.nodes[shaft][2])
            layout.rigid_arm(shaft, foot)
            self._draw_link(layout, foot, chords[side][end], load)
        return pin, center[end]

    def _draw_link(self, layout: BridgeLayout, foot: int, chord: int, load: float) -> None:
        """Draw a link, which carries the end of a truss between two pins.

        Args:
            layout: Drawing of the bridge.
            foot: Node of the lower pin.
            chord: Node at the end of the bottom chord.
            load: Weight that the link carried in 1937.
        """
        layout.cable(
            "joints", "rocker_links", self.E * data.LINK_AREA, self.density * data.LINK_AREA, (foot, chord),
            tension=-load, compression=True,
        )

    def _draw_cable_ends(self, layout: BridgeLayout, side: int, nodes: List[int]) -> None:
        """Draw the tie-downs that bend the cables down at the pylons.

        Args:
            layout: Drawing of the bridge.
            side: -1 or 1.
            nodes: Nodes of the cable, from south to north.
        """
        ends = self._cable_ends()
        for name, (station, _) in (("south_pylon", ends[0][0]), ("north_pylon", ends[1][0])):
            k = int(np.argmin(np.abs(self.cable.stations - station)))
            foot = layout.node(station, 0.5 * side * self.cable_spacing, data.TIE_DOWN_FOOT)
            layout.support(name, foot)
            layout.tie(foot, nodes[k], "transverse")
            layout.cable(
                "joints", "tie_downs", self.hanger_E * data.TIE_DOWN_AREA, self.density * data.TIE_DOWN_AREA,
                (foot, nodes[k]), tension=-self.cable.load_on(k),
            )

    def _draw(self, layout: BridgeLayout) -> None:
        """Draw the whole bridge.

        Args:
            layout: Empty drawing to fill.
        """
        self._legs: Dict[int, Dict[int, Dict[float, int]]] = {}
        super()._draw(layout)


__all__ = ["GoldenGateBridge"]

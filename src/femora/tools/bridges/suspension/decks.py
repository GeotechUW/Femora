# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Decks of a suspension bridge: a box girder or a pair of trusses."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.members import BeamSection


@dataclass(frozen=True)
class GirderDeck:
    """Deck made of one girder on the center line of the bridge.

    Rigid arms reach from the girder to the hangers.

    Attributes:
        section: Cross section of the girder.
        width: Width of the deck.
        mass: Mass of the whole deck per unit length, with its surface.

    Example:
        ```python
        from femora.tools.bridges import BeamSection, GirderDeck

        # A 28 m wide steel box girder of 14 tonnes per meter.
        box = GirderDeck(BeamSection(area=1.1, Iy=1.9, Iz=90.0, J=4.8), width=28.0, mass=14.0)
        print(box.mass)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": []}

    section: BeamSection
    width: float
    mass: float

    def draw(
        self,
        layout: BridgeLayout,
        density: float,
        stations: Sequence[float],
        hangers: Sequence[float],
        elevation: float,
        spacing: float,
    ) -> Dict[Tuple[float, int], int]:
        """Draw the deck.

        Args:
            layout: Drawing of the bridge.
            density: Mass density of the steel, not used here.
            stations: Stations of the deck's nodes, in order.
            hangers: Stations with hangers.
            elevation: Elevation of the deck.
            spacing: Distance between the two rows of hangers.

        Returns:
            Node at the foot of each hanger, by station and side.
        """
        spine = [layout.node(station, 0.0, elevation) for station in stations]
        layout.beam("deck", "girder", self.section, self.mass, spine)
        layout.deck_line = spine
        feet = {}
        for station in hangers:
            for side in (-1, 1):
                foot = layout.node(station, side * 0.5 * spacing, elevation, new=True)
                layout.rigid_arm(layout.node(station, 0.0, elevation), foot)
                feet[(station, side)] = foot
        for name, end in (("south_abutment", spine[0]), ("north_abutment", spine[-1])):
            layout.support(name, end, "transverse", "vertical", "roll")
        return feet


@dataclass(frozen=True)
class TrussDeck:
    """Deck made of two trusses under the hangers, floor beams and bracing.

    Each truss has a post at every floor beam and diagonals that fall from the
    hangers to the posts between them. Bracing in the planes of both chords
    makes the four sides stiff against wind and twisting.

    Attributes:
        depth: Distance between the axes of the top and bottom chords.
        chord: Cross section of the four chords.
        post: Cross section of the posts.
        diagonal: Cross section of the diagonals.
        floor_beam: Cross section of the floor beams.
        bracing: Cross section of the bracing between the trusses.
        mass: Mass of the whole deck per unit length, with its road surface.
            What the steel members do not weigh is carried by the floor beams.

    Example:
        ```python
        from femora.tools.bridges import BeamSection, TrussDeck

        chord = BeamSection(area=0.08, Iy=0.009, Iz=0.009, J=0.001)
        light = BeamSection(area=0.02, Iy=5.0e-4, Iz=5.0e-4, J=1.0e-5)
        floor = BeamSection(area=0.06, Iy=0.05, Iz=2.0e-4, J=1.0e-5)
        deck = TrussDeck(8.0, chord, post=light, diagonal=light, floor_beam=floor, bracing=light, mass=20.0)
        print(deck.depth)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": []}

    depth: float
    chord: BeamSection
    post: BeamSection
    diagonal: BeamSection
    floor_beam: BeamSection
    bracing: BeamSection
    mass: float

    def draw(
        self,
        layout: BridgeLayout,
        density: float,
        stations: Sequence[float],
        hangers: Sequence[float],
        elevation: float,
        spacing: float,
    ) -> Dict[Tuple[float, int], int]:
        """Draw the deck.

        Args:
            layout: Drawing of the bridge.
            density: Mass density of the steel.
            stations: Stations of the ends, hangers and towers, in order.
            hangers: Stations with hangers.
            elevation: Elevation of the top chords.
            spacing: Distance between the trusses.

        Returns:
            Node at the foot of each hanger, by station and side.

        Raises:
            ValueError: If the steel alone weighs more than ``mass``.
        """
        panels: List[float] = [stations[0]]
        for start, end in zip(stations[:-1], stations[1:]):
            panels += [0.5 * (start + end), end]

        def draw(group: str, section: BeamSection, nodes: Sequence[int]) -> None:
            """Draw beams along a line of nodes.

            Args:
                group: Kind of member.
                section: Section, with its own mass or that of its steel.
                nodes: Nodes along the line.
            """
            mass = section.area * density if section.mass is None else section.mass
            layout.beam("deck", group, section, mass, nodes)

        top = {side: [layout.node(s, side * 0.5 * spacing, elevation, new=True) for s in panels] for side in (-1, 1)}
        bottom = {
            side: [layout.node(s, side * 0.5 * spacing, elevation - self.depth, new=True) for s in panels]
            for side in (-1, 1)
        }
        center = [layout.node(s, 0.0, elevation) for s in panels]
        for side in (-1, 1):
            draw("chords", self.chord, top[side])
            draw("chords", self.chord, bottom[side])
            for k in range(len(panels)):
                draw("posts", self.post, [bottom[side][k], top[side][k]])
            for k in range(0, len(panels) - 1, 2):
                draw("diagonals", self.diagonal, [top[side][k], bottom[side][k + 1]])
                draw("diagonals", self.diagonal, [bottom[side][k + 1], top[side][k + 2]])
        for k in range(len(panels)):
            draw("floor_beams", self.floor_beam, [top[-1][k], center[k], top[1][k]])
        for k in range(0, len(panels), 2):
            draw("bracing", self.bracing, [bottom[-1][k], bottom[1][k]])
            draw("bracing", self.bracing, [bottom[-1][k], top[1][k]])
            if k + 2 < len(panels):
                for chords in (top, bottom):
                    draw("bracing", self.bracing, [chords[-1][k], chords[1][k + 2]])
                    draw("bracing", self.bracing, [chords[1][k], chords[-1][k + 2]])

        steel = sum(layout.member_mass(member) for member in layout.members if member.part == "deck")
        floors = sum(layout.member_mass(member) for member in layout.members if member.group == "floor_beams")
        length = stations[-1] - stations[0]
        total = self.mass * length
        if total <= steel:
            raise ValueError(
                f"The members of the deck weigh {steel / length:.4g} per unit length, "
                f"more than its mass of {self.mass:g}"
            )
        layout.scale_mass(["floor_beams"], floors + total - steel, -math.inf, math.inf)
        layout.deck_line = center
        for name, k in (("south_abutment", 0), ("north_abutment", -1)):
            for side in (-1, 1):
                layout.support(name, top[side][k], "transverse", "vertical")
        return {(station, side): top[side][panels.index(station)] for station in hangers for side in (-1, 1)}


__all__ = ["GirderDeck", "TrussDeck"]

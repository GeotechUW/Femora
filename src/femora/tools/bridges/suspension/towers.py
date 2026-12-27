# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Towers of a suspension bridge."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.members import BeamSection


def shaft_shortening(elevations: np.ndarray, areas: np.ndarray, masses: np.ndarray, load: float, E: float,
                     gravity: float) -> np.ndarray:
    """Return how much a tower leg shortens below each of its nodes.

    Args:
        elevations: Elevations of the nodes, from the base to the top.
        areas: Cross-sectional area of each piece.
        masses: Mass per unit length of each piece.
        load: Weight that the cable puts on the top.
        E: Young's modulus.
        gravity: Acceleration of gravity.

    Returns:
        Settlement of each node, zero at the base.
    """
    lengths = np.diff(elevations)
    weights = masses * lengths * gravity
    above = load + np.cumsum(weights[::-1])[::-1] - 0.5 * weights
    return np.concatenate([[0.0], np.cumsum(above * lengths / (E * areas))])


@dataclass(frozen=True)
class FrameTower:
    """Tower made of two upright legs and cross beams.

    The legs stand under the two main cables. The deck passes between them
    and leans on one of the cross beams when it moves sideways.

    Attributes:
        leg: Cross section of a leg.
        cross_beam: Cross section of the cross beams.
        cross_beam_elevations: Elevations of the cross beams above the base.

    Example:
        ```python
        from femora.tools.bridges import BeamSection, FrameTower

        towers = FrameTower(
            leg=BeamSection(area=1.0, Iy=6.0, Iz=4.0, J=5.0),
            cross_beam=BeamSection(area=0.4, Iy=1.5, Iz=0.5, J=0.5),
            cross_beam_elevations=(58.0, 105.0, 148.0),
        )
        print(len(towers.cross_beam_elevations))
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": []}

    leg: BeamSection
    cross_beam: BeamSection
    cross_beam_elevations: Tuple[float, ...]

    def draw(
        self,
        layout: BridgeLayout,
        name: str,
        station: float,
        height: float,
        spacing: float,
        load: float,
        E: float,
        density: float,
        gravity: float,
    ) -> Dict[int, int]:
        """Draw one tower, as tall as it is before the cables load it.

        Args:
            layout: Drawing of the bridge.
            name: Name of the tower, which its support takes too.
            station: Station of the tower.
            height: Elevation of the cables on the loaded tower.
            spacing: Distance between the legs.
            load: Weight that a cable puts on its leg.
            E: Young's modulus.
            density: Mass density of the steel.
            gravity: Acceleration of gravity.

        Returns:
            Node at the top of the leg on each side.

        Raises:
            ValueError: If a cross beam does not lie between the base and the
                top.
        """
        beams = sorted(float(value) for value in self.cross_beam_elevations)
        if not beams or beams[0] <= 0.0 or beams[-1] > height:
            raise ValueError("cross_beam_elevations must lie above the base and not above the top of the tower")
        levels = [0.0]
        for level in sorted({*beams, height}):
            pieces = max(1, int(np.ceil((level - levels[-1]) / (height / 8.0))))
            levels += np.linspace(levels[-1], level, pieces + 1)[1:].tolist()
        elevations = np.array(levels)
        ones = np.ones(len(levels) - 1)
        mass = {
            section: section.area * density if section.mass is None else section.mass
            for section in (self.leg, self.cross_beam)
        }
        drop = shaft_shortening(elevations, self.leg.area * ones, mass[self.leg] * ones, load, E, gravity)
        legs = {
            side: [layout.node(station, side * 0.5 * spacing, z) for z in elevations + drop] for side in (-1, 1)
        }
        for side in (-1, 1):
            layout.beam("towers", "tower_legs", self.leg, mass[self.leg], legs[side], p_delta=True)
            layout.support(name, legs[side][0])
        for level in beams:
            k = int(np.argmin(np.abs(elevations - level)))
            middle = layout.node(station, 0.0, elevations[k] + drop[k])
            nodes = [legs[-1][k], middle, legs[1][k]]
            layout.beam("towers", "cross_beams", self.cross_beam, mass[self.cross_beam], nodes)
        layout.tower_tops[name] = [legs[-1][-1], legs[1][-1]]
        return {side: legs[side][-1] for side in (-1, 1)}


__all__ = ["FrameTower", "shaft_shortening"]

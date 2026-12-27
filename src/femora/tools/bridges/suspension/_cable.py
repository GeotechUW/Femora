# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Statics of a main cable: the shape in which it carries its loads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np


def cable_elevations(
    stations: Sequence[float],
    loads: Sequence[float],
    weight: float,
    ends: Tuple[float, float],
    *,
    pull: Optional[float] = None,
    lowest: Optional[Tuple[float, float]] = None,
) -> Tuple[np.ndarray, float]:
    """Return the shape of a cable that carries vertical loads at its nodes.

    The cable is a chain of straight pieces. Each node is in balance under its
    load, half the weight of its two pieces and their tensions.

    Args:
        stations: Stations of the nodes, in order.
        loads: Load of each node, positive downward. Those of the two ends do
            not matter.
        weight: Weight of the cable per unit length.
        ends: Elevations of the first and of the last node.
        pull: Horizontal force in the cable.
        lowest: Station and elevation of a node that fixes the pull instead.

    Returns:
        Elevation of every node and the horizontal force.

    Raises:
        ValueError: If not exactly one of ``pull`` and ``lowest`` is given.
    """
    if (pull is None) == (lowest is None):
        raise ValueError("Give either pull or lowest")
    stations, loads = np.asarray(stations, dtype=float), np.asarray(loads, dtype=float)
    chord = np.interp(stations, stations[[0, -1]], ends)
    elevations = chord.copy()
    for _ in range(100):
        half = 0.5 * weight * np.hypot(np.diff(stations), np.diff(elevations))
        total = loads.copy()
        total[:-1] += half
        total[1:] += half
        # Moment of a simple beam under these loads: the cable hangs below its chord by moment / pull.
        inner = total[1:-1]
        first = float(np.sum(inner * (stations[-1] - stations[1:-1])) / (stations[-1] - stations[0]))
        shear = first - np.concatenate([[0.0], np.cumsum(inner)])
        moment = np.concatenate([[0.0], np.cumsum(shear * np.diff(stations))])
        if lowest is not None:
            at = lowest[0]
            pull = float(np.interp(at, stations, moment) / (np.interp(at, stations, chord) - lowest[1]))
        updated = chord - moment / pull
        change = float(np.max(np.abs(updated - elevations)))
        elevations = updated
        if change < 1.0e-12 * (stations[-1] - stations[0]):
            break
    return elevations, float(pull)


@dataclass(frozen=True)
class CableShape:
    """Shape and force of a main cable under the dead load.

    Attributes:
        stations: Station of every node.
        elevations: Elevation of every node.
        pull: Horizontal force, the same along the whole cable.
        hangers: Indices of the nodes that carry a hanger.
        towers: Indices of the nodes on the towers.
        hanger_loads: Load that each hanger takes from the deck.
        weight: Weight of the cable per unit length.
    """

    stations: np.ndarray
    elevations: np.ndarray
    pull: float
    hangers: np.ndarray
    towers: np.ndarray
    hanger_loads: np.ndarray
    weight: float

    @property
    def tensions(self) -> np.ndarray:
        """Tension of every piece."""
        along = np.diff(self.stations)
        return self.pull * np.hypot(along, np.diff(self.elevations)) / along

    def load_on(self, node: int) -> float:
        """Return the weight that the cable puts on what holds it at a node.

        Args:
            node: Index of a node between the anchorages.

        Returns:
            Force, positive downward. A tie-down receives a negative value.
        """
        slopes = np.diff(self.elevations) / np.diff(self.stations)
        lengths = np.hypot(np.diff(self.stations), np.diff(self.elevations))
        own = 0.5 * self.weight * (lengths[node - 1] + lengths[node])
        return float(self.pull * (slopes[node - 1] - slopes[node]) + own)


def tension_when_moved(stiffness: float, tension: float, balanced: float, drawn: float) -> float:
    """Return the force of a cable piece in a geometry other than its own.

    Args:
        stiffness: Axial stiffness ``EA`` of the unstressed piece.
        tension: Force at the length ``balanced``.
        balanced: Length of the piece under that force.
        drawn: Length in the other geometry.

    Returns:
        Force at the length ``drawn``.
    """
    return stiffness * (drawn / balanced * (1.0 + tension / stiffness) - 1.0)


__all__ = ["CableShape", "cable_elevations", "tension_when_moved"]

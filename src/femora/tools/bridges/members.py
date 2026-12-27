# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Cross sections of the members of a bridge."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Iterable, Tuple


@dataclass(frozen=True)
class BeamSection:
    """Elastic cross section of a bridge member.

    ``Iy`` resists bending in the vertical plane of a member and ``Iz``
    bending sideways. For a vertical member, such as a tower leg, ``Iy``
    resists bending along the bridge and ``Iz`` bending across it.

    Attributes:
        area: Cross-sectional area.
        Iy: Second moment of area for bending in the vertical plane, or along
            the bridge for a vertical member.
        Iz: Second moment of area for bending sideways, or across the bridge
            for a vertical member.
        J: Torsion constant.
        mass: Mass per unit length, or ``None`` for area times the density of
            the bridge's steel.

    Example:
        ```python
        from femora.tools.bridges import BeamSection

        leg = BeamSection(area=0.8, Iy=2.5, Iz=1.8, J=1.5)
        print(leg.scaled(2.0).area)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["scaled", "built_up"],
    }

    area: float
    Iy: float
    Iz: float
    J: float
    mass: float | None = None

    def __post_init__(self) -> None:
        """Check that every property is a positive finite number.

        Raises:
            ValueError: If a property is not finite or not positive, or if
                ``mass`` is negative.
        """
        for name in ("area", "Iy", "Iz", "J"):
            value = getattr(self, name)
            if not (math.isfinite(value) and value > 0.0):
                raise ValueError(f"{name} must be a positive finite number")
        if self.mass is not None and not (math.isfinite(self.mass) and self.mass >= 0.0):
            raise ValueError("mass must be a non-negative finite number")

    def scaled(self, factor: float) -> BeamSection:
        """Return the section with every property multiplied by one factor.

        This is the section of the same shape with thicker plates.

        Args:
            factor: Positive multiplier of the plate thicknesses.

        Returns:
            The thicker or thinner section.
        """
        return replace(
            self,
            area=self.area * factor,
            Iy=self.Iy * factor,
            Iz=self.Iz * factor,
            J=self.J * factor,
            mass=None if self.mass is None else self.mass * factor,
        )

    @classmethod
    def built_up(
        cls,
        plates: Iterable[Tuple[float, float, float, float]],
        points: Iterable[Tuple[float, float, float]] = (),
        *,
        J: float | None = None,
        unit: float = 1.0,
    ) -> BeamSection:
        """Return the section of a member made of plates and rolled shapes.

        Args:
            plates: Rectangles ``(width, height, y, z)``: the size along the
                local y and z axes and the position of the center.
            points: Small shapes ``(area, y, z)``, such as angles, given by
                their area and position. Their own inertia is left out.
            J: Torsion constant in the units of the plates. If None, the value
                of a cross section without closed cells.
            unit: Length of one unit of the given sizes, for example 0.0254
                for sizes in inches and a section in meters.

        Returns:
            The section about its own centroid.
        """
        plates, points = list(plates), list(points)
        parts = [(b * h, y, z, b * h**3 / 12.0, h * b**3 / 12.0) for b, h, y, z in plates]
        parts += [(area, y, z, 0.0, 0.0) for area, y, z in points]
        area = sum(part[0] for part in parts)
        yc = sum(part[0] * part[1] for part in parts) / area
        zc = sum(part[0] * part[2] for part in parts) / area
        Iy = sum(own + a * (z - zc) ** 2 for a, _, z, own, _ in parts)
        Iz = sum(own + a * (y - yc) ** 2 for a, y, _, _, own in parts)
        if J is None:
            J = sum(max(b, h) * min(b, h) ** 3 / 3.0 for b, h, _, _ in plates)
        return cls(area=area * unit**2, Iy=Iy * unit**4, Iz=Iz * unit**4, J=J * unit**4)


__all__ = ["BeamSection"]

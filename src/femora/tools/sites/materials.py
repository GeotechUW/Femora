# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""What the ground and the foundations of a site are made of."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from femora.core.model import Model


class Rock:
    """A rock that always springs back.

    The speed of shear waves is what geologists measure in the ground, and it
    sets the stiffness: the shear modulus is density times speed squared.

    Note:
        Values are in m, kg, N and s, whatever units the model has.

    Attributes:
        vs: Speed of shear waves.
        vp: Speed of pressure waves.
        density: Mass of one cubic meter.
        poisson: Poisson's ratio.
        damping: Damping ratio.

    Example:
        ```python
        from femora.tools.sites import Rock

        rock = Rock(vs=1200.0, density=2500.0, poisson=0.30)
        print(round(rock.vp), "m/s")
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        vs: float,
        density: float,
        poisson: float = 0.25,
        damping: float = 0.01,
        *,
        vp: Optional[float] = None,
    ) -> None:
        """Describe a rock.

        Args:
            vs: Speed of shear waves in m/s.
            density: Mass of one cubic meter in kg.
            poisson: How much the rock bulges sideways when it is pressed, from
                0 to 0.5.
            damping: Part of the motion that the rock eats up, as a damping
                ratio.
            vp: Speed of pressure waves in m/s, in place of ``poisson``.

        Raises:
            ValueError: If a value makes no sense.
        """
        if vp is not None:
            if vp**2 <= 4.0 / 3.0 * vs**2:
                raise ValueError("vp must be larger than 1.155 vs")
            poisson = (vp**2 - 2.0 * vs**2) / (2.0 * (vp**2 - vs**2))
        if not (vs > 0.0 and density > 0.0 and -1.0 < poisson < 0.5 and 0.0 <= damping < 1.0):
            raise ValueError("vs and density must be positive, poisson below 0.5 and damping from 0 to 1")
        self.vs, self.density, self.poisson, self.damping = float(vs), float(density), float(poisson), float(damping)
        self.vp = self.vs * math.sqrt(2.0 * (1.0 - self.poisson) / (1.0 - 2.0 * self.poisson))

    @property
    def yields(self) -> bool:
        """Whether the material can give way."""
        return False

    def create(self, model: Model, name: str, force: float, elastic: bool = False) -> Any:
        """Create the material in a model.

        Args:
            model: Femora model.
            name: Name of the material.
            force: Newtons in the model's unit of force.
            elastic: Whether to leave out the strength.

        Returns:
            Material of the model.
        """
        shear = self.density * self.vs**2 / force
        return model.material.nd.elastic_isotropic(
            user_name=name, E=2.0 * shear * (1.0 + self.poisson), nu=self.poisson, rho=self.density / force
        )

    def mixed(self, other: Rock, share: float) -> Rock:
        """Return a rock between this one and another one.

        Args:
            other: The other rock.
            share: Share of the other rock, from 0 to 1.

        Returns:
            Elastic rock whose speed, Poisson's ratio, density and damping lie
            between those of the two.
        """
        between = [
            a + (b - a) * share
            for a, b in zip(
                (self.vs, self.density, self.poisson, self.damping),
                (other.vs, other.density, other.poisson, other.damping),
            )
        ]
        return Rock(*between)


class Soil(Rock):
    """A soil, which may give way.

    Without ``strength`` and ``friction_angle`` it always springs back, as a
    rock does. With one of them the soil becomes softer the more it is
    sheared, and gives way when the shear stress reaches its strength.

    Note:
        - A soil that gives way feels the weight of the ground above it, so
          ``Site.shake`` puts the weight on first.
        - At the edges of the site, where the earthquake comes in, the soil
          springs back in any case.

    Attributes:
        strength: Shear stress at which clay gives way, or None.
        friction_angle: Steepest slope that sand can hold, or None.

    Example:
        ```python
        from femora.tools.sites import Soil

        clay = Soil(vs=150.0, density=1700.0, poisson=0.45, strength=30e3)
        sand = Soil(vs=220.0, density=1950.0, friction_angle=34.0)
        print(clay.yields, sand.yields)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        vs: float,
        density: float,
        poisson: float = 0.40,
        damping: float = 0.02,
        strength: Optional[float] = None,
        friction_angle: Optional[float] = None,
        *,
        vp: Optional[float] = None,
    ) -> None:
        """Describe a soil.

        Args:
            vs: Speed of shear waves in m/s.
            density: Mass of one cubic meter in kg.
            poisson: How much the soil bulges sideways when it is pressed;
                close to 0.5 for wet clay.
            damping: Part of the motion that the soil eats up, as a damping
                ratio.
            strength: For clay: the shear stress at which it gives way, in
                N/m².
            friction_angle: For sand: the steepest slope that it can hold, in
                degrees. Sand is stronger where more weight lies on it.
            vp: Speed of pressure waves in m/s, in place of ``poisson``.

        Raises:
            ValueError: If a value makes no sense, or both ``strength`` and
                ``friction_angle`` are given.
        """
        super().__init__(vs, density, poisson, damping, vp=vp)
        if strength is not None and friction_angle is not None:
            raise ValueError("Give either strength, for clay, or friction_angle, for sand")
        if (strength is not None and strength <= 0.0) or (
            friction_angle is not None and not 0.0 < friction_angle < 60.0
        ):
            raise ValueError("strength must be positive, and friction_angle between 0 and 60 degrees")
        self.strength, self.friction_angle = strength, friction_angle

    @property
    def yields(self) -> bool:
        """Whether the material can give way."""
        return self.strength is not None or self.friction_angle is not None

    def create(self, model: Model, name: str, force: float, elastic: bool = False) -> Any:
        """Create the material in a model.

        Args:
            model: Femora model.
            name: Name of the material.
            force: Newtons in the model's unit of force.
            elastic: Whether to leave out the strength.

        Returns:
            Material of the model.
        """
        if elastic or not self.yields:
            return super().create(model, name, force)
        shear = self.density * self.vs**2 / force
        bulk = shear * 2.0 * (1.0 + self.poisson) / (3.0 * (1.0 - 2.0 * self.poisson))
        if self.strength is not None:
            return model.material.nd.pressure_independ_multi_yield(
                user_name=name,
                nd=3,
                rho=self.density / force,
                refShearModul=shear,
                refBulkModul=bulk,
                cohesi=self.strength * math.sqrt(3.0) / 2.0 / force,
                peakShearStra=0.1,
            )
        return model.material.nd.pressure_depend_multi_yield(
            user_name=name,
            nd=3,
            rho=self.density / force,
            refShearModul=shear,
            refBulkModul=bulk,
            frictionAng=self.friction_angle,
            peakShearStra=0.1,
            refPress=80.0e3 / force,
            pressDependCoe=0.0,
            PTAng=self.friction_angle,
            contrac=0.0,
            dilat1=0.0,
            dilat2=0.0,
            liquefac1=0.0,
            liquefac2=0.0,
            liquefac3=0.0,
        )


class Solid(Rock):
    """A building material that always springs back, such as concrete.

    Attributes:
        E: Young's modulus.

    Example:
        ```python
        from femora.tools.sites import Solid

        old_concrete = Solid(E=25.0e9, density=2323.0)
        print(round(old_concrete.vs), "m/s")
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(self, E: float, density: float, poisson: float = 0.20, damping: float = 0.02) -> None:
        """Describe a building material.

        Args:
            E: Young's modulus in N/m².
            density: Mass of one cubic meter in kg.
            poisson: Poisson's ratio.
            damping: Damping ratio.

        Raises:
            ValueError: If a value makes no sense.
        """
        if not (E > 0.0 and density > 0.0 and -1.0 < poisson < 0.5):
            raise ValueError("E and density must be positive, and poisson below 0.5")
        super().__init__(math.sqrt(E / (2.0 * (1.0 + poisson) * density)), density, poisson, damping)
        self.E = float(E)


CONCRETE = Solid(E=30.0e9, density=2400.0, poisson=0.20)
"""Concrete of ordinary strength."""

STEEL = Solid(E=200.0e9, density=7850.0, poisson=0.30)
"""Structural steel."""

__all__ = ["CONCRETE", "Rock", "STEEL", "Soil", "Solid"]

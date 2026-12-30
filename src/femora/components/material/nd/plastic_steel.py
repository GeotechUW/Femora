# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Steel plates that yield, in layered shells (OpenSees J2PlateFibre)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class PlasticSteelMaterial(Material):
    """Steel that yields, for the plates of a layered shell section.

    The material follows the von Mises yield rule with linear hardening:
    ``Hiso`` widens the elastic range and ``Hkin`` shifts it. In simple tension
    the stiffness after yielding is ``E * H / (E + H)`` with
    ``H = Hiso + Hkin``. A plate that yields in bending needs several layers
    through its thickness in ``model.section.shell.layered``.

    Tcl form:
        ``nDMaterial J2PlateFibre <tag> <E> <nu> <fy> <Hiso> <Hkin> <rho>``

    Note:
        - Buckling is not included: the shell elements take small
          displacements.

    Attributes:
        E: Young's modulus.
        nu: Poisson's ratio.
        fy: Yield stress.
        Hiso: Isotropic hardening modulus.
        Hkin: Kinematic hardening modulus.
        rho: Mass density.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        steel = model.material.nd.plastic_steel(
            user_name="S355", E=2.0e8, nu=0.3, fy=3.55e5, Hkin=2.0e6, rho=7.85
        )
        # A plate of 20 mm in eight layers.
        plate = model.section.shell.layered(user_name="plate", layers=[(steel, 0.0025)] * 8)
        print(plate.thickness)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    def __init__(
        self,
        user_name: str = "Unnamed",
        *,
        E: float,
        nu: float,
        fy: float,
        Hiso: float = 0.0,
        Hkin: float = 0.0,
        rho: float = 0.0,
    ) -> None:
        """Create a yielding steel for layered shell sections.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            E: Young's modulus, positive.
            nu: Poisson's ratio, from 0 to below 0.5.
            fy: Yield stress in simple tension, positive.
            Hiso: Isotropic hardening modulus, non-negative.
            Hkin: Kinematic hardening modulus, non-negative.
            rho: Mass density, non-negative.

        Raises:
            ValueError: If a value is not a finite number or lies outside its
                range.
        """
        super().__init__("nDMaterial", "PlasticSteel", user_name)
        values = dict(E=E, nu=nu, fy=fy, Hiso=Hiso, Hkin=Hkin, rho=rho)
        for key, value in values.items():
            try:
                values[key] = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must be numeric") from exc
            if not math.isfinite(values[key]):
                raise ValueError(f"{key} must be finite")
        for key in ("E", "fy"):
            if values[key] <= 0.0:
                raise ValueError(f"{key} must be positive")
        for key in ("Hiso", "Hkin", "rho"):
            if values[key] < 0.0:
                raise ValueError(f"{key} must be non-negative")
        if not 0.0 <= values["nu"] < 0.5:
            raise ValueError("nu must be in [0, 0.5)")
        self.E = values["E"]
        self.nu = values["nu"]
        self.fy = values["fy"]
        self.Hiso = values["Hiso"]
        self.Hkin = values["Hkin"]
        self.rho = values["rho"]

    def to_tcl(self) -> str:
        """Render the material as an OpenSees ``J2PlateFibre`` command.

        Returns:
            str: Tcl command of this material.

        Raises:
            ValueError: If this material is not yet tagged by a manager.
        """
        return (
            f"nDMaterial J2PlateFibre {self._require_tag()} {self.E} {self.nu} {self.fy} "
            f"{self.Hiso} {self.Hkin} {self.rho}; # {self.user_name}"
        )

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        Args:
            out: Group ``/materials/nd/<tag>`` of the model file.
        """
        out.needs(1, 26)
        out.attributes(
            type="PlasticSteel",
            E=self.E,
            nu=self.nu,
            fy=self.fy,
            Hiso=self.Hiso,
            Hkin=self.Hkin,
            rho=self.rho,
        )


__all__ = ["PlasticSteelMaterial"]

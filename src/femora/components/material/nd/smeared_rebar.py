# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Reinforcing bars spread over a layer of a shell (OpenSees PlateRebar)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class SmearedRebarMaterial(Material):
    """A layer of parallel reinforcing bars in a reinforced concrete shell.

    The bars act along their direction only, with any uniaxial steel. The
    thickness of their layer in ``model.section.shell.layered`` is the bars'
    area per unit width: bars of area ``A`` at a spacing ``s`` make a layer of
    thickness ``A / s``.

    Tcl form:
        ``nDMaterial PlateRebar <tag> <uniTag> <angle>``

    Note:
        - The angle is measured from the section's x axis, which the shell
          element's ``local_axis`` sets.
        - OpenSees gives the bars no mass, so its command leaves ``rho`` out.

    Attributes:
        material: Uniaxial material of the bars.
        angle: Direction of the bars in degrees from the section's x axis.
        rho: Mass density of the bars.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        steel = model.material.uniaxial.steel02(user_name="B420", Fy=4.2e5, E0=2.0e8, b=0.01)
        vertical = model.material.nd.smeared_rebar(user_name="vertical", material=steel, angle=90.0)
        # Bars of 113 mm2 every 200 mm: a layer of 0.565 mm.
        print(vertical.angle)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    def __init__(
        self, user_name: str = "Unnamed", *, material: Material, angle: float, rho: float = 0.0
    ) -> None:
        """Create a layer material of parallel bars.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            material: Managed uniaxial material of the bars, created before
                this material.
            angle: Direction of the bars in degrees from the section's x axis.
            rho: Mass density of the bars, non-negative.

        Raises:
            ValueError: If ``material`` is not a uniaxial material, if a value
                is not finite, or if ``rho`` is negative.
        """
        super().__init__("nDMaterial", "SmearedRebar", user_name)
        if not isinstance(material, Material) or material.material_type != "uniaxialMaterial":
            raise ValueError("SmearedRebarMaterial requires a uniaxial material object")
        try:
            self.angle = float(angle)
            self.rho = float(rho)
        except (TypeError, ValueError) as exc:
            raise ValueError("angle and rho must be numeric") from exc
        if not (math.isfinite(self.angle) and math.isfinite(self.rho)):
            raise ValueError("angle and rho must be finite")
        if self.rho < 0.0:
            raise ValueError("rho must be non-negative")
        self.material = material

    def to_tcl(self) -> str:
        """Render the material as an OpenSees ``PlateRebar`` command.

        Returns:
            str: Tcl command naming the bars' uniaxial material.

        Raises:
            ValueError: If this material or the bars' material is not yet
                tagged by a manager.
        """
        return (
            f"nDMaterial PlateRebar {self._require_tag()} {self.material._require_tag()} {self.angle}; "
            f"# {self.user_name}"
        )

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        Args:
            out: Group ``/materials/nd/<tag>`` of the model file.
        """
        out.attributes(
            type="SmearedRebar",
            uniaxial=self.material._require_tag(),
            angle=self.angle,
            rho=self.rho if self.rho != 0.0 else None,
        )


__all__ = ["SmearedRebarMaterial"]

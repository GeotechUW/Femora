# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Uniaxial elastic-perfectly plastic material (OpenSees ``ElasticPP``)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class ElasticPPMaterial(Material):
    """Elastic response up to a constant yield stress.

    In a link the strain is a displacement and the stress a force, so the
    material is a friction law: the spring slips at the force ``E * epsyP``.

    Tcl form:
        ``uniaxialMaterial ElasticPP <tag> <E> <epsyP> <epsyN> <eps0>``

    Attributes:
        E: Elastic modulus.
        epsyP: Yield strain in tension.
        epsyN: Yield strain in compression, negative.
        eps0: Strain at which the stress is zero at the start.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        # Slips at 150 kN after 1 mm.
        friction = model.material.uniaxial.elastic_pp(user_name="friction", E=1.5e5, epsyP=1.0e-3)
        print(friction.E * friction.epsyP)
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
        epsyP: float,
        epsyN: float | None = None,
        eps0: float = 0.0,
    ) -> None:
        """Create an elastic-perfectly plastic material.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            E: Elastic modulus, positive.
            epsyP: Yield strain in tension, positive.
            epsyN: Yield strain in compression, negative. ``None`` takes
                ``-epsyP``.
            eps0: Strain at which the stress is zero at the start.

        Raises:
            ValueError: If a value is not a finite number, if ``E`` or
                ``epsyP`` is not positive, or if ``epsyN`` is not negative.
        """
        super().__init__("uniaxialMaterial", "ElasticPP", user_name)
        try:
            self.E = float(E)
            self.epsyP = float(epsyP)
            self.epsyN = -self.epsyP if epsyN is None else float(epsyN)
            self.eps0 = float(eps0)
        except (TypeError, ValueError) as exc:
            raise ValueError("E, epsyP, epsyN and eps0 must be numeric") from exc
        if not all(map(math.isfinite, (self.E, self.epsyP, self.epsyN, self.eps0))):
            raise ValueError("E, epsyP, epsyN and eps0 must be finite")
        if self.E <= 0.0 or self.epsyP <= 0.0:
            raise ValueError("E and epsyP must be positive")
        if self.epsyN >= 0.0:
            raise ValueError("epsyN must be negative")

    def to_tcl(self) -> str:
        """Render the material as an OpenSees ``ElasticPP`` command.

        Returns:
            str: Tcl command of this material.

        Raises:
            ValueError: If this material is not yet tagged by a manager.
        """
        return (
            f"uniaxialMaterial ElasticPP {self._require_tag()} {self.E} {self.epsyP} {self.epsyN} "
            f"{self.eps0}; # {self.user_name}"
        )

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        Args:
            out: Group ``/materials/uniaxial/<tag>`` of the model file.
        """
        out.attributes(type="ElasticPP", E=self.E, epsyP=self.epsyP, epsyN=self.epsyN, eps0=self.eps0)


__all__ = ["ElasticPPMaterial"]

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from typing import TYPE_CHECKING

from femora.core.material_base import Material
from femora.core.section_base import Section

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class ElasticMembranePlateSection(Section):
    """Linear elastic section for shell and plate elements.

    This section type represents a homogeneous elastic material that resists
    both membrane (in-plane) and plate (out-of-plane bending) actions. It is
    parameterized by material moduli and the section thickness.

    Tcl form:
        ``section ElasticMembranePlateSection <tag> <E> <nu> <h> <rho> [<Ep_mod>]``

    Note:
        - This section is ideal for modeling elastic slabs, diaphragms, and
          shear walls where nonlinear behavior is not expected.
        - `rho` is the mass density per unit volume.
        - `Ep_mod` scales the stiffness in bending alone, for example 0.35 for
          the cracked section of a slab whose in-plane stiffness stays whole.

    Tip:
        - Use this section with the elements of `model.element.shell` for
          walls, slabs, mats, tanks and tunnel linings.

    Example:
        ```python
        from femora.core.model import Model
        import femora.components.section.shell  # noqa: F401

        model = Model()
        sec = model.section.shell.elastic_membrane_plate(
            user_name="SlabSection",
            E=3600.0,
            nu=0.2,
            h=8.0,
            rho=0.00015,
        )
        print(sec.tag)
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
        h: float,
        rho: float,
        Ep_mod: float = 1.0,
    ):
        """Create an ElasticMembranePlateSection with validated constants.

        Args:
            user_name: Unique identifier for the section.
            E: Young's modulus of the shell material.
            nu: Poisson's ratio.
            h: Thickness of the shell.
            rho: Mass density (mass per unit volume).
            Ep_mod: Young's modulus in bending over ``E``.

        Raises:
            ValueError: If any parameter is not numeric, if E, h or Ep_mod are
                non-positive, if nu is not in [0, 0.5), or if rho is negative.
        """
        try:
            E = float(E)
            nu = float(nu)
            h = float(h)
            rho = float(rho)
            Ep_mod = float(Ep_mod)
        except (TypeError, ValueError) as exc:
            raise ValueError("ElasticMembranePlateSection parameters must be numeric") from exc
        if E <= 0:
            raise ValueError("E must be positive")
        if not (0 <= nu < 0.5):
            raise ValueError("nu must be in range [0, 0.5)")
        if h <= 0:
            raise ValueError("h must be positive")
        if rho < 0:
            raise ValueError("rho must be non-negative")
        if not Ep_mod > 0:
            raise ValueError("Ep_mod must be positive")

        super().__init__("section", "ElasticMembranePlateSection", user_name)
        self.E = E
        self.nu = nu
        self.h = h
        self.rho = rho
        self.Ep_mod = Ep_mod
        self.material = None

    def to_tcl(self) -> str:
        """Render the section as an OpenSees Tcl command.

        Returns:
            str: Tcl command string for this section.

        Raises:
            ValueError: If this section has not been added to a manager.
        """
        bending = f" {self.Ep_mod}" if self.Ep_mod != 1.0 else ""
        return f"section ElasticMembranePlateSection {self._require_tag()} {self.E} {self.nu} {self.h} {self.rho}{bending}; # {self.user_name}"

    def export(self, out: "ModelFileGroup") -> None:
        """Write this section into its group of a FemoraX model file.

        Args:
            out: Group ``/sections/<tag>`` of the model file.
        """
        out.attributes(
            type="ElasticMembranePlate",
            E=self.E,
            nu=self.nu,
            h=self.h,
            rho=self.rho,
            Ep_mod=self.Ep_mod if self.Ep_mod != 1.0 else None,
        )

    def get_materials(self) -> list[Material]:
        """Return materials used by this section.

        Returns:
            An empty list as this section defines its own elastic properties.
        """
        return []

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence, Tuple, Union

from femora.core.material_base import Material
from femora.core.section_base import Section

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class LayeredShellSection(Section):
    """Shell section made of layers, such as concrete and reinforcing bars.

    The layers are stacked through the thickness, from the bottom face to the
    top face along the shell's normal. Each layer follows its own material, so
    a reinforced concrete wall or slab cracks, yields and crushes layer by
    layer.

    Tcl form:
        ``section LayeredShell <tag> <nLayers> <matTag1> <thickness1> ... <matTagN> <thicknessN>``

    Note:
        - A layer's material is a concrete
          (``model.material.nd.plastic_damage_concrete``), a layer of bars
          (``model.material.nd.smeared_rebar``), a yielding steel plate
          (``model.material.nd.plastic_steel``) or an elastic one
          (``model.material.nd.elastic_isotropic``).
        - Every layer has one integration point at its middle: use about eight
          concrete layers for a section that bends.
        - OpenSees needs at least three layers.
        - The mass comes from the layers' densities and thicknesses.

    Attributes:
        layers: Layers as ``(material, thickness)`` pairs, from bottom to top.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        steel = model.material.uniaxial.steel02(user_name="B420", Fy=4.2e5, E0=2.0e8, b=0.01)
        vertical = model.material.nd.smeared_rebar(user_name="vertical", material=steel, angle=90.0)
        horizontal = model.material.nd.smeared_rebar(user_name="horizontal", material=steel, angle=0.0)
        concrete = model.material.nd.plastic_damage_concrete(
            user_name="C30", E=3.0e7, nu=0.2, rho=2.4, fc=3.0e4, MPa=1000.0, mm=0.001
        )
        # A 200 mm wall with bars of 113 mm2 every 200 mm on both faces, in both directions.
        mesh = [(vertical, 0.000565), (horizontal, 0.000565)]
        wall = model.section.shell.layered(
            user_name="wall",
            layers=[(concrete, 0.03), *mesh, *[(concrete, 0.035)] * 4, *reversed(mesh), (concrete, 0.03)],
        )
        print(wall.thickness)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "thickness"],
    }

    _LAYER_MATERIALS = ("PlasticDamageConcrete", "SmearedRebar", "PlasticSteel", "ElasticIsotropic")

    def __init__(
        self,
        user_name: str = "Unnamed",
        *,
        layers: Sequence[Tuple[Union[int, str, Material], float]],
    ):
        """Create a layered shell section.

        Args:
            user_name: Unique identifier for the section.
            layers: Layers as ``(material, thickness)`` pairs from the bottom
                face to the top face; a material is an object, a tag or a name.

        Raises:
            ValueError: If there is no layer, if a material cannot be resolved
                or is not a layer material, or if a thickness is not positive.
        """
        resolved = []
        for index, layer in enumerate(layers, start=1):
            try:
                material_input, thickness = layer
                thickness = float(thickness)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Layer {index} must be a (material, thickness) pair") from exc
            material = self.resolve_material(material_input)
            if material is None or material.material_name not in self._LAYER_MATERIALS:
                raise ValueError(
                    f"Layer {index} needs one of the materials {', '.join(self._LAYER_MATERIALS)}"
                )
            if not (math.isfinite(thickness) and thickness > 0.0):
                raise ValueError(f"The thickness of layer {index} must be positive")
            resolved.append((material, thickness))
        if not resolved:
            raise ValueError("LayeredShellSection needs at least one layer")

        super().__init__("section", "LayeredShell", user_name)
        self.layers = resolved
        self.material = resolved[0][0]

    @property
    def thickness(self) -> float:
        """Return the section's thickness, the sum of its layers'."""
        return sum(thickness for _, thickness in self.layers)

    def to_tcl(self) -> str:
        """Render the section as an OpenSees Tcl command.

        Returns:
            str: Tcl command string for this section.

        Raises:
            ValueError: If this section has not been added to a manager, or if
                it has fewer than the three layers OpenSees needs.
        """
        if len(self.layers) < 3:
            raise ValueError(f"OpenSees needs at least 3 layers in section '{self.user_name}'")
        layers = " ".join(f"{material._require_tag()} {thickness}" for material, thickness in self.layers)
        return f"section LayeredShell {self._require_tag()} {len(self.layers)} {layers}; # {self.user_name}"

    def export(self, out: "ModelFileGroup") -> None:
        """Write this section into its group of a FemoraX model file.

        Args:
            out: Group ``/sections/<tag>`` of the model file.
        """
        out.attributes(type="LayeredShell")
        out.dataset("thickness", [thickness for _, thickness in self.layers], "float64")
        out.dataset("materials", [material._require_tag() for material, _ in self.layers], "int32")

    def get_materials(self) -> list[Material]:
        """Return the materials of the layers.

        Returns:
            Every material once, in the order of its first layer.
        """
        return list(dict.fromkeys(material for material, _ in self.layers))

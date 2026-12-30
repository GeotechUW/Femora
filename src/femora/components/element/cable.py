# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

import math
from typing import TYPE_CHECKING, List

from femora.core.element_base import Element

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class CableElement(Element):
    """Straight piece of cable that moves and turns without limit.

    This two-node element carries tension only, along the line between its
    displaced nodes, so it goes slack and tightens again. It serves the pieces
    of a suspension bridge's main cable, hangers, stays and tie-downs. With
    ``compression`` it carries both signs, as a pinned bar does.

    ``tension`` is the force in the geometry of the model. In a bridge drawn as
    it stands, it balances the dead load; in a cable of unstretched length
    ``L`` between nodes at a distance ``d`` it is ``EA * (d / L - 1)``, which
    is negative when the cable hangs loose.

    Tcl form:
        ``element corotTruss <tag> <iNode> <jNode> 1.0 <matTag> -rho <rho>``

    Note:
        - The Tcl form of each cable brings its own ``Elastic`` material, in an
          ``InitStrainMaterial`` when it has a tension, with tags of 10^9 and
          above.
        - Its weight is a nodal load, as for beams and trusses.
        - A node between cables alone has no stiffness against rotation. Use
          3 DOFs per node there, or fix the rotations.

    Attributes:
        EA: Axial stiffness of the unstressed cable.
        rho: Mass per unit length.
        tension: Force in the geometry of the model.
        compression: Whether the element carries compression too.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        hanger = model.element.beam.cable(ndof=3, EA=2.0e5, rho=0.008, tension=50.0)
        line = model.meshpart.line.single_line(
            user_name="hanger", element=hanger, z0=0.0, z1=10.0, number_of_lines=1
        )
        print(line.mesh.n_cells)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__", "get_mass_per_length"],
    }

    _MATERIAL_TAGS = 10**9
    _TENSION_TAGS = 1_500_000_000

    def __init__(
        self,
        ndof: int,
        EA: float,
        rho: float,
        *,
        tension: float = 0.0,
        compression: bool = False,
        **kwargs,
    ):
        """Create a cable from its stiffness, mass and tension.

        Args:
            ndof: Number of DOFs per node. Must be 3 or 6.
            EA: Axial stiffness of the unstressed cable, positive.
            rho: Mass per unit length, positive.
            tension: Force in the geometry of the model; negative for a cable
                that hangs loose.
            compression: ``True`` for a bar that carries compression too.
            **kwargs: Additional element parameters stored on the base element.

        Raises:
            ValueError: If ``ndof`` is not 3 or 6, if a value is not finite, if
                ``EA`` or ``rho`` is not positive, or if ``EA + tension`` is
                not positive.
        """
        if ndof not in (3, 6):
            raise ValueError(f"CableElement requires 3 or 6 DOFs, but got {ndof}")
        try:
            self.EA, self.rho, self.tension = float(EA), float(rho), float(tension)
        except (TypeError, ValueError) as exc:
            raise ValueError("EA, rho and tension must be numeric") from exc
        if not all(map(math.isfinite, (self.EA, self.rho, self.tension))):
            raise ValueError("EA, rho and tension must be finite")
        if self.EA <= 0.0 or self.rho <= 0.0:
            raise ValueError("EA and rho must be positive")
        if self.EA + self.tension <= 0.0:
            raise ValueError("EA + tension must be positive")
        self.compression = bool(compression)

        super().__init__("Cable", ndof, **kwargs)

    def to_tcl(self, tag: int, nodes: List[int]) -> str:
        """Render the element as OpenSees Tcl commands.

        OpenSees measures the strain from the length in the model, so its bar
        has the stiffness ``EA + tension``.

        Args:
            tag: Assigned element tag.
            nodes: Two node tags ``[iNode, jNode]``.

        Returns:
            str: Tcl commands of the cable's material and of its
            ``corotTruss`` element, one per line.

        Raises:
            ValueError: If ``nodes`` does not contain exactly two node tags.
        """
        if len(nodes) != 2:
            raise ValueError("CableElement requires exactly 2 nodes")
        stiffness = self.EA + self.tension
        material = self._MATERIAL_TAGS + tag
        commands = [
            f"uniaxialMaterial Elastic {material} {stiffness} 0.0 {stiffness if self.compression else 0.0}"
        ]
        if self.tension != 0.0:
            initial = self._TENSION_TAGS + tag
            commands.append(
                f"uniaxialMaterial InitStrainMaterial {initial} {material} {self.tension / stiffness}"
            )
            material = initial
        commands.append(f"element corotTruss {tag} {nodes[0]} {nodes[1]} 1.0 {material} -rho {self.rho}")
        return "\n".join(commands)

    def export(self, out: ModelFileGroup) -> None:
        """Write this element definition into its group of a FemoraX model file.

        Args:
            out: Group ``/elements/<index>`` of the model file.
        """
        out.needs(1, 26)
        out.attributes(
            type="Cable",
            EA=self.EA,
            rho=self.rho,
            compression=True if self.compression else None,
        )
        if self.tension != 0.0:
            out.dataset("tension", [self.tension], "float64")

    def get_mass_per_length(self) -> float:
        """Return the mass per unit length of this cable.

        Returns:
            Mass per unit length from ``rho``.
        """
        return self.rho


__all__ = ["CableElement"]

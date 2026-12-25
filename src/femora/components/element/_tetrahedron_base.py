# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Shared behavior of the 3D tetrahedral elements."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, List, Sequence, Tuple

from femora.core.element_base import Element
from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class TetrahedronBase(Element):
    """Validation and rendering shared by the tetrahedral elements.

    A concrete element gives its OpenSees command name and its node order.
    Mesh cells keep VTK's node order; ``solver_nodes`` puts a cell's nodes in
    the order the solvers read.

    Attributes:
        b1: Constant body force in the global x-direction.
        b2: Constant body force in the global y-direction.
        b3: Constant body force in the global z-direction.
    """

    COMMAND: ClassVar[str]
    NODE_ORDER: ClassVar[Tuple[int, ...]]

    def __init__(
        self,
        ndof: int,
        material: Material,
        b1: float = 0.0,
        b2: float = 0.0,
        b3: float = 0.0,
        **kwargs,
    ):
        """Create a tetrahedral element with validated material and body forces.

        Args:
            ndof: Number of DOFs per node. Must be 3 for this element.
            material: Managed 3D ``nDMaterial`` assigned to the element.
            b1: Constant body force in the global x-direction.
            b2: Constant body force in the global y-direction.
            b3: Constant body force in the global z-direction.
            **kwargs: Additional element parameters stored on the base element.

        Raises:
            ValueError: If the material is incompatible, if ``ndof`` is not 3,
                or if any provided parameter is invalid.
        """
        if not self._is_material_compatible(material):
            raise ValueError(
                f"Material {material.user_name} with type {material.material_type} "
                f"is not compatible with {type(self).__name__}"
            )
        if ndof != 3:
            raise ValueError(f"{type(self).__name__} requires 3 DOFs, but got {ndof}")

        self.b1 = float(b1)
        self.b2 = float(b2)
        self.b3 = float(b3)

        super().__init__(self.COMMAND, ndof, material, **kwargs)

    def solver_nodes(self, nodes: Sequence[int]) -> List[int]:
        """Return the nodes of one mesh cell in the order the solvers read.

        Args:
            nodes: Node tags of the cell in VTK's order.

        Returns:
            list[int]: The same node tags in OpenSees order.

        Raises:
            ValueError: If the number of nodes is not the element's.
        """
        if len(nodes) != len(self.NODE_ORDER):
            raise ValueError(
                f"{self.COMMAND} element requires {len(self.NODE_ORDER)} nodes, but got {len(nodes)}"
            )
        return [int(nodes[k]) for k in self.NODE_ORDER]

    def to_tcl(self, tag: int, nodes: List[int]) -> str:
        """Render the element as an OpenSees Tcl command.

        Args:
            tag: Assigned element tag.
            nodes: Node tags of the mesh cell, in VTK's order.

        Returns:
            str: Tcl ``element`` command for this element; body forces are
            omitted when they are all zero.

        Raises:
            ValueError: If the number of nodes is not the element's.
        """
        nodes_str = " ".join(str(node) for node in self.solver_nodes(nodes))
        cmd = f"element {self.COMMAND} {tag} {nodes_str} {self._material.tag}"
        if self.b1 != 0.0 or self.b2 != 0.0 or self.b3 != 0.0:
            cmd += f" {self.b1} {self.b2} {self.b3}"
        return cmd

    def export(self, out: "ModelFileGroup") -> None:
        """Write this element definition into its group of a FemoraX model file.

        The body force applies to every element of the definition; the
        exporter writes the elements' tags and nodes.

        Args:
            out: Group ``/elements/<index>`` of the model file.
        """
        out.attributes(
            type=self.COMMAND,
            material=self._material.tag,
            body_force=[self.b1, self.b2, self.b3],
        )

    @classmethod
    def _is_material_compatible(cls, material: Material) -> bool:
        """Check whether the material is a 3D ``nDMaterial``.

        Args:
            material: Material instance to validate.

        Returns:
            bool: ``True`` when ``material.material_type == 'nDMaterial'``.
        """
        return material.material_type == "nDMaterial"

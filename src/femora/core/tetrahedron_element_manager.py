# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from femora.core.element_manager import ElementManager
    from femora.core.material_base import Material
    from femora.components.element.four_node_tetrahedron import FourNodeTetrahedronElement
    from femora.components.element.ten_node_tetrahedron import TenNodeTetrahedronElement


class TetrahedronElementManager:
    """Create tetrahedral definitions through ``model.element.tetrahedron``.

    Tetrahedra mesh the shapes that bricks cannot, such as piles through
    layers, pits, dams and foundations of any plan. Pass a managed nD material
    object, preferably from the same Model; integer material tags are resolved
    through that model's material registry. Mesh geometry is supplied later
    through ``model.meshpart``: the rectangular volume parts cut their boxes
    into tetrahedra, and ``general.external_mesh`` takes meshes made elsewhere.

    Example:
        ```python
        from femora import Model

        model = Model()
        soil = model.material.nd.elastic_isotropic(user_name="soil", E=1e5, nu=0.3, rho=1.8)
        tet = model.element.tetrahedron.ten_node(ndof=3, material=soil, b3=-9.81 * 1.8)
        assert tet.get_material() is soil
        ```
    """

    __doc_controls__ = {"summary": True, "members": ["four_node", "ten_node"]}

    def __init__(self, manager: "ElementManager") -> None:
        self._manager = manager

    def four_node(
        self,
        ndof: int,
        material: Material | int | str,
        *,
        b1: float = 0.0,
        b2: float = 0.0,
        b3: float = 0.0,
    ) -> FourNodeTetrahedronElement:
        """Create a 4-node tetrahedron, whose strain is constant.

        Args:
            ndof: Number of DOFs per node. Must be 3 for this element.
            material: Managed 3D ``nDMaterial`` assigned to the element.
            b1: Constant body force in the global x-direction.
            b2: Constant body force in the global y-direction.
            b3: Constant body force in the global z-direction.

        Raises:
            ValueError: If the material is incompatible, if ``ndof`` is not 3,
                or if any provided parameter is invalid.

        Returns:
            component (FourNodeTetrahedronElement): Registered definition; no solver is launched.
        """
        from femora.components.element.four_node_tetrahedron import FourNodeTetrahedronElement

        mat = self._manager._resolve_materials(material)
        component = FourNodeTetrahedronElement(ndof, mat, b1=b1, b2=b2, b3=b3)
        self._manager.add(component)
        return component

    def ten_node(
        self,
        ndof: int,
        material: Material | int | str,
        *,
        b1: float = 0.0,
        b2: float = 0.0,
        b3: float = 0.0,
    ) -> TenNodeTetrahedronElement:
        """Create a 10-node tetrahedron with quadratic shape functions.

        Args:
            ndof: Number of DOFs per node. Must be 3 for this element.
            material: Managed 3D ``nDMaterial`` assigned to the element.
            b1: Constant body force in the global x-direction.
            b2: Constant body force in the global y-direction.
            b3: Constant body force in the global z-direction.

        Raises:
            ValueError: If the material is incompatible, if ``ndof`` is not 3,
                or if any provided parameter is invalid.

        Returns:
            component (TenNodeTetrahedronElement): Registered definition; no solver is launched.
        """
        from femora.components.element.ten_node_tetrahedron import TenNodeTetrahedronElement

        mat = self._manager._resolve_materials(material)
        component = TenNodeTetrahedronElement(ndof, mat, b1=b1, b2=b2, b3=b3)
        self._manager.add(component)
        return component


__all__ = ["TetrahedronElementManager"]

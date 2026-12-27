# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from typing import TYPE_CHECKING, Mapping, Sequence

if TYPE_CHECKING:
    from femora.core.element_manager import ElementManager
    from femora.components.element.asd_embedded_node import ASDEmbeddedNodeElement3D
    from femora.components.element.embedded_node_contact import EmbeddedNodeContact3D
    from femora.components.element.ghost_node import GhostNodeElement
    from femora.components.element.link import LinkElement
    from femora.core.material_base import Material


class SpecialElementManager:
    """Create auxiliary/contact definitions through ``model.element.special``.

    Each factory registers a reusable definition in the parent ElementManager.
    It does not find contact surfaces, construct connectivity, or install a
    node/beam-solid interface. Use component-specific documentation to select
    compatible DOFs, geometry, penalty parameters, and solver capabilities.
    """

    __doc_controls__ = {
        "summary": True,
        "members": [
            "ghost_node",
            "asd_embedded_node",
            "embedded_node_contact",
            "link",
        ],
    }

    def __init__(self, manager: "ElementManager") -> None:
        self._manager = manager

    def ghost_node(self, ndof: int) -> GhostNodeElement:
        """Create a GhostNodeElement with merge-protected sentinel DOF metadata.

        Args:
            ndof: Real number of DOFs per node written during Tcl export. Must
                be 3 or 6.

        Raises:
            ValueError: If ``ndof`` is not 3 or 6.

        Returns:
            component (GhostNodeElement): Registered definition; no solver is launched.
        """
        from femora.components.element.ghost_node import GhostNodeElement

        component = GhostNodeElement(ndof)
        self._manager.add(component)
        return component

    def asd_embedded_node(
        self,
        ndof: int,
        *,
        rot: bool = False,
        p: bool = False,
        K: float | None = None,
        KP: float | None = None,
    ) -> ASDEmbeddedNodeElement3D:
        """Create an ASDEmbeddedNodeElement3D with validated constraint options.

        Args:
            ndof: Number of DOFs per node. Must be 3, 4, or 6.
            rot: Whether to constrain rotational DOFs at the embedded node.
            p: Whether to constrain pressure DOFs.
            K: Optional user-defined penalty stiffness for displacement
                constraints.
            KP: Optional user-defined penalty stiffness for pressure
                constraints.

        Raises:
            ValueError: If ``ndof`` is unsupported.

        Returns:
            component (ASDEmbeddedNodeElement3D): Registered definition; no solver is launched.
        """
        from femora.components.element.asd_embedded_node import ASDEmbeddedNodeElement3D

        component = ASDEmbeddedNodeElement3D(ndof, rot=rot, p=p, K=K, KP=KP)
        self._manager.add(component)
        return component

    def embedded_node_contact(
        self,
        ndof: int,
        Kn: float,
        Kt: float,
        mu: float,
        *,
        orient: list[float] | tuple[float, float, float] | None = None,
        orient_map: dict[int, list[float]] | None = None,
        int_type: int = 0,
        scale_map: dict[int, float] | None = None,
    ) -> EmbeddedNodeContact3D:
        """Register an embedded-node contact definition.

        Args:
            ndof (int): Nodal degrees of freedom.
            Kn (float): Normal penalty parameter in consistent component units.
            Kt (float): Tangential penalty parameter.
            mu (float): Friction coefficient.
            orient (list[float] | tuple[float, float, float] | None): Contact normal.
            orient_map (dict[int, list[float]] | None): Per-element normal overrides.
            int_type (int): Contact integration selector.
            scale_map (dict[int, float] | None): Factor per constrained node
                tag multiplying ``Kn`` and ``Kt``, such as a tributary area.

        Returns:
            element (EmbeddedNodeContact3D): Registered definition. Penalty
                calibration, connectivity, and time-step stability remain the
                modeler's responsibility; constructor errors propagate.

        """
        from femora.components.element.embedded_node_contact import EmbeddedNodeContact3D

        component = EmbeddedNodeContact3D(
            ndof=ndof,
            Kn=Kn,
            Kt=Kt,
            mu=mu,
            orient=orient,
            orient_map=orient_map,
            int_type=int_type,
            scale_map=scale_map,
        )
        self._manager.add(component)
        return component

    def link(
        self,
        ndof: int,
        springs: Mapping[int, Material],
        *,
        local_x: Sequence[float] = (1.0, 0.0, 0.0),
        local_y: Sequence[float] = (0.0, 1.0, 0.0),
        position: float = 0.5,
    ) -> LinkElement:
        """Create springs between two nodes, such as a damper or a sliding bearing.

        Args:
            ndof: Number of DOFs per node. Must be 3 or 6.
            springs: Uniaxial material of each spring by its direction: 1, 2
                and 3 for displacements along the local x, y and z axes; 4, 5
                and 6 for rotations about them, with 6 DOFs per node only.
            local_x: Direction ``[x, y, z]`` of the local x axis.
            local_y: Vector ``[x, y, z]`` in the local x-y plane, not parallel
                to ``local_x``.
            position: Where the springs act, from 0 at node i to 1 at node j.

        Raises:
            ValueError: If ``ndof`` is not 3 or 6, if there is no spring, if a
                direction does not exist for ``ndof``, if a material is not
                one of the uniaxial laws of links, if the axes are zero or
                parallel, or if ``position`` is not between 0 and 1.

        Returns:
            component (LinkElement): Registered definition; no solver is launched.
        """
        from femora.components.element.link import LinkElement

        component = LinkElement(ndof, springs, local_x=local_x, local_y=local_y, position=position)
        self._manager.add(component)
        return component


__all__ = ["SpecialElementManager"]

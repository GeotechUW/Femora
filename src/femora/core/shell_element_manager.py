# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from femora.core.element_manager import ElementManager
    from femora.core.section_base import Section
    from femora.components.element.four_node_shell import FourNodeShellElement
    from femora.components.element.three_node_shell import ThreeNodeShellElement


class ShellElementManager:
    """Create shell definitions for walls and slabs through ``model.element.shell``.

    Pass a shell section object, tag or name: an elastic one from
    ``model.section.shell.elastic_membrane_plate`` or a layered one, such as
    reinforced concrete, from ``model.section.shell.layered``. Mesh geometry is
    supplied later through ``model.meshpart.surface`` or
    ``model.meshpart.general.external_mesh``.

    Example:
        ```python
        from femora import Model

        model = Model()
        section = model.section.shell.elastic_membrane_plate(
            user_name="wall", E=3.0e7, nu=0.2, h=0.25, rho=2.4,
        )
        shell = model.element.shell.four_node(ndof=6, section=section)
        assert shell.get_section() is section
        ```
    """

    __doc_controls__ = {"summary": True, "members": ["four_node", "three_node"]}

    def __init__(self, manager: "ElementManager") -> None:
        self._manager = manager

    def four_node(
        self,
        ndof: int,
        section: Section | int | str,
        *,
        local_axis: Sequence[float] | None = None,
    ) -> FourNodeShellElement:
        """Create a 4-node shell, the element to prefer for walls and slabs.

        Args:
            ndof: Number of DOFs per node. Must be 6 for this element.
            section: Shell section object, tag or name.
            local_axis: Direction ``[x, y, z]`` whose part in the shell is the
                section's x axis: the direction from which the angles of
                reinforcing bars and the recorded section forces are measured.
                ``None`` keeps the element's own axes, which follow its nodes.

        Raises:
            ValueError: If ``ndof`` is not 6, if the section cannot be resolved
                or is not a shell section, or if ``local_axis`` is not three
                finite numbers that are not all zero.

        Returns:
            component (FourNodeShellElement): Registered definition; no solver is launched.
        """
        from femora.components.element.four_node_shell import FourNodeShellElement

        sec = self._manager._resolve_section(section)
        component = FourNodeShellElement(ndof, sec, local_axis=local_axis)
        self._manager.add(component)
        return component

    def three_node(
        self,
        ndof: int,
        section: Section | int | str,
        *,
        local_axis: Sequence[float] | None = None,
    ) -> ThreeNodeShellElement:
        """Create a 3-node shell, for the parts that quads cannot mesh.

        Args:
            ndof: Number of DOFs per node. Must be 6 for this element.
            section: Shell section object, tag or name.
            local_axis: Direction ``[x, y, z]`` whose part in the shell is the
                section's x axis: the direction from which the angles of
                reinforcing bars and the recorded section forces are measured.
                ``None`` keeps the element's own axes, which follow its nodes.

        Raises:
            ValueError: If ``ndof`` is not 6, if the section cannot be resolved
                or is not a shell section, or if ``local_axis`` is not three
                finite numbers that are not all zero.

        Returns:
            component (ThreeNodeShellElement): Registered definition; no solver is launched.
        """
        from femora.components.element.three_node_shell import ThreeNodeShellElement

        sec = self._manager._resolve_section(section)
        component = ThreeNodeShellElement(ndof, sec, local_axis=local_axis)
        self._manager.add(component)
        return component


__all__ = ["ShellElementManager"]

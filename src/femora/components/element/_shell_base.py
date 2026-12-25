# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Shared behavior of the shell elements."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, ClassVar, List, Optional, Sequence, Tuple

from femora.core.element_base import Element
from femora.core.section_base import Section

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class ShellBase(Element):
    """Validation and rendering shared by the shell elements.

    A concrete element gives its name in the model file, its OpenSees command
    name and its number of nodes.

    Attributes:
        local_axis: Direction whose part in the shell is the section's x axis,
            or ``None`` for the element's own axes.
    """

    NAME: ClassVar[str]
    COMMAND: ClassVar[str]
    NODES: ClassVar[int]
    SECTIONS: ClassVar[Tuple[str, ...]] = ("ElasticMembranePlateSection", "LayeredShell")

    def __init__(
        self,
        ndof: int,
        section: Section,
        local_axis: Optional[Sequence[float]] = None,
        **kwargs,
    ):
        """Create a shell element with a validated section and orientation.

        Args:
            ndof: Number of DOFs per node. Must be 6 for this element.
            section: Managed shell section: an elastic membrane-plate or a
                layered shell section.
            local_axis: Direction ``[x, y, z]`` whose part in the shell is the
                section's x axis: the direction from which the angles of
                reinforcing bars and the recorded section forces are measured.
                ``None`` keeps the element's own axes, which follow its nodes.
            **kwargs: Additional element parameters stored on the base element.

        Raises:
            ValueError: If ``ndof`` is not 6, if the section is not a shell
                section, or if ``local_axis`` is not three finite numbers that
                are not all zero.
        """
        name = type(self).__name__
        if ndof != 6:
            raise ValueError(f"{name} requires 6 DOFs, but got {ndof}")
        if not isinstance(section, Section):
            raise ValueError(
                f"{name} requires a managed Section object; pass it directly or use model.element.shell"
            )
        if section.section_name not in self.SECTIONS:
            raise ValueError(
                f"Section {section.user_name} of type {section.section_name} is not a shell section; "
                f"{name} takes {' or '.join(self.SECTIONS)}"
            )

        self.local_axis = None
        if local_axis is not None:
            axis = [float(value) for value in local_axis]
            if len(axis) != 3 or not all(map(math.isfinite, axis)) or not any(axis):
                raise ValueError("local_axis must be three finite numbers that are not all zero")
            self.local_axis = axis

        super().__init__(self.NAME, ndof, section=section, **kwargs)

    def to_tcl(self, tag: int, nodes: List[int]) -> str:
        """Render the element as an OpenSees Tcl command.

        Args:
            tag: Assigned element tag.
            nodes: Node tags in order around the shell.

        Returns:
            str: Tcl ``element`` command for this element, with ``-local`` when
            a local axis is given.

        Raises:
            ValueError: If the number of nodes is not the element's.
        """
        if len(nodes) != self.NODES:
            raise ValueError(f"{self.NAME} element requires {self.NODES} nodes, but got {len(nodes)}")
        nodes_str = " ".join(str(node) for node in nodes)
        cmd = f"element {self.COMMAND} {tag} {nodes_str} {self._section.tag}"
        if self.local_axis is not None:
            cmd += " -local " + " ".join(str(value) for value in self.local_axis)
        return cmd

    def export(self, out: "ModelFileGroup") -> None:
        """Write this element definition into its group of a FemoraX model file.

        Args:
            out: Group ``/elements/<index>`` of the model file.
        """
        out.attributes(type=self.NAME, section=self._section.tag, local_axis=self.local_axis)

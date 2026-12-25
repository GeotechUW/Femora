# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from femora.components.element._shell_base import ShellBase


class FourNodeShellElement(ShellBase):
    """4-node shell for walls, slabs, mats, tanks and tunnel linings.

    The element carries in-plane forces, bending and transverse shear, with
    6 DOFs per node, so walls and slabs share nodes with beams and columns. It
    is OpenSees' ASDShellQ4: it does not lock in thin shells, it follows
    in-plane bending of walls with few elements across them, and it accepts
    warped shapes. Displacements are small.

    Tcl form:
        ``element ASDShellQ4 <tag> <n1> <n2> <n3> <n4> <secTag> [-local <x> <y> <z>]``

    Note:
        - Requires a shell section
          (``model.section.shell.elastic_membrane_plate`` or
          ``model.section.shell.layered``) and exactly 6 DOFs per node.
        - The mass comes from the section's density and thickness. A shell has
          no body force: give its weight as nodal loads.
        - Its cells are ``pyvista.CellType.QUAD`` cells, with the nodes in
          order around the shell.

    Attributes:
        local_axis: Direction whose part in the shell is the section's x axis,
            or ``None`` for the element's own axes.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        concrete = model.section.shell.elastic_membrane_plate(
            user_name="Wall",
            E=3.0e7,
            nu=0.2,
            h=0.25,
            rho=2.4,
        )
        ele = model.element.shell.four_node(
            ndof=6,
            section=concrete,
            local_axis=[1.0, 0.0, 0.0],
        )
        print(ele.tag)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
        "inherited_members": ["__init__"],
    }

    NAME = "FourNodeShell"
    COMMAND = "ASDShellQ4"
    NODES = 4

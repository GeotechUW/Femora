# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from femora.components.element._shell_base import ShellBase


class ThreeNodeShellElement(ShellBase):
    """3-node shell for the parts of walls and slabs that quads cannot mesh.

    The element carries in-plane forces, bending and transverse shear, with
    6 DOFs per node. It is OpenSees' ASDShellT3. Coarse meshes of it are too
    stiff where a thin shell curves in two directions; prefer
    ``FourNodeShellElement`` and use triangles around openings and at skew
    edges. Displacements are small.

    Tcl form:
        ``element ASDShellT3 <tag> <n1> <n2> <n3> <secTag> [-local <x> <y> <z>]``

    Note:
        - Requires a shell section
          (``model.section.shell.elastic_membrane_plate`` or
          ``model.section.shell.layered``) and exactly 6 DOFs per node.
        - The mass comes from the section's density and thickness. A shell has
          no body force: give its weight as nodal loads.
        - Its cells are ``pyvista.CellType.TRIANGLE`` cells: the surface mesh
          parts cut each quad into two triangles for it, and
          ``external_mesh`` takes triangulated surfaces.

    Attributes:
        local_axis: Direction whose part in the shell is the section's x axis,
            or ``None`` for the element's own axes.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        concrete = model.section.shell.elastic_membrane_plate(
            user_name="Slab",
            E=3.0e7,
            nu=0.2,
            h=0.2,
            rho=2.4,
        )
        ele = model.element.shell.three_node(ndof=6, section=concrete)
        print(ele.tag)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
        "inherited_members": ["__init__"],
    }

    NAME = "ThreeNodeShell"
    COMMAND = "ASDShellT3"
    NODES = 3

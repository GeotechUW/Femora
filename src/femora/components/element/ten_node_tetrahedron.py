# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from femora.components.element._tetrahedron_base import TetrahedronBase


class TenNodeTetrahedronElement(TetrahedronBase):
    """10-node tetrahedron with quadratic shape functions for 3D continua.

    Four integration points and a node on every edge make it accurate in
    bending and in soil that deforms at constant volume, where the 4-node
    tetrahedron is too stiff. Its edges may be curved. A mesh of cells twice
    as large as those of a brick mesh has about the same number of nodes.

    Tcl form:
        ``element TenNodeTetrahedron <tag> <n1> ... <n10> <matTag> [<b1> <b2> <b3>]``

    Note:
        - Requires a 3D ``nDMaterial`` and exactly 3 DOFs per node.
        - Its cells are ``pyvista.CellType.QUADRATIC_TETRA`` cells in VTK's
          node order, as mesh generators such as Gmsh give them through
          PyVista. OpenSees numbers the last two edge nodes the other way
          round; Femora reorders them when the model is written.
        - Body forces are constant in global coordinates and omitted from the
          Tcl command when zero.

    Attributes:
        b1: Constant body force in the global x-direction.
        b2: Constant body force in the global y-direction.
        b3: Constant body force in the global z-direction.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        soil = model.material.nd.elastic_isotropic(
            user_name="Soil",
            E=5.0e4,
            nu=0.3,
            rho=1.8,
        )
        ele = model.element.tetrahedron.ten_node(ndof=3, material=soil, b3=-9.81 * 1.8)
        print(ele.tag)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
        "inherited_members": ["__init__"],
    }

    COMMAND = "TenNodeTetrahedron"
    NODE_ORDER = (0, 1, 2, 3, 4, 5, 6, 7, 9, 8)

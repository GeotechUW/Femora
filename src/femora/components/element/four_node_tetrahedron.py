# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from femora.components.element._tetrahedron_base import TetrahedronBase


class FourNodeTetrahedronElement(TetrahedronBase):
    """4-node tetrahedron with linear shape functions for 3D continua.

    The strain is constant in the element. It fills shapes that bricks cannot
    mesh, but it is too stiff in bending and where the soil deforms at constant
    volume, such as undrained clay and plastic flow. Use it to fill; for the
    ground that matters prefer bricks, or ``TenNodeTetrahedronElement`` where
    bricks do not fit.

    Tcl form:
        ``element FourNodeTetrahedron <tag> <n1> ... <n4> <matTag> [<b1> <b2> <b3>]``

    Note:
        - Requires a 3D ``nDMaterial`` and exactly 3 DOFs per node.
        - Its cells are ``pyvista.CellType.TETRA`` cells: the rectangular
          volume mesh parts cut their boxes into six tetrahedra each, and
          ``external_mesh`` takes tetrahedral meshes.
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
        ele = model.element.tetrahedron.four_node(ndof=3, material=soil, b3=-9.81 * 1.8)
        print(ele.tag)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
        "inherited_members": ["__init__"],
    }

    COMMAND = "FourNodeTetrahedron"
    NODE_ORDER = (0, 1, 2, 3)

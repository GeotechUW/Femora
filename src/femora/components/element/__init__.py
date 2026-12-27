"""---
icon: material/vector-triangle
---

Element component package for Femora.

This package contains runtime finite-element definitions that are created
through [ElementManager][femora.core.element_manager.ElementManager] and
exported to OpenSees Tcl as ``element`` commands. Components are grouped into
beam, brick, tetrahedron, shell, and special-purpose families.

Normal runtime usage should go through a [Model][femora.core.model.Model]
instance and its element manager entry points, such as
``model.element.beam.*``, ``model.element.brick.*``,
``model.element.tetrahedron.*``, ``model.element.shell.*``, and
``model.element.special.*``.
"""

from femora.core.element_base import Element
from .ssp_brick import SSPbrickElement
from .std_brick import stdBrickElement
from .pml_3d import PML3DElement
from .four_node_tetrahedron import FourNodeTetrahedronElement
from .ten_node_tetrahedron import TenNodeTetrahedronElement
from .four_node_shell import FourNodeShellElement
from .three_node_shell import ThreeNodeShellElement
from .asd_embedded_node import ASDEmbeddedNodeElement3D
from .embedded_node_contact import EmbeddedNodeContact3D
from .disp_beam_column import DispBeamColumnElement
from .force_beam_column import ForceBeamColumnElement
from .elastic_beam_column import ElasticBeamColumnElement
from .ghost_node import GhostNodeElement
from .truss import TrussElement
from .cable import CableElement
from .link import LinkElement
from .node_contact import NodeContactElement

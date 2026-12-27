"""---
icon: material/atom-variant
---

Material component package for Femora.

This package contains runtime material component classes that are registered
through [MaterialManager][femora.core.material_manager.MaterialManager] and
exported to OpenSees Tcl as ``nDMaterial`` or ``uniaxialMaterial`` commands.

Normal runtime usage should go through a [Model][femora.core.model.Model]
instance and its material manager entry points, such as
``model.material.nd.*`` and ``model.material.uniaxial.*``. Direct imports from
this package are mainly useful for typed references, tests, and low-level
component work.

This package includes:
- [femora.components.material.nd][]: continuum nD materials for solid elements
- [femora.components.material.uniaxial][]: uniaxial materials for truss,
  spring, and fiber models
"""

from femora.components.material.nd import (
    DruckerPragerMaterial,
    ElasticIsotropicMaterial,
    J2CyclicBoundingSurfaceMaterial,
    ManzariDafaliasMaterial,
    PlasticDamageConcreteMaterial,
    PlasticSteelMaterial,
    PressureDependMultiYield02Material,
    PressureDependMultiYield03Material,
    PressureDependMultiYieldMaterial,
    PressureIndependMultiYieldMaterial,
    SmearedRebarMaterial,
)
from femora.components.material.uniaxial import (
    Concrete02Material,
    ElasticPPMaterial,
    ElasticUniaxialMaterial,
    Steel01Material,
    Steel02Material,
)

__all__ = [
    "Concrete02Material",
    "DruckerPragerMaterial",
    "ElasticIsotropicMaterial",
    "ElasticPPMaterial",
    "ElasticUniaxialMaterial",
    "J2CyclicBoundingSurfaceMaterial",
    "ManzariDafaliasMaterial",
    "PlasticDamageConcreteMaterial",
    "PlasticSteelMaterial",
    "PressureDependMultiYield02Material",
    "PressureDependMultiYield03Material",
    "PressureDependMultiYieldMaterial",
    "PressureIndependMultiYieldMaterial",
    "SmearedRebarMaterial",
    "Steel01Material",
    "Steel02Material",
]

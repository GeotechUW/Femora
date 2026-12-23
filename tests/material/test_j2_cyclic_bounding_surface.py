# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tests for J2CyclicBoundingSurfaceMaterial: its Tcl form and its model-file export."""

import h5py
import numpy as np
import pytest

from femora.components.material.nd import J2CyclicBoundingSurfaceMaterial
from femora.core.model import Model
from femora.io.model_file import ModelFile


@pytest.fixture(autouse=True)
def manager():
    mm = Model()
    mm.clear_model()
    yield mm.material
    mm.clear_model()


def clay():
    return dict(G=4.0e4, K=1.0e5, Su=40.0, Den=1.7, h=1.0, m=1.0, h0=0.0, chi=0.0, beta=0.5)


def test_j2_cyclic_to_tcl_and_material_stage(manager):
    mat = manager.add(J2CyclicBoundingSurfaceMaterial(user_name="Clay", **clay()))
    assert mat.to_tcl() == (
        f"nDMaterial J2CyclicBoundingSurface {mat.tag} 40000.0 100000.0 40.0 1.7 "
        "1.0 1.0 0.0 0.0 0.5; # Clay"
    )
    assert mat.updateMaterialStage("Plastic") == f"updateMaterialStage -material {mat.tag} -stage 1"


def test_j2_cyclic_export_writes_the_schema_attributes(manager, tmp_path):
    mat = manager.add(J2CyclicBoundingSurfaceMaterial(user_name="Clay", **clay()))
    path = tmp_path / "materials.h5"
    with ModelFile(str(path)) as out:
        mat.export(out.group("j2"))
    with h5py.File(path, "r") as f:
        attrs = f["j2"].attrs
        assert dict(attrs) == dict(clay(), type="J2CyclicBoundingSurface")
        for key in clay():
            assert attrs[key].dtype == np.float64, key


@pytest.mark.parametrize(
    "bad, message",
    [
        (dict(h=-1.0), "'h' = -1.0 must not be negative"),
        (dict(m=-0.5), "'m' = -0.5 must not be negative"),
        (dict(h0=-0.1), "'h0' = -0.1 must not be negative"),
        (dict(chi=-0.01), "'chi' = -0.01 must not be negative"),
        (dict(Su=float("inf")), "'Su' = inf must be finite"),
    ],
)
def test_j2_cyclic_export_refuses_values_the_model_file_does_not_accept(manager, tmp_path, bad, message):
    mat = manager.add(J2CyclicBoundingSurfaceMaterial(user_name="Clay", **dict(clay(), **bad)))
    with ModelFile(str(tmp_path / "materials.h5")) as out:
        with pytest.raises(ValueError, match=message):
            mat.export(out.group("j2"))

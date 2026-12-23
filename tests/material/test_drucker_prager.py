# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tests for DruckerPragerMaterial: its Tcl form and its model-file export."""

import h5py
import numpy as np
import pytest

from femora.components.material.nd import DruckerPragerMaterial
from femora.core.model import Model
from femora.io.model_file import ModelFile


@pytest.fixture(autouse=True)
def manager():
    mm = Model()
    mm.clear_model()
    yield mm.material
    mm.clear_model()


def sand():
    return dict(k=27777.78, G=9259.26, sigmaY=5.0, rho=0.398, theta=1.0, density=1.8)


def test_drucker_prager_to_tcl(manager):
    mat = manager.add(DruckerPragerMaterial(user_name="DP", **sand()))
    assert mat.to_tcl() == (
        f"nDMaterial DruckerPrager {mat.tag} 27777.78 9259.26 5.0 0.398 0.398 "
        "0.0 0.0 0.0 0.0 0.0 1.0 1.8 101.0; # DP"
    )


def test_drucker_prager_has_no_material_stage(manager):
    mat = manager.add(DruckerPragerMaterial(user_name="DP", **sand()))
    assert mat.updateMaterialStage("Elastic") == ""
    assert mat.updateMaterialStage("Plastic") == ""


def test_drucker_prager_export_writes_the_schema_attributes(manager, tmp_path):
    mat = manager.add(DruckerPragerMaterial(user_name="DP", **sand()))
    path = tmp_path / "materials.h5"
    with ModelFile(str(path)) as out:
        mat.export(out.group("dp"))
    with h5py.File(path, "r") as f:
        attrs = f["dp"].attrs
        assert dict(attrs) == {
            "type": "DruckerPrager",
            "k": 27777.78,
            "G": 9259.26,
            "sigmaY": 5.0,
            "rho": 0.398,
            "rhoBar": 0.398,
            "Kinf": 0.0,
            "Ko": 0.0,
            "delta1": 0.0,
            "delta2": 0.0,
            "H": 0.0,
            "theta": 1.0,
            "density": 1.8,
            "atmPressure": 101.0,
        }
        for key, value in attrs.items():
            if key != "type":
                assert value.dtype == np.float64, key


@pytest.mark.parametrize(
    "bad, message",
    [
        (dict(atmPressure=0.0), "'atmPressure' = 0.0 must be positive"),
        (dict(k=float("inf")), "'k' = inf must be finite"),
        (dict(H=float("nan")), "'H' = nan must be finite"),
    ],
)
def test_drucker_prager_export_refuses_values_the_model_file_does_not_accept(manager, tmp_path, bad, message):
    mat = manager.add(DruckerPragerMaterial(user_name="DP", **dict(sand(), **bad)))
    with ModelFile(str(tmp_path / "materials.h5")) as out:
        with pytest.raises(ValueError, match=message):
            mat.export(out.group("dp"))

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tests for PressureDependMultiYield03Material using the manager-owned architecture."""

import h5py
import numpy as np
import pytest

from femora.components.material.nd import PressureDependMultiYield03Material
from femora.core.model import Model
from femora.io.model_file import ModelFile


@pytest.fixture(autouse=True)
def manager():
    mm = Model()
    mm.clear_model()
    yield mm.material
    mm.clear_model()


def base_params():
    return dict(
        nd=3,
        rho=1.9,
        refShearModul=9.0e4,
        refBulkModul=2.2e5,
        frictionAng=32.0,
        peakShearStra=0.1,
        refPress=101.0,
        pressDependCoe=0.5,
        PTAng=26.0,
        mType=0,
        ca=0.067,
        cb=5.0,
        cc=0.23,
        cd=16.0,
        ce=2.0,
        da=0.06,
        db=3.0,
        dc=-0.3,
    )


def test_pdmy03_tag_none_before_add_and_to_tcl_needs_a_manager():
    mat = PressureDependMultiYield03Material(user_name="Unmanaged", **base_params())
    assert mat.tag is None
    with pytest.raises(ValueError, match="managed"):
        mat.to_tcl()


def test_pdmy03_to_tcl_writes_every_optional_argument_with_its_default(manager):
    mat = manager.add(PressureDependMultiYield03Material(user_name="Sand", **base_params()))
    assert mat.to_tcl() == (
        f"nDMaterial PressureDependMultiYield03 {mat.tag} 3 1.9 90000.0 220000.0 "
        "32.0 0.1 101.0 0.5 26.0 0 0.067 5.0 0.23 16.0 2.0 0.06 3.0 -0.3 20 "
        "1.0 0.0 101.0 1.73; # Sand"
    )


def test_pdmy03_to_tcl_with_backbone_pairs_and_optionals(manager):
    params = base_params()
    params.update(
        mType=2,
        noYieldSurf=-2,
        pairs=[1.0e-4, 0.95, 1.0e-2, 0.4],
        liquefac1=0.8,
        liquefac2=0.2,
        pa=100.0,
        c=0.5,
    )
    mat = manager.add(PressureDependMultiYield03Material(user_name="Backbone", **params))
    assert mat.to_tcl() == (
        f"nDMaterial PressureDependMultiYield03 {mat.tag} 3 1.9 90000.0 220000.0 "
        "32.0 0.1 101.0 0.5 26.0 2 0.067 5.0 0.23 16.0 2.0 0.06 3.0 -0.3 -2 "
        "0.0001 0.95 0.01 0.4 0.8 0.2 100.0 0.5; # Backbone"
    )


def test_pdmy03_factory_registers_the_material():
    model = Model()
    mat = model.material.nd.pressure_depend_multi_yield03(user_name="sand", **base_params())
    assert isinstance(mat, PressureDependMultiYield03Material)
    assert model.material.get_by_name("sand") is mat
    assert mat.params["c"] == 1.73


def test_pdmy03_material_stage_commands(manager):
    mat = manager.add(PressureDependMultiYield03Material(user_name="Staged", **base_params()))
    assert mat.updateMaterialStage("Elastic") == f"updateMaterialStage -material {mat.tag} -stage 0"
    assert mat.updateMaterialStage("plastic") == f"updateMaterialStage -material {mat.tag} -stage 1"
    assert mat.updateMaterialStage("other") == ""


@pytest.mark.parametrize(
    "bad_params, message",
    [
        (dict(dc=None), "requires the 'dc'"),
        (dict(nd=1), "'nd' must be 2"),
        (dict(mType=3), "'mType' must be 0"),
        (dict(mType=0.5), "'mType' must be 0"),
        (dict(rho=-1.0), "'rho' must be non-negative"),
        (dict(refShearModul=0.0), "'refShearModul' must be positive"),
        (dict(refPress=-1.0), "'refPress' must be positive"),
        (dict(frictionAng=90.0), "'frictionAng' must be in degrees within"),
        (dict(PTAng=91.0), "'PTAng' must be in degrees within"),
        (dict(pressDependCoe=-0.5), "'pressDependCoe' must be non-negative"),
        (dict(ca="x"), "It must be numeric"),
        (dict(cd=float("-inf")), "'cd' must be finite"),
        (dict(noYieldSurf=-40), "noYieldSurf"),
        (dict(noYieldSurf=-1, pairs=[(1.0e-4, 0.0)]), "Each Gs must be in"),
        (dict(pa=0.0), "'pa' must be positive"),
        (dict(c=-1.0), "'c' must be non-negative"),
    ],
)
def test_pdmy03_validation(bad_params, message):
    params = base_params()
    params.update(bad_params)
    with pytest.raises(ValueError, match=message):
        PressureDependMultiYield03Material(user_name="Bad", **params)


def test_pdmy03_export_writes_the_schema_attributes(manager, tmp_path):
    auto = manager.add(PressureDependMultiYield03Material(user_name="Auto", **base_params()))
    params = base_params()
    params.update(mType=1, noYieldSurf=-1, pairs=[(1.0e-3, 0.5)])
    backbone = manager.add(PressureDependMultiYield03Material(user_name="Backbone", **params))
    path = tmp_path / "materials.h5"
    with ModelFile(str(path)) as out:
        auto.export(out.group("auto"))
        backbone.export(out.group("backbone"))
    with h5py.File(path, "r") as f:
        assert dict(f["auto"].attrs) == {
            "type": "PressureDependMultiYield03",
            "nd": 3,
            "rho": 1.9,
            "refShearModul": 9.0e4,
            "refBulkModul": 2.2e5,
            "frictionAng": 32.0,
            "peakShearStra": 0.1,
            "refPress": 101.0,
            "pressDependCoe": 0.5,
            "PTAng": 26.0,
            "mType": 0,
            "ca": 0.067,
            "cb": 5.0,
            "cc": 0.23,
            "cd": 16.0,
            "ce": 2.0,
            "da": 0.06,
            "db": 3.0,
            "dc": -0.3,
            "noYieldSurf": 20,
            "liquefac1": 1.0,
            "liquefac2": 0.0,
            "pa": 101.0,
            "c": 1.73,
        }
        for key in ("nd", "mType", "noYieldSurf"):
            assert f["auto"].attrs[key].dtype == np.int32
        assert f["auto"].attrs["cb"].dtype == np.float64
        assert "pairs" not in f["auto"]
        assert f["backbone"].attrs["mType"] == 1
        assert f["backbone"]["pairs"][()].tolist() == [[1.0e-3, 0.5]]

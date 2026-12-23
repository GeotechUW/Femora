# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tests for PressureDependMultiYield02Material using the manager-owned architecture."""

import h5py
import numpy as np
import pytest

from femora.components.material.nd import PressureDependMultiYield02Material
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
        rho=1.7,
        refShearModul=6.0e4,
        refBulkModul=1.6e5,
        frictionAng=31.0,
        peakShearStra=0.1,
        refPress=101.0,
        pressDependCoe=0.5,
        PTAng=31.0,
        contrac1=0.087,
        contrac3=0.18,
        dilat1=0.0,
        dilat3=0.0,
    )


def test_pdmy02_tag_none_before_add_and_to_tcl_needs_a_manager():
    mat = PressureDependMultiYield02Material(user_name="Unmanaged", **base_params())
    assert mat.tag is None
    with pytest.raises(ValueError, match="managed"):
        mat.to_tcl()


def test_pdmy02_to_tcl_writes_every_optional_argument_with_its_default(manager):
    mat = manager.add(PressureDependMultiYield02Material(user_name="Loose", **base_params()))
    assert mat.to_tcl() == (
        f"nDMaterial PressureDependMultiYield02 {mat.tag} 3 1.7 60000.0 160000.0 "
        "31.0 0.1 101.0 0.5 31.0 0.087 0.18 0.0 0.0 20 "
        "5.0 3.0 1.0 0.0 0.6 0.9 0.02 0.7 101.0 0.1; # Loose"
    )


def test_pdmy02_to_tcl_with_backbone_pairs_and_optionals(manager):
    params = base_params()
    params.update(
        noYieldSurf=-2,
        pairs=[(1.0e-4, 0.95), (1.0e-2, 0.4)],
        contrac2=4.0,
        dilat2=2.0,
        liquefac1=0.9,
        liquefac2=0.1,
        e=0.85,
        cs1=0.8,
        cs2=0.03,
        cs3=0.6,
        pa=100.0,
        c=0.2,
    )
    mat = manager.add(PressureDependMultiYield02Material(user_name="Backbone", **params))
    assert mat.to_tcl() == (
        f"nDMaterial PressureDependMultiYield02 {mat.tag} 3 1.7 60000.0 160000.0 "
        "31.0 0.1 101.0 0.5 31.0 0.087 0.18 0.0 0.0 -2 0.0001 0.95 0.01 0.4 "
        "4.0 2.0 0.9 0.1 0.85 0.8 0.03 0.6 100.0 0.2; # Backbone"
    )


def test_pdmy02_factory_registers_the_material():
    model = Model()
    mat = model.material.nd.pressure_depend_multi_yield02(user_name="sand", **base_params())
    assert isinstance(mat, PressureDependMultiYield02Material)
    assert model.material.get_by_name("sand") is mat
    assert mat.params["c"] == 0.1


def test_pdmy02_material_stage_commands(manager):
    mat = manager.add(PressureDependMultiYield02Material(user_name="Staged", **base_params()))
    assert mat.updateMaterialStage("Elastic") == f"updateMaterialStage -material {mat.tag} -stage 0"
    assert mat.updateMaterialStage("plastic") == f"updateMaterialStage -material {mat.tag} -stage 1"
    assert mat.updateMaterialStage("other") == ""


@pytest.mark.parametrize(
    "bad_params, message",
    [
        (dict(contrac1=None), "requires the 'contrac1'"),
        (dict(nd=4), "'nd' must be 2"),
        (dict(rho=-1.0), "'rho' must be non-negative"),
        (dict(refShearModul=0.0), "'refShearModul' must be positive"),
        (dict(refBulkModul=-1.0), "'refBulkModul' must be positive"),
        (dict(peakShearStra=0.0), "'peakShearStra' must be positive"),
        (dict(refPress=0.0), "'refPress' must be positive"),
        (dict(frictionAng=0.0), "'frictionAng' must be in degrees within"),
        (dict(frictionAng=90.0), "'frictionAng' must be in degrees within"),
        (dict(PTAng=0.0), "'PTAng' must be in degrees within"),
        (dict(pressDependCoe=-0.1), "'pressDependCoe' must be non-negative"),
        (dict(dilat1="x"), "It must be numeric"),
        (dict(contrac3=float("inf")), "'contrac3' must be finite"),
        (dict(noYieldSurf=0), "noYieldSurf"),
        (dict(noYieldSurf=40), "noYieldSurf"),
        (dict(noYieldSurf=2.5), "must be an integer"),
        (dict(noYieldSurf=-2), "pairs"),
        (dict(noYieldSurf=-1, pairs=[0.0, 0.5]), "Each gamma must be positive"),
        (dict(noYieldSurf=-1, pairs=[1.0e-4, 1.2]), "Each Gs must be in"),
        (dict(e=-0.1), "'e' must be non-negative"),
        (dict(cs2=-0.1), "'cs2' must be non-negative"),
        (dict(c=-0.1), "'c' must be non-negative"),
        (dict(pa=0.0), "'pa' must be positive"),
        (dict(liquefac2=float("nan")), "'liquefac2' must be finite"),
    ],
)
def test_pdmy02_validation(bad_params, message):
    params = base_params()
    params.update(bad_params)
    with pytest.raises(ValueError, match=message):
        PressureDependMultiYield02Material(user_name="Bad", **params)


def test_pdmy02_export_writes_the_schema_attributes(manager, tmp_path):
    auto = manager.add(PressureDependMultiYield02Material(user_name="Auto", **base_params()))
    params = base_params()
    params.update(noYieldSurf=-2, pairs=[1.0e-4, 0.95, 1.0e-2, 0.4], e=0.85)
    backbone = manager.add(PressureDependMultiYield02Material(user_name="Backbone", **params))
    path = tmp_path / "materials.h5"
    with ModelFile(str(path)) as out:
        auto.export(out.group("auto"))
        backbone.export(out.group("backbone"))
    with h5py.File(path, "r") as f:
        attrs = dict(f["auto"].attrs)
        assert attrs == {
            "type": "PressureDependMultiYield02",
            "nd": 3,
            "rho": 1.7,
            "refShearModul": 6.0e4,
            "refBulkModul": 1.6e5,
            "frictionAng": 31.0,
            "peakShearStra": 0.1,
            "refPress": 101.0,
            "pressDependCoe": 0.5,
            "PTAng": 31.0,
            "contrac1": 0.087,
            "contrac3": 0.18,
            "dilat1": 0.0,
            "dilat3": 0.0,
            "noYieldSurf": 20,
            "contrac2": 5.0,
            "dilat2": 3.0,
            "liquefac1": 1.0,
            "liquefac2": 0.0,
            "e": 0.6,
            "cs1": 0.9,
            "cs2": 0.02,
            "cs3": 0.7,
            "pa": 101.0,
            "c": 0.1,
        }
        assert f["auto"].attrs["nd"].dtype == np.int32
        assert f["auto"].attrs["noYieldSurf"].dtype == np.int32
        assert f["auto"].attrs["dilat1"].dtype == np.float64
        assert "pairs" not in f["auto"]
        assert f["backbone"].attrs["noYieldSurf"] == -2
        assert f["backbone"].attrs["e"] == 0.85
        pairs = f["backbone"]["pairs"]
        assert pairs.dtype == np.float64
        assert pairs[()].tolist() == [[1.0e-4, 0.95], [1.0e-2, 0.4]]

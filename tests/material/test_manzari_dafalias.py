# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Tests for ManzariDafaliasMaterial using the manager-owned architecture."""

import h5py
import numpy as np
import pytest

from femora.components.material.nd import ManzariDafaliasMaterial
from femora.core.model import Model
from femora.io.model_file import ModelFile


@pytest.fixture(autouse=True)
def manager():
    mm = Model()
    mm.clear_model()
    yield mm.material
    mm.clear_model()


def toyoura():
    """Toyoura sand (Dafalias and Manzari 2004), kPa and Mg/m^3."""
    return dict(
        G0=125.0,
        nu=0.05,
        e_init=0.8,
        Mc=1.25,
        c=0.712,
        lambda_c=0.019,
        e0=0.934,
        ksi=0.7,
        P_atm=100.0,
        m=0.01,
        h0=7.05,
        Ch=0.968,
        nb=1.1,
        A0=0.704,
        nd=3.5,
        z_max=4.0,
        cz=600.0,
        Rho=1.42,
    )


def test_manzari_dafalias_tag_none_before_add_and_to_tcl_needs_a_manager():
    mat = ManzariDafaliasMaterial(user_name="Unmanaged", **toyoura())
    assert mat.tag is None
    with pytest.raises(ValueError, match="managed"):
        mat.to_tcl()


def test_manzari_dafalias_to_tcl_writes_the_options_with_their_defaults(manager):
    mat = manager.add(ManzariDafaliasMaterial(user_name="Toyoura", **toyoura()))
    assert mat.to_tcl() == (
        f"nDMaterial ManzariDafalias {mat.tag} 125.0 0.05 0.8 1.25 0.712 0.019 0.934 0.7 "
        "100.0 0.01 7.05 0.968 1.1 0.704 3.5 4.0 600.0 1.42 1 0 1 1e-07 1e-07; # Toyoura"
    )


def test_manzari_dafalias_to_tcl_with_options(manager):
    params = toyoura()
    params.update(IntScheme=2, TanType=2, JacoType=0, TolF=1.0e-8, TolR=1.0e-9)
    mat = manager.add(ManzariDafaliasMaterial(user_name="Implicit", **params))
    assert mat.to_tcl().endswith(" 1.42 2 2 0 1e-08 1e-09; # Implicit")


def test_manzari_dafalias_factory_registers_the_material():
    model = Model()
    mat = model.material.nd.manzari_dafalias(user_name="sand", **toyoura())
    assert isinstance(mat, ManzariDafaliasMaterial)
    assert model.material.get_by_name("sand") is mat
    assert (mat.params["IntScheme"], mat.params["TanType"], mat.params["JacoType"]) == (1, 0, 1)


def test_manzari_dafalias_material_stage_commands(manager):
    mat = manager.add(ManzariDafaliasMaterial(user_name="Staged", **toyoura()))
    assert mat.updateMaterialStage("Elastic") == f"updateMaterialStage -material {mat.tag} -stage 0"
    assert mat.updateMaterialStage("plastic") == f"updateMaterialStage -material {mat.tag} -stage 1"
    assert mat.updateMaterialStage("other") == ""


@pytest.mark.parametrize(
    "bad_params, message",
    [
        (dict(z_max=None), "requires the 'z_max'"),
        (dict(G0=0.0), "'G0' must be positive"),
        (dict(e_init=0.0), "'e_init' must be positive"),
        (dict(Mc=-1.0), "'Mc' must be positive"),
        (dict(c=0.0), "'c' must be positive"),
        (dict(P_atm=0.0), "'P_atm' must be positive"),
        (dict(nu=0.5), "'nu' must be within"),
        (dict(nu=-1.0), "'nu' must be within"),
        (dict(m=-0.01), "'m' must be non-negative"),
        (dict(Rho=-1.0), "'Rho' must be non-negative"),
        (dict(h0="x"), "It must be numeric"),
        (dict(cz=float("inf")), "'cz' must be finite"),
        (dict(IntScheme=1.5), "'IntScheme' must be an integer"),
        (dict(TanType="elastic"), "'TanType' must be an integer"),
        (dict(TolF=0.0), "'TolF' must be positive"),
        (dict(TolR=-1.0e-7), "'TolR' must be positive"),
    ],
)
def test_manzari_dafalias_validation(bad_params, message):
    params = toyoura()
    params.update(bad_params)
    with pytest.raises(ValueError, match=message):
        ManzariDafaliasMaterial(user_name="Bad", **params)


def test_manzari_dafalias_export_writes_the_schema_attributes(manager, tmp_path):
    mat = manager.add(ManzariDafaliasMaterial(user_name="Toyoura", **toyoura()))
    path = tmp_path / "materials.h5"
    with ModelFile(str(path)) as out:
        mat.export(out.group("md"))
    expected = dict(toyoura(), type="ManzariDafalias", IntScheme=1, TanType=0, JacoType=1, TolF=1.0e-7, TolR=1.0e-7)
    with h5py.File(path, "r") as f:
        attrs = f["md"].attrs
        assert dict(attrs) == expected
        for key in ("IntScheme", "TanType", "JacoType"):
            assert attrs[key].dtype == np.int32
        for key in toyoura():
            assert attrs[key].dtype == np.float64
        assert attrs["TolF"].dtype == np.float64

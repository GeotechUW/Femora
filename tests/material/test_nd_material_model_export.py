# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The soil materials of schema 1.22 written by ``model.export`` into a whole model file."""

import femora.components.element.std_brick  # noqa: F401
import h5py
import pytest

from femora.core.model import Model
from femora.io.model_file import SCHEMA_VERSION

MATERIALS = {
    "drucker_prager": (
        "DruckerPrager",
        dict(k=27777.78, G=9259.26, sigmaY=5.0, rho=0.398, theta=1.0, density=1.8),
        False,
    ),
    "j2_cyclic_bounding_surface": (
        "J2CyclicBoundingSurface",
        dict(G=4.0e4, K=1.0e5, Su=40.0, Den=1.7, h=1.0, m=1.0, h0=0.0, chi=0.0, beta=0.5),
        True,
    ),
    "pressure_depend_multi_yield02": (
        "PressureDependMultiYield02",
        dict(
            nd=3, rho=1.7, refShearModul=6.0e4, refBulkModul=1.6e5, frictionAng=31.0,
            peakShearStra=0.1, refPress=101.0, pressDependCoe=0.5, PTAng=31.0,
            contrac1=0.087, contrac3=0.18, dilat1=0.0, dilat3=0.0,
            noYieldSurf=-2, pairs=[(1.0e-4, 0.95), (1.0e-2, 0.4)],
        ),
        True,
    ),
    "pressure_depend_multi_yield03": (
        "PressureDependMultiYield03",
        dict(
            nd=3, rho=1.9, refShearModul=9.0e4, refBulkModul=2.2e5, frictionAng=32.0,
            peakShearStra=0.1, refPress=101.0, pressDependCoe=0.5, PTAng=26.0, mType=2,
            ca=0.067, cb=5.0, cc=0.23, cd=16.0, ce=2.0, da=0.06, db=3.0, dc=-0.3,
        ),
        True,
    ),
    "manzari_dafalias": (
        "ManzariDafalias",
        dict(
            G0=125.0, nu=0.05, e_init=0.8, Mc=1.25, c=0.712, lambda_c=0.019, e0=0.934,
            ksi=0.7, P_atm=100.0, m=0.01, h0=7.05, Ch=0.968, nb=1.1, A0=0.704, nd=3.5,
            z_max=4.0, cz=600.0, Rho=1.42,
        ),
        True,
    ),
}


def _column(tmp_path, factory, params):
    """A 1 x 1 x 2 column of one soil material, switched to its plastic stage, then at rest."""
    model = Model(model_name=f"column_{factory}", model_path=str(tmp_path))
    soil = getattr(model.material.nd, factory)(user_name="soil", **params)
    brick = model.element.brick.std(ndof=3, material=soil, b3=-17.0, lumped=True)
    model.meshpart.volume.uniform_rectangular_grid(
        user_name="column", element=brick, region=None,
        x_min=0.0, x_max=1.0, y_min=0.0, y_max=1.0, z_min=-2.0, z_max=0.0, nx=1, ny=1, nz=2,
    )
    model.assembler.create_section(meshparts=["column"], num_partitions=0, merge_points=True)
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    model.constraint.sp.fix_macro_z_min(dofs=[1, 1, 1], tol=1.0e-6)
    model.process.add_step(model.actions.update_material_stage_to_plastic(), "Plastic")
    model.process.add_step(model.analysis.gravity(plastic=False), "At rest")
    return model, soil


@pytest.mark.parametrize("factory", sorted(MATERIALS))
def test_model_export_writes_each_soil_material(tmp_path, factory):
    kind, params, staged = MATERIALS[factory]
    model, soil = _column(tmp_path, factory, params)
    assert model.export() is True
    with h5py.File(tmp_path / f"column_{factory}.femorax.h5", "r") as f:
        assert tuple(f.attrs["schema_version"]) == SCHEMA_VERSION == (1, 22)
        group = f[f"materials/nd/{soil.tag}"]
        assert group.attrs["type"] == kind
        assert group.attrs["femora_name"] == "soil"
        for key, value in params.items():
            if key == "pairs":
                assert group["pairs"][()].tolist() == [list(pair) for pair in value]
            else:
                assert group.attrs[key] == value, key
        assert f["elements/000000"].attrs["material"] == soil.tag
        stage = f["process/000000"]
        assert stage.attrs["kind"] == "update_material_stage" and stage.attrs["stage"] == 1
        assert list(stage["materials"][()]) == ([soil.tag] if staged else [])

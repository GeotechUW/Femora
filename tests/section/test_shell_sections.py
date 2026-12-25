# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The materials and sections of shells."""

import numpy as np
import pytest

from femora.components.material.nd._concrete_laws import concrete_laws
from femora.core.model import Model

STRENGTH = dict(E=3.0e7, nu=0.2, rho=2.4, fc=3.0e4, MPa=1000.0, mm=0.001)
POINTS = dict(
    tension_strain=[0.0, 1.0e-4, 1.0e-3],
    tension_stress=[0.0, 3.0, 0.1],
    compression_strain=[0.0, 5.0e-4, 2.0e-3, 1.0e-2],
    compression_stress=[0.0, 15.0, 30.0, 5.0],
)


def test_concrete_from_its_strength_does_not_depend_on_the_units():
    model = Model()
    metres = model.material.nd.plastic_damage_concrete(user_name="kPa, m", **STRENGTH)
    millimetres = model.material.nd.plastic_damage_concrete(
        user_name="MPa, mm", E=3.0e4, nu=0.2, rho=2.4e-9, fc=30.0, MPa=1.0, mm=1.0
    )
    assert metres.params["lch_ref"] == pytest.approx(0.1) and millimetres.params["lch_ref"] == 100.0
    for side in ("tension", "compression"):
        a, b = getattr(metres, side), getattr(millimetres, side)
        np.testing.assert_allclose(a.strain, b.strain, rtol=1e-12)
        np.testing.assert_allclose(a.stress, 1000.0 * np.array(b.stress), rtol=1e-12)
        np.testing.assert_allclose(a.damage, b.damage, atol=1e-12)
    assert max(millimetres.compression.stress) == 30.0
    assert max(millimetres.tension.stress) == pytest.approx(0.3 * 30.0 ** (2.0 / 3.0))


@pytest.mark.parametrize("fc", [15.0, 30.0, 60.0])
@pytest.mark.parametrize("lch_ref", [50.0, 100.0, 200.0])
def test_a_crack_takes_the_fracture_energy(fc, lch_ref):
    E, ft = 21500.0 * (fc / 10.0) ** (1.0 / 3.0), 0.3 * fc ** (2.0 / 3.0)
    tension, compression = concrete_laws(E, fc, ft, lch_ref)
    strain, stress = np.array(tension.strain[:-1]), np.array(tension.stress[:-1])
    energy = np.sum(0.5 * (stress[1:] + stress[:-1]) * np.diff(strain)) * lch_ref
    assert energy == pytest.approx(0.073 * fc**0.18, rel=0.01)
    for law in (tension, compression):
        assert len(law.strain) <= 15 and np.all(np.diff(law.strain) > 0.0)
        assert law.damage[0] == law.damage[1] == 0.0 or law.damage[1] < 1e-12
        assert np.all(np.diff(law.damage) >= 0.0) and law.damage[-1] < 1.0
        # Unloading ends at a permanent strain between zero and the strain itself.
        e, s, d = (np.array(values[1:]) for values in law)
        permanent = e - s / ((1.0 - d) * E)
        assert np.all(permanent > -1e-12) and np.all(permanent < e)
    # The curve in compression starts with the slope E and is flat at the strength.
    assert compression.stress[1] / compression.strain[1] == pytest.approx(E)


def test_concrete_by_points():
    model = Model()
    concrete = model.material.nd.plastic_damage_concrete(user_name="C30", E=3.0e4, nu=0.2, Kc=0.7, **POINTS)
    assert concrete.params["lch_ref"] is None
    assert concrete.to_tcl() == (
        "nDMaterial ASDConcrete3D 1 30000.0 0.2 -Te 0.0 0.0001 0.001 -Ts 0.0 3.0 0.1 -Td 0.0 0.0 0.0 "
        "-Ce 0.0 0.0005 0.002 0.01 -Cs 0.0 15.0 30.0 5.0 -Cd 0.0 0.0 0.0 0.0 -rho 0.0 -Kc 0.7 -cdf 0.0; # C30"
    )
    fitted = model.material.nd.plastic_damage_concrete(user_name="fitted", E=3.0e4, nu=0.2, lch_ref=200, **POINTS)
    assert "-autoRegularization 200.0; # fitted" in fitted.to_tcl()


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(E=0.0), "'E' must be greater than 0"),
        (dict(nu=0.5), "'nu' must be less than 0.5"),
        (dict(rho=-1.0), "'rho' must be at least 0"),
        (dict(Kc=1.2), "'Kc' must be at most 1"),
        (dict(cdf=float("nan")), "'cdf' must be finite"),
        (dict(fc="strong"), "'fc' must be numeric"),
        (dict(MPa=None), "fc needs MPa and mm"),
        (dict(fc=None), "used with fc only"),
        (dict(fc=None, MPa=None, mm=None), "Give fc, or tension_strain"),
        (dict(tension_strain=[0.0, 1.0e-4]), "either fc or the points"),
        (dict(E=1.0e6), "E is too low"),
        (dict(fc=6.0e4, lch_ref=0.4), "too large for the energies"),
    ],
)
def test_concrete_refuses_values_it_cannot_use(change, message):
    with pytest.raises(ValueError, match=message):
        Model().material.nd.plastic_damage_concrete(**{**STRENGTH, **change})


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(tension_stress=[0.0, 3.0]), "same number of points"),
        (dict(tension_strain=[0.0, 1.0e-3, 1.0e-4]), "must grow"),
        (dict(tension_stress=[0.0, 0.0, 0.0]), "positive strain and stress"),
        (dict(compression_damage=[0.0, 0.0, 0.0, 1.1]), "'compression_damage' must be at most 1"),
        (dict(tension_strain=list(range(16)), tension_stress=[1.0] * 16), "1 to 15 points"),
    ],
)
def test_concrete_refuses_bad_points(change, message):
    with pytest.raises(ValueError, match=message):
        Model().material.nd.plastic_damage_concrete(E=3.0e4, nu=0.2, **{**POINTS, **change})


def test_smeared_rebar():
    model = Model()
    steel = model.material.uniaxial.steel01(user_name="steel", Fy=4.2e5, E0=2.0e8, b=0.01)
    bars = model.material.nd.smeared_rebar(user_name="vertical", material=steel, angle=90)
    assert bars.to_tcl() == "nDMaterial PlateRebar 2 1 90.0; # vertical"
    with pytest.raises(ValueError, match="uniaxial material"):
        model.material.nd.smeared_rebar(user_name="other", material=bars, angle=0.0)
    with pytest.raises(ValueError, match="rho must be non-negative"):
        model.material.nd.smeared_rebar(user_name="other", material=steel, angle=0.0, rho=-1.0)
    with pytest.raises(ValueError, match="finite"):
        model.material.nd.smeared_rebar(user_name="other", material=steel, angle=float("inf"))


def test_layered_section():
    model = Model()
    steel = model.material.uniaxial.steel01(user_name="steel", Fy=4.2e5, E0=2.0e8, b=0.01)
    bars = model.material.nd.smeared_rebar(user_name="bars", material=steel, angle=0.0)
    concrete = model.material.nd.plastic_damage_concrete(user_name="C30", **STRENGTH)
    wall = model.section.shell.layered(user_name="wall", layers=[(concrete, 0.1), ("bars", 5e-4), (concrete.tag, 0.1)])
    assert wall.layers == [(concrete, 0.1), (bars, 5e-4), (concrete, 0.1)]
    assert wall.thickness == pytest.approx(0.2005)
    assert wall.get_materials() == [concrete, bars]
    assert wall.to_tcl() == "section LayeredShell 1 3 3 0.1 2 0.0005 3 0.1; # wall"
    thin = model.section.shell.layered(user_name="thin", layers=[(concrete, 0.1)])
    with pytest.raises(ValueError, match="at least 3 layers"):
        thin.to_tcl()
    for layers, message in (
        ([], "at least one layer"),
        ([(steel, 0.1)], "Layer 1 needs one of the materials"),
        ([(concrete, 0.1), ("unknown", 0.1)], "Material not found: unknown"),
        ([(concrete, 0.0)], "thickness of layer 1 must be positive"),
        ([concrete], "must be a .material, thickness. pair"),
    ):
        with pytest.raises(ValueError, match=message):
            model.section.shell.layered(user_name="bad", layers=layers)


def test_elastic_section_with_a_softer_bending_stiffness():
    model = Model()
    options = dict(E=3.0e7, nu=0.2, h=0.25, rho=2.4)
    whole = model.section.shell.elastic_membrane_plate(user_name="whole", **options)
    cracked = model.section.shell.elastic_membrane_plate(user_name="cracked", Ep_mod=0.35, **options)
    assert whole.to_tcl() == "section ElasticMembranePlateSection 1 30000000.0 0.2 0.25 2.4; # whole"
    assert cracked.to_tcl() == "section ElasticMembranePlateSection 2 30000000.0 0.2 0.25 2.4 0.35; # cracked"
    with pytest.raises(ValueError, match="Ep_mod"):
        model.section.shell.elastic_membrane_plate(user_name="bad", Ep_mod=0.0, **options)

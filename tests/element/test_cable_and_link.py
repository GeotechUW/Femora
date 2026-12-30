# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Cables, links, their materials, and the model files and Tcl they write."""

import h5py
import numpy as np
import pytest

from femora.core.model import Model


def test_a_cable_in_tcl():
    model = Model()
    loose = model.element.beam.cable(ndof=3, EA=1000.0, rho=0.01)
    assert loose.get_ndof() == 3 and loose.get_mass_per_length() == 0.01
    assert loose.to_tcl(7, [1, 2]).splitlines() == [
        "uniaxialMaterial Elastic 1000000007 1000.0 0.0 0.0",
        "element corotTruss 7 1 2 1.0 1000000007 -rho 0.01",
    ]
    # OpenSees measures the strain from the stressed length: EA + tension, and the tension's strain.
    bar = model.element.beam.cable(ndof=6, EA=1000.0, rho=0.01, tension=250.0, compression=True)
    assert bar.to_tcl(8, [1, 2]).splitlines() == [
        "uniaxialMaterial Elastic 1000000008 1250.0 0.0 1250.0",
        "uniaxialMaterial InitStrainMaterial 1500000008 1000000008 0.2",
        "element corotTruss 8 1 2 1.0 1500000008 -rho 0.01",
    ]
    with pytest.raises(ValueError, match="exactly 2 nodes"):
        bar.to_tcl(8, [1])


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(ndof=4), "3 or 6 DOFs"), (dict(EA=0.0), "EA and rho must be positive"),
        (dict(rho=0.0), "EA and rho must be positive"), (dict(EA="stiff"), "numeric"),
        (dict(tension=float("nan")), "finite"), (dict(tension=-1000.0), "EA \\+ tension"),
    ],
)
def test_invalid_cables(change, message):
    with pytest.raises(ValueError, match=message):
        Model().element.beam.cable(**{**dict(ndof=3, EA=1000.0, rho=0.01), **change})


def _laws(model):
    friction = model.material.uniaxial.elastic_pp(user_name="friction", E=2.0e4, epsyP=5.0e-3)
    damper = model.material.uniaxial.steel01(user_name="damper", Fy=90.0, E0=2.5e4, b=0.05)
    return friction, damper


def test_a_link_in_tcl():
    model = Model()
    friction, damper = _laws(model)
    link = model.element.special.link(ndof=6, springs={6: damper, 1: friction, 2: friction})
    assert list(link.springs) == [1, 2, 6] and link.get_materials() == [friction, friction, damper]
    assert link.to_tcl(5, [3, 4]) == (
        "element twoNodeLink 5 3 4 -mat 1 1 2 -dir 1 2 6 -orient 1.0 0.0 0.0 0.0 1.0 0.0"
    )
    turned = model.element.special.link(
        ndof=3, springs={1: damper}, local_x=[0, 0, 2], local_y=[1, 0, 0], position=0.25
    )
    assert turned.to_tcl(5, [3, 4]) == (
        "element twoNodeLink 5 3 4 -mat 2 -dir 1 -shearDist 0.25 0.25 -orient 0.0 0.0 2.0 1.0 0.0 0.0"
    )
    with pytest.raises(ValueError, match="exactly 2 nodes"):
        link.to_tcl(5, [3, 4, 5])


def test_invalid_links():
    model = Model()
    friction, _ = _laws(model)
    concrete = model.material.uniaxial.concrete02(fc=-3.0e4, epsc0=-2.0e-3, fcu=-6.0e3, epscu=-6.0e-3)
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=5.0e4, nu=0.3, rho=1.8)
    make = model.element.special.link
    with pytest.raises(ValueError, match="3 or 6 DOFs"):
        make(ndof=2, springs={1: friction})
    with pytest.raises(ValueError, match="at least one spring"):
        make(ndof=6, springs={})
    for ndof, direction in ((6, 0), (6, 7), (3, 4), (6, "x"), (6, True)):
        with pytest.raises(ValueError, match="must be an integer from 1"):
            make(ndof=ndof, springs={direction: friction})
    for material in (concrete, soil, None):
        with pytest.raises(ValueError, match="Elastic, ElasticPP, Steel01, Steel02"):
            make(ndof=6, springs={1: material})
    for axes in (dict(local_x=[0, 0, 0]), dict(local_y=[-2, 0, 0])):
        with pytest.raises(ValueError, match="zero or parallel"):
            make(ndof=6, springs={1: friction}, **axes)
    with pytest.raises(ValueError, match="three finite numbers"):
        make(ndof=6, springs={1: friction}, local_x=[1, 0])
    with pytest.raises(ValueError, match="position"):
        make(ndof=6, springs={1: friction}, position=1.5)


def test_the_materials():
    model = Model()
    law = model.material.uniaxial.elastic_pp(user_name="friction", E=1.0e4, epsyP=1.0e-3)
    assert law.to_tcl() == "uniaxialMaterial ElasticPP 1 10000.0 0.001 -0.001 0.0; # friction"
    for change in (dict(E=0.0), dict(epsyP=-1.0), dict(epsyN=1.0), dict(eps0=float("inf")), dict(E="hard")):
        with pytest.raises(ValueError):
            model.material.uniaxial.elastic_pp(**{**dict(E=1.0e4, epsyP=1.0e-3), **change})
    steel = model.material.nd.plastic_steel(user_name="S355", E=2.0e8, nu=0.3, fy=3.55e5, Hkin=2.0e6, rho=7.85)
    assert steel.to_tcl() == "nDMaterial J2PlateFibre 2 200000000.0 0.3 355000.0 0.0 2000000.0 7.85; # S355"
    for change in (dict(E=0.0), dict(nu=0.5), dict(fy=0.0), dict(Hiso=-1.0), dict(rho=-1.0), dict(fy="high")):
        with pytest.raises(ValueError):
            model.material.nd.plastic_steel(**{**dict(E=2.0e8, nu=0.3, fy=3.55e5), **change})


def _hung_deck(tmp_path):
    """A steel deck on four hangers, with a friction damper at one corner."""
    model = Model(model_name="deck", model_path=str(tmp_path))
    friction, _ = _laws(model)
    steel = model.material.nd.plastic_steel(user_name="S355", E=2.0e8, nu=0.3, fy=3.55e5, rho=7.85)
    plate = model.section.shell.layered(user_name="plate", layers=[(steel, 0.005)] * 4)
    model.meshpart.surface.rectangle(
        user_name="deck", element=model.element.shell.four_node(ndof=6, section=plate),
        origin=[0, 0, 0], edge_1=[4, 0, 0], edge_2=[0, 2, 0], n_1=4, n_2=2,
    )
    hanger = model.element.beam.cable(ndof=6, EA=2.0e4, rho=0.001, tension=3.1)
    model.meshpart.line.structured_lines(
        user_name="hangers", element=hanger, grid_size_1=1, grid_size_2=1, spacing_1=4.0, spacing_2=2.0,
        length=5.0, number_of_lines=1,
    )
    damper = model.element.special.link(ndof=6, springs={1: friction})
    model.meshpart.line.single_line(
        user_name="damper", element=damper, x0=4.0, y0=0.0, z0=0.0, x1=5.0, y1=0.0, z1=0.0, number_of_lines=1
    )
    model.assembler.create_section(meshparts=["deck", "hangers", "damper"], num_partitions=0, merge_points=True)
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    model.process.add_step(model.analysis.gravity(), "At rest")
    return model


def test_the_model_file(tmp_path):
    model = _hung_deck(tmp_path)
    assert model.export() is True
    with h5py.File(tmp_path / "deck.femorax.h5", "r") as f:
        assert tuple(f.attrs["schema_version"]) == (1, 26)
        groups = {group.attrs["type"]: group for group in f["elements"].values()}
        cable, link = groups["Cable"], groups["Link"]
        assert {k: cable.attrs[k] for k in ("EA", "rho")} == dict(EA=2.0e4, rho=0.001)
        assert "compression" not in cable.attrs and cable["tension"][()].tolist() == [3.1]
        ends = f["nodes/coords"][()][cable["connectivity"][()] - 1]
        np.testing.assert_allclose(ends[:, 1] - ends[:, 0], np.tile([0.0, 0.0, 5.0], (4, 1)))
        assert link["directions"][()].tolist() == [1] and link["materials"][()].tolist() == [1]
        assert link["connectivity"].shape == (1, 2) and link.attrs["position"] == 0.5
        assert link.attrs["x"].tolist() == [1.0, 0.0, 0.0] and link.attrs["yp"].tolist() == [0.0, 1.0, 0.0]
        assert f["materials/uniaxial/1"].attrs["type"] == "ElasticPP"
        assert f["materials/uniaxial/1"].attrs["epsyN"] == -5.0e-3
        steel = f["materials/nd/3"].attrs
        assert steel["type"] == "PlasticSteel" and steel["fy"] == 3.55e5 and steel["Hiso"] == 0.0
        assert f["sections/1/materials"][()].tolist() == [3] * 4


def test_the_tcl_file(tmp_path):
    _hung_deck(tmp_path).export_to_tcl(str(tmp_path / "deck.tcl"))
    lines = [line.strip() for line in (tmp_path / "deck.tcl").read_text(encoding="utf-8").splitlines()]
    for command, count in (
        ("element corotTruss", 4), ("uniaxialMaterial InitStrainMaterial", 4), ("element twoNodeLink", 1),
        ("nDMaterial J2PlateFibre", 1), ("uniaxialMaterial ElasticPP", 1),
    ):
        assert sum(line.startswith(command) for line in lines) == count, command

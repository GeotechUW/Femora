# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Shells, tetrahedra and their materials written by ``model.export`` and ``model.export_to_tcl``."""

import h5py
import numpy as np
import pytest

from femora.core.model import Model
from femora.io.model_file import SCHEMA_VERSION


def _house(tmp_path):
    """A reinforced concrete wall that carries a slab, beside a block of tetrahedra."""
    model = Model(model_name="house", model_path=str(tmp_path))
    steel = model.material.uniaxial.steel02(user_name="B420", Fy=4.2e5, E0=2.0e8, b=0.01)
    bars = model.material.nd.smeared_rebar(user_name="bars", material=steel, angle=90.0, rho=7.8)
    concrete = model.material.nd.plastic_damage_concrete(
        user_name="C30", E=3.0e7, nu=0.2, rho=2.4, fc=3.0e4, MPa=1000.0, mm=0.001
    )
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=5.0e4, nu=0.3, rho=1.8)
    wall = model.section.shell.layered(user_name="wall", layers=[(concrete, 0.1), (bars, 5.0e-4), (concrete, 0.1)])
    slab = model.section.shell.elastic_membrane_plate(
        user_name="slab", E=3.0e7, nu=0.2, h=0.2, rho=2.4, Ep_mod=0.35
    )
    model.meshpart.surface.rectangle(
        user_name="wall", element=model.element.shell.four_node(ndof=6, section=wall, local_axis=[1, 0, 0]),
        origin=[0, 0, 0], edge_1=[2, 0, 0], edge_2=[0, 0, 3], n_1=2, n_2=3,
    )
    model.meshpart.surface.rectangle(
        user_name="slab", element=model.element.shell.three_node(ndof=6, section=slab),
        origin=[0, 0, 3], edge_1=[2, 0, 0], edge_2=[0, 2, 0], n_1=2, n_2=2,
    )
    for name, factory, x in (("linear", "four_node", 10), ("quadratic", "ten_node", 20)):
        model.meshpart.volume.uniform_rectangular_grid(
            user_name=name, element=getattr(model.element.tetrahedron, factory)(ndof=3, material=soil, b3=-17.66),
            x_min=x, x_max=x + 1, y_min=0, y_max=1, z_min=-1, z_max=0, nx=1, ny=1, nz=1,
        )
    model.assembler.create_section(
        meshparts=["wall", "slab", "linear", "quadratic"], num_partitions=0, merge_points=True
    )
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    forces = model.recorder.vtkhdf(file_base_name="house.vtkhdf", resp_types=["disp", "shellForce8"], delta_t=0.01)
    model.process.add_step(forces, "Record")
    model.process.add_step(model.analysis.gravity(), "At rest")
    return model


def test_model_file(tmp_path):
    model = _house(tmp_path)
    assert model.export() is True
    points = np.asarray(model.assembled_mesh.points)
    with h5py.File(tmp_path / "house.femorax.h5", "r") as f:
        assert tuple(f.attrs["schema_version"]) == SCHEMA_VERSION >= (1, 25)
        concrete = f["materials/nd/3"]
        assert concrete.attrs["type"] == "PlasticDamageConcrete"
        assert concrete.attrs["lch_ref"] == pytest.approx(0.1)
        assert concrete["compression_stress"][()].max() == 3.0e4
        for side in ("tension", "compression"):
            sizes = {concrete[f"{side}_{part}"].shape for part in ("strain", "stress", "damage")}
            assert len(sizes) == 1
        bars = f["materials/nd/2"]
        assert dict(type=bars.attrs["type"], uniaxial=bars.attrs["uniaxial"], angle=bars.attrs["angle"]) == dict(
            type="SmearedRebar", uniaxial=1, angle=90.0
        )
        wall, slab = f["sections/1"], f["sections/2"]
        assert wall.attrs["type"] == "LayeredShell"
        assert wall["thickness"][()].tolist() == [0.1, 5.0e-4, 0.1]
        assert wall["materials"][()].tolist() == [3, 2, 3]
        assert slab.attrs["type"] == "ElasticMembranePlate"
        assert slab.attrs["Ep_mod"] == 0.35

        groups = {group.attrs["type"]: group for group in f["elements"].values()}
        assert {kind: group["connectivity"].shape for kind, group in groups.items()} == {
            "FourNodeShell": (6, 4), "ThreeNodeShell": (8, 3),
            "FourNodeTetrahedron": (6, 4), "TenNodeTetrahedron": (6, 10),
        }
        assert groups["FourNodeShell"].attrs["section"] == 1
        assert groups["FourNodeShell"].attrs["local_axis"].tolist() == [1.0, 0.0, 0.0]
        assert "local_axis" not in groups["ThreeNodeShell"].attrs
        assert groups["TenNodeTetrahedron"].attrs["body_force"].tolist() == [0.0, 0.0, -17.66]
        # The solver's edge nodes: 1-2, 2-3, 3-1, 1-4, 3-4, 2-4.
        cells = points[groups["TenNodeTetrahedron"]["connectivity"][()] - 1]
        for node, (i, j) in enumerate([(0, 1), (1, 2), (2, 0), (0, 3), (2, 3), (1, 3)], start=4):
            np.testing.assert_allclose(cells[:, node], 0.5 * (cells[:, i] + cells[:, j]))
        assert set(f["nodes/ndf"][()][f["nodes/coords"][()][:, 0] < 5.0]) == {6}
        assert f["recorders/1"].attrs["responses"] == "disp shellForce8"


def test_tcl(tmp_path):
    model = _house(tmp_path)
    with pytest.warns(UserWarning, match="shellForce8 is left out"):
        model.export_to_tcl(str(tmp_path / "house.tcl"))
    lines = (tmp_path / "house.tcl").read_text(encoding="utf-8").splitlines()
    for command, count in (
        ("element ASDShellQ4", 6), ("element ASDShellT3", 8),
        ("element FourNodeTetrahedron", 6), ("element TenNodeTetrahedron", 6),
        ("nDMaterial ASDConcrete3D", 1), ("nDMaterial PlateRebar", 1),
        ("section LayeredShell", 1), ("section ElasticMembranePlateSection", 1),
    ):
        assert sum(line.strip().startswith(command) for line in lines) == count, command
    assert not any("shellForce8" in line for line in lines)


def test_only_shell_forces_have_no_tcl(tmp_path):
    model = _house(tmp_path)
    recorder = model.recorder.vtkhdf(file_base_name="forces.vtkhdf", resp_types=["shellForce8"])
    with pytest.raises(NotImplementedError, match="model.export"):
        recorder.to_tcl()

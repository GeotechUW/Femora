# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Gaps and stops between nodes, contacts without springs, and the model files they write."""

import h5py
import numpy as np
import pytest

from femora.core.model import Model


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(ndof=2), "3, 4 or 6 DOFs"), (dict(mu=-0.1), "mu must be"), (dict(mu=float("nan")), "mu must be"),
        (dict(gap=-1.0e-3), "gap must be"), (dict(gap=float("inf")), "gap must be"),
        (dict(normal=[1.0, 0.0]), "normal must be"), (dict(normal=[0.0, 0.0, 0.0]), "normal must be"),
        (dict(normal=[1.0, 0.0, float("nan")]), "normal must be"),
    ],
)
def test_invalid_node_contacts(change, message):
    with pytest.raises(ValueError, match=message):
        Model().element.special.node_contact(**{**dict(ndof=3), **change})


def test_a_node_contact_has_no_opensees_form():
    with pytest.raises(NotImplementedError, match="model.export"):
        Model().element.special.node_contact(ndof=3).to_tcl(1, [1, 2])


def _joint(tmp_path, **contact):
    """Two bricks 5 cm apart along x with a contact between two of their corners."""
    model = Model(model_name="joint", model_path=str(tmp_path))
    concrete = model.material.nd.elastic_isotropic(user_name="concrete", E=3.0e7, nu=0.2, rho=2.4)
    brick = model.element.brick.std(ndof=3, material=concrete)
    for name, x in (("left", 0.0), ("right", 1.05)):
        model.meshpart.volume.uniform_rectangular_grid(
            user_name=name, element=brick, x_min=x, x_max=x + 1.0, y_min=0.0, y_max=1.0, z_min=0.0, z_max=1.0,
            nx=1, ny=1, nz=1,
        )
    model.meshpart.line.single_line(
        user_name="joint", element=model.element.special.node_contact(ndof=3, **contact),
        x0=1.0, y0=0.0, z0=1.0, x1=1.05, y1=0.0, z1=1.0, number_of_lines=1,
    )
    model.assembler.create_section(meshparts=["left", "right", "joint"], num_partitions=0, merge_points=True)
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    model.process.add_step(model.analysis.dynamic(final_time=0.01), "Shake")
    return model


@pytest.mark.parametrize(
    "contact, normal, gaps",
    [(dict(mu=0.4), [1.0, 0.0, 0.0], None), (dict(normal=[2.0, 0.0, 0.0], gap=0.01), [1.0, 0.0, 0.0], [0.01])],
)
def test_the_model_file(tmp_path, contact, normal, gaps):
    assert _joint(tmp_path, **contact).export() is True
    with h5py.File(tmp_path / "joint.femorax.h5", "r") as f:
        assert tuple(f.attrs["schema_version"]) >= (1, 27)
        group = next(g for g in f["elements"].values() if g.attrs["type"] == "NodeContact")
        assert group.attrs["mu"] == contact.get("mu", 0.0) and "material" not in group.attrs
        given = group["normals"][()]
        np.testing.assert_allclose(given / np.linalg.norm(given, axis=1, keepdims=True), [normal], atol=1e-6)
        assert ("gaps" in group) == (gaps is not None) and (gaps is None or group["gaps"][()].tolist() == gaps)
        x = f["nodes/coords"][()][group["connectivity"][0] - 1, 0]
        np.testing.assert_allclose(x, [1.0, 1.05], atol=1e-6)  # joined to the bricks' corners, in order
        assert len(f["nodes/tags"]) == 16


def test_an_embedded_contact_without_springs(tmp_path):
    from femora.io.model_file import ModelFile

    special = Model().element.special
    contact = special.embedded_node_contact(ndof=3, Kn=None, Kt=None, mu=0.5, solved=True)
    with ModelFile(str(tmp_path / "contact.h5")) as out:
        contact.export(out.group("elements/000000"))
    with h5py.File(tmp_path / "contact.h5", "r") as f:
        assert dict(f["elements/000000"].attrs) == {"type": "EmbeddedNodeContact", "mu": 0.5, "solved": 1}
    with pytest.raises(ValueError, match="give Kn and Kt"):
        contact.to_tcl(1, [1, 2, 3, 4, 5])
    springs = special.embedded_node_contact(ndof=3, Kn=1.0e8, Kt=1.0e8, mu=0.5, solved=True)
    assert springs.to_tcl(1, [1, 2, 3, 4, 5]).startswith("element EmbeddedNodeContact 1 1 2 3 4 5 100000000.0")
    with pytest.raises(ValueError, match="Kn must be"):
        special.embedded_node_contact(ndof=3, Kn=None, Kt=None, mu=0.5)


def test_the_interface_passes_solved_on():
    model = Model()
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=5.0e4, nu=0.3, rho=1.8)
    brick = model.element.brick.std(ndof=3, material=soil)
    for name, half, bottom, top in (("soil", 2.0, -2.0, 0.0), ("footing", 1.0, 0.0, 1.0)):
        model.meshpart.volume.uniform_rectangular_grid(
            user_name=name, element=brick, x_min=-half, x_max=half, y_min=-half, y_max=half, z_min=bottom, z_max=top,
            nx=2, ny=2, nz=1,
        )
    make = dict(constrained_node="footing", retained_nodes=["soil"], normal_filter=[0, 0, -1])
    for change in (dict(solved=True), dict(contact=True, solved=True, area_scaled=True)):
        with pytest.raises(ValueError, match="solved applies to contact interfaces only"):
            model.interface.node_interface(name="wrong", **make, **change)
    model.interface.node_interface(name="base", contact=True, mu=0.3, solved=True, **make)
    model.assembler.create_section(meshparts=["soil", "footing"], num_partitions=0, merge_points=False)
    model.assembler.assemble(merge_points=False, progress_callback=lambda *_: None)
    contacts = [e for e in model.element.get_all().values() if e.element_type == "EmbeddedNodeContact"]
    assert [(c.solved, c.mu) for c in contacts] == [(True, 0.3)]

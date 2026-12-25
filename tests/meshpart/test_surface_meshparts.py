# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Walls, slabs, tanks and linings of shells."""

import numpy as np
import pytest

from femora.core.model import Model


def _shell(kind="four_node"):
    model = Model()
    section = model.section.shell.elastic_membrane_plate(user_name="wall", E=3.0e7, nu=0.2, h=0.25, rho=2.4)
    return model, getattr(model.element.shell, kind)(ndof=6, section=section)


def _areas(mesh):
    """Area vectors of the cells, along their normals."""
    cells = mesh.cell_connectivity.reshape(mesh.n_cells, -1)
    corners = mesh.points[cells]
    return 0.5 * np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]) + (
        0.5 * np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 0]) if cells.shape[1] == 4 else 0.0
    )


@pytest.mark.parametrize("kind, cells", [("four_node", 12), ("three_node", 24)])
def test_a_rectangle(kind, cells):
    model, shell = _shell(kind)
    wall = model.meshpart.surface.rectangle(
        user_name="wall", element=shell, origin=[1, 2, 0], edge_1=[4, 0, 0], edge_2=[0, 0, 3], n_1=4, n_2=3
    )
    assert model.meshpart.get("wall") is wall
    assert wall.mesh.n_cells == cells and wall.mesh.n_points == 20
    np.testing.assert_allclose(wall.mesh.bounds, [1, 5, 2, 2, 0, 3])
    np.testing.assert_allclose(_areas(wall.mesh), np.tile([0.0, -12.0 / cells, 0.0], (cells, 1)))


@pytest.mark.parametrize("kind", ["four_node", "three_node"])
@pytest.mark.parametrize("axis", [[0, 0, 5], [0, 7, 0], [3, 0, 0], [1, 2, 2]])
def test_a_closed_cylinder(kind, axis):
    model, shell = _shell(kind)
    base, axis = np.array([1.0, 2.0, 3.0]), np.array(axis, dtype=float)
    tank = model.meshpart.surface.cylinder(
        user_name="tank", element=shell, base=base, axis=axis, radius=2.0, n_around=9, n_along=4
    )
    length = np.linalg.norm(axis)
    along = axis / length
    assert tank.mesh.n_points == 9 * 5
    reach = tank.mesh.points - base
    np.testing.assert_allclose(np.linalg.norm(reach - np.outer(reach @ along, along), axis=1), 2.0)
    areas = _areas(tank.mesh)
    assert np.linalg.norm(areas, axis=1).sum() == pytest.approx(length * 9 * 2 * 2.0 * np.sin(np.pi / 9))
    np.testing.assert_allclose(areas.sum(axis=0), 0.0, atol=1e-12)
    centers = tank.mesh.points[tank.mesh.cell_connectivity.reshape(tank.mesh.n_cells, -1)].mean(axis=1) - base
    outward = centers - np.outer(centers @ along, along)
    assert np.all(np.einsum("ij,ij->i", areas, outward) > 0.0)


def test_a_part_of_a_cylinder():
    model, shell = _shell()
    vault = model.meshpart.surface.cylinder(
        user_name="vault", element=shell, base=[0, 0, 0], axis=[0, 0, 1], radius=1.0,
        n_around=2, n_along=1, start_angle=0.0, end_angle=90.0,
    )
    assert vault.mesh.n_points == 6
    np.testing.assert_allclose(vault.mesh.points[[0, 4]], [[1, 0, 0], [0, 1, 0]], atol=1e-12)


def test_walls_and_slabs_share_their_nodes():
    model, shell = _shell()
    surface = model.meshpart.surface
    surface.rectangle(user_name="wall", element=shell, origin=[0, 0, 0], edge_1=[4, 0, 0], edge_2=[0, 0, 3], n_1=4, n_2=3)
    surface.rectangle(user_name="slab", element=shell, origin=[0, 0, 3], edge_1=[4, 0, 0], edge_2=[0, 5, 0], n_1=4, n_2=5)
    model.assembler.create_section(meshparts=["wall", "slab"], num_partitions=0, merge_points=True)
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    assert model.assembled_mesh.n_cells == 12 + 20
    assert model.assembled_mesh.n_points == 20 + 30 - 5
    assert set(model.assembled_mesh.point_data["ndf"]) == {6}


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(edge_2=[2, 0, 0]), "span a surface"),
        (dict(origin=[0, 0]), "origin must have three"),
        (dict(edge_1=[0, 0, float("inf")]), "edge_1 must have three"),
        (dict(n_1=0), "n_1 must be a positive integer"),
        (dict(n_2=1.5), "n_2 must be a positive integer"),
    ],
)
def test_a_rectangle_refuses_bad_geometry(change, message):
    model, shell = _shell()
    options = dict(origin=[0, 0, 0], edge_1=[4, 0, 0], edge_2=[0, 0, 3], n_1=4, n_2=3)
    with pytest.raises(ValueError, match=message):
        model.meshpart.surface.rectangle(user_name="wall", element=shell, **{**options, **change})


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(axis=[0, 0, 0]), "axis must have a length"),
        (dict(radius=0.0), "radius must be positive"),
        (dict(end_angle=-10.0), "end_angle must be after"),
        (dict(end_angle=370.0), "end_angle must be after"),
        (dict(n_around=2), "at least 3"),
    ],
)
def test_a_cylinder_refuses_bad_geometry(change, message):
    model, shell = _shell()
    options = dict(base=[0, 0, 0], axis=[0, 0, 5], radius=2.0, n_around=8, n_along=4)
    with pytest.raises(ValueError, match=message):
        model.meshpart.surface.cylinder(user_name="tank", element=shell, **{**options, **change})


def test_a_surface_needs_a_shell():
    model = Model()
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=1.0e5, nu=0.3, rho=1.8)
    brick = model.element.brick.std(ndof=3, material=soil)
    with pytest.raises(ValueError, match="need a shell element"):
        model.meshpart.surface.rectangle(
            user_name="wall", element=brick, origin=[0, 0, 0], edge_1=[4, 0, 0], edge_2=[0, 0, 3], n_1=4, n_2=3
        )

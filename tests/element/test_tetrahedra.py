# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The tetrahedral elements and the meshes that the volume parts cut for them."""

import numpy as np
import pytest
import pyvista as pv

from femora.core.model import Model


def _tetrahedron(kind, **options):
    model = Model()
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=1.0e5, nu=0.3, rho=1.8)
    return model, getattr(model.element.tetrahedron, kind)(ndof=3, material=soil, **options)


def test_the_tcl_puts_the_nodes_in_opensees_order():
    _, linear = _tetrahedron("four_node", b3=-17.0)
    assert linear.to_tcl(5, [11, 12, 13, 14]) == "element FourNodeTetrahedron 5 11 12 13 14 1 0.0 0.0 -17.0"
    _, quadratic = _tetrahedron("ten_node")
    # VTK numbers the edge nodes 2-4 and 3-4 as 8 and 9, OpenSees as 9 and 8.
    assert quadratic.to_tcl(5, list(range(1, 11))) == "element TenNodeTetrahedron 5 1 2 3 4 5 6 7 8 10 9 1"
    with pytest.raises(ValueError, match="requires 10 nodes, but got 8"):
        quadratic.to_tcl(5, list(range(1, 9)))


def test_invalid_inputs():
    model = Model()
    soil = model.material.nd.elastic_isotropic(user_name="soil", E=1.0e5, nu=0.3, rho=1.8)
    steel = model.material.uniaxial.elastic(user_name="steel", E=2.0e8)
    with pytest.raises(ValueError, match="FourNodeTetrahedronElement requires 3 DOFs"):
        model.element.tetrahedron.four_node(ndof=6, material=soil)
    with pytest.raises(ValueError, match="not compatible with TenNodeTetrahedronElement"):
        model.element.tetrahedron.ten_node(ndof=3, material=steel)


def _grid(model, element, factory):
    volume = model.meshpart.volume
    if factory == "custom":
        return volume.custom_rectangular_grid(
            user_name="soil", element=element, x_coords="0,1,3", y_coords="0,2", z_coords="0,0.5,2"
        )
    bounds = dict(x_min=0, x_max=3, y_min=0, y_max=2, z_min=0, z_max=2, nx=2, ny=1, nz=2)
    if factory == "geometric":
        return volume.geometric_rectangular_grid(user_name="soil", element=element, x_ratio=2.0, **bounds)
    return volume.uniform_rectangular_grid(user_name="soil", element=element, **bounds)


@pytest.mark.parametrize("factory", ["uniform", "custom", "geometric"])
@pytest.mark.parametrize("kind", ["four_node", "ten_node"])
def test_a_grid_is_cut_into_matching_tetrahedra(kind, factory):
    model, element = _tetrahedron(kind)
    mesh = _grid(model, element, factory).mesh
    assert mesh.n_cells == 4 * 6
    assert set(mesh.celltypes) == {pv.CellType.TETRA if kind == "four_node" else pv.CellType.QUADRATIC_TETRA}
    cells = mesh.cell_connectivity.reshape(mesh.n_cells, -1)
    a, b, c, d = (mesh.points[cells[:, k]] for k in range(4))
    volumes = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0
    assert volumes.min() > 0.0
    assert volumes.sum() == pytest.approx(12.0)
    # Every face belongs to two cells, or lies on the box.
    faces = np.sort(cells[:, [[0, 1, 2], [0, 1, 3], [1, 2, 3], [0, 2, 3]]].reshape(-1, 3), axis=1)
    faces, count = np.unique(faces, axis=0, return_counts=True)
    corners = mesh.points[faces[count == 1]]
    flat = np.ptp(corners, axis=1) == 0.0
    assert count.max() == 2 and flat.any(axis=1).all()
    if kind == "ten_node":
        for node, (i, j) in enumerate([(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)], start=4):
            middle = 0.5 * (mesh.points[cells[:, i]] + mesh.points[cells[:, j]])
            np.testing.assert_allclose(mesh.points[cells[:, node]], middle)
        assert len(np.unique(mesh.points, axis=0)) == mesh.n_points


def test_an_imported_tetrahedral_mesh_is_kept():
    model, element = _tetrahedron("four_node")
    grid = _grid(model, element, "uniform").mesh
    part = model.meshpart.general.external_mesh(user_name="imported", element=element, mesh=grid.copy())
    assert part.is_elemnt_compatible(element.element_type)
    np.testing.assert_array_equal(part.mesh.cell_connectivity, grid.cell_connectivity)

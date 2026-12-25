# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Cells that a mesh part's element needs, cut from hexahedra and quads."""

from __future__ import annotations

import numpy as np
import pyvista as pv

from femora.components.element.ten_node_tetrahedron import TenNodeTetrahedronElement
from femora.components.element._tetrahedron_base import TetrahedronBase
from femora.core.element_base import Element

# Six tetrahedra around the diagonal from node 0 to node 6 of a VTK hexahedron. Neighboring
# boxes of a grid cut their common face along the same diagonal, so the cells match.
_TETRAHEDRA_OF_A_HEXAHEDRON = np.array(
    [[0, 1, 2, 6], [0, 5, 1, 6], [0, 2, 3, 6], [0, 3, 7, 6], [0, 4, 5, 6], [0, 7, 4, 6]]
)
# The edges of a tetrahedron in the order of VTK's quadratic tetrahedron.
_EDGES_OF_A_TETRAHEDRON = np.array([[0, 1], [1, 2], [2, 0], [0, 3], [1, 3], [2, 3]])


def volume_cells(grid: pv.UnstructuredGrid, element: Element) -> pv.UnstructuredGrid:
    """Return a grid of boxes as the cells of a volume element.

    Args:
        grid: Grid of hexahedra.
        element: Element of the mesh part.

    Returns:
        pyvista.UnstructuredGrid: The same grid for a brick. For a tetrahedral
        element each box is cut into six tetrahedra, with a node in the middle
        of every edge for the 10-node element.
    """
    if not isinstance(element, TetrahedronBase):
        return grid
    boxes = np.asarray(grid.cell_connectivity).reshape(-1, 8)
    cells = boxes[:, _TETRAHEDRA_OF_A_HEXAHEDRON].reshape(-1, 4)
    points = np.asarray(grid.points)
    cell_type = pv.CellType.TETRA
    if isinstance(element, TenNodeTetrahedronElement):
        ends = np.sort(cells[:, _EDGES_OF_A_TETRAHEDRON].reshape(-1, 2), axis=1)
        edges, index = np.unique(ends, axis=0, return_inverse=True)
        cells = np.hstack([cells, len(points) + index.reshape(-1, 6)])
        points = np.vstack([points, 0.5 * (points[edges[:, 0]] + points[edges[:, 1]])])
        cell_type = pv.CellType.QUADRATIC_TETRA
    return unstructured_grid(points, cells, cell_type)


def unstructured_grid(points: np.ndarray, cells: np.ndarray, cell_type: int) -> pv.UnstructuredGrid:
    """Return a grid whose cells all have one type.

    Args:
        points: Point coordinates, one row per point.
        cells: Point indices, one row per cell.
        cell_type: VTK cell type.

    Returns:
        pyvista.UnstructuredGrid: The grid.
    """
    sizes = np.full((len(cells), 1), cells.shape[1])
    return pv.UnstructuredGrid(
        np.hstack([sizes, cells]).ravel(), np.full(len(cells), cell_type, dtype=np.uint8), points
    )

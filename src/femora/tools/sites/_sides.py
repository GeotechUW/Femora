# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Waves that come into a site from all sides.

The motion at the edges is computed at fewer places than there are nodes, because a wave is much longer than a brick.
The nodes between are filled in with smooth curves.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Iterator, List, Tuple

import h5py
import numpy as np
from scipy.interpolate import CubicSpline

if TYPE_CHECKING:
    from femora.tools.sites.site import Site

PLACES_PER_WAVE = 12


def sparse_lines(line: np.ndarray, spacing: float) -> np.ndarray:
    """Choose the lines at which a motion is computed.

    Args:
        line: Places of the brick edges along one axis.
        spacing: Largest wanted distance.

    Returns:
        Numbers of the chosen lines, with the two outermost at both ends.
    """
    ends = [0, 1, len(line) - 2, len(line) - 1]
    count = max(int(np.ceil((line[-2] - line[1]) / spacing)), 1)
    wanted = np.linspace(line[1], line[-2], count + 1)
    return np.unique(np.append(ends, np.abs(line[:, None] - wanted).argmin(0)))


def spacing_of(site: Site) -> float:
    """Return the distance between the places where the motion is computed.

    Args:
        site: Site.

    Returns:
        Distance in m.
    """
    if site.edges.wave_spacing is not None:
        return site.edges.wave_spacing
    softest = min(rock.vs for _, rock in site.grid().edge_column().layers)
    return softest / site.fmax / PLACES_PER_WAVE


def wave_points(site: Site) -> Tuple[np.ndarray, np.ndarray, List[Tuple[float, ...]]]:
    """Return where the motion of the edges is needed, and the ground there.

    Args:
        site: Site.

    Returns:
        Places as x, y and depth below the flat ground as negative z, whether
        each lies on the inner side, and the layers of the ground as rows of
        thickness, vp, vs, density, Qp and Qs.

    Raises:
        ValueError: If the edges are not absorbing or not flat.
    """
    if site.edges.kind != "absorbing":
        raise ValueError("waves from all sides need absorbing edges")
    grid = site.grid()
    if grid.around.shape != "flat":
        raise ValueError(
            "waves from all sides need flat ground at the edges: give the site edges=Edges(shape='flat'), "
            "or use the motion of one place and waves from below"
        )
    points, inner = grid.edge(site.edges.layers).ring()
    keep = np.ones(len(points), dtype=bool)
    for axis in range(2):
        line = grid.axes[axis]
        chosen = line[sparse_lines(line, spacing_of(site))]
        keep &= np.abs(points[:, axis, None] - chosen).min(1) < 1e-6
    points = points[keep]
    column, bottom, layers = grid.edge_column(), float(grid.axes[2][0]), []
    left = column.top - bottom
    for thickness, rock in column.layers:
        thickness = min(thickness, left)
        quality = 1.0 / (2.0 * max(rock.damping, 1e-4))
        layers.append((thickness, rock.vp, rock.vs, rock.density, quality, quality))
        left -= thickness
    return points - (0.0, 0.0, column.top), inner[keep], layers


def write_sides(path: str, site: Site, motion: Any) -> None:
    """Write the motion of every node at the edges as an H5DRM file.

    Args:
        path: Name of the file.
        site: Site.
        motion: Motion at the places of ``wave_points``.

    Raises:
        ValueError: If the motion was computed for other places.
    """
    grid = site.grid()
    level = grid.edge_column().top
    own = np.asarray(motion.points, dtype=float) + (0.0, 0.0, level)
    wanted, _, _ = wave_points(site)
    wanted = wanted + (0.0, 0.0, level)
    if len(own) != len(wanted) or np.abs(own - wanted).max() > 1e-2:
        raise ValueError("this motion was computed for another site, or for other edges of this site")
    points, inner = grid.edge(site.edges.layers).ring()
    order = np.lexsort((points[:, 1], points[:, 0], points[:, 2].round(4)))
    points, inner = points[order], inner[order]
    times = len(motion.time)
    with h5py.File(path, "w") as file:
        data = file.create_group("DRM_Data")
        data["xyz"] = points
        data.create_dataset("internal", data=inner.astype(np.int8))
        data["data_location"] = (3 * np.arange(len(points))).astype(np.int32)
        shape, chunks = (3 * len(points), times), (min(3 * len(points), 384), min(times, 256))
        for name in ("displacement", "acceleration"):
            out = data.create_dataset(name, shape, "f4", chunks=chunks)
            for first, values in _filled(motion, name, own, points):
                out[3 * first : 3 * (first + len(values))] = values.reshape(3 * len(values), times)
        about = file.create_group("DRM_Metadata")
        about["dt"], about["tstart"], about["tend"] = float(motion.step), 0.0, float(motion.step) * (times - 1)
        about["drmbox_x0"] = np.zeros(3)
        for axis, low, high in zip("xyz", points.min(0), points.max(0)):
            about[f"drmbox_{axis}min"], about[f"drmbox_{axis}max"] = low, high


def _filled(motion: Any, name: str, own: np.ndarray, points: np.ndarray) -> Iterator[Tuple[int, np.ndarray]]:
    """Give the motion of all nodes, one height and one line along y at a time.

    Args:
        motion: Motion at some of the places.
        name: ``"displacement"`` or ``"acceleration"``.
        own: These places.
        points: All nodes, sorted by z, then x, then y.

    Yields:
        Number of the first node, and the motion of the nodes from there on,
        of shape ``[nodes, 3, times]``.
    """
    lines, weights, number = [], [], []
    for axis in range(2):
        line, which = np.unique(own[:, axis].round(4), return_inverse=True)
        lines.append(line)
        number.append(np.ravel(which))
        # A curve through ones and zeros: the share of every chosen line in the motion at a node.
        weights.append(CubicSpline(line, np.eye(len(line)))(points[:, axis]))
    first = 0
    while first < len(points):
        level = first + int(np.searchsorted(points[first:, 2], points[first, 2] + 1e-6))
        rows = np.flatnonzero(np.abs(own[:, 2] - points[first, 2]) < 1e-3)
        known = np.zeros((len(lines[0]), len(lines[1]), 3, len(motion.time)), dtype="f4")
        known[number[0][rows], number[1][rows]] = motion.read(name, rows.tolist())
        while first < level:
            last = first + int(np.searchsorted(points[first:level, 0], points[first, 0] + 1e-6))
            x, y = weights[0][first], weights[1][first:last]
            use_x, use_y = np.abs(x) > 1e-12, (np.abs(y) > 1e-12).any(0)
            on_line = np.tensordot(x[use_x], known[use_x][:, use_y], 1)
            yield first, np.tensordot(y[:, use_y], on_line, 1).astype("f4")
            first = last


__all__ = ["PLACES_PER_WAVE", "sparse_lines", "spacing_of", "wave_points", "write_sides"]

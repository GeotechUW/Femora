# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The weight of a site and the wave that comes into it."""

from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

import numpy as np

from femora.tools.sites import _joints as joints
from femora.tools.sites._block import GRAVITY, Block, write_waves
from femora.tools.sites._sides import write_sides
from femora.tools.sites._waves import VALUES_PER_WAVE, Spectrum, rising_waves

if TYPE_CHECKING:
    from femora.tools.sites.site import Site

WAYS = ("from_below", "all_sides")


def shake(
    site: Site,
    block: Block,
    motion: Any,
    way: Optional[str],
    measured_at: Tuple[float, float],
    duration: Optional[float],
    gravity: bool,
    record: Optional[float],
) -> None:
    """Add the weight, the recorders and the earthquake to the process of a model.

    Args:
        site: Site, already built.
        block: Its ground in the model.
        motion: Motion of one place, or of all sides.
        way: ``"from_below"``, ``"all_sides"`` or None.
        measured_at: Place of the motion.
        duration: Seconds of shaking.
        gravity: Whether the weight is put on.
        record: Seconds between two recorded pictures, or None.

    Raises:
        ValueError: If the motion does not fit the site.
    """
    model = block.model
    whole = bool(getattr(motion, "is_block", False))
    way = way or ("all_sides" if whole else "from_below")
    if way not in WAYS:
        raise ValueError(f"way must be one of {', '.join(WAYS)}")
    if whole != (way == "all_sides"):
        raise ValueError(
            "the waves come from all sides only with the motion that simulate computed for this site, "
            "and from below only with the motion of one place"
        )
    folder = Path(model.model_path or ".").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    handle, file = tempfile.mkstemp(".h5drm", f"{site.name}_waves_", folder)
    os.close(handle)
    if way == "all_sides":
        write_sides(file, site, motion)
        pattern, total = [_drm(model, file)], float(motion.time[-1] - motion.time[0])
        total, site.lead = total if duration is None else min(total, float(duration)), 0.0
    else:
        pattern, total = _from_below(site, block, motion, measured_at, duration, file)

    if gravity:
        _put_weight(site, block)
    else:
        for element in block.weights:
            element.b3 = 0.0
    if record is not None:
        _add_recorders(site, block, float(record))
    for part in pattern:
        model.process.add_step(part, "The earthquake")
    model.process.add_step(model.analysis.dynamic(final_time=total), "Shaking")


# ------------------------------------------------------------------- the weight


def _put_weight(site: Site, block: Block) -> None:
    """Add the weight of the structures and of the ground.

    Ground that can give way carries its own weight first. Then the
    foundations and the structures are put into it.

    Args:
        site: Site.
        block: Its ground in the model.
    """
    model, step = block.model, block.model.process.add_step
    patterns = [pattern for placed in site.placed for pattern in placed.weights(model)]
    if any(kind.weighs and kind.owner is None for kind in block.kinds) and block.edge is not None:
        patterns.append(joints.weight_pattern(model, _weight_of_layers(block)))
    if not patterns and not block.weights:
        return
    for pattern in patterns:
        step(pattern, "Weight")
    yields = any(kind.yields for kind in block.kinds)
    late = [name for placed in site.placed for name in placed.parts]
    late += [name for name in block.parts if block.owners.get(name) is not None]
    if yields and late and not block.loose:
        step(model.analysis.gravity(plastic=False), "The ground comes to rest")
        step(model.actions.activate(meshparts=late), "Build the foundations and the structures")
    strict = [placed.thing.rest_tolerance for placed in site.placed if hasattr(placed.thing, "rest_tolerance")]
    tolerance = min(strict, default=None)
    step(model.analysis.gravity(plastic=yields, tolerance=tolerance), "Everything comes to rest")


def _weight_of_layers(block: Block) -> np.ndarray:
    """Return the weight of the absorbing layers, which have none of their own.

    Args:
        block: Ground in the model.

    Returns:
        Weight at every point of the model.
    """
    mesh = block.model.assembled_mesh
    out = np.zeros(mesh.n_points)
    tags = np.asarray(mesh.cell_data["MeshPartTag_celldata"])
    points, (starts, connectivity) = np.asarray(mesh.points), joints.cell_table(mesh)
    for name, density in block.layer_density.items():
        cells = np.flatnonzero(tags == block.model.meshpart.get(name).tag)
        nodes = connectivity[starts[cells][:, None] + np.arange(8)]
        size = np.ptp(points[nodes], axis=1)
        np.add.at(out, nodes, (density * GRAVITY / block.force * size.prod(1) / 8.0)[:, None])
    return out


# ---------------------------------------------------------------- the recorders


def _add_recorders(site: Site, block: Block, every: float) -> None:
    """Record the structures and the surface of the ground.

    Args:
        site: Site, whose ``recorders`` this fills.
        block: Its ground in the model.
        every: Seconds between two pictures.
    """
    model = block.model
    for placed in site.placed:
        if not placed.parts:
            continue
        regions = joints.own_regions(model, placed.parts)
        site.recorders[placed.name] = model.recorder.vtkhdf(
            file_base_name=f"{placed.name}.vtkhdf",
            resp_types=["disp", "vel", "accel", "force3D", "localForce3D"],
            delta_t=every,
            region=regions[0] if len(regions) == 1 else regions,
        )
    site.recorders["ground"] = model.recorder.vtkhdf(
        file_base_name="ground.vtkhdf", resp_types=["disp", "accel"], delta_t=every, nodes=surface_nodes(site, block)
    )
    for name, recorder in site.recorders.items():
        model.process.add_step(recorder, f"Record {name}")


def surface_nodes(site: Site, block: Block) -> List[int]:
    """Return the nodes on top of the ground, without the strip around the site.

    Args:
        site: Site.
        block: Its ground in the model.

    Returns:
        Node tags.
    """
    points = np.asarray(block.model.assembled_mesh.points)
    ground = joints.part_nodes(block.model, block.parts)
    here = points[ground]
    inside = (np.abs(here[:, :2]) <= 0.5 * np.array(site.size) + 1e-3).all(1)
    ground, here = ground[inside], here[inside].round(3)
    order = np.lexsort((here[:, 2], here[:, 1], here[:, 0]))
    last = np.append((np.diff(here[order][:, :2], axis=0) != 0.0).any(1), True)
    return (ground[order[last]] + block.model.get_start_node_tag()).tolist()


# --------------------------------------------------------------------- the wave


def _record_of(site: Site, motion: Any) -> Tuple[float, np.ndarray]:
    """Return the displacement of a motion along the axes of the site.

    Args:
        site: Site.
        motion: Motion of one place.

    Returns:
        Seconds between two values, and values of shape ``[3, times]``.

    Raises:
        ValueError: If the motion belongs to several places.
    """
    if len(motion.points) != 1:
        raise ValueError("the wave from below needs the motion of one place, not of several")
    if abs((motion.heading - site.heading + 180.0) % 360.0 - 180.0) > 0.01:
        motion = motion.turned(site.heading)
    return float(motion.step), np.asarray(motion.read("displacement", 0), dtype=float)


def _from_below(
    site: Site,
    block: Block,
    motion: Any,
    measured_at: Tuple[float, float],
    duration: Optional[float],
    file: str,
) -> Tuple[List[Any], float]:
    """Return the loads of a wave that comes straight up.

    Args:
        site: Site, whose ``lead`` this sets.
        block: Its ground in the model.
        motion: Motion of one place.
        measured_at: That place.
        duration: Seconds of shaking, or None.
        file: File for the motion of the edges.

    Returns:
        Load patterns, and the seconds of the run.

    Raises:
        ValueError: If the place lies outside the site.
    """
    model, grid = block.model, site.grid()
    if any(abs(at) > 0.5 * length for at, length in zip(measured_at, site.size)):
        raise ValueError("measured_at lies outside the site")
    step, displacement = _record_of(site, motion)
    length = (displacement.shape[1] - 1) * step if duration is None else float(duration)
    bottom = float(grid.axes[2][0])
    measured = grid.column(*measured_at)
    lead = math.ceil(10.0 * (measured.travel_time(bottom) + 2.0 / site.fmax)) / 10.0
    spectrum = Spectrum(step, displacement, site.fmax, lead)
    site.lead = spectrum.lead
    total = site.lead + length
    fine = 1.0 / (VALUES_PER_WAVE * site.fmax)
    if block.edge is None:  # the bottom moves as it would in the real ground
        moves = rising_waves(spectrum, measured, measured, [bottom], bottom)[0]
        _, acceleration = spectrum.sample(moves, fine, total)
        return [
            model.pattern.uniform_excitation(dof=k + 1, time_series=model.time_series.path(dt=fine, values=list(row)))
            for k, row in enumerate(acceleration)
            if row.any()
        ], total
    points, inner = block.edge.ring()
    if grid.around.shape == "flat":
        heights, row = np.unique(points[:, 2].round(4), return_inverse=True)
        moves = rising_waves(spectrum, measured, grid.edge_column(), heights, bottom)
        motions = spectrum.sample(moves, fine, total)
    else:
        from femora.tools.sites._slices import motion_of_section

        row, motions = motion_of_section(site, spectrum, measured, points, fine, total, Path(file).parent)
    write_waves(file, points, inner, np.ravel(row), motions, fine)
    return [_drm(model, file)], total


def _drm(model: Any, file: str) -> Any:
    """Return the load of the waves at the edges.

    Args:
        model: Femora model.
        file: H5DRM file.

    Returns:
        Load pattern.
    """
    return model.pattern.h5drm(file, 1.0, 1.0, 1e-2, 0, [1, 0, 0, 0, 1, 0, 0, 0, 1], [0, 0, 0])


__all__ = ["shake", "surface_nodes"]

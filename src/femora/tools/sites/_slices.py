# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The motion of ground that changes along one direction only.

A slice of this ground, one brick thick and much longer than the site, is shaken by a wave from below. It is run twice:
once for the motion along the slice and upward, and once for the motion across it. Far away on both sides the slice
turns into flat ground, for which the wave is known.
"""

from __future__ import annotations

import math
import tempfile
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, List, Sequence, Tuple

import h5py
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

from femora.tools.sites._block import Block, Edge, Kind, write_waves
from femora.tools.sites._mesh import middles, whole_bricks
from femora.tools.sites._waves import Column, Spectrum, _smooth_step, rising_waves
from femora.tools.sites.ground import Layers

if TYPE_CHECKING:
    from femora.tools.sites.site import Site

_MIXES = 8  # steps in which one rock turns into another
_TIMES_AT_ONCE, _PLACES_AT_ONCE = 256, 1024  # a long earthquake does not fit into memory as a whole


def motion_of_section(
    site: Site,
    spectrum: Spectrum,
    measured: Column,
    points: np.ndarray,
    step: float,
    total: float,
    folder: Path,
) -> Tuple[np.ndarray, List[np.ndarray]]:
    """Return the motion at the edges of a site whose edges are a section.

    Args:
        site: Site.
        spectrum: Motion of the measured place.
        measured: Ground under it.
        points: Nodes of the outermost bricks of the site.
        step: Seconds between two values.
        total: Seconds of the run.
        folder: Folder for the runs.

    Returns:
        For every node the number of its motion, and displacement and
        acceleration of shape ``[motions, 3, times]``.

    Raises:
        ValueError: If a node of the site is not in the slice.
    """
    along = site.grid().around.along
    slab = _Slice(site)
    out: List[np.ndarray] = []
    with tempfile.TemporaryDirectory(dir=folder, prefix="slices-") as inside:
        for way, components in (("in", (along, 2)), ("out", (1 - along,))):
            path = slab.run(way, components, spectrum, measured, step, total, Path(inside))
            row, times, moves = _recorded(path, points[:, [along, 2]], (0, 2) if way == "in" else (1,))
            path.unlink()
            if not out:
                own = np.arange(int(round(total / step)) + 1) * step
                out = [np.zeros((moves.shape[1], 3, len(own)), dtype="f4") for _ in range(2)]
            now = np.minimum(own, times[-1])
            for first in range(0, moves.shape[1], _PLACES_AT_ONCE):
                some = slice(first, first + _PLACES_AT_ONCE)
                curve = CubicSpline(times, moves[:, some], axis=0)
                for values, order in zip(out, (0, 2)):
                    found = curve(now, order)
                    for k, component in enumerate(components):
                        values[some, component] = found[:, :, k].T
    return row, out


def _recorded(path: Path, wanted: np.ndarray, directions: Sequence[int]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Read the recorded motion of a slice at some places.

    Args:
        path: Recorded file.
        wanted: Places along the slice and up.
        directions: Directions of the slice to read.

    Returns:
        For every place the number of its motion, times, and displacements of
        shape ``[times, motions, directions]``.

    Raises:
        ValueError: If a place is not in the slice.
    """
    with h5py.File(path) as file:
        group = file["VTKHDF"]
        times, data = group["Steps/Values"][:], group["PointData/displacement"]
        count = int(group["NumberOfPoints"][0])
        away, row = cKDTree(group["Points"][:count][:, [0, 2]]).query(wanted)
        if away.max() > 1e-2:
            raise ValueError("a node at the edges of the site has no partner in the slice")
        used, row = np.unique(row, return_inverse=True)
        moves = np.zeros((len(times), len(used), len(directions)))
        for first in range(0, len(times), _TIMES_AT_ONCE):
            last = min(first + _TIMES_AT_ONCE, len(times))
            some = data[first * count : last * count].reshape(last - first, count, 3)
            moves[first:last] = some[:, used][:, :, list(directions)]
    if times[0] > 0.0:
        times, moves = np.append(0.0, times), np.concatenate([np.zeros_like(moves[:1]), moves])
    return np.ravel(row), times, moves


class _Slice:
    """The bricks of the slice.

    Attributes:
        axes: Places of the brick edges along the slice, across it and up.
        numbers: Material number of every brick, 0 for air.
        kinds: Material of every number.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import Edges, Rock, Site
        from femora.tools.sites._slices import _Slice

        site = Site(
            size=(200, 100), bottom=-60, surface=lambda x, y: 0.1 * x, ground=lambda x, y, z: "rock",
            materials={"rock": Rock(vs=1000, density=2400)}, edges=Edges(shape="section"),
        )
        print(_Slice(site).numbers.shape)
        ```
    """

    def __init__(self, site: Site) -> None:
        """Cut the slice into bricks.

        Args:
            site: Site whose edges it stands for.
        """
        grid = site.grid()
        around, brick = grid.around, grid.brick
        self.site, self.brick = site, brick
        line, z = grid.axes[around.along], grid.axes[2]
        self._low, self._high, self._bottom = float(line[0]), float(line[-1]), float(z[0])
        deep = float(z[-1] - z[0])
        real, turn = self._high + 0.7 * deep, 2.8 * deep  # the real section goes on for `real`, then it turns
        count = math.ceil((real + turn + 0.3 * deep - self._high) / brick)
        grow = brick * np.arange(1, count + 1)
        line = np.concatenate([line[0] - grow[::-1], line, line[-1] + grow])
        thick = float(z[1] - z[0])
        z = np.concatenate([z[0] - thick * np.arange(2, 0, -1), z])  # its lowest row must not lie in the site's
        self.axes = [line, np.array([0.0, brick]), z]
        s, up = middles(line), middles(z)
        near = np.clip(s, -real, real)
        ends = np.asarray(around.height(np.array([-real, real])))
        self.level = float(z[np.abs(z - ends.mean()).argmin()])
        far = _smooth_step((np.abs(s) - real) / turn)
        height = (1.0 - far) * around.height(near) + far * self.level
        numbers = self._numbers(near, up, height)
        self.kinds = [Kind(kind.name, kind.rock) for kind in grid.kinds]
        self.count = (up[None, :] < height[:, None]).sum(1)
        self._even_ends(numbers, far)
        numbers = np.where(up[None, :] < height[:, None], numbers, 0)
        self.numbers = numbers[:, None, :]

    def _numbers(self, s: np.ndarray, z: np.ndarray, height: np.ndarray) -> np.ndarray:
        """Return the material numbers of the section.

        Args:
            s: Places along the slice.
            z: Heights.
            height: Height of the ground at the places.

        Returns:
            Numbers of shape ``[len(s), len(z)]``.
        """
        around = self.site.grid().around
        if not isinstance(self.site.ground, Layers):
            return around.numbers(s, z)
        x, up = np.meshgrid(s, z, indexing="ij")
        return self.site.numbers(x, np.zeros(x.shape), up, np.repeat(height[:, None], len(z), 1))

    def _even_ends(self, numbers: np.ndarray, far: np.ndarray) -> None:
        """Make both ends of the slice the same.

        If they are not the same already, the ground turns into the rock at
        the bottom, in steps.

        Args:
            numbers: Material numbers, which this changes.
            far: How much the ground has turned at every place.
        """
        most, _ = Counter(numbers[:, 2].tolist()).most_common(1)[0]
        numbers[:, :2] = most
        first, last = (numbers[k, : self.count[k]] for k in (0, -1))
        if len(first) == len(last) and (first == last).all():
            return
        base, mixed = self.kinds[most - 1].rock, {}
        for i in np.flatnonzero(far > 0.0):
            share = min(int(far[i] * _MIXES) + 1, _MIXES)
            for number in np.unique(numbers[i]):
                if number == most:
                    continue
                key = (int(number), share)
                if key not in mixed:
                    if share == _MIXES:
                        mixed[key] = most
                    else:
                        kind = self.kinds[number - 1]
                        self.kinds.append(Kind(f"{kind.name}_{share}", kind.rock.mixed(base, share / _MIXES)))
                        mixed[key] = len(self.kinds)
                numbers[i][numbers[i] == number] = -mixed[key]
            numbers[i] = np.abs(numbers[i])

    def run(
        self,
        way: str,
        components: Sequence[int],
        spectrum: Spectrum,
        measured: Column,
        step: float,
        total: float,
        folder: Path,
    ) -> Path:
        """Shake the slice.

        Args:
            way: ``"in"`` for motion in its plane, ``"out"`` for motion across.
            components: Directions of the site that this gives.
            spectrum: Motion of the measured place.
            measured: Ground under it.
            step: Seconds between two values.
            total: Seconds of the run.
            folder: Folder for the run.

        Returns:
            File with the recorded motion.
        """
        from femora.core.model import Model

        model = Model()
        block = Block(model, "slice", self.kinds, self.site.newtons, self.site.fmax)
        mesh = whole_bricks(self.axes, self.numbers)
        block.add_ground(mesh, np.ones(len(mesh.bricks), dtype=bool))
        edge = Edge(self.axes, self.numbers, self.brick, self.site.edges.layers, sides=(0,))
        block.add_layers(edge)
        model.assembler.create_section(meshparts=block.parts + block.layers, num_partitions=1)
        model.assembler.assemble(merge_points=True)
        block.hold_layers(across=way)

        points, inner = edge.ring()
        heights, row = np.unique(points[:, 2].round(4), return_inverse=True)
        count = int(self.count[0])
        flat = Column.from_bricks(
            self.axes[2][: count + 1], [self.kinds[n - 1].rock for n in self.numbers[0, 0, :count]]
        )
        moves = rising_waves(spectrum, measured, flat, heights, self._bottom)
        own = {"in": (0, 2), "out": (1,)}[way]  # directions of the slice
        turned = np.zeros_like(moves)
        turned[:, own] = moves[:, components]
        file = folder / f"{way}.h5drm"
        write_waves(str(file), points, inner, np.ravel(row), spectrum.sample(turned, step, total), step)

        here, values = block.nodes()
        use = (values == 3) & (here[:, 1] < 1e-3) & (here[:, 2] > self._bottom - 1e-3)
        use &= (here[:, 0] > self._low - 1e-3) & (here[:, 0] < self._high + 1e-3)
        nodes = np.flatnonzero(use)
        recorder = model.recorder.vtkhdf(
            file_base_name="slice.vtkhdf",
            resp_types=["disp"],
            delta_t=step,
            nodes=(nodes + model.get_start_node_tag()).tolist(),
        )
        model.process.add_step(recorder, "Record")
        model.process.add_step(
            model.pattern.h5drm(str(file), 1.0, 1.0, 1e-2, 0, [1, 0, 0, 0, 1, 0, 0, 0, 1], [0, 0, 0]), "Wave"
        )
        model.process.add_step(model.analysis.dynamic(final_time=total), f"The ground at the edges, moving {way}")
        results = model.run(output_dir=str(folder), show_output=False)
        return Path(results[recorder].path)


__all__ = ["motion_of_section"]

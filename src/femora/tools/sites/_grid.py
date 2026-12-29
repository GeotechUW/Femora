# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The bricks of a site: where their edges lie, and what each one is made of."""

from __future__ import annotations

import math
import warnings
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List, Sequence, Tuple

import numpy as np
from scipy import ndimage

from femora.tools.sites._block import Edge, Kind
from femora.tools.sites._mesh import EMPTY, GroundMesh, middles, smooth_mesh, whole_bricks
from femora.tools.sites._waves import Column, _smooth_step
from femora.tools.sites.bricks import BRICKS_PER_WAVE, grid_lines
from femora.tools.sites.ground import HeightRule, Layers

if TYPE_CHECKING:
    from femora.tools.sites.foundations import FoundationPlan
    from femora.tools.sites._placed import Placed
    from femora.tools.sites.site import Site

SMALL_HILLS = 0.1  # of the width of the site: up to here the ground at the edges turns into flat ground
FEWEST_PER_WAVE = 6  # bricks; below this the user gets a warning
_OUTER = 2  # rows of whole bricks at the edges, where no body may lie


@dataclass
class Surroundings:
    """The even ground around a site, for which the wave can be computed.

    Attributes:
        shape: ``"flat"``, or ``"section"`` for ground that changes along one
            axis only.
        along: That axis, 0 or 1.
        strip: Width of the band in which the real ground turns into it.
        turn: Width of the part of the band that is used for the turn.
        height: Height of the even ground at places along the axis.
        numbers: Material number at places along the axis and at heights.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._grid import Surroundings

        flat = Surroundings("flat", 0, 0.0, 0.0, lambda s: np.zeros(len(s)), lambda s, z: np.ones((len(s), len(z))))
        print(flat.height(np.arange(3.0)))
        ```
    """

    shape: str
    along: int
    strip: float
    turn: float
    height: object
    numbers: object


@dataclass
class Grid:
    """The bricks of a site before they become a mesh.

    Attributes:
        axes: Places of the brick edges along x, y and z, strip included.
        ground: Material number of the ground in every brick, also above the
            surface.
        body: Number of the body in every brick, -1 for an empty space, 0 for
            the ground.
        kinds: Material of every number, from 1.
        height: Height of the ground, which turns into the even ground.
        around: Even ground around the site.
        smooth: Whether the top follows the surface.
        brick: Brick size at the edges.

    Example:
        ```python
        from femora.tools.sites import Rock, Site
        from femora.tools.sites._grid import plan_grid

        site = Site(size=(60, 60), bottom=-30, ground=lambda x, y, z: "rock", materials={"rock": Rock(800, 2200)})
        print(plan_grid(site).ground.shape)
        ```
    """

    axes: List[np.ndarray]
    ground: np.ndarray
    body: np.ndarray
    kinds: List[Kind]
    height: HeightRule
    around: Surroundings
    smooth: bool
    brick: float

    def mesh(self) -> GroundMesh:
        """Return the bricks and tetrahedra.

        Returns:
            Mesh of the ground and the bodies.
        """
        rocks = [kind.rock for kind in self.kinds]
        if self.smooth:
            return smooth_mesh(self.axes, self.ground, self.body, self.height, rocks, edge=_OUTER)
        return whole_bricks(self.axes, self._solid())

    def _solid(self) -> np.ndarray:
        """Return the material number of every brick, with steps at the surface.

        Returns:
            Numbers, ``EMPTY`` for air.
        """
        x, y, z = map(middles, self.axes)
        top = self.height(*np.meshgrid(x, y, indexing="ij"))
        out = np.where(z[None, None, :] < top[:, :, None], self.ground, EMPTY)
        return np.where(self.body > 0, self.body, np.where(self.body < 0, EMPTY, out))

    def outermost(self, mesh: GroundMesh) -> np.ndarray:
        """Return which bricks lie at the sides or at the bottom.

        Args:
            mesh: Mesh of this grid.

        Returns:
            True for every such brick.
        """
        places = mesh.points[mesh.bricks]
        low, high = places.min(1), places.max(1)
        out = low[:, 2] < self.axes[2][0] + 1e-6
        for k in (0, 1):
            out |= (low[:, k] < self.axes[k][0] + 1e-6) | (high[:, k] > self.axes[k][-1] - 1e-6)
        return out

    def edge(self, layers: int) -> Edge:
        """Return this grid with absorbing layers around it.

        Args:
            layers: Number of layers.

        Returns:
            Grid with its layers.
        """
        return Edge(self.axes, self._solid(), self.brick, layers)

    def edge_column(self) -> Column:
        """Return the layers of the flat ground at the edges.

        Returns:
            Layers from the surface down, as the outermost bricks have them.
        """
        x, y = (middles(axis)[:1] for axis in self.axes[:2])
        z = self.axes[2]
        count = int((middles(z) < float(self.height(x, y)[0])).sum())
        return Column.from_bricks(z[: count + 1], [self.kinds[n - 1].rock for n in self.ground[0, 0, :count]])

    def column(self, x: float, y: float) -> Column:
        """Return the layers of ground under a place, without any body.

        Args:
            x: Place along x.
            y: Place along y.

        Returns:
            Layers from the surface down.
        """
        i, j = (int(np.clip(np.searchsorted(axis, at) - 1, 0, len(axis) - 2)) for axis, at in zip(self.axes, (x, y)))
        top, z = float(self.height(np.array([x]), np.array([y]))[0]), self.axes[2]
        count = int(np.clip(np.searchsorted(middles(z), top), 1, len(z) - 1))
        lines = np.concatenate([z[:count], [top]])
        return Column.from_bricks(lines, [self.kinds[n - 1].rock for n in self.ground[i, j, :count]])


def _spans(site: Site, plan: FoundationPlan, far: float, spans: List[List], marks: List[List]) -> None:
    """Add the places where a foundation needs small bricks and brick edges.

    Args:
        site: Site with its brick sizes.
        plan: Foundation at its place.
        far: Largest brick.
        spans: Start, end and size along x, y and z, to which this adds.
        marks: Places of edges along x, y and z, to which this adds.
    """
    given = site.brick_size.near
    near = min(given or plan.near, far)
    for body in plan.bodies:
        extent = [high - low for low, high in body.shape.bounds]
        for k, (low, high) in enumerate(body.shape.bounds):
            size = near
            if given is None:
                gaps = np.diff(np.unique(np.round(body.shape.lines[k], 6)))
                if len(gaps):
                    size = min(size, float(gaps.min()))
                elif extent[k] > 6.0 * min(extent):  # along a tunnel or a wall nothing changes
                    size = min(3.0 * size, far)
            spans[k].append((low, high, size))
            marks[k].extend(body.shape.lines[k])
    for pile in plan.piles:
        for k in (0, 1):
            spans[k].append((pile.top[k] - pile.radius, pile.top[k] + pile.radius, near))


def _perimeter(site: Site, count: int = 81) -> np.ndarray:
    """Return places along the four sides of a site.

    Args:
        site: Site.
        count: Places on each side.

    Returns:
        Places of shape ``[4 * count, 2]``.
    """
    a, b = 0.5 * site.size[0], 0.5 * site.size[1]
    x, y = np.linspace(-a, a, count), np.linspace(-b, b, count)
    one = np.ones(count)
    return np.concatenate([np.c_[x, -b * one], np.c_[x, b * one], np.c_[-a * one, y], np.c_[a * one, y]])


def _surroundings(site: Site, levels: np.ndarray, brick: float) -> Surroundings:
    """Choose the even ground at the edges.

    Args:
        site: Site.
        levels: Heights at which the materials at the edges are compared.
        brick: Brick size at the edges.

    Returns:
        Even ground with the width of its strip.

    Raises:
        ValueError: If the edges of the site do not allow it.
    """
    edges = site.edges
    border = _perimeter(site)
    real = site.height(border[:, 0], border[:, 1])
    rise = float(np.ptp(real))
    if edges.kind == "fixed":
        return Surroundings("flat", 0, 0.0, 0.0, None, None)
    level = float(real.mean())
    x, y = (np.repeat(border[:, k][:, None], len(levels), 1) for k in (0, 1))
    if isinstance(site.ground, Layers):
        z = np.broadcast_to(levels, x.shape)
        columns = site.numbers(x[:1], y[:1], z[:1], np.full((1, len(levels)), level))
        same = True
    else:
        columns = site.numbers(x, y, np.broadcast_to(levels, x.shape), np.repeat(real[:, None], len(levels), 1))
        same = bool((columns == columns[0]).all())
    even = rise < 0.02 * brick
    shape = edges.shape or ("flat" if rise <= SMALL_HILLS * min(site.size) else "section")
    if edges.kind == "laminar" and not (even and same):
        raise ValueError("laminar edges need flat ground with the same layers at all four sides")
    along = 0 if site.size[0] >= site.size[1] else 1

    if shape == "flat":
        most, _ = Counter(map(bytes, columns.astype(np.int32))).most_common(1)[0]
        usual = np.frombuffer(most, dtype=np.int32)

        def numbers(s: np.ndarray, z: np.ndarray) -> np.ndarray:
            """Return the material numbers of the flat ground.

            Args:
                s: Places along the axis.
                z: Heights.

            Returns:
                Numbers of shape ``[len(s), len(z)]``.
            """
            if isinstance(site.ground, Layers):
                row = site.numbers(np.zeros(len(z)), np.zeros(len(z)), z, np.full(len(z), level))
            else:
                row = usual[np.abs(levels[None, :] - z[:, None]).argmin(1)]
            return np.repeat(row[None, :], len(s), 0)

        def height(s: np.ndarray) -> np.ndarray:
            """Return the height of the flat ground.

            Args:
                s: Places along the axis.

            Returns:
                The same height everywhere.
            """
            return np.full(np.shape(s), level)

        off = rise if same else max(rise, 1e-9)
        wanted = brick if even and same else max(4.0 * off, 6.0 * brick)
    else:
        height, numbers = _section(site, along, brick)
        off = float(np.abs(real - height(border[:, along])).max())
        wanted = max(4.0 * off, 6.0 * brick)
    strip = wanted if edges.strip is None else edges.strip
    least = 0.0 if shape == "flat" and even and same else 5.0 * brick
    if strip < least:
        raise ValueError(f"the ground is not even at the edges of the site: strip must be at least {least:g} m")
    if edges.kind != "absorbing":
        return Surroundings("flat", along, 0.0, 0.0, height, numbers)
    strip = brick * max(math.ceil(strip / brick - 1e-6), 1)  # the wave comes in through the outermost bricks
    return Surroundings(shape, along, strip, max(strip - 3.0 * brick, 0.1 * brick), height, numbers)


def _section(site: Site, along: int, brick: float) -> Tuple[object, object]:
    """Return ground that changes along one axis only.

    Its height is the mean of the real heights across the site. Its materials
    are those on the middle line of the site.

    Args:
        site: Site.
        along: The axis.
        brick: Brick size at the edges.

    Returns:
        Functions for the height and for the material numbers.
    """
    across = np.linspace(-1.0, 1.0, 45) * (0.5 * site.size[1 - along] + 4.0 * brick)

    def height(s: np.ndarray) -> np.ndarray:
        """Return the mean height across the site.

        Args:
            s: Places along the axis.

        Returns:
            Heights.
        """
        s = np.asarray(s, dtype=float)
        total = np.zeros(s.shape)
        for other in across:
            place = [s, np.full(s.shape, other)]
            total += site.height(*(place if along == 0 else place[::-1]))
        return total / len(across)

    def numbers(s: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Return the material numbers on the middle line.

        Args:
            s: Places along the axis.
            z: Heights.

        Returns:
            Numbers of shape ``[len(s), len(z)]``.
        """
        here, up = np.meshgrid(s, z, indexing="ij")
        place = (here, np.zeros(here.shape)) if along == 0 else (np.zeros(here.shape), here)
        return site.numbers(*place, up, np.repeat(height(np.asarray(s))[:, None], len(z), 1))

    return height, numbers


def _sizes(site: Site, top: float) -> Tuple[float, np.ndarray, np.ndarray]:
    """Return the largest bricks that still carry the waves.

    Args:
        site: Site.
        top: Height of the highest ground.

    Returns:
        Size along x and y, heights, and the size upward at these heights.
    """
    levels = np.linspace(site.bottom, top, 241)
    levels = 0.5 * (levels[1:] + levels[:-1])
    x, y, z = np.meshgrid(*(np.linspace(-0.49, 0.49, 24) * length for length in site.size), levels, indexing="ij")
    height = site.height(x[:, :, 0], y[:, :, 0])[:, :, None]
    speed = np.array([0.0] + [rock.vs for rock in site.rocks])[site.numbers(x, y, z, np.broadcast_to(height, x.shape))]
    speed = np.where(z < height, speed, np.inf).reshape(-1, len(levels)).min(0)
    speed = np.where(np.isfinite(speed), speed, speed[np.isfinite(speed)].min())
    limit = speed / site.fmax / BRICKS_PER_WAVE
    far = site.brick_size.far
    if far is not None:
        few = far * site.fmax * FEWEST_PER_WAVE
        if speed.min() < few:
            warnings.warn(
                f"Bricks of {far:g} m are too large for ground with vs = {speed.min():.0f} m/s: they carry waves up to "
                f"about {speed.min() / far / BRICKS_PER_WAVE:.2g} per second there, and fmax is {site.fmax:g}.",
                stacklevel=5,
            )
        return far, levels, np.full(len(levels), far)
    across = float(limit.min())
    if isinstance(site.ground, Layers) and site.ground.follow_surface and len(site.ground.layers) > 1:
        ground = float(height.min()) - site.ground.depths[-1]
        if np.ptp(height) > 1e-6:  # sloping layers need a few bricks through each
            thin = max(min(thickness for thickness, _ in site.ground.layers[:-1]) / 1.5, 0.3 * across)
            limit = np.where(levels > ground, np.minimum(limit, thin), limit)
    return across, levels, limit


def plan_grid(site: Site) -> Grid:
    """Cut a site into bricks and say what each one is made of.

    Args:
        site: Site with everything that was added to it, at its place.

    Returns:
        Bricks of the site.

    Raises:
        ValueError: If something does not fit.
    """
    placed: Sequence[Placed] = site.placed
    half = 0.5 * np.array(site.size)
    fine = np.meshgrid(*(np.linspace(-h, h, max(3, min(601, int(h) + 1))) for h in half), indexing="ij")
    real = site.height(*fine)
    if real.min() <= site.bottom:
        raise ValueError(f"the ground goes down to {real.min():.1f} m, so the bottom must lie below that")
    far, levels, limit = _sizes(site, float(real.max()))
    spans: List[List] = [[], [], []]
    marks: List[List] = [[], [], []]
    top = float(real.max())
    for thing in placed:
        for _, plan in thing.plans:
            _spans(site, plan, far, spans, marks)
            top = max([top] + [body.shape.bounds[2][1] for body in plan.bodies if body.material is not None])
        if not thing.plans and site.brick_size.near is not None:
            for place in np.concatenate(list(thing.feet().values()) or [np.zeros((0, 3))]):
                for k in range(2):
                    spans[k].append((place[k], place[k], min(site.brick_size.near, far)))
    for place in site.brick_size.around:
        for k in range(2):
            spans[k].append((place[k], place[k], min(site.brick_size.near or 0.5 * far, far)))

    growth = site.brick_size.growth
    axes = [grid_lines(-half[k], half[k], spans[k], marks[k], far, growth) for k in range(2)]
    brick = site.edges.brick or float(max(np.diff(axis).max() for axis in axes))
    around = _surroundings(site, levels, brick)
    count = int(round(around.strip / brick))
    outward = brick * np.arange(1, count + 1)
    axes = [np.concatenate([axis[0] - outward[::-1], axis, axis[-1] + outward]).round(6) for axis in axes]
    height = _blended(site, around)

    surface = [] if around.height is None else np.unique(np.round(around.height(axes[around.along]), 6)).tolist()
    top = max([top] + surface)
    if len(surface) == 1:
        marks[2].append(surface[0])
        if isinstance(site.ground, Layers):
            depths = site.ground.depths
            marks[2].extend(surface[0] - depths if site.ground.follow_surface else -depths)
    elif isinstance(site.ground, Layers) and not site.ground.follow_surface:
        marks[2].extend(-site.ground.depths)

    def upward(z: np.ndarray) -> np.ndarray:
        """Return the largest brick at some heights.

        Args:
            z: Heights.

        Returns:
            Sizes.
        """
        return limit[np.abs(np.asarray(z)[:, None] - levels[None, :]).argmin(1)]

    axes.append(grid_lines(site.bottom, top, spans[2], marks[2], upward, growth))
    kinds = [Kind(name, rock, site.materials[name]) for name, rock in site.named_rocks.items()]
    ground = _label_ground(site, axes, height, around)
    used = [kinds[n - 1] for n in np.unique(ground)]
    if isinstance(site.ground, Layers):
        for thickness, name in site.ground.layers:
            if name not in {kind.name for kind in used}:
                warnings.warn(
                    f"No brick of the site lies in {name}. A layer of {thickness:g} m needs smaller bricks: "
                    "give brick_size, or a larger fmax.",
                    stacklevel=4,
                )
    if any(kind.yields for kind in used):  # the strength of the ground depends on the weight that lies on it
        for kind in kinds:
            kind.weighs = True
    body = _label_bodies(site, placed, axes, kinds)
    _drop_loose(axes, height, body, kinds)
    return Grid(axes, ground, body, kinds, height, around, site.smooth_surface, brick)


def _blended(site: Site, around: Surroundings) -> HeightRule:
    """Return the real height, which turns into that of the even ground.

    Args:
        site: Site.
        around: Even ground.

    Returns:
        Height as a function of x and y.
    """
    if around.height is None or around.strip <= 0.0:
        return site.height

    def height(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Return the height of the model's ground.

        Args:
            x: Places along x.
            y: Places along y.

        Returns:
            Heights.
        """
        share = _share(site, around, x, y)
        return share * site.height(x, y) + (1.0 - share) * around.height((x, y)[around.along])

    return height


def _share(site: Site, around: Surroundings, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Return how much of the real ground is left at some places.

    Args:
        site: Site.
        around: Even ground.
        x: Places along x.
        y: Places along y.

    Returns:
        1 in the site, 0 at the edges.
    """
    away = np.maximum(np.abs(x) - 0.5 * site.size[0], np.abs(y) - 0.5 * site.size[1])
    return _smooth_step(1.0 - np.clip(away, 0.0, None) / around.turn)


def _label_ground(site: Site, axes: Sequence[np.ndarray], height: HeightRule, around: Surroundings) -> np.ndarray:
    """Return the material number of the ground in every brick.

    Args:
        site: Site.
        axes: Places of the brick edges.
        height: Height of the ground.
        around: Even ground, whose materials the outer half of the strip has.

    Returns:
        Numbers of shape ``[bricks along x, y, z]``.
    """
    x, y, z = map(middles, axes)
    here, there = np.meshgrid(x, y, indexing="ij")
    top = np.asarray(height(here, there))
    out = np.zeros((len(x), len(y), len(z)), dtype=np.int32)
    for i in range(0, len(x), 32):
        part = slice(i, i + 32)
        cells = np.broadcast_arrays(here[part][:, :, None], there[part][:, :, None], z, top[part][:, :, None])
        out[part] = site.numbers(*cells)
    if around.strip > 0.0:
        beyond = _share(site, around, here, there) < 0.5
        even = around.numbers((x, y)[around.along], z)
        even = even[:, None, :] if around.along == 0 else even[None, :, :]
        out = np.where(beyond[:, :, None], even, out)
    return out


def _label_bodies(site: Site, placed: Sequence[Placed], axes: Sequence[np.ndarray], kinds: List[Kind]) -> np.ndarray:
    """Return which body fills every brick, and add the bodies' materials.

    Args:
        site: Site.
        placed: What was added to the site.
        axes: Places of the brick edges.
        kinds: Materials, to which this adds one for every solid part.

    Returns:
        Number of the material, -1 for an empty space, 0 for the ground.

    Raises:
        ValueError: If a body lies outside the site or between the bricks.
    """
    centers = [middles(axis) for axis in axes]
    out = np.zeros([len(c) for c in centers], dtype=np.int32)
    for number, thing in enumerate(placed):
        known: Dict[str, int] = {}
        for _, plan in thing.plans:
            for body in plan.bodies:
                name = thing.name if body.name in (None, thing.name) else f"{thing.name}_{body.name}"
                cells = []
                for k, (low, high) in enumerate(body.shape.bounds):
                    inside = np.flatnonzero((centers[k] > low) & (centers[k] < high))
                    last = len(centers[k]) - (_OUTER if k < 2 else 0)
                    cells.append(inside[(inside >= _OUTER) & (inside < last)])
                part = np.ix_(*cells)
                points = np.stack(np.meshgrid(*(c[i] for c, i in zip(centers, cells)), indexing="ij"), -1)
                inside = body.shape.contains(points.reshape(-1, 3)).reshape(points.shape[:3])
                if not inside.any():
                    raise ValueError(
                        f"no brick lies inside {name}: it is outside the site, or the bricks are too large"
                    )
                if body.material is None:
                    value = -1
                else:
                    if name not in known:
                        rock = site.as_rock(body.material)
                        slides = thing.joined == "contact"
                        kinds.append(Kind(name, rock, body.material, weighs=True, owner=number, slides=slides))
                        known[name] = len(kinds)
                    value = known[name]
                block = out[part]
                block[inside] = value
                out[part] = block
    return out


def _drop_loose(axes: Sequence[np.ndarray], height: HeightRule, body: np.ndarray, kinds: Sequence[Kind]) -> None:
    """Take out ground that hangs in the air.

    Args:
        axes: Places of the brick edges.
        height: Height of the ground.
        body: Number of the body in every brick, which this changes.
        kinds: Material of every number.

    Raises:
        ValueError: If a solid body does not touch the ground.
    """
    if not body.any():
        return
    x, y, z = map(middles, axes)
    top = np.asarray(height(*np.meshgrid(x, y, indexing="ij")))
    solid = ((z[None, None, :] < top[:, :, None]) & (body >= 0)) | (body > 0)
    parts, count = ndimage.label(solid)
    if count == 1:
        return
    sizes = np.bincount(parts.ravel())
    sizes[0] = 0
    loose = solid & (parts != sizes.argmax())
    bodies = np.unique(body[loose & (body > 0)])
    if len(bodies):
        raise ValueError(f"{', '.join(kinds[n - 1].name for n in bodies)} does not touch the ground")
    body[loose] = -1


__all__ = ["Grid", "Surroundings", "plan_grid"]

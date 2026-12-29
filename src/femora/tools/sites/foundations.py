# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""What structures stand on: slabs, footings and piles."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Tuple

import numpy as np

from femora.tools.sites.materials import CONCRETE, STEEL, Rock
from femora.tools.sites.shapes import Body, Box

if TYPE_CHECKING:
    from femora.core.model import Model
    from femora.tools.sites._mesh import GroundMesh


@dataclass
class Pile:
    """One pile of a foundation.

    Attributes:
        top: Upper end, inside the cap.
        tip: Lower end.
        radius: Outer radius.
        wall: Wall thickness, or None for a full round pile.
        piece: Length of one beam piece, or None for about one soil brick.
        material: What it is made of.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import CONCRETE
        from femora.tools.sites.foundations import Pile

        pile = Pile(np.array([0.0, 0.0, -0.75]), np.array([0.0, 0.0, -19.5]), 0.3, None, None, CONCRETE)
        print(round(pile.section[0], 3))
        ```
    """

    top: np.ndarray
    tip: np.ndarray
    radius: float
    wall: Optional[float]
    piece: Optional[float]
    material: Rock

    @property
    def section(self) -> Tuple[float, float]:
        """Area of the cross section, and its moment of inertia about a diameter."""
        inner = 0.0 if self.wall is None else self.radius - self.wall
        return math.pi * (self.radius**2 - inner**2), 0.25 * math.pi * (self.radius**4 - inner**4)


@dataclass
class FoundationPlan:
    """The parts of a foundation at the place of its supports.

    Attributes:
        bodies: Solid parts and empty spaces.
        piles: Piles.
        seat: Height at which the supports stand.
        near: Brick size that the foundation needs.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import Mat

        plan = Mat(thickness=1.5).plan(np.array([[0.0, 0.0, 0.0], [8.0, 8.0, 0.0]]), 0.0)
        print(plan.seat, len(plan.bodies))
        ```
    """

    bodies: List[Body] = field(default_factory=list)
    piles: List[Pile] = field(default_factory=list)
    seat: float = 0.0
    near: float = math.inf


@dataclass
class Frame:
    """Where a structure stands in a site.

    Attributes:
        rotation: Matrix that turns the structure's directions into those of
            the site.
        shift: Place of the structure's zero point in the site.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites.foundations import Frame

        frame = Frame(np.eye(3), np.array([10.0, 0.0, 0.0]))
        print(frame.to_site(np.zeros((1, 3))))
        ```
    """

    rotation: np.ndarray
    shift: np.ndarray

    def to_site(self, points: np.ndarray) -> np.ndarray:
        """Turn places of the structure into places of the site.

        Args:
            points: Places of shape ``[N, 3]`` in the structure's coordinates.

        Returns:
            Places in the site.
        """
        return np.asarray(points, dtype=float) @ self.rotation.T + self.shift

    def lines(self, axes: Sequence[np.ndarray]) -> List[np.ndarray]:
        """Return the brick edges of a site in the structure's coordinates.

        Args:
            axes: Places of the brick edges of the site along x, y and z.

        Returns:
            Places along the structure's own x, y and z.

        Raises:
            ValueError: If the structure does not stand along the bricks.
        """
        out = []
        for own in self.rotation.T:
            k = int(np.abs(own).argmax())
            if abs(abs(own[k]) - 1.0) > 1e-6:
                raise ValueError("the structure must stand along the x or the y axis of the site")
            out.append(np.sort((np.asarray(axes[k]) - self.shift[k]) * np.sign(own[k])))
        return out


class Foundation:
    """Base of everything that a structure can stand on.

    To make a kind of foundation of your own, give it a ``plan`` function. A
    foundation that belongs to one structure can also have parts that are not
    bricks (``build``) and its own way to join the structure (``join``).

    Attributes:
        own_place: Whether ``plan`` works in the coordinates of the structure.
            Usually it gets the supports around the middle of the structure.

    Example:
        ```python
        from femora.tools.sites import Foundation, Mat

        print(issubclass(Mat, Foundation))
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["plan", "build", "join"]}

    own_place = False

    def plan(self, supports: np.ndarray, ground: float) -> FoundationPlan:
        """Return the parts of the foundation under some supports.

        Args:
            supports: Places of the supports, of shape ``[N, 3]``, along the
                structure's own x and y.
            ground: Height of the ground there in m.

        Returns:
            Parts of the foundation, along the same x and y.

        Raises:
            NotImplementedError: Always. Each kind of foundation has its own.
        """
        raise NotImplementedError

    def build(self, model: Model, name: str, frame: Frame, axes: Sequence[np.ndarray], force: float) -> List[str]:
        """Create mesh parts that are not bricks, such as walls.

        Args:
            model: Femora model.
            name: Name of the structure, for the names of the parts.
            frame: Where the structure stands.
            axes: Places of the brick edges of the site along x, y and z.
            force: Newtons in the model's unit of force.

        Returns:
            Names of the mesh parts. None by default.
        """
        return []

    def join(
        self, model: Model, thing: Any, name: str, frame: Frame, ground: GroundMesh, bricks: Sequence[str]
    ) -> bool:
        """Join the structure to the foundation after the assembly.

        Args:
            model: Assembled model.
            thing: Structure.
            name: Name of the structure.
            frame: Where the structure stands.
            ground: Bricks and tetrahedra of the site.
            bricks: Names of the mesh parts of the site.

        Returns:
            Whether this did it. False lets the site tie every support to the
            brick it stands in.
        """
        return False


def _slab(x: Sequence[float], y: Sequence[float], low: float, high: float, material: Rock, name: str) -> Body:
    """Return a slab that gets at least two bricks through its thickness.

    Args:
        x: Lowest and highest x.
        y: Lowest and highest y.
        low: Height of its lower face.
        high: Height of its upper face.
        material: What it is made of.
        name: Name for messages.

    Returns:
        The slab.
    """
    box = Box(x, y, (low, high))
    box.lines = (box.lines[0], box.lines[1], (low, high, 0.5 * (low + high)))
    return Body(box, material, name)


class Mat(Foundation):
    """One slab under the whole structure.

    A deep mat is a basement: walls hold back the ground around it, and the
    structure stands on the slab at its bottom.

    Example:
        ```python
        from femora.tools.sites import Mat

        slab, basement = Mat(thickness=1.5), Mat(thickness=1.0, depth=4.0)
        print(slab.depth, basement.depth)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        thickness: float,
        margin: float = 1.0,
        depth: Optional[float] = None,
        material: Rock = CONCRETE,
        walls: float = 0.5,
    ) -> None:
        """Describe a mat.

        Args:
            thickness: Thickness of the slab in m.
            margin: How far the slab reaches out beyond the outer supports, in
                m.
            depth: How deep its lower face lies in m. None sets it to the
                thickness, so that the top is level with the ground.
            material: What it is made of.
            walls: Thickness of the basement walls in m, if ``depth`` is
                larger than ``thickness``. They stand on the edge of the slab.

        Raises:
            ValueError: If a size is not positive.
        """
        self.thickness, self.margin = float(thickness), float(margin)
        self.depth = self.thickness if depth is None else float(depth)
        self.material, self.walls = material, float(walls)
        if not (self.thickness > 0.0 and self.margin >= 0.0 and self.depth > 0.0 and self.walls > 0.0):
            raise ValueError("thickness, depth and walls must be positive, and margin must not be negative")

    def plan(self, supports: np.ndarray, ground: float) -> FoundationPlan:
        """Return the slab, and the walls and the space of a basement.

        Args:
            supports: Places of the supports, of shape ``[N, 3]``.
            ground: Height of the ground there in m.

        Returns:
            Parts of the foundation.

        Raises:
            ValueError: If the slab would have no width.
        """
        (x0, y0), (x1, y1) = supports[:, :2].min(0) - self.margin, supports[:, :2].max(0) + self.margin
        if x1 <= x0 or y1 <= y0:
            raise ValueError("a mat under supports in one line needs a margin")
        low = ground - self.depth
        seat = low + self.thickness
        bodies = [_slab((x0, x1), (y0, y1), low, seat, self.material, "mat")]
        if self.depth > self.thickness:
            t = self.walls
            bodies.append(Body(Box((x0, x1), (y0, y1), (seat, ground)), self.material, "walls"))
            bodies.append(Body(Box((x0 + t, x1 - t), (y0 + t, y1 - t), (seat, ground)), None, "basement"))
        return FoundationPlan(bodies, [], seat, min(x1 - x0, y1 - y0) / 6.0)


class Footings(Foundation):
    """One square block under each support.

    Example:
        ```python
        from femora.tools.sites import Footings

        print(Footings(width=3.0, thickness=1.0).depth)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self, width: float, thickness: float, depth: Optional[float] = None, material: Rock = CONCRETE
    ) -> None:
        """Describe the footings.

        Args:
            width: Side length of each block in m.
            thickness: Thickness of the blocks in m.
            depth: How deep their lower faces lie in m. None sets it to the
                thickness, so that the tops are level with the ground.
            material: What they are made of.

        Raises:
            ValueError: If a size is not positive, or ``depth`` is smaller
                than nothing.
        """
        self.width, self.thickness = float(width), float(thickness)
        self.depth, self.material = self.thickness if depth is None else float(depth), material
        if not (self.width > 0.0 and self.thickness > 0.0 and self.depth > 0.0):
            raise ValueError("width, thickness and depth must be positive")

    def plan(self, supports: np.ndarray, ground: float) -> FoundationPlan:
        """Return one block for every support.

        A footing that lies deeper than its thickness has an open pit above
        it, in which the column stands.

        Args:
            supports: Places of the supports, of shape ``[N, 3]``.
            ground: Height of the ground there in m.

        Returns:
            Parts of the foundation.
        """
        low, half = ground - self.depth, 0.5 * self.width
        seat = low + self.thickness
        bodies = []
        for x, y in np.unique(supports[:, :2].round(6), axis=0):
            sides = (x - half, x + half), (y - half, y + half)
            bodies.append(_slab(*sides, low, seat, self.material, "footing"))
            if self.depth > self.thickness:
                bodies.append(Body(Box(*sides, (seat, ground)), None, "pit"))
        return FoundationPlan(bodies, [], seat, self.width / 4.0)


class Piles(Foundation):
    """A group of upright piles with a slab on top that joins them.

    Note:
        - The piles are lines of beams. Every point along a pile moves with
          the bricks around it.
        - The slab, the cap, is level with the ground. The structure stands
          on it.

    Example:
        ```python
        from femora.tools.sites import Piles

        nine = Piles(rows=(3, 3), spacing=4.0, length=18, radius=0.3)
        tubes = Piles(rows=(2, 2), spacing=5.0, length=30, radius=0.6, wall=0.012)
        print(nine.material.E, tubes.material.E)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        rows: Tuple[int, int],
        spacing: float,
        length: float,
        radius: float,
        wall: Optional[float] = None,
        cap: float = 1.5,
        piece: Optional[float] = None,
        material: Optional[Rock] = None,
    ) -> None:
        """Describe a group of piles.

        Args:
            rows: How many piles stand along x and along y.
            spacing: Distance between the middles of two piles in m.
            length: Length of the piles below the cap in m.
            radius: Outer radius in m.
            wall: Wall thickness of a hollow pile in m. None makes a full
                round pile.
            cap: Thickness of the slab that joins the pile heads in m. It is
                made of concrete.
            piece: Length of one beam piece in m. None takes about one piece
                per brick, because the bricks cannot follow shorter ones.
            material: What the piles are made of. None takes steel for hollow
                piles and concrete for full ones.

        Raises:
            ValueError: If a value makes no sense.
        """
        self.rows = (int(rows[0]), int(rows[1]))
        self.spacing, self.length, self.radius = float(spacing), float(length), float(radius)
        self.wall, self.cap = None if wall is None else float(wall), float(cap)
        self.piece = None if piece is None else float(piece)
        self.material = material or (CONCRETE if wall is None else STEEL)
        if min(self.rows) < 1 or min(self.length, self.radius, self.cap) <= 0.0:
            raise ValueError("rows must be at least one, and length, radius and cap positive")
        if max(self.rows) > 1 and self.spacing <= 2.0 * self.radius:
            raise ValueError("the spacing must be larger than the diameter of the piles")
        if (self.wall is not None and not 0.0 < self.wall < self.radius) or (self.piece is not None and piece <= 0.0):
            raise ValueError("wall must be thinner than the radius, and piece positive")

    def plan(self, supports: np.ndarray, ground: float) -> FoundationPlan:
        """Return the cap and the piles.

        The cap reaches one diameter beyond the outer piles, and half a meter
        beyond the outer supports.

        Args:
            supports: Places of the supports, of shape ``[N, 3]``.
            ground: Height of the ground there in m.

        Returns:
            Parts of the foundation.
        """
        low, high = supports[:, :2].min(0), supports[:, :2].max(0)
        middle = 0.5 * (low + high)
        group = 0.5 * self.spacing * (np.array(self.rows) - 1)
        reach = np.maximum(group + 2.0 * self.radius, 0.5 * (high - low) + 0.5)
        x, y = np.c_[middle - reach, middle + reach]
        under = ground - self.cap
        piles = []
        for a in np.linspace(-group[0], group[0], self.rows[0]):
            for b in np.linspace(-group[1], group[1], self.rows[1]):
                place = middle + (a, b)
                top, tip = (np.array([*place, z]) for z in (under + 0.5 * self.cap, under - self.length))
                piles.append(Pile(top, tip, self.radius, self.wall, self.piece, self.material))
        cap = _slab(x, y, under, ground, CONCRETE, "cap")
        return FoundationPlan([cap], piles, ground, 4.0 * self.radius)


__all__ = ["Frame", "Footings", "Foundation", "FoundationPlan", "Mat", "Pile", "Piles"]

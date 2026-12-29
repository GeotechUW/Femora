# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""How large the bricks of the ground are."""

from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np

BRICKS_PER_WAVE = 10  # a wave needs about ten bricks

SizeRule = Callable[[np.ndarray], np.ndarray]


class BrickSize:
    """Small bricks next to what stands on the site, and larger ones farther away.

    Note:
        The bricks stand in straight rows. Small bricks at a building continue
        as thin rows to the edges of the site.

    Attributes:
        near: Brick size next to what was added to the site.
        far: Largest brick allowed, or None for a tenth of the shortest wave.
        growth: How much larger a brick may be for every meter of distance.
        around: More places that need small bricks.

    Example:
        ```python
        from femora.tools.sites import BrickSize

        size = BrickSize(near=2.5, far=12, around=[(60, 0)])
        print(size.near, size.far)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        near: Optional[float],
        far: Optional[float] = None,
        growth: float = 0.15,
        around: Iterable[Sequence[float]] = (),
    ) -> None:
        """Give the sizes of the bricks.

        Args:
            near: Brick size next to everything that was added to the site, in
                m. None lets the software choose.
            far: Largest brick in m. None takes a tenth of the shortest wave
                in the ground.
            growth: How quickly the bricks grow with distance: 0.15 allows
                bricks that are 6 m larger 40 m away. 0 keeps all of them
                small.
            around: More places that need small bricks, as points x, y.

        Raises:
            ValueError: If a size is not positive, or ``growth`` is negative.
        """
        if (near is not None and near <= 0.0) or (far is not None and far <= 0.0) or growth < 0.0:
            raise ValueError("near and far must be positive, and growth must not be negative")
        self.near = None if near is None else float(near)
        self.far = None if far is None else float(far)
        self.growth = float(growth)
        self.around = [(float(place[0]), float(place[1])) for place in around]

    @staticmethod
    def of(size: Union[None, float, BrickSize]) -> BrickSize:
        """Return the sizes made of what a user may give for them.

        Args:
            size: Nothing, one number for all bricks, or ``BrickSize``.

        Returns:
            Sizes of the bricks.
        """
        if isinstance(size, BrickSize):
            return size
        return BrickSize(None) if size is None else BrickSize(near=size, far=size)


def grid_lines(
    low: float,
    high: float,
    spans: Sequence[Tuple[float, float, float]],
    marks: Sequence[float],
    far: Union[float, SizeRule],
    growth: float,
) -> np.ndarray:
    """Return the places of the brick edges along one axis.

    Between two marks the bricks may get 8 % larger than wanted, and a single
    one 30 %. Smaller bricks would shorten the time step of the analysis.

    Args:
        low: Start of the site along the axis.
        high: End of the site along the axis.
        spans: Stretches that need small bricks: start, end and brick size.
        marks: Places that must be an edge, the most important ones first. A
            mark that lies too close to an earlier one is left out.
        far: Largest brick, as a number or as a function of the place.
        growth: How much larger a brick may be for every meter from a span.

    Returns:
        Rising places from ``low`` to ``high``.
    """
    largest: SizeRule = far if callable(far) else lambda s: np.full_like(s, float(far))

    def size(s: np.ndarray) -> np.ndarray:
        """Return the brick size wanted at places of the axis.

        Args:
            s: Places along the axis.

        Returns:
            Sizes.
        """
        out = largest(s)
        for a, b, near in spans:
            out = np.minimum(out, near + growth * np.clip(np.maximum(a - s, s - b), 0.0, None))
        return out

    kept: List[float] = [float(low), float(high)]
    for mark in map(float, marks):
        if low < mark < high:
            closest = min(abs(mark - other) for other in kept)
            beside = mark + 0.005 * (high - low) * np.array([-1.0, 1.0])  # the ground may change at a mark
            if closest > 0.3 * float(size(beside).min()):
                kept.append(mark)
    kept.sort()
    lines = [np.array([float(low)])]
    for a, b in zip(kept, kept[1:]):
        s = np.linspace(a, b, 401)
        density = 1.0 / size(s)
        count = np.concatenate([[0.0], np.cumsum(0.5 * (density[1:] + density[:-1]) * np.diff(s))])
        number = 1 if count[-1] < 1.3 else int(np.ceil(count[-1] / 1.08))  # a little too large beats very thin
        lines.append(np.interp(np.arange(1, number + 1) * count[-1] / number, count, s))
        lines[-1][-1] = b
    return np.concatenate(lines).round(6)


__all__ = ["BRICKS_PER_WAVE", "BrickSize", "grid_lines"]

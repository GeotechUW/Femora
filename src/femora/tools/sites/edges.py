# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""What happens where the model of a site ends."""

from __future__ import annotations

from typing import Optional

KINDS = ("absorbing", "laminar", "fixed")
SHAPES = ("flat", "section")


class Edges:
    """The four sides and the bottom of a site.

    A model has to end somewhere, but the real ground does not. The edges let
    the waves leave, which would otherwise come back like water in a bathtub.

    Note:
        - The wave has to be known at the edges, and it can only be computed
          there for ground of an even shape. So in a strip around the site the
          real hills turn slowly into an even shape.
        - An even shape is flat ground, or a section: ground that changes
          along the longer side of the site only.

    Attributes:
        kind: ``"absorbing"``, ``"laminar"`` or ``"fixed"``.
        strip: Width of the strip in m, or None for enough.
        layers: Number of absorbing layers.
        brick: Brick size in the strip and in the absorbing layers in m.
        wave_spacing: Distance in m between the places where the motion is
            computed when the waves come from all sides.
        shape: ``"flat"``, ``"section"``, or None for the software's choice.

    Example:
        ```python
        from femora.tools.sites import Edges

        edges = Edges(kind="absorbing", strip=240, layers=8, brick=12)
        print(edges.layers)
        ```
    """

    __doc_controls__ = {"show_docstring_attributes": True, "members": ["__init__"]}

    def __init__(
        self,
        kind: str = "absorbing",
        strip: Optional[float] = None,
        layers: int = 8,
        brick: Optional[float] = None,
        wave_spacing: Optional[float] = None,
        shape: Optional[str] = None,
    ) -> None:
        """Choose the edges of a site.

        Args:
            kind: ``"absorbing"`` for layers that swallow the waves,
                ``"laminar"`` for opposite sides that move together, which
                fits flat ground only, or ``"fixed"`` for edges that do not
                move, which is for tests only.
            strip: Width in m of the band around the site in which the real
                hills turn into an even shape. None takes enough for the hills
                of the site, and 0 for flat ground.
            layers: How many absorbing layers. More layers echo less.
            brick: Brick size in the strip and in the absorbing layers in m.
                None takes the largest brick of the site.
            wave_spacing: Only when the waves come from all sides: the motion
                is computed at the edge every so many meters, and the points
                between are filled in. None takes a twelfth of the shortest
                wave.
            shape: ``"flat"`` turns the ground at the edges into flat ground,
                ``"section"`` into ground that changes along the longer side
                only. None takes flat ground for small hills. Waves from all
                sides need ``"flat"``.

        Raises:
            ValueError: If a name is not known or a size makes no sense.
        """
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        if shape is not None and shape not in SHAPES:
            raise ValueError(f"shape must be one of {', '.join(SHAPES)}")
        if int(layers) < 1 or (strip is not None and strip < 0.0):
            raise ValueError("layers must be at least one, and strip must not be negative")
        if (brick is not None and brick <= 0.0) or (wave_spacing is not None and wave_spacing <= 0.0):
            raise ValueError("brick and wave_spacing must be positive")
        self.kind, self.shape = kind, shape
        self.strip = None if strip is None else float(strip)
        self.layers = int(layers)
        self.brick = None if brick is None else float(brick)
        self.wave_spacing = None if wave_spacing is None else float(wave_spacing)


__all__ = ["Edges"]

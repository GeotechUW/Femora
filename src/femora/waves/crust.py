# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The ground between the earthquake and the block: flat layers."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterable, Sequence

import numpy as np


@dataclass(frozen=True)
class Layer:
    """One flat layer of the crust.

    A layer holds everything the waves need to know about the ground at its depth. The last layer of a crust has no
    lower end, so its thickness is not used.

    Example:
        ```python
        from femora.waves import Layer

        rock = Layer(thickness=2000.0, vp=4500.0, vs=2400.0, density=2280.0, qp=600.0, qs=300.0)
        print(rock.shear_modulus)
        ```
    """

    thickness: float
    vp: float
    vs: float
    density: float
    qp: float
    qs: float

    @property
    def shear_modulus(self) -> float:
        """Return the stiffness against shear, in Pa."""
        return self.density * self.vs**2


class Crust:
    """The crust as flat layers over a half-space.

    The layers are given from the ground downwards, in SI units: thickness in m, wave speeds in m/s, density in kg/m³,
    and the quality factors Q of compression and shear waves (damping ratio = 1 / (2 Q)).

    Note:
        - The layers are flat and endless: hills, basins and faults between layers are not part of this model. They
          belong into the block of the local model.
        - The wave speeds hold at ``reference_frequency``. Q does not depend on the frequency, so the speeds rise
          slightly with it.

    Example:
        ```python
        from femora.waves import Crust

        crust = Crust([
            (200.0, 1320.0, 750.0, 2400.0, 150.0, 75.0),
            (800.0, 2750.0, 1570.0, 2500.0, 300.0, 150.0),
            (0.0, 5500.0, 3140.0, 2500.0, 600.0, 300.0),
        ])
        print(crust.vs(500.0))
        ```
    """

    def __init__(self, layers: Iterable[Layer | Sequence[float]], reference_frequency: float = 1.0, name: str = ""):
        """Create a crust from its layers.

        Args:
            layers: Layers from the ground downwards, each a ``Layer`` or a row of thickness, vp, vs, density, Qp, Qs.
            reference_frequency: Frequency in Hz at which the wave speeds hold.
            name: Name shown in messages.

        Raises:
            ValueError: If there is no layer, a value is not positive, or vp is too small for vs.
        """
        self.layers = [x if isinstance(x, Layer) else Layer(*map(float, x)) for x in layers]
        self.reference_frequency = float(reference_frequency)
        self.name = name
        if not self.layers:
            raise ValueError("A crust needs at least one layer.")
        for i, x in enumerate(self.layers):
            if min(x.vp, x.vs, x.density, x.qp, x.qs) <= 0 or (i + 1 < len(self.layers) and x.thickness <= 0):
                raise ValueError(f"Layer {i + 1}: thickness, wave speeds, density and Q must be positive.")
            if x.vp**2 <= 4 / 3 * x.vs**2:
                raise ValueError(f"Layer {i + 1}: vp must be larger than 1.155 vs.")

    @classmethod
    def from_file(cls, path: str | Path, **options) -> "Crust":
        """Read a crust from a text file with one layer per line.

        Args:
            path: File with thickness, vp, vs, density, Qp, Qs per line, separated by spaces or commas. Lines that
                start with ``#`` are left out.
            **options: Further arguments of the constructor.

        Returns:
            The crust.
        """
        rows = [x.replace(",", " ").split() for x in Path(path).read_text().splitlines()]
        return cls([[float(v) for v in r] for r in rows if r and not r[0].startswith("#")], **options)

    @classmethod
    def from_profile(cls, rule: Callable[[float], Sequence[float]], cuts: Sequence[float], **options) -> "Crust":
        """Make layers from a formula that changes smoothly with depth.

        Each layer gets the average of the formula between its two cuts, so that waves need the same time through it:
        the wave speeds are averaged as travel times, the density and Q as they are. Below the last cut the values stay
        those of the last cut.

        Args:
            rule: Function that takes a depth in m and returns vp, vs, density, Qp and Qs.
            cuts: Depths in m at which a new layer begins; the first one is 0.
            **options: Further arguments of the constructor.

        Returns:
            The crust.

        Raises:
            ValueError: If the cuts do not rise from 0.

        Example:
            ```python
            from femora.waves import Crust

            def rock(depth):
                vs = min(1200.0 + 0.6 * depth, 3400.0)
                return 1.8 * vs, vs, 2600.0, 0.2 * vs, 0.1 * vs

            crust = Crust.from_profile(rock, cuts=[0.0, 100.0, 500.0, 1000.0, 3000.0])
            print(crust)
            ```
        """
        if len(cuts) < 1 or cuts[0] != 0 or np.any(np.diff(cuts) <= 0):
            raise ValueError("The cuts must be depths that rise from 0.")
        layers = []
        for a, b in zip(cuts[:-1], cuts[1:]):
            # Gauss points lie inside the layer, so a formula that jumps at a cut is read on the right side.
            x, w = np.polynomial.legendre.leggauss(20)
            v = np.array([rule(float(0.5 * (a + b) + 0.5 * (b - a) * s)) for s in x], float)
            speeds = 1 / (0.5 * w @ (1 / v[:, :2]))
            layers.append((b - a, *speeds, *(0.5 * w @ v[:, 2:])))
        return cls([*layers, (0.0, *rule(float(cuts[-1])))], **options)

    @classmethod
    def bay_area(cls) -> "Crust":
        """Return the crust under the San Francisco Bay Area, on rock.

        It is the U.S. Geological Survey's model GIL7 (Stidham and others, 1999) with two softer layers in the first
        100 m, as used for the 2014 South Napa earthquake (Gallovič, 2016, Seismological Research Letters 87(1),
        electronic supplement, table S2).

        Returns:
            The crust. For a place on soil, put the soil on top with ``with_soil``.
        """
        deep = (600.0, 300.0)
        rows = [
            (50.0, 900.0, 500.0, 1900.0, 50.0, 25.0),
            (50.0, 1500.0, 800.0, 2000.0, 100.0, 50.0),
            (900.0, 3200.0, 1500.0, 2280.0, *deep),
            (2000.0, 4500.0, 2400.0, 2280.0, *deep),
            (1000.0, 4800.0, 2780.0, 2580.0, *deep),
            (1000.0, 5510.0, 3180.0, 2580.0, *deep),
            (12000.0, 6210.0, 3400.0, 2680.0, *deep),
            (8000.0, 6890.0, 3980.0, 3000.0, *deep),
            (0.0, 7830.0, 4520.0, 3260.0, *deep),
        ]
        return cls(rows, name="San Francisco Bay Area (GIL7)")

    def with_soil(self, layers: Iterable[Layer | Sequence[float]], name: str = "") -> "Crust":
        """Return this crust with other layers in place of its upper part.

        Args:
            layers: Layers from the ground downwards, each a ``Layer`` or a row of thickness, vp, vs, density, Qp, Qs.
                What lies below their lower end stays as it is.
            name: Name of the new crust.

        Returns:
            A new crust; this one does not change.

        Example:
            ```python
            from femora.waves import Crust

            mud = (10.0, 1500.0, 110.0, 1600.0, 40.0, 40.0)
            site = Crust.bay_area().with_soil([mud], name="Bay mud on rock")
            print(site.vs(5.0), site.vs(20.0))
            ```
        """
        top = [x if isinstance(x, Layer) else Layer(*map(float, x)) for x in layers]
        end = sum(x.thickness for x in top)
        tops = self.tops
        first = int(np.searchsorted(tops, end + 1e-6, side="right")) - 1
        rest = list(self.layers[first:])
        if first + 1 < len(self.layers):
            rest[0] = replace(rest[0], thickness=float(tops[first + 1] - end))
        return Crust(top + rest, self.reference_frequency, name or self.name)

    @property
    def table(self) -> np.ndarray:
        """Return the layers as rows of thickness, vp, vs, density, Qp, Qs."""
        return np.array([[x.thickness, x.vp, x.vs, x.density, x.qp, x.qs] for x in self.layers])

    @property
    def tops(self) -> np.ndarray:
        """Return the depth of every layer's top, in m."""
        return np.concatenate([[0.0], np.cumsum([x.thickness for x in self.layers[:-1]])])

    def at(self, depth: float) -> Layer:
        """Return the layer at a depth.

        Args:
            depth: Depth below the ground in m. At the border of two layers it is the lower one.

        Returns:
            The layer.
        """
        return self.layers[int(np.searchsorted(self.tops, depth + 1e-6, side="right")) - 1]

    def vs(self, depth: float) -> float:
        """Return the shear wave speed at a depth, in m/s.

        Args:
            depth: Depth below the ground in m.

        Returns:
            The speed.
        """
        return self.at(depth).vs

    def shear_modulus(self, depth: float) -> float:
        """Return the stiffness against shear at a depth, in Pa.

        Args:
            depth: Depth below the ground in m.

        Returns:
            The stiffness.
        """
        return self.at(depth).shear_modulus

    def arrival(self, distance: float, depth: float, wave: str = "p", receiver_depth: float = 0.0) -> float:
        """Return the time of the first wave from a source to a point.

        Args:
            distance: Horizontal distance in m.
            depth: Depth of the source in m.
            wave: ``"p"`` for compression, ``"s"`` for shear waves.
            receiver_depth: Depth of the point in m.

        Returns:
            The earliest travel time in s, over the straight way and the ways along deeper, faster layers.
        """
        speed = np.array([x.vp if wave == "p" else x.vs for x in self.layers])
        tops, a, b = self.tops, min(depth, receiver_depth), max(depth, receiver_depth)
        ends = np.append(tops[1:], np.inf)
        path = np.clip(np.minimum(ends, b) - np.maximum(tops, a), 0, None)

        def reach(p: float, h: np.ndarray) -> float:
            return float(np.sum(h * p * speed / np.sqrt(np.maximum(1 - (p * speed) ** 2, 1e-30))))

        def time(p: float, h: np.ndarray) -> float:
            return float(np.sum(h / speed / np.sqrt(np.maximum(1 - (p * speed) ** 2, 1e-30))))

        best = distance / speed[int(np.searchsorted(tops, a + 1e-6, side="right")) - 1]
        if path.any():
            lo, hi = 0.0, 1 / speed[path > 0].max()
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if reach(mid, path) < distance else (lo, mid)
            best = time(lo, path) + max(0.0, distance - reach(lo, path)) * lo
        for i, top in enumerate(tops):  # down to a deeper layer, along its top, and up
            if top < b - 1e-6 or i == 0:
                continue
            legs = np.clip(np.minimum(ends, top) - np.maximum(tops, a), 0, None)
            legs = legs + np.clip(np.minimum(ends, top) - np.maximum(tops, b), 0, None)
            if speed[i] <= speed[:i][legs[:i] > 0].max(initial=0):
                continue
            p = 1 / speed[i]
            legs[i:] = 0
            x = reach(p, legs)
            if x <= distance:
                best = min(best, time(p, legs) + (distance - x) * p)
        return best

    def __repr__(self) -> str:
        """Return the layers as a short table."""
        rows = [
            f"{t:8.0f} m  vp {x.vp:6.0f}  vs {x.vs:6.0f} m/s  {x.density:6.0f} kg/m³  Q {x.qp:.0f}/{x.qs:.0f}"
            for t, x in zip(self.tops, self.layers)
        ]
        return "\n".join([f"Crust {self.name}".rstrip(), *rows])

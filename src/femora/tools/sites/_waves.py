# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Waves that come straight up through flat layers of ground."""

from __future__ import annotations

import math
from typing import List, Sequence, Tuple

import numpy as np

from femora.tools.sites.materials import Rock

REFERENCE = 1.0  # Hz, the frequency at which wave speeds hold when the ground is damped
VALUES_PER_WAVE = 40  # of the motions given to the solver, which joins them by straight lines


class Column:
    """Flat layers of ground under one place, the last one without an end.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites import Rock, Soil
        from femora.tools.sites._waves import Column

        column = Column(0.0, [(12.0, Soil(vs=100, density=1600)), (0.0, Rock(vs=800, density=2200))])
        print(round(column.travel_time(-40.0), 3), "s")
        ```
    """

    def __init__(self, top: float, layers: Sequence[Tuple[float, Rock]]) -> None:
        """Take the layers from the top down.

        Args:
            top: Height of the ground in m.
            layers: Thickness and material of every layer. The thickness of
                the last one is not used.
        """
        self.top, self.layers = float(top), [(float(thickness), rock) for thickness, rock in layers]

    @classmethod
    def from_bricks(cls, lines: np.ndarray, rocks: Sequence[Rock]) -> Column:
        """Return the layers of a column of bricks.

        Args:
            lines: Heights of the edges of the bricks, rising.
            rocks: Material of every brick, from the bottom up.

        Returns:
            Layers, with bricks of one material put together.
        """
        layers: List[List] = []
        for thickness, rock in zip(np.diff(lines)[::-1], list(rocks)[::-1]):
            if layers and layers[-1][1] is rock:
                layers[-1][0] += thickness
            else:
                layers.append([thickness, rock])
        return cls(lines[-1], [tuple(layer) for layer in layers])

    def _speeds(self, frequency: np.ndarray, rock: Rock, wave: str) -> np.ndarray:
        """Return the speed of a wave in damped ground, as a complex number.

        Args:
            frequency: Frequencies in Hz.
            rock: Material.
            wave: ``"s"`` or ``"p"``.

        Returns:
            Speed for every frequency.
        """
        speed = rock.vs if wave == "s" else rock.vp
        shifted = np.maximum(frequency, 1e-3) / REFERENCE
        return speed * (1.0 + 2.0 * rock.damping / math.pi * (np.log(shifted) + 0.5j * math.pi))

    def travel_time(self, bottom: float) -> float:
        """Return how long a shear wave takes from a depth to the top.

        Args:
            bottom: Height at which it starts.

        Returns:
            Time in s.
        """
        time, level = 0.0, self.top
        for k, (thickness, rock) in enumerate(self.layers):
            way = level - bottom if k == len(self.layers) - 1 else min(thickness, level - bottom)
            time, level = time + max(way, 0.0) / rock.vs, level - way
        return time

    def response(
        self, frequency: np.ndarray, heights: Sequence[float], bottom: float, wave: str
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Return the motion at some heights when the top moves by one.

        Args:
            frequency: Frequencies in Hz.
            heights: Heights in m.
            bottom: Height at which the wave from below is wanted, in the last
                layer.
            wave: ``"s"`` for shear waves, which shake sideways, or ``"p"``
                for pressure waves, which shake up and down.

        Returns:
            Motion at every height, of shape ``[heights, frequencies]``, and
            the part of the motion at ``bottom`` that goes up.
        """
        heights = np.asarray(heights, dtype=float)
        out = np.zeros((len(heights), len(frequency)), dtype=complex)
        up = down = np.full(len(frequency), 0.5, dtype=complex)
        level = self.top
        for k, (thickness, rock) in enumerate(self.layers):
            last = k == len(self.layers) - 1
            speed = self._speeds(frequency, rock, wave)
            number = 2.0 * math.pi * frequency / speed
            floor = -math.inf if last else level - thickness
            here = (heights <= level + 1e-9) & (heights > floor + 1e-9) | ((k == 0) & (heights > level))
            for i in np.flatnonzero(here):
                s = min(heights[i] - level, 0.0)
                out[i] = up * np.exp(-1j * number * s) + down * np.exp(1j * number * s)
            if last:
                up = up * np.exp(1j * number * (level - bottom))
                break
            up, down = up * np.exp(1j * number * thickness), down * np.exp(-1j * number * thickness)
            under = self.layers[k + 1][1]
            ratio = rock.density * speed / (under.density * self._speeds(frequency, under, wave))
            up, down = (
                0.5 * ((1.0 + ratio) * up + (1.0 - ratio) * down),
                0.5 * ((1.0 - ratio) * up + (1.0 + ratio) * down),
            )
            level = floor
        return out, up


def _smooth_step(s: np.ndarray) -> np.ndarray:
    """Return a step from 0 to 1 without corners.

    Args:
        s: Places, 0 at the start of the step and 1 at its end.

    Returns:
        Values from 0 to 1.
    """
    s = np.clip(s, 0.0, 1.0)
    return s**3 * (10.0 - 15.0 * s + 6.0 * s**2)


class Spectrum:
    """A motion as a sum of waves, ready to be changed and sampled again.

    Attributes:
        frequency: Frequencies in Hz.
        values: Displacement for every direction and frequency.
        lead: Seconds before the first value of the motion.

    Example:
        ```python
        import numpy as np

        from femora.tools.sites._waves import Spectrum

        time = np.arange(0.0, 4.0, 0.01)
        pulse = np.exp(-((time - 2.0) ** 2) / 0.05)
        spectrum = Spectrum(0.01, np.tile(pulse, (3, 1)), fmax=5.0, lead=1.0)
        displacement, acceleration = spectrum.sample(spectrum.values, 0.005, 5.0)
        print(displacement.shape, round(displacement.max(), 2))
        ```
    """

    def __init__(self, step: float, displacement: np.ndarray, fmax: float, lead: float) -> None:
        """Take a motion apart into waves.

        The motion starts from rest, and its last value goes on and returns
        to zero slowly, long after the time that is used. Waves fade out
        between ``fmax`` and 1.25 times ``fmax``.

        Args:
            step: Seconds between two values.
            displacement: Displacement of shape ``[3, times]`` in m.
            fmax: Fastest wave in Hz.
            lead: Seconds to add before the motion.
        """
        before = int(round(lead / step))
        self.lead, count = before * step, displacement.shape[1]
        n = 2 ** math.ceil(math.log2(2 * (before + count) + int(40.0 / step)))
        padded = np.zeros((len(displacement), n))
        padded[:, before : before + count] = displacement
        rest = n - before - count
        padded[:, before + count :] = displacement[:, -1:] * _smooth_step(np.linspace(1.0, 0.0, rest))
        if before:
            padded[:, :before] = displacement[:, :1] * _smooth_step(np.linspace(0.0, 1.0, before))
        self._length = n * step
        self.frequency = np.fft.rfftfreq(n, step)
        fade = 0.5 * (1.0 + np.cos(math.pi * np.clip((self.frequency / fmax - 1.0) / 0.25, 0.0, 1.0)))
        keep = fade > 0.0
        self.frequency = self.frequency[keep]
        self.values = (np.fft.rfft(padded, axis=1) * step)[:, keep] * fade[keep]

    def sample(self, values: np.ndarray, step: float, duration: float) -> Tuple[np.ndarray, np.ndarray]:
        """Return waves as values over time.

        Args:
            values: Displacement for every frequency, of shape
                ``[..., frequencies]``.
            step: Seconds between two values.
            duration: Seconds of motion, lead included.

        Returns:
            Displacement and acceleration, of shape ``[..., times]``.
        """
        count = int(round(duration / step)) + 1
        n = max(int(math.ceil(self._length / step)), 2 * (len(self.frequency) + 1))
        fine = self._length / n  # sampled on a step that fits the length, then read at the wanted times
        times, own = np.arange(count) * step, np.arange(n + 1) * fine
        out = []
        for spectrum in (values, -((2.0 * math.pi * self.frequency) ** 2) * values):
            full = np.zeros((*values.shape[:-1], n // 2 + 1), dtype=complex)
            full[..., : len(self.frequency)] = spectrum
            series = np.fft.irfft(full, n, axis=-1) * n / self._length
            if abs(fine - step) < 1e-12 * step:
                out.append(series[..., :count])
                continue
            from scipy.interpolate import CubicSpline

            series = np.concatenate([series, series[..., :1]], axis=-1)
            out.append(CubicSpline(own, series, axis=-1)(times))
        return out[0], out[1]


def rising_waves(
    spectrum: Spectrum, measured: Column, edge: Column, heights: Sequence[float], bottom: float
) -> np.ndarray:
    """Return the motion in flat ground from the motion of another place.

    The motion measured on top of one column of ground gives the wave that
    came from below. The same wave then rises through the ground at the edge.

    Args:
        spectrum: Motion on top of ``measured``.
        measured: Ground under the place of the motion.
        edge: Ground whose motion is wanted.
        heights: Heights in m where it is wanted.
        bottom: Height at which both grounds get the same wave from below.

    Returns:
        Displacement for every height, direction and frequency.
    """
    out = np.zeros((len(heights), 3, len(spectrum.frequency)), dtype=complex)
    for wave, directions in (("s", (0, 1)), ("p", (2,))):
        motion, rising = edge.response(spectrum.frequency, heights, bottom, wave)
        _, needed = measured.response(spectrum.frequency, [measured.top], bottom, wave)
        for direction in directions:
            out[:, direction] = motion * (needed / rising) * spectrum.values[direction]
    return out


__all__ = ["Column", "REFERENCE", "Spectrum", "VALUES_PER_WAVE", "rising_waves"]

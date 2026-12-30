# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""How a fault breaks: how far, when and how quickly every part of it slips."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np

from femora.waves.crust import Crust
from femora.waves.fault import Fault
from femora.waves.rupture import front_times, magnitude_of, moment_of, slip_rate

_DEPTH = [5.0, 8.0, 15.0, 18.0]  # km: between the middle two the recipe's front is fast and its rise times are short
_BRUNE = 4.744  # 95 % of the slip of the curve t exp(-t / t0) has happened after so many t0


@dataclass
class Sheet:
    """The wall of a fault, unrolled and cut into cells: what a way to slip works on.

    Attributes:
        fault: The fault.
        rows: Number of cells down the slope.
        columns: Number of cells along the line.
        depth: Depth of every row's middle in m.
        vs: Shear wave speed of every row in m/s.
        stiffness: Stiffness against shear of every row in Pa.
        area: Area of every cell in m²: rows, columns.

    Example:
        ```python
        import numpy as np
        from femora.waves import Crust, Fault
        from femora.waves.slip import Sheet

        fault = Fault([(0.0, 0.0), (10000.0, 0.0)], bottom=8000.0, in_meters=True)
        sheet = Sheet.cut(fault, Crust.bay_area(), rows=8, columns=10)
        print(sheet.area.sum() / 1e6, "square km")
        ```
    """

    fault: Fault
    rows: int
    columns: int
    depth: np.ndarray
    vs: np.ndarray
    stiffness: np.ndarray
    area: np.ndarray

    @classmethod
    def cut(cls, fault: Fault, crust: Crust, rows: int, columns: int, stretch: np.ndarray | float = 1.0) -> "Sheet":
        """Cut a fault into cells.

        Args:
            fault: The fault.
            crust: The rock around it.
            rows: Number of cells down the slope.
            columns: Number of cells along the line.
            stretch: Area of the wall per m along and m down, for every column.

        Returns:
            The cells.
        """
        depth = fault.top + (np.arange(rows) + 0.5) * (fault.bottom - fault.top) / rows
        area = np.broadcast_to(np.asarray(stretch) * fault.width / rows * fault.length / columns, (rows, columns))
        return cls(
            fault,
            rows,
            columns,
            depth,
            np.array([crust.vs(z) for z in depth]),
            np.array([crust.shear_modulus(z) for z in depth]),
            area,
        )

    @property
    def along(self) -> np.ndarray:
        """Return the middle of every column in m along the line."""
        return (np.arange(self.columns) + 0.5) * self.fault.length / self.columns

    @property
    def down(self) -> np.ndarray:
        """Return the middle of every row in m down the slope."""
        return (np.arange(self.rows) + 0.5) * self.fault.width / self.rows

    def moment(self, slip: np.ndarray) -> float:
        """Return the seismic moment of a slip in N m.

        Args:
            slip: Slip of every cell in m.

        Returns:
            The moment.
        """
        return float((self.stiffness[:, None] * self.area * slip).sum())

    def front(self, share: float, start: Sequence[float]) -> np.ndarray:
        """Return when a front reaches every cell.

        Args:
            share: Speed of the front as a share of the shear wave speed; it is slower near the ground.
            start: Where it starts: m along the line and m down the slope.

        Returns:
            The times in s.
        """
        speed = share * self.vs * np.interp(self.depth / 1000, _DEPTH, [0.6, 1, 1, 0.6])
        return front_times(
            np.repeat(speed[:, None], self.columns, 1),
            self.fault.width / self.rows,
            self.fault.length / self.columns,
            start[1],
            start[0],
        )

    def patches(self, rng: np.random.Generator, magnitude: float, below: float = np.inf) -> np.ndarray:
        """Return one random field with patches as large as those of an earthquake (Graves and Pitarka 2016, eq. 2).

        Args:
            rng: Source of random numbers.
            magnitude: Size of the earthquake.
            below: Leave out patches that are larger than this, in m.

        Returns:
            The field, with mean 0 and deviation 1 before the large patches are left out.
        """
        # Twice the size, so that opposite edges of the fault do not repeat each other.
        n, m = 2 * self.rows, 2 * self.columns
        ax, az = 1000 * 10 ** (0.5 * magnitude - 2.5), 1000 * 10 ** (magnitude / 3 - 1.5)
        kz, kx = (
            np.fft.fftfreq(n, self.fault.width / self.rows)[:, None],
            np.fft.rfftfreq(m, self.fault.length / self.columns)[None, :],
        )
        noise = np.fft.rfft2(rng.standard_normal((n, m))) * (
            1 + (2 * np.pi * az * kz) ** 2 + (2 * np.pi * ax * kx) ** 2
        ) ** (-0.5 * (1 + 0.75))
        field = np.fft.irfft2(noise, (n, m))[: self.rows, : self.columns]
        if not np.isfinite(below):
            return (field - field.mean()) / field.std()
        return (
            np.fft.irfft2(noise * (1 - np.exp(-((np.hypot(kz, kx) * below) ** 4))), (n, m))[: self.rows, : self.columns]
            / field.std()
        )


@dataclass
class Slip:
    """What happens in every cell of a sheet.

    Attributes:
        slip: How far the two sides slide, in m.
        times: When the cell starts, in s.
        rake: Direction of the slip in degrees.
        shapes: What the curve of the slip over time depends on, such as its rise time in s; one or more fields.
        curves: Function that returns one curve per row of shapes, given the time step: the speed of the slip over time
            with an area of 1, and how long before the start of the cell the curves begin, in s.

    Example:
        ```python
        import numpy as np
        from femora.waves.rupture import slip_rate
        from femora.waves.slip import Slip

        rise = np.full((2, 3), 1.0)
        even = Slip(
            slip=np.ones((2, 3)), times=np.zeros((2, 3)), rake=np.full((2, 3), 180.0), shapes=(rise,),
            curves=lambda shapes, step: (slip_rate(np.arange(0.0, 1.2, step), shapes[:, 0]), 0.0),
        )
        print(even.slip.mean())
        ```
    """

    slip: np.ndarray
    times: np.ndarray
    rake: np.ndarray
    shapes: tuple[np.ndarray, ...]
    curves: Callable[[np.ndarray, float], tuple[np.ndarray, float]]


def _liu(rise: np.ndarray, step: float) -> np.ndarray:
    """Return curves with a quick start and a slow end, one row per rise time in s, with an area of 1."""
    rates = slip_rate(np.arange(int(np.ceil(rise.max() / step)) + 2) * step, rise)
    return rates / (rates.sum(1, keepdims=True) * step)


def _mean_rise(moment: float, dip: float = 90.0, rake: float = 180.0) -> float:
    """Return the usual rise time in s of an earthquake with a moment in N m (Graves and Pitarka 2016, eq. A5 to A8)."""
    steep = 1 - (dip - 45) / 45 if dip > 45 else 1.0
    thrust = 1 - abs(rake - 90) / 90 if 0 <= rake <= 180 else 0.0
    return 1.6e-9 * (1e7 * moment) ** (1 / 3) / (1 + 0.1 * steep * thrust)


def _on_slope(fault: Fault, start: Sequence[float]) -> tuple[float, float]:
    """Return a start point, given as m along and m deep, as m along and m down the slope."""
    return float(start[0]), (float(start[1]) - fault.top) / float(np.sin(np.radians(fault.dip)))


class RandomSlip:
    """A random earthquake of a given magnitude that behaves like real ones.

    It follows the published recipe of Graves and Pitarka (2016, version GP15.4): patches of large and small slip, a
    front that runs from the start point at a share of the shear wave speed, faster through large slip and slower near
    the ground, and a slip that starts quickly and ends slowly.

    Note:
        - The recipe was calibrated by its authors for earthquakes of the western United States on the Southern
          California Earthquake Center's Broadband Platform. Different seeds give different earthquakes of the same
          kind: use several.
        - The whole fault breaks. For a smaller earthquake on a long fault give a piece of it:
          ``Fault.part``.
        - The roughness of the fault, which the paper adds for fast waves, is not part of this version.

    Example:
        ```python
        from femora.waves import Crust, Earthquake, Fault, RandomSlip

        fault = Fault.straight(center=(37.67, -122.07), direction=144.0, length=54000.0, top=3000.0)
        quake = Earthquake(fault, RandomSlip(magnitude=6.8, seed=1))
        print(round(quake.points(Crust.bay_area(), fmax=0.5).magnitude, 2))
        ```
    """

    def __init__(
        self,
        magnitude: float,
        seed: int,
        variation: float = 0.85,
        front_speed: float | None = None,
        rise_time: float | None = None,
        direction_variation: float = 15.0,
    ):
        """Choose a random earthquake.

        Args:
            magnitude: Moment magnitude. One more means 32 times the energy.
            seed: Number of the random earthquake. The same number gives the same one, as long as the fault is cut into
                cells of the same size, so ``fmax`` must stay the same too.
            variation: How patchy the slip is: its deviation over its mean. 0 is the same slip everywhere.
            front_speed: Speed at which the break runs along the fault, as a share of the shear wave speed; random
                between 0.725 and 0.825 when left out.
            rise_time: How long a place keeps slipping, in s, on average; from the magnitude when left out.
            direction_variation: Deviation of the slip's direction in degrees.

        Raises:
            ValueError: If a value makes no sense.
        """
        if (
            variation < 0
            or (front_speed is not None and front_speed <= 0)
            or (rise_time is not None and rise_time <= 0)
        ):
            raise ValueError(
                "The variation must not be negative, and the front speed and the rise time must be positive."
            )
        self.magnitude, self.seed, self.variation = float(magnitude), int(seed), float(variation)
        self.front_speed, self.rise_time, self.direction_variation = front_speed, rise_time, float(direction_variation)

    def on(self, sheet: Sheet, start: Sequence[float] | None) -> Slip:
        """Break a sheet.

        Args:
            sheet: The cells of the fault.
            start: Where the break starts: m along the line and m deep; random in the middle of the lower half when
                left out.

        Returns:
            What happens in every cell.
        """
        fault, rng = sheet.fault, np.random.default_rng(self.seed)
        usual = 1e6 * 10 ** (self.magnitude - 3.99)  # m², Leonard (2014), strike-slip faults between plates
        if not 1 / 3 < sheet.area.sum() / usual < 3:
            warnings.warn(
                f"A magnitude {self.magnitude:g} earthquake usually breaks about {usual / 1e6:.0f} km², but "
                f"this fault has {sheet.area.sum() / 1e6:.0f} km².",
                stacklevel=2,
            )
        share = rng.uniform(0.725, 0.825) if self.front_speed is None else self.front_speed
        first = (
            (rng.uniform(0.2, 0.8) * fault.length, rng.uniform(0.5, 0.8) * fault.width)
            if start is None
            else _on_slope(fault, start)
        )

        def following(pattern: np.ndarray) -> np.ndarray:
            field = 0.8 * pattern + 0.6 * sheet.patches(rng, self.magnitude)  # eq. A2
            return (field - field.mean()) / field.std()

        pattern = sheet.patches(rng, self.magnitude)
        slip = np.maximum(1 + self.variation * pattern, 0.0)
        moment = moment_of(self.magnitude)
        slip *= moment / sheet.moment(slip)
        times = sheet.front(share, first) - 1.1e-9 * (1e7 * moment) ** (1 / 3) * following(
            pattern
        )  # eq. A1; its constants are for dyne cm
        times = np.maximum(times, 0.0)
        times -= times.min()
        rise = (
            np.sqrt(np.maximum(1 + self.variation * following(pattern), 0.05))
            * np.interp(sheet.depth / 1000, _DEPTH, [2, 1, 1, 2])[:, None]
        )
        rise *= (self.rise_time or _mean_rise(moment, fault.dip, fault.rake)) / rise.mean()
        rake = fault.rake + self.direction_variation * sheet.patches(rng, self.magnitude)
        return Slip(slip, times, rake, (rise,), lambda shapes, step: (_liu(shapes[:, 0], step), 0.0))

    def __repr__(self) -> str:
        """Return the magnitude and the number in one line."""
        return f"RandomSlip of magnitude {self.magnitude:g}, seed {self.seed}"


class SlipTable:
    """An earthquake that somebody has published: how far, and when, every part of the fault slipped.

    The values between the given ones are filled in. The magnitude follows from the slip, the size of the fault and the
    stiffness of the rock.

    Published slip is smooth, so it gives too little fast shaking. With ``detail_seed`` the parts that the table is too
    coarse to show are filled with random patches after Graves and Pitarka (2016), and waves faster than
    ``detail_above`` come from slip that starts quickly. Slower waves keep the published earthquake.

    Note:
        - Each place slips along the curve t exp(-t / t0), as in the 1906 earthquake of the U.S. Geological Survey
          (Aagaard and others 2009, Data Series 413). A place that slips far takes longer, and near the ground too.

    Example:
        ```python
        from femora.waves import Crust, Earthquake, Fault, SlipTable

        fault = Fault([(0.0, 0.0), (60000.0, 0.0)], bottom=12000.0, in_meters=True)
        table = SlipTable(slip=[[1.0, 4.5, 3.0, 0.5, 2.0], [0.5, 3.5, 5.0, 1.0, 1.0], [0.0, 1.0, 2.0, 0.5, 0.0]])
        quake = Earthquake(fault, table, start=(20000.0, 9000.0))
        print(round(quake.points(Crust.bay_area(), fmax=0.5).magnitude, 1))
        ```
    """

    def __init__(
        self,
        slip: float | Sequence[Sequence[float]],
        along: Sequence[float] | None = None,
        down: Sequence[float] | None = None,
        start_times: Sequence[Sequence[float]] | None = None,
        front_speed: float = 0.8,
        rise_times: float | Sequence[Sequence[float]] | None = None,
        magnitude: float | None = None,
        detail_seed: int | None = None,
        detail_above: float = 1.0,
        detail_size: float | None = None,
    ):
        """Give the numbers of an earthquake.

        Args:
            slip: How far the two sides slide, in m: one row per depth from the top down, one column per place along
                the fault from its first point; or one number for the same slip everywhere.
            along: Where the columns are, in m along the line; spread evenly over the fault when left out.
            down: Where the rows are, in m down the slope; spread evenly over the wall when left out.
            start_times: When each place starts to slip, in s, in a table like ``slip``; from the start point and
                ``front_speed`` when left out.
            front_speed: Speed at which the break runs, as a share of the shear wave speed; not used with
                ``start_times``.
            rise_times: How long each place keeps slipping until 95 % of the slip has happened, in s: one number or a
                table like ``slip``; longer where the slip is larger when left out.
            magnitude: Size to which all slip is made larger or smaller; when left out, the slip stays as it is.
            detail_seed: Number of the random patches that are added; none when left out.
            detail_above: Frequency in Hz above which the waves come from the detailed slip.
            detail_size: Size in m of the largest patches that are added; twice the distance between two values of the
                table when left out.

        Raises:
            ValueError: If the tables do not fit each other.
        """
        self.slip = np.atleast_2d(np.asarray(slip, float))
        self.along, self.down = (None if v is None else np.asarray(v, float) for v in (along, down))
        self.start_times = None if start_times is None else np.atleast_2d(np.asarray(start_times, float))
        self.rise_times = None if rise_times is None else np.atleast_2d(np.asarray(rise_times, float))
        self.front_speed, self.magnitude = float(front_speed), magnitude
        self.detail_seed, self.detail_above, self.detail_size = detail_seed, float(detail_above), detail_size
        if self.slip.min() < 0 or self.slip.max() <= 0:
            raise ValueError(
                "The slip must not be negative, and must be positive somewhere. Turn the fault's type around "
                "for slip in the other direction."
            )
        for name, table in (("start_times", self.start_times), ("rise_times", self.rise_times)):
            if table is not None and table.shape != self.slip.shape and not (name == "rise_times" and table.size == 1):
                raise ValueError(
                    f"The table {name} must have as many rows and columns as the slip: {self.slip.shape[0]} and "
                    f"{self.slip.shape[1]}."
                )
        for name, places, n in (("along", self.along, self.slip.shape[1]), ("down", self.down, self.slip.shape[0])):
            if places is not None and (len(places) != n or (n > 1 and np.diff(places).min() <= 0)):
                raise ValueError(f"``{name}`` must hold {n} rising values.")

    def on(self, sheet: Sheet, start: Sequence[float] | None) -> Slip:
        """Break a sheet.

        Args:
            sheet: The cells of the fault.
            start: Where the break starts: m along the line and m deep; the middle of the fault, two thirds down, when
                left out. Not used when the table has start times.

        Returns:
            What happens in every cell.
        """
        fault = sheet.fault
        along = np.linspace(0, fault.length, self.slip.shape[1]) if self.along is None else self.along
        down = np.linspace(0, fault.width, self.slip.shape[0]) if self.down is None else self.down

        def fill(table: np.ndarray) -> np.ndarray:
            rows = (
                np.array([np.interp(sheet.along, along, r) for r in np.broadcast_to(table, self.slip.shape)])
                if len(along) > 1
                else np.repeat(table, sheet.columns, 1)
            )
            return (
                np.array([np.interp(sheet.down, down, c) for c in rows.T]).T
                if len(down) > 1
                else np.repeat(rows, sheet.rows, 0)
            )

        slip, km = fill(self.slip), (sheet.depth / 1000)[:, None]
        mean = slip.mean()
        if self.start_times is not None:
            times = fill(self.start_times)
        else:
            times = sheet.front(
                self.front_speed,
                (0.5 * fault.length, 2 / 3 * fault.width) if start is None else _on_slope(fault, start),
            )
        size = sheet.moment(slip) if self.magnitude is None else moment_of(self.magnitude)
        rise = None
        if self.detail_seed is not None:
            gaps = [np.diff(v).mean() for v in (along, down) if len(v) > 1]
            largest = (2 * max(gaps) if gaps else np.inf) if self.detail_size is None else self.detail_size
            rng = np.random.default_rng(self.detail_seed)
            a, b, c = (sheet.patches(rng, magnitude_of(size), largest) for _ in range(3))
            slip = np.maximum(slip + 0.85 * mean * a * np.minimum(slip / mean, 1.5), 0.0)
            times = times - 1.1e-9 * (1e7 * size) ** (1 / 3) * (0.8 * a + 0.6 * b)
            rise = np.sqrt(np.maximum(slip / slip.mean(), 0.05)) * np.exp(0.3 * c) * np.interp(km, _DEPTH, [2, 1, 1, 2])
            usual = _mean_rise(size, fault.dip, fault.rake)
            rise = np.maximum(rise * usual / rise.mean(), 0.1 * usual)
        if self.magnitude is not None:
            slip = slip * size / sheet.moment(slip)
        if self.rise_times is not None:
            slow = (
                np.broadcast_to(self.rise_times / _BRUNE, slip.shape)
                if self.rise_times.size == 1
                else fill(self.rise_times) / _BRUNE
            )
        else:
            slow = np.sqrt(np.maximum(slip, 0.01 * mean)) / (
                np.e * np.interp(km, [0, 5], [0.6, 1.2])
            )  # eq. 5 of the report
        slip = np.where(slip < 0.01 * mean, 0.0, slip)
        shapes = (slow,) if rise is None else (slow, rise)
        return Slip(slip, np.maximum(times, 0.0), np.full(slip.shape, fault.rake), shapes, self._curves)

    def _curves(self, shapes: np.ndarray, step: float) -> tuple[np.ndarray, float]:
        """Return the slip curves: slow waves from the published curve, fast ones from a slip that starts quickly.

        Args:
            shapes: t0 of the published curve and, with detail, the rise time of the quick one, in s.
            step: Time step in s.

        Returns:
            One curve per row, and how long before the start they begin, in s.
        """
        slow = shapes[:, :1]
        t = np.arange(int(np.ceil(12 * slow.max() / step)) + 3) * step
        rates = t / slow**2 * np.exp(-t / slow)
        rates /= rates.sum(1, keepdims=True) * step
        if shapes.shape[1] == 1:
            return rates, 0.0
        # The two shares add up to 1 at every frequency and do not shift the waves; they ring for a moment on both
        # sides.
        ring = int(np.ceil(3 / self.detail_above / step))
        fast = _liu(shapes[:, 1], step)
        n = max(rates.shape[1], fast.shape[1]) + 2 * ring
        f = np.fft.rfftfreq(n, step)
        share = 1 / (1 + (f / self.detail_above) ** 8)
        both = np.fft.irfft(np.fft.rfft(rates, n) * share + np.fft.rfft(fast, n) * (1 - share), n)
        return np.roll(both, ring, 1), ring * step

    def __repr__(self) -> str:
        """Return the size of the table in one line."""
        detail = "" if self.detail_seed is None else f", detail {self.detail_seed} above {self.detail_above:g} Hz"
        return (
            f"SlipTable of {self.slip.shape[0]} by {self.slip.shape[1]} values, up to {self.slip.max():.1f} m{detail}"
        )

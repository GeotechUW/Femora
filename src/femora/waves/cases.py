# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Earthquakes that are ready to use. They hold numbers only; everything else is done by the other parts."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from femora.waves.earthquake import Earthquake
from femora.waves.fault import Fault
from femora.waves.slip import SlipTable


def SanAndreas1906(version: int | None = 1, magnitude: float | None = None) -> Earthquake:
    """Return the great San Francisco earthquake of 1906 on the San Andreas Fault, magnitude 7.8.

    The line of the fault, the slip and the start times are those of the U.S. Geological Survey (Aagaard and others
    2009, Data Series 413, https://pubs.usgs.gov/ds/413/, its source "SongMod" after Song and others 2008), read from
    the report's figure 14. The break starts near San Francisco and runs along 468 km of the fault, down to 13 km.

    Warning:
        - It is what is known about 1906, with random detail for the fast waves: a scenario, not a record and not a
          forecast.

    Args:
        version: Number of the random detail that is added for waves faster than one per second; None for the smooth
            published earthquake alone.
        magnitude: Size to which the slip is made larger or smaller; the published slip when left out.

    Returns:
        The earthquake, on the map.

    Example:
        ```python
        from femora.waves import Crust, SanAndreas1906

        quake = SanAndreas1906(version=None)
        print(round(quake.points(Crust.bay_area(), fmax=0.2).magnitude, 1))
        ```
    """
    with np.load(Path(__file__).with_name("data") / "san_andreas_1906.npz") as f:
        data = {k: f[k].astype(float) for k in f.files}
    fault = Fault(data["trace"], bottom=13000.0, name="San Andreas 1906").part(0.0, data["along"][-1])
    slip = SlipTable(
        data["slip"],
        data["along"],
        data["down"],
        data["start_times"],
        magnitude=magnitude,
        detail_seed=version,
        detail_size=2500.0,
    )
    return Earthquake(fault, slip)

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Earthquake waves from a fault to the block of a local model.

The usual way: the rock (``Crust``); a ``Fault`` and how it breaks
(``RandomSlip`` or ``SlipTable``), joined to an
``Earthquake``; the points where the motion is wanted (``Block`` or
``Stations``); and ``simulate``, which returns a
``Motion``.
"""

from femora.waves.cases import SanAndreas1906
from femora.waves.crust import Crust, Layer
from femora.waves.earthquake import Earthquake
from femora.waves.fault import Fault
from femora.waves.motion import Motion
from femora.waves.place import Place
from femora.waves.receivers import Block, Stations
from femora.waves.run import find_program, simulate
from femora.waves.rupture import Rupture, moment_tensor
from femora.waves.slip import RandomSlip, SlipTable

__all__ = [
    "Block",
    "Crust",
    "Earthquake",
    "Fault",
    "Layer",
    "Motion",
    "Place",
    "RandomSlip",
    "Rupture",
    "SanAndreas1906",
    "SlipTable",
    "Stations",
    "find_program",
    "moment_tensor",
    "simulate",
]

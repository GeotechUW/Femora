# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Femora's package list for setuptools; the rest of the packaging is in pyproject.toml.

Femora's packages under ``src``, and the repository's ``examples`` folder installed as
``femora._example_files`` (pyproject.toml maps it), which ``femora.examples`` reads.
pyproject.toml cannot list both: mapping a folder outside ``src`` turns off setuptools'
automatic package discovery.
"""

from setuptools import find_packages, setup

setup(packages=find_packages("src") + ["femora._example_files"])

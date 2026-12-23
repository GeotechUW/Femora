# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["motions_dir"]


def motions_dir() -> Path:
    """
    Return the directory containing shared example input motions.

    Resolution order:
    1) Environment override via `FEMORA_MOTIONS_DIR`
    2) The motions installed with Femora's examples (the repository's
       `examples/inputs/motions` in a checkout)

    Note:
    - New scripts can name one file with [femora.examples.input][], for example
      `femora.examples.input("motions/kobe.acc")`.

    Returns:
        Path: The motions directory.

    Raises:
        FileNotFoundError: If the override is unset and the examples are not
            installed.
    """
    override = os.getenv("FEMORA_MOTIONS_DIR")
    if override:
        p = Path(override).expanduser()
        return p.resolve() if p.exists() else p

    from femora.examples import input as example_input

    return example_input("motions")

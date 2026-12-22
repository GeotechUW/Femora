# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Femora's logo, printed once per model, before the first output of that model."""

from __future__ import annotations

from importlib import metadata
import sys
import weakref

__all__ = ["show_logo"]

# Block characters only: terminals, notebooks and Windows consoles all show them,
# as they show tqdm's progress bars.
_LOGO = (
    "\u2588\u2580\u2580 \u2588\u2580\u2580 \u2588\u2580\u2584\u2580\u2588 \u2588\u2580\u2588 \u2588\u2580\u2588 \u2584\u2580\u2588",
    "\u2588\u2580  \u2588\u2588\u2584 \u2588 \u2580 \u2588 \u2588\u2584\u2588 \u2588\u2580\u2584 \u2588\u2580\u2588",
)
_SHOWN = weakref.WeakSet()  # the models that have shown the logo


def _version() -> str:
    try:
        return metadata.version("femora")
    except metadata.PackageNotFoundError:
        return ""


def show_logo(model) -> None:
    """Print Femora's logo and version, the first time a model prints anything.

    The logo is two lines of block characters. Where standard output cannot
    encode them (output redirected to a file in a legacy encoding), the word
    FEMORA is printed instead.

    Args:
        model: The model about to print its first output. Later calls with the
            same model print nothing.

    Example:
        ```python
        from femora.utils.banner import show_logo

        def begin_output(model):
            show_logo(model)
            print("Assembling")
        ```
    """
    if model in _SHOWN:
        return
    _SHOWN.add(model)
    version = _version()
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        "".join(_LOGO).encode(encoding)
        lines = [_LOGO[0], f"{_LOGO[1]}  {version}".rstrip()]
    except (LookupError, UnicodeEncodeError):
        lines = [f"FEMORA {version}".rstrip()]
    print("\n".join(lines), flush=True)

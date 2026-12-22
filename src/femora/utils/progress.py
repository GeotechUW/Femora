# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

"""Reusable progress-reporting helpers used across the Femora package.

To show progress in long-running operations we often need a simple callback
with the signature ``callback(value: float, message: str)`` where *value* is a
percentage in the 0–100 range.

This module centralises that logic so every component can obtain the same
consistent progress reporter (currently powered by *tqdm*). It avoids
duplicating the progress-bar code in many classes (e.g. Model).
"""

from typing import Callable, Optional
from tqdm.auto import tqdm

__all__ = ["Progress", "get_progress_callback"]


class Progress:
    """Manages a global progress bar for reporting operation progress.

    This singleton class provides a consistent way to display progress using
    `tqdm` across different parts of the Femora package. It ensures only
    one progress bar is active at a time and provides methods for updating
    and closing it.

    Attributes:
        _bar (Optional[tqdm]): The internal `tqdm` progress bar instance,
            or `None` if the bar has not been initialized or has been closed.
        _last_value (int): The last integer progress value reported (0-100).

    Example:
        ```python
        from femora.utils.progress import Progress

        Progress.callback(value=0, desc="Loading Data")
        Progress.callback(value=50, message="Processing chunk 1")
        Progress.callback(value=100)
        ```
    """

    _bar: Optional[tqdm] = None
    _last_value: int = 0
    _base_desc: str = "Processing"
    _leave: bool = True

    @classmethod
    def _ensure_bar(cls, desc: str) -> None:
        if cls._bar is None:
            # Lazily create the bar when the first update happens
            cls._base_desc = desc
            cls._leave = not desc.startswith("Assembly Section")
            # tqdm.auto: notebook bars in Jupyter and Colab, as model.run() shows; the
            # width follows the window.
            cls._bar = tqdm(
                total=100,
                desc=desc,
                leave=cls._leave,
                dynamic_ncols=True,
                bar_format="{l_bar}{bar}| [{elapsed}<{remaining}]",
            )
            cls._last_value = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @classmethod
    def callback(cls, value: float, message: str = "", *, desc: str = "Processing") -> None:
        """Updates the progress bar with the given value and message.

        This method ensures the progress bar is initialized (if not already)
        and updates its current value and postfix message. If the `value`
        reaches 100, the bar is automatically closed.

        Args:
            value: The current progress, a float between 0 and 100.
                It will be cast to an integer for display.
            message: An optional short status string to display next to the bar.
                Defaults to an empty string.
            desc: The description for the progress bar. This is only used
                when the bar is created for the first time. Defaults to
                "Processing".

        Example:
            ```python
            from femora.utils.progress import Progress

            Progress.callback(value=0, desc="File Transfer")
            Progress.callback(value=25, message="Downloading part A")
            Progress.callback(value=75, message="Verifying checksum")
            Progress.callback(value=100, message="Complete")
            ```
        """
        value_int = int(value)
        cls._ensure_bar(desc)
        if cls._bar is None:  # for type checkers
            return

        phase = message.strip()
        if phase:
            cls._bar.set_description_str(f"{cls._base_desc} - {phase}")
        else:
            cls._bar.set_description_str(cls._base_desc)
        cls._bar.n = value_int
        cls._bar.refresh()
        cls._last_value = value_int

        if value_int >= 100:
            cls.close()

    # ------------------------------------------------------------------
    @classmethod
    def close(cls) -> None:
        """Closes the internal `tqdm` progress bar and resets its state.

        This method should be called explicitly if a progress operation is
        aborted or finishes without `value` reaching 100 (which automatically
        closes the bar). It ensures that no lingering `tqdm` bar remains open.

        Example:
            ```python
            from femora.utils.progress import Progress

            Progress.callback(value=0, desc="Long Operation")
            Progress.close()
            ```
        """
        if cls._bar is not None:
            cls._bar.close()
            cls._bar = None
            cls._last_value = 0
            cls._base_desc = "Processing"
            cls._leave = True


# Convenience helpers --------------------------------------------------

def get_progress_callback(desc: str = "Processing") -> Callable[[float, str], None]:
    """Returns a pre-configured progress callback function.

    This function wraps `Progress.callback`, allowing a default description
    (`desc`) to be set once and then reused for subsequent progress updates
    without needing to pass `desc` every time.

    Args:
        desc: The default description string for the progress bar.
            This description is used when the progress bar is first initialized
            by the returned callback. Defaults to "Processing".

    Returns:
        A callable function `(value: float, message: str) -> None` that can
        be used to update the global progress bar.

    Example:
        ```python
        from femora.utils.progress import get_progress_callback

        export_progress = get_progress_callback(desc="Exporting Data")
        export_progress(value=0, message="Starting export...")
        export_progress(value=50, message="Writing chunks...")
        export_progress(value=100, message="Export complete.")
        ```
    """

    def _cb(value: float, message: str = "") -> None:  # noqa: D401
        Progress.callback(value, message, desc=desc)

    return _cb

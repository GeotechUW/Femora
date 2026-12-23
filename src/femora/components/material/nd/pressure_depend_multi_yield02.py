# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Pressure-dependent multi-yield sand plasticity (OpenSees PressureDependMultiYield02)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict, List

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class PressureDependMultiYield02Material(Material):
    """Multi-yield sand plasticity with contraction and dilation that depend on the loading history.

    This model extends PressureDependMultiYield for sands under cyclic
    loading: the contraction and the dilation rates each have three
    parameters, which make them depend on the confining stress and on the
    dilation or contraction that came before, and two damage parameters
    control how permanent shear strain accumulates. It suits liquefiable
    sands in site-response and soil-structure interaction models. Parameter
    names follow the OpenSees command vocabulary.

    Tcl form:
        ``nDMaterial PressureDependMultiYield02 <tag> nd rho refShearModul refBulkModul frictionAng peakShearStra refPress pressDependCoe PTAng contrac1 contrac3 dilat1 dilat3 noYieldSurf [gamma Gs ...] contrac2 dilat2 liquefac1 liquefac2 e cs1 cs2 cs3 pa c; #``

    Note:
        - ``nd`` must be ``2`` for plane strain or ``3`` for three-dimensional use.
        - Positive ``noYieldSurf`` requests auto-generated nested yield surfaces.
        - Negative ``noYieldSurf`` switches to user-defined backbone input with
          ``abs(noYieldSurf)`` ``(gamma, Gs)`` pairs.
        - Supplied ``pairs`` may be a flat list ``[g1, Gs1, ...]`` or a list of
          ``(gamma, Gs)`` tuples.
        - OpenSees reads the optional arguments by position, so the Tcl command
          always lists ``contrac2`` to ``c``, with their defaults when they are
          not given.
        - The material-stage actions switch it between its elastic stage
          (gravity) and its plastic stage.
        - Unrecognized keyword arguments are ignored for compatibility.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        mat = model.material.nd.pressure_depend_multi_yield02(
            user_name="loose_sand",
            nd=3,
            rho=1.7,
            refShearModul=6.0e4,
            refBulkModul=1.6e5,
            frictionAng=31.0,
            peakShearStra=0.1,
            refPress=101.0,
            pressDependCoe=0.5,
            PTAng=31.0,
            contrac1=0.087,
            contrac3=0.18,
            dilat1=0.0,
            dilat3=0.0,
            noYieldSurf=20,
            e=0.85,
        )
        print(mat.tag)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    def __init__(self, user_name: str = "Unnamed", **kwargs: Any) -> None:
        """Construct the material from keyword arguments matching OpenSees naming.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            nd: Spatial dimension flag, either ``2`` or ``3``.
            rho: Saturated mass density, non-negative.
            refShearModul: Reference low-strain shear modulus at ``refPress``,
                strictly positive.
            refBulkModul: Reference bulk modulus at ``refPress``, strictly
                positive.
            frictionAng: Friction angle in degrees, in ``(0, 90)``.
            peakShearStra: Octahedral shear strain at peak strength, strictly
                positive.
            refPress: Reference mean effective confining pressure, strictly
                positive.
            pressDependCoe: Non-negative coefficient of the moduli's
                dependence on confinement.
            PTAng: Phase-transformation angle in degrees, in ``(0, 90]``.
            contrac1: Rate of shear-induced contraction (pore pressure
                buildup).
            contrac3: Dependence of the contraction on the overburden stress.
            dilat1: Rate of dilation after phase transformation.
            dilat3: Dependence of the dilation on the overburden stress.
            noYieldSurf: Surface count or negative custom-backbone selector,
                non-zero and less than ``40`` in magnitude, default ``20``.
            pairs: Custom backbone data required when ``noYieldSurf < 0``:
                each ``gamma`` positive and each ``Gs`` in ``(0, 1]``.
            contrac2: Optional dependence of the contraction on the dilation
                history, default ``5.0``.
            dilat2: Optional dependence of the dilation on the contraction
                history, default ``3.0``.
            liquefac1: Optional damage parameter of the permanent shear strain
                accumulated with the dilation history, default ``1.0``.
            liquefac2: Optional damage parameter of the permanent shear strain
                accumulated with the load reversals, default ``0.0``.
            e: Optional initial void ratio, non-negative, default ``0.6``.
            cs1: Optional critical-state coefficient, non-negative, default
                ``0.9``.
            cs2: Optional critical-state coefficient, non-negative, default
                ``0.02``.
            cs3: Optional critical-state coefficient, non-negative, default
                ``0.7``.
            pa: Optional atmospheric pressure, strictly positive, default
                ``101.0``.
            c: Optional cohesion, non-negative, default ``0.1``.

        Raises:
            ValueError: If a required Tcl argument is missing.
            ValueError: If a numeric Tcl argument cannot be converted correctly
                or is not finite.
            ValueError: If any validated value falls outside the supported range.
        """
        super().__init__("nDMaterial", "PressureDependMultiYield02", user_name)
        validated: Dict[str, Any] = {}

        required = [
            "nd",
            "rho",
            "refShearModul",
            "refBulkModul",
            "frictionAng",
            "peakShearStra",
            "refPress",
            "pressDependCoe",
            "PTAng",
            "contrac1",
            "contrac3",
            "dilat1",
            "dilat3",
        ]

        for key in required:
            value = kwargs.get(key)
            if value is None:
                raise ValueError(f"PressureDependMultiYield02 requires the '{key}' parameter.")
            try:
                value_float = float(value)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid value for '{key}'. It must be numeric.") from exc
            if not math.isfinite(value_float):
                raise ValueError(f"'{key}' must be finite.")
            if key == "nd":
                if value_float not in (2, 3):
                    raise ValueError("'nd' must be 2 (plane strain) or 3 (3D).")
                validated[key] = int(value_float)
                continue
            if key == "rho" and value_float < 0:
                raise ValueError("'rho' must be non-negative.")
            if key in ("refShearModul", "refBulkModul", "peakShearStra", "refPress") and value_float <= 0:
                raise ValueError(f"'{key}' must be positive.")
            if key == "frictionAng" and not (0 < value_float < 90):
                raise ValueError("'frictionAng' must be in degrees within (0, 90).")
            if key == "PTAng" and not (0 < value_float <= 90):
                raise ValueError("'PTAng' must be in degrees within (0, 90].")
            if key == "pressDependCoe" and value_float < 0:
                raise ValueError("'pressDependCoe' must be non-negative.")
            validated[key] = value_float

        no_yield = kwargs.get("noYieldSurf", 20)
        try:
            no_yield_float = float(no_yield)
        except (ValueError, TypeError) as exc:
            raise ValueError("'noYieldSurf' must be an integer.") from exc
        if not no_yield_float.is_integer():
            raise ValueError("'noYieldSurf' must be an integer.")
        no_yield_int = int(no_yield_float)
        if no_yield_int == 0 or abs(no_yield_int) >= 40:
            raise ValueError("'noYieldSurf' must be non-zero and less than 40 in magnitude.")
        validated["noYieldSurf"] = no_yield_int

        if no_yield_int < 0:
            expected_pairs = abs(no_yield_int)
            pairs_param = kwargs.get("pairs")
            if pairs_param is None:
                raise ValueError(
                    "When 'noYieldSurf' is negative, provide 'pairs' as a list of "
                    "(gamma, Gs) or a flat list of length 2N."
                )
            pairs_list: List[tuple[float, float]] = []
            if isinstance(pairs_param, list):
                if (
                    len(pairs_param) == 2 * expected_pairs
                    and all(isinstance(x, (int, float)) for x in pairs_param)
                ):
                    it = iter(pairs_param)
                    pairs_list = [(float(gamma), float(gs)) for gamma, gs in zip(it, it)]
                else:
                    try:
                        pairs_list = [
                            (float(gamma), float(gs)) for gamma, gs in pairs_param
                        ]
                    except Exception as exc:
                        raise ValueError(
                            "'pairs' must be a list of (gamma, Gs) or a flat list of "
                            "numeric values of length 2N."
                        ) from exc
            else:
                raise ValueError("'pairs' must be provided as a list.")
            if len(pairs_list) != expected_pairs:
                raise ValueError(
                    f"Expected {expected_pairs} (gamma, Gs) pairs, got {len(pairs_list)}."
                )
            for gamma, gs in pairs_list:
                if not (math.isfinite(gamma) and gamma > 0):
                    raise ValueError("Each gamma must be positive.")
                if not (0 < gs <= 1.0):
                    raise ValueError("Each Gs must be in (0, 1].")
            validated["pairs"] = pairs_list

        optionals = {
            "contrac2": 5.0,
            "dilat2": 3.0,
            "liquefac1": 1.0,
            "liquefac2": 0.0,
            "e": 0.6,
            "cs1": 0.9,
            "cs2": 0.02,
            "cs3": 0.7,
            "pa": 101.0,
            "c": 0.1,
        }
        for key, default in optionals.items():
            raw = kwargs.get(key)
            if raw is None:
                raw = default
            try:
                vf = float(raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid value for '{key}'. It must be numeric.") from exc
            if not math.isfinite(vf):
                raise ValueError(f"'{key}' must be finite.")
            if key in ("e", "cs1", "cs2", "cs3", "c") and vf < 0:
                raise ValueError(f"'{key}' must be non-negative.")
            if key == "pa" and vf <= 0:
                raise ValueError("'pa' must be positive.")
            validated[key] = vf

        self.params = validated

    def to_tcl(self) -> str:
        """Flatten parameters into the OpenSees PressureDependMultiYield02 line.

        Returns:
            str: Tcl text beginning with ``nDMaterial PressureDependMultiYield02``
            followed by the primary soil parameters, ``noYieldSurf``, the
            backbone pairs when ``noYieldSurf`` is negative, and every optional
            parameter from ``contrac2`` to ``c``.

        Raises:
            ValueError: If the material is not yet tagged by a manager.
        """
        p = self.params
        parts = [
            self.material_type,
            "PressureDependMultiYield02",
            str(self._require_tag()),
            str(int(p["nd"])),
            str(p["rho"]),
            str(p["refShearModul"]),
            str(p["refBulkModul"]),
            str(p["frictionAng"]),
            str(p["peakShearStra"]),
            str(p["refPress"]),
            str(p["pressDependCoe"]),
            str(p["PTAng"]),
            str(p["contrac1"]),
            str(p["contrac3"]),
            str(p["dilat1"]),
            str(p["dilat3"]),
        ]

        no_yield = int(p["noYieldSurf"])
        parts.append(str(no_yield))

        if no_yield < 0:
            for gamma, gs in p["pairs"]:
                parts.append(str(gamma))
                parts.append(str(gs))

        parts.extend(
            str(p[key])
            for key in (
                "contrac2", "dilat2", "liquefac1", "liquefac2",
                "e", "cs1", "cs2", "cs3", "pa", "c",
            )
        )

        return " ".join(parts) + f"; # {self.user_name}"

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        The attributes carry the Tcl argument names, the optional ones
        included. With a negative ``noYieldSurf`` the backbone pairs are
        written as the ``pairs`` dataset, one ``(gamma, Gs)`` row per surface.

        Args:
            out: Group ``/materials/nd/<tag>`` of the model file.
        """
        p = self.params
        reals = (
            "rho", "refShearModul", "refBulkModul", "frictionAng", "peakShearStra",
            "refPress", "pressDependCoe", "PTAng", "contrac1", "contrac3", "dilat1",
            "dilat3", "contrac2", "dilat2", "liquefac1", "liquefac2", "e", "cs1",
            "cs2", "cs3", "pa", "c",
        )
        out.attributes(
            type="PressureDependMultiYield02",
            nd=int(p["nd"]),
            noYieldSurf=int(p["noYieldSurf"]),
            **{key: float(p[key]) for key in reals},
        )
        if p["noYieldSurf"] < 0:
            out.dataset("pairs", p["pairs"], "float64")

    def updateMaterialStage(self, state: str) -> str:
        """Return Tcl that toggles elastic staging for staged analysis workflows.

        Args:
            state: ``"elastic"`` maps to stage ``0`` and ``"plastic"``
                maps to stage ``1``. Other strings yield an empty return.

        Returns:
            str: An ``updateMaterialStage`` command or an empty string.

        Raises:
            ValueError: If the material tag is still ``None``.
        """
        if state.lower() == "elastic":
            return f"updateMaterialStage -material {self._require_tag()} -stage 0"
        if state.lower() == "plastic":
            return f"updateMaterialStage -material {self._require_tag()} -stage 1"
        return ""


__all__ = ["PressureDependMultiYield02Material"]

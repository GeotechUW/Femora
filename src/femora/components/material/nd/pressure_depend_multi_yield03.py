# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Pressure-dependent multi-yield sand plasticity (OpenSees PressureDependMultiYield03)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict, List

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class PressureDependMultiYield03Material(Material):
    """Multi-yield sand plasticity calibrated to liquefaction triggering relations.

    This model modifies PressureDependMultiYield02 (Khosravifar et al., 2018)
    so that liquefaction triggering follows the established dependence on
    the number of loading cycles, the overburden stress and the static shear
    stress. The contraction is set by five parameters ``ca`` to ``ce`` and
    the dilation by three parameters ``da`` to ``dc``, and ``mType`` names
    the stress path the friction angles are given for. Parameter names follow
    the OpenSees command vocabulary.

    Tcl form:
        ``nDMaterial PressureDependMultiYield03 <tag> nd rho refShearModul refBulkModul frictionAng peakShearStra refPress pressDependCoe PTAng mType ca cb cc cd ce da db dc noYieldSurf [gamma Gs ...] liquefac1 liquefac2 pa c; #``

    Note:
        - ``nd`` must be ``2`` for plane strain or ``3`` for three-dimensional use.
        - ``mType`` is ``0`` for triaxial compression, ``1`` for triaxial
          extension and ``2`` for direct shear.
        - Positive ``noYieldSurf`` requests auto-generated nested yield surfaces.
        - Negative ``noYieldSurf`` switches to user-defined backbone input with
          ``abs(noYieldSurf)`` ``(gamma, Gs)`` pairs.
        - Supplied ``pairs`` may be a flat list ``[g1, Gs1, ...]`` or a list of
          ``(gamma, Gs)`` tuples.
        - OpenSees reads the optional arguments by position, so the Tcl command
          always lists ``liquefac1`` to ``c``, with their defaults when they are
          not given.
        - The material-stage actions switch it between its elastic stage
          (gravity) and its plastic stage.
        - Unrecognized keyword arguments are ignored for compatibility.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        mat = model.material.nd.pressure_depend_multi_yield03(
            user_name="liquefiable_sand",
            nd=3,
            rho=1.9,
            refShearModul=9.0e4,
            refBulkModul=2.2e5,
            frictionAng=32.0,
            peakShearStra=0.1,
            refPress=101.0,
            pressDependCoe=0.5,
            PTAng=26.0,
            mType=0,
            ca=0.067,
            cb=5.0,
            cc=0.23,
            cd=16.0,
            ce=2.0,
            da=0.06,
            db=3.0,
            dc=-0.3,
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
            frictionAng: Friction angle in degrees on the ``mType`` stress
                path, in ``(0, 90)``.
            peakShearStra: Octahedral shear strain at peak strength, strictly
                positive.
            refPress: Reference mean effective confining pressure, strictly
                positive.
            pressDependCoe: Non-negative coefficient of the moduli's
                dependence on confinement.
            PTAng: Phase-transformation angle in degrees, in ``(0, 90]``.
            mType: Stress path of the friction angles: ``0`` triaxial
                compression, ``1`` triaxial extension, ``2`` direct shear.
            ca: First contraction parameter.
            cb: Second contraction parameter.
            cc: Third contraction parameter.
            cd: Fourth contraction parameter.
            ce: Fifth contraction parameter.
            da: First dilation parameter.
            db: Second dilation parameter.
            dc: Third dilation parameter.
            noYieldSurf: Surface count or negative custom-backbone selector,
                non-zero and less than ``40`` in magnitude, default ``20``.
            pairs: Custom backbone data required when ``noYieldSurf < 0``:
                each ``gamma`` positive and each ``Gs`` in ``(0, 1]``.
            liquefac1: Optional damage parameter of the permanent shear strain
                accumulated with the dilation history, default ``1.0``.
            liquefac2: Optional damage parameter of the permanent shear strain
                accumulated with the load reversals, default ``0.0``.
            pa: Optional atmospheric pressure, strictly positive, default
                ``101.0``.
            c: Optional cohesion, non-negative, default ``1.73``.

        Raises:
            ValueError: If a required Tcl argument is missing.
            ValueError: If a numeric Tcl argument cannot be converted correctly
                or is not finite.
            ValueError: If any validated value falls outside the supported range.
        """
        super().__init__("nDMaterial", "PressureDependMultiYield03", user_name)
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
            "mType",
            "ca",
            "cb",
            "cc",
            "cd",
            "ce",
            "da",
            "db",
            "dc",
        ]

        for key in required:
            value = kwargs.get(key)
            if value is None:
                raise ValueError(f"PressureDependMultiYield03 requires the '{key}' parameter.")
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
            if key == "mType":
                if value_float not in (0, 1, 2):
                    raise ValueError(
                        "'mType' must be 0 (triaxial compression), 1 (triaxial "
                        "extension) or 2 (direct shear)."
                    )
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
            "liquefac1": 1.0,
            "liquefac2": 0.0,
            "pa": 101.0,
            "c": 1.73,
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
            if key == "pa" and vf <= 0:
                raise ValueError("'pa' must be positive.")
            if key == "c" and vf < 0:
                raise ValueError("'c' must be non-negative.")
            validated[key] = vf

        self.params = validated

    def to_tcl(self) -> str:
        """Flatten parameters into the OpenSees PressureDependMultiYield03 line.

        Returns:
            str: Tcl text beginning with ``nDMaterial PressureDependMultiYield03``
            followed by the primary soil parameters, ``mType``, the contraction
            and dilation parameters, ``noYieldSurf``, the backbone pairs when
            ``noYieldSurf`` is negative, and ``liquefac1 liquefac2 pa c``.

        Raises:
            ValueError: If the material is not yet tagged by a manager.
        """
        p = self.params
        parts = [
            self.material_type,
            "PressureDependMultiYield03",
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
            str(int(p["mType"])),
        ]
        parts.extend(str(p[key]) for key in ("ca", "cb", "cc", "cd", "ce", "da", "db", "dc"))

        no_yield = int(p["noYieldSurf"])
        parts.append(str(no_yield))

        if no_yield < 0:
            for gamma, gs in p["pairs"]:
                parts.append(str(gamma))
                parts.append(str(gs))

        parts.extend(str(p[key]) for key in ("liquefac1", "liquefac2", "pa", "c"))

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
            "refPress", "pressDependCoe", "PTAng", "ca", "cb", "cc", "cd", "ce",
            "da", "db", "dc", "liquefac1", "liquefac2", "pa", "c",
        )
        out.attributes(
            type="PressureDependMultiYield03",
            nd=int(p["nd"]),
            mType=int(p["mType"]),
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


__all__ = ["PressureDependMultiYield03Material"]

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Critical-state bounding-surface sand plasticity (OpenSees ManzariDafalias)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict

from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class ManzariDafaliasMaterial(Material):
    """Critical-state bounding-surface plasticity for sand with fabric-dilatancy effects.

    This model is the Dafalias and Manzari (2004) sand model: a small yield
    cone moves inside bounding, dilatancy and critical-state surfaces whose
    positions follow the state parameter (the void ratio's distance from the
    critical-state line), and a fabric-dilatancy tensor makes the contraction
    after a dilative phase stronger. One set of parameters describes a sand
    at any density and confinement, which suits drained and undrained cyclic
    loading and liquefaction. Parameter names follow the OpenSees command
    vocabulary.

    Tcl form:
        ``nDMaterial ManzariDafalias <tag> G0 nu e_init Mc c lambda_c e0 ksi P_atm m h0 Ch nb A0 nd z_max cz Rho IntScheme TanType JacoType TolF TolR; #``

    Note:
        - ``nd`` is the dilatancy-surface exponent, not a spatial dimension,
          and ``Rho`` is the mass density.
        - The critical-state line is ``e_c = e0 - lambda_c (p / P_atm) ** ksi``.
        - OpenSees reads the optional arguments by position, so the Tcl command
          always lists ``IntScheme TanType JacoType TolF TolR``, with their
          defaults when they are not given.
        - The material-stage actions switch it between its elastic stage
          (gravity) and its elastoplastic stage.
        - Unrecognized keyword arguments are ignored for compatibility.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        mat = model.material.nd.manzari_dafalias(
            user_name="toyoura_sand",
            G0=125.0,
            nu=0.05,
            e_init=0.8,
            Mc=1.25,
            c=0.712,
            lambda_c=0.019,
            e0=0.934,
            ksi=0.7,
            P_atm=100.0,
            m=0.01,
            h0=7.05,
            Ch=0.968,
            nb=1.1,
            A0=0.704,
            nd=3.5,
            z_max=4.0,
            cz=600.0,
            Rho=1.42,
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
            G0: Dimensionless shear modulus constant, strictly positive.
            nu: Poisson's ratio, in ``(-1, 0.5)``.
            e_init: Initial void ratio, strictly positive.
            Mc: Critical-state stress ratio in triaxial compression, strictly
                positive.
            c: Ratio of the critical-state stress ratios in extension and in
                compression, strictly positive.
            lambda_c: Critical-state line constant.
            e0: Void ratio of the critical-state line at zero pressure.
            ksi: Critical-state line exponent.
            P_atm: Atmospheric pressure, strictly positive.
            m: Opening of the yield cone, non-negative.
            h0: Plastic modulus constant.
            Ch: Plastic modulus constant.
            nb: Bounding-surface constant.
            A0: Dilatancy constant.
            nd: Dilatancy-surface constant.
            z_max: Largest value of the fabric-dilatancy tensor.
            cz: Rate of evolution of the fabric-dilatancy tensor.
            Rho: Mass density, non-negative.
            IntScheme: Optional integration scheme of the constitutive update,
                default ``1`` (modified Euler with error control); OpenSees
                also has ``0`` and ``2`` to ``9`` and ``45``.
            TanType: Optional tangent: ``0`` elastic (default), ``1``
                continuum elastoplastic, ``2`` consistent elastoplastic.
            JacoType: Optional Jacobian of the implicit update: ``0`` finite
                differences, ``1`` analytical (default).
            TolF: Optional tolerance on the yield function, strictly positive,
                default ``1e-7``.
            TolR: Optional tolerance on the residual, strictly positive,
                default ``1e-7``.

        Raises:
            ValueError: If a required Tcl argument is missing.
            ValueError: If a numeric Tcl argument cannot be converted correctly
                or is not finite.
            ValueError: If ``IntScheme``, ``TanType`` or ``JacoType`` is not an
                integer.
            ValueError: If any validated value falls outside the supported range.
        """
        super().__init__("nDMaterial", "ManzariDafalias", user_name)
        validated: Dict[str, Any] = {}

        required = [
            "G0",
            "nu",
            "e_init",
            "Mc",
            "c",
            "lambda_c",
            "e0",
            "ksi",
            "P_atm",
            "m",
            "h0",
            "Ch",
            "nb",
            "A0",
            "nd",
            "z_max",
            "cz",
            "Rho",
        ]

        for key in required:
            value = kwargs.get(key)
            if value is None:
                raise ValueError(f"ManzariDafalias requires the '{key}' parameter.")
            try:
                vf = float(value)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid value for '{key}'. It must be numeric.") from exc
            if not math.isfinite(vf):
                raise ValueError(f"'{key}' must be finite.")
            if key in ("G0", "e_init", "Mc", "c", "P_atm") and vf <= 0:
                raise ValueError(f"'{key}' must be positive.")
            if key == "nu" and not (-1 < vf < 0.5):
                raise ValueError("'nu' must be within (-1, 0.5).")
            if key in ("m", "Rho") and vf < 0:
                raise ValueError(f"'{key}' must be non-negative.")
            validated[key] = vf

        switches = {"IntScheme": 1, "TanType": 0, "JacoType": 1}
        for key, default in switches.items():
            raw = kwargs.get(key)
            if raw is None:
                raw = default
            try:
                number = float(raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"'{key}' must be an integer.") from exc
            if not number.is_integer():
                raise ValueError(f"'{key}' must be an integer.")
            validated[key] = int(number)

        tolerances = {"TolF": 1.0e-7, "TolR": 1.0e-7}
        for key, default in tolerances.items():
            raw = kwargs.get(key)
            if raw is None:
                raw = default
            try:
                vf = float(raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid value for '{key}'. It must be numeric.") from exc
            if not (math.isfinite(vf) and vf > 0):
                raise ValueError(f"'{key}' must be positive.")
            validated[key] = vf

        self.params = validated

    def to_tcl(self) -> str:
        """Flatten parameters into the OpenSees ManzariDafalias line.

        Returns:
            str: Tcl text beginning with ``nDMaterial ManzariDafalias`` followed
            by the 18 model constants and ``IntScheme TanType JacoType TolF
            TolR``.

        Raises:
            ValueError: If the material is not yet tagged by a manager.
        """
        p = self.params
        parts = [self.material_type, "ManzariDafalias", str(self._require_tag())]
        parts.extend(
            str(p[key])
            for key in (
                "G0", "nu", "e_init", "Mc", "c", "lambda_c", "e0", "ksi", "P_atm",
                "m", "h0", "Ch", "nb", "A0", "nd", "z_max", "cz", "Rho",
            )
        )
        parts.extend(str(int(p[key])) for key in ("IntScheme", "TanType", "JacoType"))
        parts.extend(str(p[key]) for key in ("TolF", "TolR"))
        return " ".join(parts) + f"; # {self.user_name}"

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        The attributes carry the Tcl argument names, the optional ones
        included: ``IntScheme``, ``TanType`` and ``JacoType`` as integers,
        every other value as a real number.

        Args:
            out: Group ``/materials/nd/<tag>`` of the model file.
        """
        p = self.params
        reals = (
            "G0", "nu", "e_init", "Mc", "c", "lambda_c", "e0", "ksi", "P_atm",
            "m", "h0", "Ch", "nb", "A0", "nd", "z_max", "cz", "Rho", "TolF", "TolR",
        )
        out.attributes(
            type="ManzariDafalias",
            IntScheme=int(p["IntScheme"]),
            TanType=int(p["TanType"]),
            JacoType=int(p["JacoType"]),
            **{key: float(p[key]) for key in reals},
        )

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


__all__ = ["ManzariDafaliasMaterial"]

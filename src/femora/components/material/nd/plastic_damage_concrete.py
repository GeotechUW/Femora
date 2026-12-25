# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Concrete that cracks and crushes (OpenSees ASDConcrete3D)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, List, Optional, Sequence

from femora.components.material.nd._concrete_laws import (
    UniaxialLaw,
    concrete_laws,
    mean_tensile_strength,
)
from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class PlasticDamageConcreteMaterial(Material):
    """Concrete that cracks, crushes, keeps permanent strains and closes its cracks.

    A plastic-damage model for the layers of reinforced concrete shells
    (``model.section.shell.layered``). Its behavior in tension and in
    compression is given either by the concrete's strength, from which Femora
    makes both laws, or by the points of the two laws.

    Tcl form:
        ``nDMaterial ASDConcrete3D <tag> <E> <nu> -Te ... -Ts ... -Td ... -Ce ... -Cs ... -Cd ... -rho <rho> -Kc <Kc> -cdf <cdf> [-autoRegularization <lch_ref>]``

    Note:
        - From the strength: tension follows the fib Model Code 2010 (fracture
          energy and bilinear crack opening), compression the curve of
          Eurocode 2 and the crushing energy of Nakamura and Higai (2001), and
          the damage Birtel and Mark (2006). These formulas hold in MPa and mm,
          so ``MPa`` and ``mm`` say what those units are in the model.
        - With ``lch_ref`` every element's laws are fitted to its own size, so
          that the energy that a crack takes does not depend on the mesh.
          Without it the laws are used as given.
        - Strains and stresses of both laws are positive numbers.

    Attributes:
        params: Validated constants keyed by ``E``, ``nu``, ``rho``, ``Kc``,
            ``cdf`` and ``lch_ref`` (``None`` when not given).
        tension: Strains, stresses and damage of the law in tension.
        compression: Strains, stresses and damage of the law in compression.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        # C30 concrete in kPa, m and t: 1 MPa is 1000 kPa and 1 mm is 0.001 m.
        concrete = model.material.nd.plastic_damage_concrete(
            user_name="C30",
            E=3.0e7,
            nu=0.2,
            rho=2.4,
            fc=3.0e4,
            MPa=1000.0,
            mm=0.001,
        )
        print(max(concrete.tension.stress))
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    def __init__(
        self,
        user_name: str = "Unnamed",
        *,
        E: float,
        nu: float,
        rho: float = 0.0,
        fc: Optional[float] = None,
        ft: Optional[float] = None,
        MPa: Optional[float] = None,
        mm: Optional[float] = None,
        tension_strain: Optional[Sequence[float]] = None,
        tension_stress: Optional[Sequence[float]] = None,
        tension_damage: Optional[Sequence[float]] = None,
        compression_strain: Optional[Sequence[float]] = None,
        compression_stress: Optional[Sequence[float]] = None,
        compression_damage: Optional[Sequence[float]] = None,
        lch_ref: Optional[float] = None,
        Kc: float = 2.0 / 3.0,
        cdf: float = 0.0,
    ) -> None:
        """Create the concrete from its strength or from the points of its laws.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            E: Young's modulus, positive.
            nu: Poisson's ratio, in ``[0, 0.5)``.
            rho: Mass density, non-negative.
            fc: Compressive strength, positive. Needs ``MPa`` and ``mm``.
            ft: Tensile strength, positive. Only with ``fc``; by default
                ``0.3 fc^(2/3)`` in MPa.
            MPa: Value of 1 MPa in the model's units, such as 1000 for kPa.
            mm: Value of 1 mm in the model's units, such as 0.001 for m.
            tension_strain: Total strains of the law in tension, growing from
                point to point. The four strain and stress lists are given
                together, instead of ``fc``.
            tension_stress: Stresses at ``tension_strain``.
            tension_damage: Damage at ``tension_strain``, 0 to 1; by default 0.
            compression_strain: Total strains of the law in compression, as
                positive numbers growing from point to point.
            compression_stress: Stresses at ``compression_strain``, as positive
                numbers.
            compression_damage: Damage at ``compression_strain``, 0 to 1; by
                default 0.
            lch_ref: Element size to which the laws' softening belongs. By
                default 100 mm with ``fc``; with laws by points ``None``, which
                uses the laws as given in every element.
            Kc: Shape of the failure surface, from 2/3 to 1.
            cdf: Part of the damage from tension that counts in compression,
                non-negative.

        Raises:
            ValueError: If the laws are given both ways or neither, if ``fc``
                comes without ``MPa`` and ``mm``, or if a value is outside its
                range.
        """
        super().__init__("nDMaterial", "PlasticDamageConcrete", user_name)
        points = (tension_strain, tension_stress, compression_strain, compression_stress)
        damages = (tension_damage, compression_damage)
        self.params = {
            "E": _number("E", E, above=0.0),
            "nu": _number("nu", nu, least=0.0, below=0.5),
            "rho": _number("rho", rho, least=0.0),
            "Kc": _number("Kc", Kc, least=2.0 / 3.0, most=1.0),
            "cdf": _number("cdf", cdf, least=0.0),
            "lch_ref": None if lch_ref is None else _number("lch_ref", lch_ref, above=0.0),
        }

        if fc is not None:
            if any(value is not None for value in points + damages):
                raise ValueError("Give either fc or the points of the laws, not both")
            if MPa is None or mm is None:
                raise ValueError(
                    "fc needs MPa and mm, the values of 1 MPa and of 1 mm in the model's units "
                    "(1000 and 0.001 for kPa and m)"
                )
            MPa = _number("MPa", MPa, above=0.0)
            mm = _number("mm", mm, above=0.0)
            strength = _number("fc", fc, above=0.0) / MPa
            tensile = mean_tensile_strength(strength) if ft is None else _number("ft", ft, above=0.0) / MPa
            if self.params["lch_ref"] is None:
                self.params["lch_ref"] = 100.0 * mm
            laws = concrete_laws(self.params["E"] / MPa, strength, tensile, self.params["lch_ref"] / mm)
            self.tension, self.compression = (
                UniaxialLaw(law.strain, [stress * MPa for stress in law.stress], law.damage) for law in laws
            )
            return

        if any(value is not None for value in (ft, MPa, mm)):
            raise ValueError("ft, MPa and mm are used with fc only")
        if any(value is None for value in points):
            raise ValueError(
                "Give fc, or tension_strain, tension_stress, compression_strain and compression_stress"
            )
        self.tension = _law("tension", tension_strain, tension_stress, tension_damage)
        self.compression = _law("compression", compression_strain, compression_stress, compression_damage)

    def to_tcl(self) -> str:
        """Render the material as an OpenSees ``ASDConcrete3D`` command.

        Returns:
            str: Tcl command with both laws by points.

        Raises:
            ValueError: If the material is not yet tagged by a manager.
        """
        p = self.params
        parts = ["nDMaterial", "ASDConcrete3D", self._require_tag(), p["E"], p["nu"]]
        for option, values in (
            ("-Te", self.tension.strain),
            ("-Ts", self.tension.stress),
            ("-Td", self.tension.damage),
            ("-Ce", self.compression.strain),
            ("-Cs", self.compression.stress),
            ("-Cd", self.compression.damage),
        ):
            parts.extend([option, *values])
        parts.extend(["-rho", p["rho"], "-Kc", p["Kc"], "-cdf", p["cdf"]])
        if p["lch_ref"] is not None:
            parts.extend(["-autoRegularization", p["lch_ref"]])
        return " ".join(str(part) for part in parts) + f"; # {self.user_name}"

    def export(self, out: ModelFileGroup) -> None:
        """Write this material into its group of the model file.

        Args:
            out: Group ``/materials/nd/<tag>`` of the model file.
        """
        out.attributes(type="PlasticDamageConcrete", **self.params)
        for side, law in (("tension", self.tension), ("compression", self.compression)):
            out.dataset(f"{side}_strain", law.strain, "float64")
            out.dataset(f"{side}_stress", law.stress, "float64")
            out.dataset(f"{side}_damage", law.damage, "float64")


def _number(
    name: str,
    value: float,
    *,
    above: Optional[float] = None,
    least: Optional[float] = None,
    most: Optional[float] = None,
    below: Optional[float] = None,
) -> float:
    """Return a finite number within its range.

    Args:
        name: Parameter name for the error message.
        value: Value to convert.
        above: Exclusive lower bound.
        least: Inclusive lower bound.
        most: Inclusive upper bound.
        below: Exclusive upper bound.

    Returns:
        float: The converted value.

    Raises:
        ValueError: If the value is not a finite number or is out of range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{name}' must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"'{name}' must be finite")
    for limit, inside, text in (
        (above, lambda x: number > x, "greater than"),
        (least, lambda x: number >= x, "at least"),
        (most, lambda x: number <= x, "at most"),
        (below, lambda x: number < x, "less than"),
    ):
        if limit is not None and not inside(limit):
            raise ValueError(f"'{name}' must be {text} {limit:g}")
    return number


def _law(
    side: str,
    strain: Sequence[float],
    stress: Sequence[float],
    damage: Optional[Sequence[float]],
) -> UniaxialLaw:
    """Return a law given by points, checked.

    Args:
        side: ``"tension"`` or ``"compression"``, for the error messages.
        strain: Total strains.
        stress: Stresses at the strains.
        damage: Damage at the strains, or ``None`` for none.

    Returns:
        UniaxialLaw: The points as floats.

    Raises:
        ValueError: If the lists differ in length or have more than 15 points,
            or if a value is out of range.
    """
    count = len(strain)
    lists: List[List[float]] = []
    for name, values, most in (
        ("strain", strain, None),
        ("stress", stress, None),
        ("damage", [0.0] * count if damage is None else damage, 1.0),
    ):
        if len(values) != count:
            raise ValueError(f"{side}_strain and {side}_{name} must have the same number of points")
        lists.append([_number(f"{side}_{name}", value, least=0.0, most=most) for value in values])
    if not 1 <= count <= 15:
        raise ValueError(f"The law in {side} needs 1 to 15 points, not {count}")
    if any(b <= a for a, b in zip(lists[0], lists[0][1:])):
        raise ValueError(f"{side}_strain must grow from point to point")
    if not any(e > 0.0 and s > 0.0 for e, s in zip(lists[0], lists[1])):
        raise ValueError(f"The law in {side} needs a point with a positive strain and stress")
    return UniaxialLaw(*lists)


__all__ = ["PlasticDamageConcreteMaterial"]

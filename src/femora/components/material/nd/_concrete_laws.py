# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Uniaxial laws of plain concrete from its strength."""

from __future__ import annotations

from typing import List, NamedTuple, Tuple


class UniaxialLaw(NamedTuple):
    """Points of a uniaxial law: total strains, stresses and damage.

    Attributes:
        strain: Total strains, growing from point to point.
        stress: Stresses at the strains.
        damage: Damage at the strains, from 0 (none) to 1 (no stiffness left).
    """

    strain: List[float]
    stress: List[float]
    damage: List[float]


# Permanent part of the inelastic strain in tension and in compression (Birtel and Mark, 2006).
_PERMANENT_TENSION = 0.1
_PERMANENT_COMPRESSION = 0.7


def mean_tensile_strength(fc: float) -> float:
    """Return the mean tensile strength of concrete (fib Model Code 2010).

    Args:
        fc: Compressive strength in MPa.

    Returns:
        float: ``0.3 fc^(2/3)`` in MPa.
    """
    return 0.3 * fc ** (2.0 / 3.0)


def concrete_laws(
    E: float, fc: float, ft: float, lch_ref: float
) -> Tuple[UniaxialLaw, UniaxialLaw]:
    """Return the laws in tension and in compression of plain concrete.

    Tension is elastic up to the strength; then a crack opens with the
    bilinear law of the fib Model Code 2010, whose area is the fracture energy
    ``0.073 fc^0.18`` N/mm. Compression is elastic up to 0.4 of the strength
    and follows the curve of Eurocode 2 up to the strength; then it softens on
    a straight line to a tenth of the strength, with the crushing energy
    ``8.8 sqrt(fc)`` N/mm of Nakamura and Higai (2001) under the full line.
    The part of the inelastic strain that stays after unloading is 0.1 in
    tension and 0.7 in compression (Birtel and Mark, 2006), which gives the
    damage.

    Args:
        E: Young's modulus in MPa.
        fc: Compressive strength in MPa, positive.
        ft: Tensile strength in MPa, positive.
        lch_ref: Element size in mm to which the softening strains belong.

    Returns:
        tuple[UniaxialLaw, UniaxialLaw]: Laws in tension and in compression,
        with positive strains and stresses in MPa.

    Raises:
        ValueError: If the modulus is too low for the strength, or if
            ``lch_ref`` is too large for the energies.
    """
    opening = 0.073 * fc**0.18 / ft
    ends = [(1.0, 0.0), (0.6, 0.5 * opening), (0.2, opening), (0.1, 3.0 * opening), (1.0e-3, 5.0 * opening)]
    strain, stress = [0.0], [0.0]
    for part, width in ends:
        strain.append(part * ft / E + width / lch_ref)
        stress.append(part * ft)
    strain.append(2.0 * strain[-1])
    stress.append(stress[-1])
    tension = _with_damage(E, strain, stress, _PERMANENT_TENSION)

    peak = 0.7e-3 * fc**0.31
    k = E * peak / fc
    if k <= 1.0:
        raise ValueError(f"E is too low for concrete with a strength of {fc:g} MPa")
    strain, stress = [0.0, 0.4 * fc / E], [0.0, 0.4 * fc]
    start = strain[-1] / peak
    for i in range(1, 9):
        eta = start + (1.0 - start) * i / 8
        strain.append(eta * peak)
        stress.append(fc * (k * eta - eta * eta) / (1.0 + (k - 2.0) * eta))
    crushing = 2.0 * 8.8 * fc**0.5 / fc
    inelastic = peak - fc / E
    for part in (0.55, 0.1):
        strain.append(part * fc / E + inelastic + (1.0 - part) * crushing / lch_ref)
        stress.append(part * fc)
    strain.append(2.0 * strain[-1])
    stress.append(stress[-1])
    compression = _with_damage(E, strain, stress, _PERMANENT_COMPRESSION)

    for law in (tension, compression):
        if any(b <= a for a, b in zip(law.strain, law.strain[1:])):
            raise ValueError(f"lch_ref ({lch_ref:g} mm) is too large for the energies of this concrete")
    return tension, compression


def _with_damage(E: float, strain: List[float], stress: List[float], permanent: float) -> UniaxialLaw:
    """Add the damage that leaves a given part of the inelastic strain.

    Unloading from a point goes on a straight line to its permanent strain;
    the damage is the part of the elastic stiffness that this line has lost.

    Args:
        E: Young's modulus.
        strain: Total strains, from 0.
        stress: Stresses at the strains.
        permanent: Part of the inelastic strain that is permanent.

    Returns:
        UniaxialLaw: The points with their damage, which never decreases.
    """
    damage = [0.0]
    for e, s in zip(strain[1:], stress[1:]):
        lost = 1.0 - s / (E * (e - permanent * (e - s / E)))
        damage.append(max(damage[-1], lost, 0.0))
    return UniaxialLaw(strain, stress, damage)

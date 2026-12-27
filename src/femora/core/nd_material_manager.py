# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from femora.core.material_base import Material
    from femora.core.material_manager import MaterialManager

from femora.components.material.nd import (
    DruckerPragerMaterial,
    ElasticIsotropicMaterial,
    J2CyclicBoundingSurfaceMaterial,
    ManzariDafaliasMaterial,
    PlasticDamageConcreteMaterial,
    PlasticSteelMaterial,
    PressureDependMultiYield02Material,
    PressureDependMultiYield03Material,
    PressureDependMultiYieldMaterial,
    PressureIndependMultiYieldMaterial,
    SmearedRebarMaterial,
)


class NDMaterialManager:
    """Create multidimensional materials through ``model.material.nd``.

    Factories construct a concrete material and register it with the parent
    MaterialManager, assigning its tag and enforcing a unique user name.
    Use a consistent stress/density unit system; no unit conversion is applied.
    Component pages describe constitutive parameters and assumptions.

    Example:
        ```python
        from femora import Model

        model = Model()
        soil = model.material.nd.elastic_isotropic(
            user_name="soil", E=108000.0, nu=1.0 / 3.0, rho=1.8,
        )
        assert model.material.get_by_name("soil") is soil
        ```

    Note:
        ``name`` is an explicit compatibility alias for ``user_name``. A supplied
        non-None ``name`` takes precedence; prefer one spelling per call.
        Distinct materials should have distinct names, including when using
        defaults. Registration and constructor validation can raise errors.
    """

    __doc_controls__ = {
        "summary": True,
        "members": [
            "elastic_isotropic",
            "j2_cyclic_bounding_surface",
            "drucker_prager",
            "pressure_depend_multi_yield",
            "pressure_depend_multi_yield02",
            "pressure_depend_multi_yield03",
            "pressure_independ_multi_yield",
            "manzari_dafalias",
            "plastic_damage_concrete",
            "smeared_rebar",
            "plastic_steel",
        ],
    }

    def __init__(self, manager: "MaterialManager") -> None:
        self._manager = manager

    @staticmethod
    def _normalize_user_name(kwargs):
        if "name" in kwargs:
            if "user_name" in kwargs:
                raise TypeError("Use only one of 'name' or 'user_name'")
            kwargs["user_name"] = kwargs.pop("name")
        return kwargs

    def elastic_isotropic(
        self,
        user_name: str = "Unnamed",
        E: float = 1.0,
        nu: float = 0.3,
        rho: float = 0.0,
        *,
        name: str | None = None,
    ) -> ElasticIsotropicMaterial:
        """Create an elastic isotropic material with validated parameters.

        Args:
            user_name: Label included in the emitted Tcl comment and stored by
                the owning material manager.
            E: Young's modulus. Must be a positive numeric value.
            nu: Poisson's ratio. Must be numeric and in the range ``[0, 0.5)``.
            rho: Mass density. Must be a non-negative numeric value.

        Raises:
            ValueError: If ``E`` or ``nu`` is missing, if any numeric parameter
                cannot be converted to ``float``, if ``E`` is not positive, if
                ``nu`` is outside ``[0, 0.5)``, or if ``rho`` is negative.

        Returns:
            material (ElasticIsotropicMaterial): Registered material with a model-local tag.

        Note:
            The keyword-only name alias overrides user_name when non-None.
            Unknown keywords are rejected; component validation remains authoritative.
        """
        material = ElasticIsotropicMaterial(
            user_name=user_name if name is None else name, E=E, nu=nu, rho=rho
        )
        self._manager.add(material)
        return material

    def j2_cyclic_bounding_surface(
        self,
        user_name: str = "Unnamed",
        *,
        G: float | None = None,
        K: float | None = None,
        Su: float | None = None,
        Den: float | None = None,
        h: float | None = None,
        m: float | None = None,
        h0: float | None = None,
        chi: float | None = None,
        beta: float = 0.5,
        name: str | None = None,
    ) -> J2CyclicBoundingSurfaceMaterial:
        """Create a J2 cyclic bounding surface material with validated parameters.

        Args:
            user_name: Instance label appended to Tcl and stored by the owning manager.
            G: Shear modulus, strictly positive.
            K: Bulk modulus, strictly positive.
            Su: Undrained shear strength, strictly positive.
            Den: Mass density for inertia or body-force coupling, ``>= 0``.
            h: Hardening parameter controlling plastic modulus evolution.
            m: Hardening exponent shaping the nonlinear hardening curve.
            h0: Initial or reference hardening level.
            chi: Viscous damping coefficient used by the OpenSees model.
            beta: Implicit-explicit blending weight on ``[0, 1]``.

        Raises:
            ValueError: If any mandatory parameter is missing.
            ValueError: If a numeric parameter cannot be converted to ``float``.
            ValueError: If ``G``, ``K``, or ``Su`` is not positive, if ``Den``
                is negative, or if ``beta`` falls outside ``[0, 1]``.

        Returns:
            material (J2CyclicBoundingSurfaceMaterial): Registered material with a model-local tag.

        Note:
            The keyword-only name alias overrides user_name when non-None.
            Unknown keywords are rejected; component validation remains authoritative.
        """
        material = J2CyclicBoundingSurfaceMaterial(
            user_name=user_name if name is None else name,
            G=G,
            K=K,
            Su=Su,
            Den=Den,
            h=h,
            m=m,
            h0=h0,
            chi=chi,
            beta=beta,
        )
        self._manager.add(material)
        return material

    def drucker_prager(
        self,
        user_name: str = "Unnamed",
        *,
        k: float | None = None,
        G: float | None = None,
        sigmaY: float | None = None,
        rho: float | None = None,
        rhoBar: float | None = None,
        Kinf: float | None = None,
        Ko: float | None = None,
        delta1: float | None = None,
        delta2: float | None = None,
        H: float | None = None,
        theta: float | None = None,
        density: float | None = None,
        atmPressure: float | None = None,
        name: str | None = None,
    ) -> DruckerPragerMaterial:
        """Create a Drucker-Prager material object with validated inputs.

        Args:
            user_name: Stored in Tcl suffix comments and enforced unique among
                managed materials.
            k: Bulk modulus analogue in the Tcl command, strictly greater than
                zero.
            G: Shear modulus analogue in the Tcl command, strictly greater than
                zero.
            sigmaY: Initial yield intercept, strictly positive.
            rho: Cohesion-like Drucker-Prager strength parameter, strictly
                positive.
            rhoBar: Optional cap on dilatancy evolution. Defaults to ``rho`` and
                must satisfy ``0 <= rhoBar <= rho``.
            Kinf: Optional long-run isotropic strengthening magnitude, ``>= 0``.
            Ko: Additional isotropic evolution parameter, ``>= 0``.
            delta1: Isotropic modulus expansion coefficient, ``>= 0``.
            delta2: Softening or decay coefficient, ``>= 0``.
            H: Combined hardening modulus, ``>= 0``.
            theta: Blend in ``[0, 1]`` between isotropic and kinematic mechanisms.
            density: Optional mass density, ``>= 0``.
            atmPressure: Reference pressure for modulus updates, ``>= 0``.

        Raises:
            ValueError: If a required parameter is missing.
            ValueError: If a numeric value cannot be converted to ``float``.
            ValueError: If any validated value falls outside the supported interval.

        Returns:
            material (DruckerPragerMaterial): Registered material with a model-local tag.

        Note:
            The keyword-only name alias overrides user_name when non-None.
            Unknown keywords are rejected; component validation remains authoritative.
        """
        material = DruckerPragerMaterial(
            user_name=user_name if name is None else name,
            k=k,
            G=G,
            sigmaY=sigmaY,
            rho=rho,
            rhoBar=rhoBar,
            Kinf=Kinf,
            Ko=Ko,
            delta1=delta1,
            delta2=delta2,
            H=H,
            theta=theta,
            density=density,
            atmPressure=atmPressure,
        )
        self._manager.add(material)
        return material

    def pressure_depend_multi_yield(
        self,
        user_name: str = "Unnamed",
        *,
        nd: int,
        rho: float,
        refShearModul: float,
        refBulkModul: float,
        frictionAng: float,
        peakShearStra: float,
        refPress: float,
        pressDependCoe: float,
        PTAng: float,
        contrac: float,
        dilat1: float,
        dilat2: float,
        liquefac1: float,
        liquefac2: float,
        liquefac3: float,
        e: float = 0.6,
        cs1: float = 0.9,
        cs2: float = 0.02,
        cs3: float = 0.7,
        pa: float = 101.0,
        c: float = 0.3,
        noYieldSurf: int = 20,
        pairs: list[float] | list[tuple[float, float]] | None = None,
        name: str | None = None,
    ) -> PressureDependMultiYieldMaterial:
        """Construct the material from keyword arguments matching OpenSees naming.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            nd: Spatial dimension flag, either ``2`` or ``3``.
            rho: Saturated mass density, strictly positive in model units.
            refShearModul: Reference low-strain shear modulus at ``refPress``.
            refBulkModul: Reference bulk modulus at ``refPress``.
            frictionAng: Peak friction angle in degrees.
            peakShearStra: Octahedral shear strain at peak strength, strictly positive.
            refPress: Reference mean effective stress, strictly positive.
            pressDependCoe: Non-negative confinement dependence coefficient.
            PTAng: Phase-transformation angle in degrees.
            contrac: Contractive plasticity parameter.
            dilat1: First dilatancy parameter.
            dilat2: Second dilatancy parameter.
            liquefac1: Liquefaction parameter 1.
            liquefac2: Liquefaction parameter 2.
            liquefac3: Liquefaction parameter 3.
            noYieldSurf: Surface count or negative custom-backbone selector.
            pairs: Custom backbone data required when ``noYieldSurf < 0``.
            e: Optional void ratio, default ``0.6``.
            cs1: Optional critical-state coefficient, default ``0.9``.
            cs2: Optional critical-state coefficient, default ``0.02``.
            cs3: Optional critical-state coefficient, default ``0.7``.
            pa: Optional atmospheric or reference pressure, default ``101.0``.
            c: Optional cohesion-like intercept, default ``0.3``.

        Raises:
            ValueError: If a supplied parameter fails component validation.
            ValueError: If a numeric Tcl argument cannot be converted correctly.
            ValueError: If any validated value falls outside the supported range.

        Returns:
            material (PressureDependMultiYieldMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = PressureDependMultiYieldMaterial(
            user_name=user_name if name is None else name,
            nd=nd,
            rho=rho,
            refShearModul=refShearModul,
            refBulkModul=refBulkModul,
            frictionAng=frictionAng,
            peakShearStra=peakShearStra,
            refPress=refPress,
            pressDependCoe=pressDependCoe,
            PTAng=PTAng,
            contrac=contrac,
            dilat1=dilat1,
            dilat2=dilat2,
            liquefac1=liquefac1,
            liquefac2=liquefac2,
            liquefac3=liquefac3,
            e=e,
            cs1=cs1,
            cs2=cs2,
            cs3=cs3,
            pa=pa,
            c=c,
            noYieldSurf=noYieldSurf,
            pairs=pairs,
        )
        self._manager.add(material)
        return material

    def pressure_depend_multi_yield02(
        self,
        user_name: str = "Unnamed",
        *,
        nd: int,
        rho: float,
        refShearModul: float,
        refBulkModul: float,
        frictionAng: float,
        peakShearStra: float,
        refPress: float,
        pressDependCoe: float,
        PTAng: float,
        contrac1: float,
        contrac3: float,
        dilat1: float,
        dilat3: float,
        noYieldSurf: int = 20,
        pairs: list[float] | list[tuple[float, float]] | None = None,
        contrac2: float = 5.0,
        dilat2: float = 3.0,
        liquefac1: float = 1.0,
        liquefac2: float = 0.0,
        e: float = 0.6,
        cs1: float = 0.9,
        cs2: float = 0.02,
        cs3: float = 0.7,
        pa: float = 101.0,
        c: float = 0.1,
        name: str | None = None,
    ) -> PressureDependMultiYield02Material:
        """Create a PressureDependMultiYield02 sand material with validated parameters.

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
                non-zero and less than ``40`` in magnitude.
            pairs: Custom backbone data required when ``noYieldSurf < 0``.
            contrac2: Dependence of the contraction on the dilation history.
            dilat2: Dependence of the dilation on the contraction history.
            liquefac1: Damage parameter of the permanent shear strain
                accumulated with the dilation history.
            liquefac2: Damage parameter of the permanent shear strain
                accumulated with the load reversals.
            e: Initial void ratio, non-negative.
            cs1: Critical-state coefficient, non-negative.
            cs2: Critical-state coefficient, non-negative.
            cs3: Critical-state coefficient, non-negative.
            pa: Atmospheric pressure, strictly positive.
            c: Cohesion, non-negative.

        Raises:
            ValueError: If a supplied parameter fails component validation.
            ValueError: If a numeric value cannot be converted correctly or is
                not finite.
            ValueError: If any validated value falls outside the supported range.
            ValueError: If ``pairs`` is malformed or invalid when required.

        Returns:
            material (PressureDependMultiYield02Material): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = PressureDependMultiYield02Material(
            user_name=user_name if name is None else name,
            nd=nd,
            rho=rho,
            refShearModul=refShearModul,
            refBulkModul=refBulkModul,
            frictionAng=frictionAng,
            peakShearStra=peakShearStra,
            refPress=refPress,
            pressDependCoe=pressDependCoe,
            PTAng=PTAng,
            contrac1=contrac1,
            contrac3=contrac3,
            dilat1=dilat1,
            dilat3=dilat3,
            noYieldSurf=noYieldSurf,
            pairs=pairs,
            contrac2=contrac2,
            dilat2=dilat2,
            liquefac1=liquefac1,
            liquefac2=liquefac2,
            e=e,
            cs1=cs1,
            cs2=cs2,
            cs3=cs3,
            pa=pa,
            c=c,
        )
        self._manager.add(material)
        return material

    def pressure_depend_multi_yield03(
        self,
        user_name: str = "Unnamed",
        *,
        nd: int,
        rho: float,
        refShearModul: float,
        refBulkModul: float,
        frictionAng: float,
        peakShearStra: float,
        refPress: float,
        pressDependCoe: float,
        PTAng: float,
        mType: int,
        ca: float,
        cb: float,
        cc: float,
        cd: float,
        ce: float,
        da: float,
        db: float,
        dc: float,
        noYieldSurf: int = 20,
        pairs: list[float] | list[tuple[float, float]] | None = None,
        liquefac1: float = 1.0,
        liquefac2: float = 0.0,
        pa: float = 101.0,
        c: float = 1.73,
        name: str | None = None,
    ) -> PressureDependMultiYield03Material:
        """Create a PressureDependMultiYield03 sand material with validated parameters.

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
                non-zero and less than ``40`` in magnitude.
            pairs: Custom backbone data required when ``noYieldSurf < 0``.
            liquefac1: Damage parameter of the permanent shear strain
                accumulated with the dilation history.
            liquefac2: Damage parameter of the permanent shear strain
                accumulated with the load reversals.
            pa: Atmospheric pressure, strictly positive.
            c: Cohesion, non-negative.

        Raises:
            ValueError: If a supplied parameter fails component validation.
            ValueError: If a numeric value cannot be converted correctly or is
                not finite.
            ValueError: If any validated value falls outside the supported range.
            ValueError: If ``pairs`` is malformed or invalid when required.

        Returns:
            material (PressureDependMultiYield03Material): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = PressureDependMultiYield03Material(
            user_name=user_name if name is None else name,
            nd=nd,
            rho=rho,
            refShearModul=refShearModul,
            refBulkModul=refBulkModul,
            frictionAng=frictionAng,
            peakShearStra=peakShearStra,
            refPress=refPress,
            pressDependCoe=pressDependCoe,
            PTAng=PTAng,
            mType=mType,
            ca=ca,
            cb=cb,
            cc=cc,
            cd=cd,
            ce=ce,
            da=da,
            db=db,
            dc=dc,
            noYieldSurf=noYieldSurf,
            pairs=pairs,
            liquefac1=liquefac1,
            liquefac2=liquefac2,
            pa=pa,
            c=c,
        )
        self._manager.add(material)
        return material

    def pressure_independ_multi_yield(
        self,
        user_name: str = "Unnamed",
        *,
        nd: int,
        rho: float,
        refShearModul: float,
        refBulkModul: float,
        cohesi: float,
        peakShearStra: float,
        frictionAng: float = 0.0,
        refPress: float = 100.0,
        pressDependCoe: float = 0.0,
        noYieldSurf: int = 20,
        pairs: list[float] | list[tuple[float, float]] | None = None,
        name: str | None = None,
    ) -> PressureIndependMultiYieldMaterial:
        """Validate soil keyword arguments before storing them for Tcl export.

        Args:
            user_name: Comment annotation and manager registry key.
            nd: ``2`` or ``3`` dimensional analysis flag.
            rho: Saturated density, strictly positive.
            refShearModul: Reference small-strain shear modulus, strictly positive.
            refBulkModul: Reference bulk modulus, strictly positive.
            cohesi: Apparent cohesion intercept, non-negative.
            peakShearStra: Octahedral shear strain marker for peak strength.
            frictionAng: Friction angle in degrees. Defaults to ``0`` when omitted.
            refPress: Positive reference mean stress. Defaults to ``100``.
            pressDependCoe: Non-negative confinement scaling coefficient.
            noYieldSurf: Surface count or negative backbone selector.
            pairs: Mandatory custom backbone list when ``noYieldSurf < 0``.

        Raises:
            ValueError: If a supplied parameter fails component validation.
            ValueError: If a numeric value cannot be converted correctly.
            ValueError: If any validated value falls outside the supported range.
            ValueError: If ``pairs`` is malformed or invalid when required.

        Returns:
            material (PressureIndependMultiYieldMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = PressureIndependMultiYieldMaterial(
            user_name=user_name if name is None else name,
            nd=nd,
            rho=rho,
            refShearModul=refShearModul,
            refBulkModul=refBulkModul,
            cohesi=cohesi,
            peakShearStra=peakShearStra,
            frictionAng=frictionAng,
            refPress=refPress,
            pressDependCoe=pressDependCoe,
            noYieldSurf=noYieldSurf,
            pairs=pairs,
        )
        self._manager.add(material)
        return material

    def manzari_dafalias(
        self,
        user_name: str = "Unnamed",
        *,
        G0: float,
        nu: float,
        e_init: float,
        Mc: float,
        c: float,
        lambda_c: float,
        e0: float,
        ksi: float,
        P_atm: float,
        m: float,
        h0: float,
        Ch: float,
        nb: float,
        A0: float,
        nd: float,
        z_max: float,
        cz: float,
        Rho: float,
        IntScheme: int = 1,
        TanType: int = 0,
        JacoType: int = 1,
        TolF: float = 1.0e-7,
        TolR: float = 1.0e-7,
        name: str | None = None,
    ) -> ManzariDafaliasMaterial:
        """Create a ManzariDafalias sand material with validated parameters.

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
            IntScheme: Integration scheme of the constitutive update, ``1``
                for modified Euler with error control.
            TanType: Tangent: ``0`` elastic, ``1`` continuum elastoplastic,
                ``2`` consistent elastoplastic.
            JacoType: Jacobian of the implicit update: ``0`` finite
                differences, ``1`` analytical.
            TolF: Tolerance on the yield function, strictly positive.
            TolR: Tolerance on the residual, strictly positive.

        Raises:
            ValueError: If a supplied parameter fails component validation.
            ValueError: If a numeric value cannot be converted correctly or is
                not finite.
            ValueError: If any validated value falls outside the supported range.

        Returns:
            material (ManzariDafaliasMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = ManzariDafaliasMaterial(
            user_name=user_name if name is None else name,
            G0=G0,
            nu=nu,
            e_init=e_init,
            Mc=Mc,
            c=c,
            lambda_c=lambda_c,
            e0=e0,
            ksi=ksi,
            P_atm=P_atm,
            m=m,
            h0=h0,
            Ch=Ch,
            nb=nb,
            A0=A0,
            nd=nd,
            z_max=z_max,
            cz=cz,
            Rho=Rho,
            IntScheme=IntScheme,
            TanType=TanType,
            JacoType=JacoType,
            TolF=TolF,
            TolR=TolR,
        )
        self._manager.add(material)
        return material

    def plastic_damage_concrete(
        self,
        user_name: str = "Unnamed",
        *,
        E: float,
        nu: float,
        rho: float = 0.0,
        fc: float | None = None,
        ft: float | None = None,
        MPa: float | None = None,
        mm: float | None = None,
        tension_strain: Sequence[float] | None = None,
        tension_stress: Sequence[float] | None = None,
        tension_damage: Sequence[float] | None = None,
        compression_strain: Sequence[float] | None = None,
        compression_stress: Sequence[float] | None = None,
        compression_damage: Sequence[float] | None = None,
        lch_ref: float | None = None,
        Kc: float = 2.0 / 3.0,
        cdf: float = 0.0,
        name: str | None = None,
    ) -> PlasticDamageConcreteMaterial:
        """Create concrete that cracks and crushes, for layered shell sections.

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

        Returns:
            material (PlasticDamageConcreteMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        material = PlasticDamageConcreteMaterial(
            user_name=user_name if name is None else name,
            E=E,
            nu=nu,
            rho=rho,
            fc=fc,
            ft=ft,
            MPa=MPa,
            mm=mm,
            tension_strain=tension_strain,
            tension_stress=tension_stress,
            tension_damage=tension_damage,
            compression_strain=compression_strain,
            compression_stress=compression_stress,
            compression_damage=compression_damage,
            lch_ref=lch_ref,
            Kc=Kc,
            cdf=cdf,
        )
        self._manager.add(material)
        return material

    def smeared_rebar(
        self,
        user_name: str = "Unnamed",
        *,
        material: Material,
        angle: float,
        rho: float = 0.0,
        name: str | None = None,
    ) -> SmearedRebarMaterial:
        """Create a layer of parallel reinforcing bars for layered shell sections.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            material: Managed uniaxial material of the bars, created before
                this material.
            angle: Direction of the bars in degrees from the section's x axis.
            rho: Mass density of the bars, non-negative.

        Raises:
            ValueError: If ``material`` is not a uniaxial material, if a value
                is not finite, or if ``rho`` is negative.

        Returns:
            material (SmearedRebarMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        bars = SmearedRebarMaterial(
            user_name=user_name if name is None else name,
            material=material,
            angle=angle,
            rho=rho,
        )
        self._manager.add(bars)
        return bars

    def plastic_steel(
        self,
        user_name: str = "Unnamed",
        *,
        E: float,
        nu: float,
        fy: float,
        Hiso: float = 0.0,
        Hkin: float = 0.0,
        rho: float = 0.0,
        name: str | None = None,
    ) -> PlasticSteelMaterial:
        """Create a yielding steel for the plates of layered shell sections.

        Args:
            user_name: Label placed in the trailing Tcl comment once managed.
            E: Young's modulus, positive.
            nu: Poisson's ratio, from 0 to below 0.5.
            fy: Yield stress in simple tension, positive.
            Hiso: Isotropic hardening modulus, non-negative.
            Hkin: Kinematic hardening modulus, non-negative.
            rho: Mass density, non-negative.

        Raises:
            ValueError: If a value is not a finite number or lies outside its
                range.

        Returns:
            material (PlasticSteelMaterial): Registered material with a model-local tag.

        Note:
            name overrides user_name when non-None. Missing required keywords and
            unknown keywords raise TypeError at this factory boundary.
        """
        steel = PlasticSteelMaterial(
            user_name=user_name if name is None else name,
            E=E,
            nu=nu,
            fy=fy,
            Hiso=Hiso,
            Hkin=Hkin,
            rho=rho,
        )
        self._manager.add(steel)
        return steel


__all__ = ["NDMaterialManager"]

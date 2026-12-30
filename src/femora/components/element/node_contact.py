# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

import math
from typing import TYPE_CHECKING, List, Sequence

import numpy as np

from femora.core.element_base import Element

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class NodeContactElement(Element):
    """A gap or a stop between two nodes, with friction.

    The two nodes move freely until the gap between them closes. Then they
    push on each other, and slide along each other only when the force across
    the contact passes ``mu`` times the pressure. They part again when nothing
    presses them together. Typical uses are expansion joints and pounding
    decks, stops of a sliding bearing, and a footing on a rigid floor.

    The contact has no stiffness to choose. Each step of an explicit analysis
    finds the forces that keep the nodes from overlapping, so the contact does
    not make the time step smaller.

    Note:
        - It runs in ``gravity`` stages, in ``static`` stages with
          ``solution="relaxation"`` and in explicit ``dynamic`` stages.
          Implicit stages stop with a message.
        - The contact direction stays that of the undeformed model, so the
          sliding should be small against the parts in contact.
        - An impact takes a little energy out of the motion. The run's summary
          reports it.
        - OpenSees has no such element: ``model.export_to_tcl()`` refuses it.

    Tip:
        Nodes at one place merge when parts are assembled with merged points.
        Draw touching nodes a small distance apart and give ``gap=0.0``.

    Attributes:
        mu: Friction coefficient.
        normal: Contact direction, or ``None`` for the direction of the line.
        gap: How far the nodes can close before they touch, or ``None`` for
            their distance along the contact direction.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        # Two decks 5 cm apart collide when they close the joint.
        joint = model.element.special.node_contact(ndof=6, mu=0.4)
        model.meshpart.line.single_line(
            user_name="joint", element=joint,
            x0=20.0, y0=0.0, z0=6.0, x1=20.05, y1=0.0, z1=6.0, number_of_lines=1,
        )
        print(joint.mu)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    def __init__(
        self,
        ndof: int,
        mu: float = 0.0,
        *,
        normal: Sequence[float] | None = None,
        gap: float | None = None,
        **kwargs,
    ):
        """Create a contact from its friction, direction and gap.

        Args:
            ndof: Number of DOFs per node. Must be 3, 4 or 6. The contact acts
                on the first three.
            mu: Friction coefficient.
            normal: Contact direction ``[x, y, z]``, from node i to node j. If
                None, the direction of the line between them.
            gap: How far the nodes can close along the contact direction
                before they touch. If None, their distance along it.
            **kwargs: Additional element parameters stored on the base element.

        Raises:
            ValueError: If ``ndof`` is not 3, 4 or 6, if ``mu`` or ``gap`` is
                negative or not finite, or if ``normal`` is not three finite
                numbers that differ from zero.
        """
        if ndof not in (3, 4, 6):
            raise ValueError(f"NodeContactElement requires 3, 4 or 6 DOFs, but got {ndof}")
        self.mu = float(mu)
        self.gap = None if gap is None else float(gap)
        for name, value in (("mu", self.mu), ("gap", self.gap)):
            if value is not None and not (math.isfinite(value) and value >= 0.0):
                raise ValueError(f"{name} must be a non-negative finite number")
        self.normal = None if normal is None else [float(component) for component in normal]
        if self.normal is not None and not (
            len(self.normal) == 3 and all(map(math.isfinite, self.normal)) and math.hypot(*self.normal) > 1.0e-12
        ):
            raise ValueError("normal must be three finite numbers, not all zero")

        super().__init__("NodeContact", ndof, material=None, **kwargs)

    def normals(self, ends: np.ndarray) -> np.ndarray:
        """Return the contact direction of each element.

        Args:
            ends: Coordinates of nodes i and j of every element, of shape
                ``[M, 2, 3]``.

        Returns:
            Directions from node i to node j, of shape ``[M, 3]``.
        """
        ends = np.asarray(ends, dtype=float)
        if self.normal is not None:
            return np.tile(self.normal, (len(ends), 1))
        return ends[:, 1] - ends[:, 0]

    def to_tcl(self, tag: int, nodes: List[int]) -> str:
        """Refuse the OpenSees export, which has no form for this element.

        Args:
            tag: Assigned element tag.
            nodes: Two node tags ``[iNode, jNode]``.

        Raises:
            NotImplementedError: Always: run the model with ``model.run()`` or
                export it with ``model.export()``.
        """
        raise NotImplementedError(
            "NodeContactElement has no OpenSees form: run the model with model.run() or export it with model.export()"
        )

    def export(self, out: ModelFileGroup) -> None:
        """Write this element definition into its group of a FemoraX model file.

        The exporter adds each element's contact direction
        ([normals][femora.components.element.node_contact.NodeContactElement.normals])
        and, when ``gap`` is given, its gap.

        Args:
            out: Group ``/elements/<index>`` of the model file.
        """
        out.needs(1, 27)
        out.attributes(type="NodeContact", mu=self.mu)


__all__ = ["NodeContactElement"]

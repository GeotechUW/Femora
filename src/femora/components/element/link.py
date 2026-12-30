# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

from __future__ import annotations

import math
from typing import TYPE_CHECKING, List, Mapping, Sequence

from femora.core.element_base import Element
from femora.core.material_base import Material

if TYPE_CHECKING:
    from femora.io.model_file import ModelFileGroup


class LinkElement(Element):
    """Springs between two nodes: dampers, sliding bearings and ties.

    Each spring acts in one local direction and follows a uniaxial material in
    force and displacement, or in moment and rotation. Directions without a
    spring are free. Typical laws are ``elastic_pp`` for friction that slips at
    a constant force, ``steel01`` and ``steel02`` for steel that yields, and
    ``elastic`` for a bearing's vertical stiffness.

    The local axes are given, not taken from the nodes: ``local_x`` is the
    local x axis, and ``local_y`` gives the plane of x and y.

    Tcl form:
        ``element twoNodeLink <tag> <iNode> <jNode> -mat <matTags> -dir <dirs> <-shearDist s s> -orient x1 x2 x3 y1 y2 y3``

    Note:
        - The link has no mass and no damping of its own.
        - In explicit analyses a link must not be much stiffer than what it
          joins. The analysis stops and says by how much when it is.
        - OpenSees balances the moments at the two ends only when ``local_x``
          runs from node i to node j.

    Attributes:
        springs: Uniaxial material of each spring by its direction.
        local_x: Local x axis.
        local_y: Vector in the local x-y plane.
        position: Where the springs act, as a share of the way from node i to
            node j.

    Example:
        ```python
        from femora.core.model import Model

        model = Model()
        friction = model.material.uniaxial.elastic_pp(user_name="friction", E=2.0e4, epsyP=5.0e-3)
        bearing = model.material.uniaxial.elastic(user_name="bearing", E=1.0e6)
        # Slides at 100 kN along x and y, and stands on its local z.
        slider = model.element.special.link(ndof=6, springs={1: friction, 2: friction, 3: bearing})
        print(sorted(slider.springs))
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": ["__init__"],
    }

    _LAWS = ("Elastic", "ElasticPP", "Steel01", "Steel02")

    def __init__(
        self,
        ndof: int,
        springs: Mapping[int, Material],
        *,
        local_x: Sequence[float] = (1.0, 0.0, 0.0),
        local_y: Sequence[float] = (0.0, 1.0, 0.0),
        position: float = 0.5,
        **kwargs,
    ):
        """Create a link from its springs and local axes.

        Args:
            ndof: Number of DOFs per node. Must be 3 or 6.
            springs: Uniaxial material of each spring by its direction: 1, 2
                and 3 for displacements along the local x, y and z axes; 4, 5
                and 6 for rotations about them, with 6 DOFs per node only.
            local_x: Direction ``[x, y, z]`` of the local x axis.
            local_y: Vector ``[x, y, z]`` in the local x-y plane, not parallel
                to ``local_x``.
            position: Where the springs act, from 0 at node i to 1 at node j.
            **kwargs: Additional element parameters stored on the base element.

        Raises:
            ValueError: If ``ndof`` is not 3 or 6, if there is no spring, if a
                direction does not exist for ``ndof``, if a material is not
                one of the uniaxial laws of links, if the axes are zero or
                parallel, or if ``position`` is not between 0 and 1.
        """
        if ndof not in (3, 6):
            raise ValueError(f"LinkElement requires 3 or 6 DOFs, but got {ndof}")
        if not springs:
            raise ValueError("LinkElement needs at least one spring")
        for direction, material in springs.items():
            if isinstance(direction, bool) or not isinstance(direction, int) or not 1 <= direction <= ndof:
                raise ValueError(f"Direction {direction!r} must be an integer from 1 to {ndof}")
            if (
                not isinstance(material, Material)
                or material.material_type != "uniaxialMaterial"
                or material.material_name not in self._LAWS
            ):
                raise ValueError(
                    f"The spring in direction {direction} needs one of the uniaxial materials "
                    f"{', '.join(self._LAWS)}"
                )
        self.springs = {direction: springs[direction] for direction in sorted(springs)}

        self.local_x = self._vector("local_x", local_x)
        self.local_y = self._vector("local_y", local_y)
        (ax, ay, az), (bx, by, bz) = self.local_x, self.local_y
        normal = math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
        if normal <= 1.0e-12 * math.hypot(ax, ay, az) * math.hypot(bx, by, bz):
            raise ValueError("local_x and local_y must not be zero or parallel")
        self.position = float(position)
        if not 0.0 <= self.position <= 1.0:
            raise ValueError("position must be between 0 and 1")

        super().__init__("Link", ndof, material=list(self.springs.values()), **kwargs)

    @staticmethod
    def _vector(name: str, value: Sequence[float]) -> List[float]:
        """Return a direction as three finite numbers.

        Args:
            name: Argument name used in the error message.
            value: Direction ``[x, y, z]``.

        Returns:
            The three components as floats.

        Raises:
            ValueError: If ``value`` is not three finite numbers.
        """
        vector = [float(component) for component in value]
        if len(vector) != 3 or not all(map(math.isfinite, vector)):
            raise ValueError(f"{name} must be three finite numbers")
        return vector

    def to_tcl(self, tag: int, nodes: List[int]) -> str:
        """Render the element as an OpenSees Tcl command.

        Args:
            tag: Assigned element tag.
            nodes: Two node tags ``[iNode, jNode]``.

        Returns:
            str: Tcl ``element twoNodeLink`` command for this element.

        Raises:
            ValueError: If ``nodes`` does not contain exactly two node tags.
        """
        if len(nodes) != 2:
            raise ValueError("LinkElement requires exactly 2 nodes")
        materials = " ".join(str(material._require_tag()) for material in self.springs.values())
        directions = " ".join(map(str, self.springs))
        shares = f" -shearDist {self.position} {self.position}" if self.position != 0.5 else ""
        axes = " ".join(map(str, self.local_x + self.local_y))
        return (
            f"element twoNodeLink {tag} {nodes[0]} {nodes[1]} "
            f"-mat {materials} -dir {directions}{shares} -orient {axes}"
        )

    def export(self, out: ModelFileGroup) -> None:
        """Write this element definition into its group of a FemoraX model file.

        Args:
            out: Group ``/elements/<index>`` of the model file.
        """
        out.needs(1, 26)
        out.attributes(type="Link", x=self.local_x, yp=self.local_y, position=self.position)
        out.dataset("directions", list(self.springs), "int32")
        out.dataset("materials", [material._require_tag() for material in self.springs.values()], "int32")


__all__ = ["LinkElement"]

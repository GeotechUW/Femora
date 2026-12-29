# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Common base of the bridge models."""

from __future__ import annotations

import copy
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.spatial import cKDTree

from femora.core.event_bus import FemoraEvent
from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.results import BridgeResults
from femora.tools.buildings.building import Building

if TYPE_CHECKING:
    from femora.components.mesh.general_meshparts import CompositeMesh
    from femora.core.model import Model
    from femora.core.pattern_base import Pattern
    from femora.core.recorder_base import Recorder
    from femora.core.region_base import RegionBase

_DIRECTIONS = ("longitudinal", "transverse", "vertical")


class Bridge:
    """Base class for the bridges of this package.

    A bridge knows its own geometry. It has stations along its length,
    counted from the start of the deck, and three directions of its own:
    ``"longitudinal"`` along the bridge, ``"transverse"`` across it and
    ``"vertical"``. ``origin`` and ``heading`` place it in the model.

    A bridge is a structure only. It brings no soil, no ground motion and no
    analysis: ``supports`` gives the places where it stands, to fix them with
    ``fix_supports`` or to join them to footings, piles and soil.

    Note:
        This class is not built directly. Use one of its bridges, such as
        ``SuspensionBridge`` or ``GoldenGateBridge``.

    Attributes:
        name: Prefix of the names of the bridge's mesh parts.
        origin: Coordinates of station 0 on the center line, at elevation 0.
        heading: Angle from the global x axis to the bridge, in degrees.
        E: Young's modulus of the steel.
        G: Shear modulus of the steel.
        density: Mass density of the steel.
        gravity: Acceleration of gravity.
        parts: Mesh parts of the bridge by name, after ``build``.
        region: Region of all its elements, after ``build``.

    Example:
        ```python
        from femora.tools.bridges import Bridge, GoldenGateBridge

        bridge = GoldenGateBridge()
        print(isinstance(bridge, Bridge), round(bridge.length))
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": [
            "__init__", "spans", "length", "deck_width", "supports", "build", "fix_supports", "support_nodes",
            "create_dead_load", "get_modes", "get_recorders", "get_results",
        ],
    }

    def __init__(
        self,
        name: str,
        *,
        origin: Sequence[float] = (0.0, 0.0, 0.0),
        heading: float = 0.0,
        E: float = 2.0e8,
        G: float = 7.7e7,
        density: float = 7.85,
        gravity: float = 9.81,
    ) -> None:
        """Place a bridge in the model.

        Args:
            name: Prefix of the names of the bridge's mesh parts.
            origin: Coordinates ``[x, y, z]`` of station 0 on the center line,
                at elevation 0 of the bridge.
            heading: Angle from the global x axis to the bridge, in degrees.
                Must be a multiple of 90, because the joints of a bridge act
                along the axes of the model.
            E: Young's modulus of the steel. The default is in kN and m.
            G: Shear modulus of the steel.
            density: Mass density of the steel. The default is in tonnes and m.
            gravity: Acceleration of gravity.

        Raises:
            ValueError: If ``origin`` is not three finite numbers, if
                ``heading`` is not a multiple of 90, or if another value is not
                a positive finite number.
        """
        self.name = str(name)
        self.origin = tuple(float(value) for value in origin)
        if len(self.origin) != 3 or not all(map(math.isfinite, self.origin)):
            raise ValueError("origin must be three finite numbers")
        self.heading = float(heading) % 360.0
        if self.heading % 90.0 != 0.0:
            raise ValueError("heading must be a multiple of 90 degrees")
        self.E, self.G, self.density, self.gravity = float(E), float(G), float(density), float(gravity)
        for label, value in (("E", self.E), ("G", self.G), ("density", self.density), ("gravity", self.gravity)):
            self._check_positive(label, value)
        quarter = int(self.heading // 90)
        along = np.array([(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)][quarter])
        self.axes = np.array([along, np.cross((0.0, 0.0, 1.0), along), (0.0, 0.0, 1.0)])
        self.parts: Dict[str, CompositeMesh] = {}
        self.region: Optional[RegionBase] = None
        self._layout: Optional[BridgeLayout] = None
        self._node_tags: Optional[np.ndarray] = None
        self._constraints: List[Tuple[Any, Any]] = []
        self._loaded = False

    @staticmethod
    def _check_positive(label: str, value: float) -> None:
        """Refuse a value that is not positive and finite.

        Args:
            label: Name of the argument.
            value: Value to check.

        Raises:
            ValueError: If the value is not a positive finite number.
        """
        if not (math.isfinite(value) and value > 0.0):
            raise ValueError(f"{label} must be a positive finite number")

    @property
    def spans(self) -> Tuple[float, ...]:
        """Lengths of the spans, from the start of the bridge to its end."""
        raise NotImplementedError

    @property
    def length(self) -> float:
        """Length of the deck."""
        return sum(self.spans)

    @property
    def deck_width(self) -> float:
        """Width of the deck."""
        raise NotImplementedError

    def _draw(self, layout: BridgeLayout) -> None:
        """Draw the nodes, members, joints and supports of the bridge.

        Args:
            layout: Empty drawing to fill.

        Raises:
            NotImplementedError: Always. Each kind of bridge draws itself.
        """
        raise NotImplementedError

    @property
    def layout(self) -> BridgeLayout:
        """The drawn bridge: its nodes, members and joints before meshing."""
        if self._layout is None:
            layout = BridgeLayout()
            self._draw(layout)
            self._layout = layout
        return self._layout

    @property
    def supports(self) -> Dict[str, np.ndarray]:
        """Coordinates of the support points, by the name of the support."""
        return {
            name: self.to_global(np.array([self.layout.nodes[node] for node, _ in nodes]))
            for name, nodes in self.layout.supports.items()
        }

    def to_global(self, points: np.ndarray) -> np.ndarray:
        """Turn places on the bridge into coordinates of the model.

        Args:
            points: Station, distance across and elevation, of shape
                ``[N, 3]``.

        Returns:
            Coordinates, of shape ``[N, 3]``.
        """
        return np.asarray(points, dtype=float) @ self.axes + np.array(self.origin)

    def place(self, origin: Sequence[float], turn: float = 0.0) -> None:
        """Move the bridge to another place, before it is built.

        Args:
            origin: How far to move it along x, y and z, after the turn.
            turn: Turn about the vertical axis through x = y = 0, in degrees,
                a multiple of 90.

        Raises:
            ValueError: If the bridge is built already, or the turn is not a
                multiple of 90.
        """
        if self.parts:
            raise ValueError(f"{self.name} is already built")
        if turn % 90.0 != 0.0:
            raise ValueError(f"{self.name} can only be turned by multiples of 90 degrees")
        c, s = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)][int(turn % 360.0 // 90)]
        rotation = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        self.origin = tuple((rotation @ self.origin + np.asarray(origin, dtype=float)).tolist())
        self.axes = self.axes @ rotation.T
        self.heading = (self.heading + turn) % 360.0

    def degree_of_freedom(self, direction: str) -> int:
        """Return the degree of freedom that acts in a direction of the bridge.

        Args:
            direction: ``"longitudinal"``, ``"transverse"`` or ``"vertical"``.

        Returns:
            Number of the degree of freedom: 1, 2 or 3.

        Raises:
            ValueError: If the direction has another name.
        """
        if direction not in _DIRECTIONS:
            raise ValueError(f"direction must be one of {', '.join(_DIRECTIONS)}")
        return int(np.argmax(np.abs(self.axes[_DIRECTIONS.index(direction)]))) + 1

    def build(self, model: Model) -> Dict[str, CompositeMesh]:
        """Create the mesh parts of the bridge in a model.

        Put the returned parts in one assembly section with merged points. The
        joints of the bridge, such as the arms between floor beams and roadway,
        are made by themselves when the model is assembled.

        Args:
            model: Femora model to add the bridge to.

        Returns:
            Mesh parts by name, also kept in ``parts``.

        Raises:
            ValueError: If the bridge was built before.
        """
        if self.parts:
            raise ValueError(f"{self.name} is already built; create another bridge for another model")
        self.region = model.region.element()
        self.parts = self.layout.create_parts(self, model, self.region)

        def join(**_: Any) -> None:
            """Make the joints of the bridge after an assembly.

            Args:
                **_: Details of the event, which are not needed.
            """
            self._join(model)

        model.events.subscribe(FemoraEvent.POST_ASSEMBLE, join)
        return self.parts

    def _join(self, model: Model) -> None:
        """Find the bridge's nodes in an assembled model and make its joints.

        Args:
            model: Assembled model.

        Raises:
            ValueError: If only some of the bridge's parts were assembled.
        """
        for manager, constraint in self._constraints:
            if constraint.tag is not None:
                manager.remove(constraint.tag)
        self._constraints, self._node_tags = [], None
        mesh = model.assembled_mesh
        candidates = np.flatnonzero(np.asarray(mesh.point_data["ndf"]) == 6)
        if len(candidates) == 0:
            return
        points = self.to_global(np.array(self.layout.nodes))
        distances, found = cKDTree(np.asarray(mesh.points)[candidates]).query(points)
        here = distances < 1.0e-4
        if not here.any():
            return
        if not here.all():
            raise ValueError(f"Put every part of {self.name} in the assembly: {', '.join(sorted(self.parts))}")
        tags = candidates[found] + model.get_start_node_tag()
        self._node_tags = tags
        multiple, single = model.constraint.mp, model.constraint.sp
        for joint in self.layout.joints:
            master, slave = int(tags[joint.master]), int(tags[joint.slave])
            if joint.kind == "rigid":
                constraint = multiple.rigid_link("beam", master, [slave])
            else:
                dofs = sorted(self.degree_of_freedom(direction) for direction in joint.directions)
                constraint = multiple.equal_dof(master, [slave], dofs)
            self._constraints.append((multiple, constraint))
        for node in self.layout.loose_rotations():
            self._constraints.append((single, single.fix(int(tags[node]), [0, 0, 0, 1, 1, 1])))

    def _assembled_tags(self) -> np.ndarray:
        """Return the node tag of every node of the drawing.

        Returns:
            Node tags in drawing order.

        Raises:
            ValueError: If the bridge is not part of an assembled model.
        """
        if self._node_tags is None:
            raise ValueError(f"Build {self.name} and assemble the model first")
        return self._node_tags

    def support_nodes(self, name: str) -> List[int]:
        """Return the node tags of a support, to join it to a foundation.

        Args:
            name: Name of the support, one of the keys of ``supports``.

        Returns:
            Node tags in the order of the support's coordinates.

        Raises:
            KeyError: If the bridge has no such support.
            ValueError: If the model is not assembled yet.
        """
        if name not in self.layout.supports:
            raise KeyError(f"{name} is not one of the supports {', '.join(self.layout.supports)}")
        tags = self._assembled_tags()
        return [int(tags[node]) for node, _ in self.layout.supports[name]]

    def fix_supports(self, model: Model, names: Optional[Sequence[str]] = None) -> None:
        """Hold the bridge at its supports.

        Leave out the supports that stand on soil or on a foundation of the
        model, and join those with ``support_nodes``.

        Args:
            model: Assembled model of the bridge.
            names: Supports to hold. If None, all of them.

        Raises:
            KeyError: If the bridge has no such support.
            ValueError: If the model is not assembled yet.
        """
        for name in self.layout.supports if names is None else names:
            for (_, directions), tag in zip(self.layout.supports.get(name, []), self.support_nodes(name)):
                held = {
                    self.degree_of_freedom("longitudinal") + 3
                    if direction == "roll"
                    else self.degree_of_freedom(direction)
                    for direction in directions
                } or set(range(1, 7))
                model.constraint.sp.fix(tag, [int(dof in held) for dof in range(1, 7)])

    def create_dead_load(self, model: Model) -> Pattern:
        """Create the weight of the bridge as a load pattern.

        The weight is that of the masses of the bridge's elements, which
        include the road surface, rails and rivets, so the same numbers give
        its inertia. Add the pattern to the process before a ``gravity``
        stage.

        Args:
            model: Assembled model of the bridge.

        Returns:
            Plain pattern with a constant time series.

        Raises:
            ValueError: If the model is not assembled yet.
        """
        tags, own = np.unique(self._assembled_tags(), return_inverse=True)
        weights = np.bincount(own.ravel(), self.layout.nodal_masses() * self.gravity)
        pattern = model.pattern.plain(time_series=model.time_series.constant(factor=1.0), factor=1.0)
        for tag, weight in zip(tags.tolist(), weights.tolist()):
            if weight > 0.0:
                force = [0.0, 0.0, -float(f"{weight:.9g}"), 0.0, 0.0, 0.0]
                pattern.add_load.node(node_tag=tag, values=force)
        self._loaded = True
        return pattern

    def get_modes(
        self,
        model: Model,
        num_modes: int,
        *,
        opensees_exe: Optional[str] = None,
        dead_load: Optional[Pattern] = None,
        print_results: bool = False,
    ) -> Dict[str, np.ndarray]:
        """Calculate undamped modes of the assembled model.

        Call it when the supports are held. The model's process is not run.
        The solver of Femora takes models of up to 2,000 equations. Larger
        ones need an OpenSees executable, which has no stops and gaps: build
        the bridge without them for its modes.

        Args:
            model: Assembled model of the bridge.
            num_modes: Number of modes, from the longest period.
            opensees_exe: OpenSees executable to use.
            dead_load: Pattern from ``create_dead_load``. When given, OpenSees
                first brings the bridge to rest under it, and the modes are
                those of the loaded bridge.
            print_results: Whether to print the frequencies and periods.

        Returns:
            ``frequencies``, ``periods``, ``node_tags`` and ``eigenvectors``
            of shape ``[modes, nodes, 6]``.

        Raises:
            ValueError: If the model is not assembled, if ``num_modes`` is not
                positive, or if ``dead_load`` is given without OpenSees.
            RuntimeError: If the solver fails.
        """
        from femora.core.process_manager import ProcessManager
        from femora.io.run_model import _executable

        self._assembled_tags()
        if isinstance(num_modes, bool) or int(num_modes) < 1:
            raise ValueError("num_modes must be a positive integer")
        if dead_load is not None and opensees_exe is None:
            raise ValueError("dead_load needs opensees_exe")
        copied = copy.copy(model)
        copied.process = ProcessManager(mesh_maker=copied)
        first, last = model.get_start_node_tag(), model.get_max_node_tag()
        with tempfile.TemporaryDirectory(prefix="femora_modes_") as directory:
            folder = Path(directory)
            if opensees_exe is None:
                path = folder / "bridge.femorax.h5"
                copied.export(str(path))
                command = [str(_executable()), "modes", str(path), str(num_modes)]
            else:
                if dead_load is not None:
                    copied.process.add_step(dead_load, description="Dead load")
                copied.process.add_step(
                    copied.actions.tcl(self._modes_tcl(num_modes, first, last, dead_load is not None)),
                    description="Modes",
                )
                path = folder / "bridge.tcl"
                copied.export_to_tcl(str(path), decimals=12)
                command = [str(opensees_exe), str(path)]
            run = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        if run.returncode:
            raise RuntimeError(f"The modal analysis failed: {run.stderr.strip()[-2000:] or run.stdout.strip()[-2000:]}")
        if opensees_exe is None:
            raw = json.loads(run.stdout)
            order = np.argsort(raw["node_tags"])
            frequencies = np.asarray(raw["frequencies"], dtype=float)
            modes = dict(
                frequencies=frequencies,
                periods=1.0 / frequencies,
                node_tags=np.asarray(raw["node_tags"])[order],
                eigenvectors=np.asarray(raw["eigenvectors"], dtype=float)[:, order, :],
            )
        else:
            modes = Building._parse_eigen_stdout(
                run.stdout + "\n" + run.stderr, num_modes=num_modes, start_node=first, end_node=last
            )
        if print_results:
            Building._print_modal_table(modes["frequencies"], modes["periods"], title=f"Modes of {self.name}")
        return modes

    @staticmethod
    def _modes_tcl(num_modes: int, first: int, last: int, loaded: bool) -> str:
        """Return the OpenSees commands of a modal analysis.

        Args:
            num_modes: Number of modes.
            first: First node tag.
            last: Last node tag.
            loaded: Whether to bring the model to rest under its loads first.

        Returns:
            Tcl commands that print one line per eigenvalue and eigenvector.
        """
        rest = "analyze 1\n" if loaded else ""
        return f"""
wipeAnalysis
constraints Transformation
numberer RCM
system UmfPack
test NormDispIncr 1.0e-8 50 0
algorithm Newton
integrator LoadControl 1.0
analysis Static
{rest}set eigenvalues [eigen {num_modes}]
set mode 0
foreach lambda $eigenvalues {{
    incr mode
    set frequency [expr {{sqrt($lambda) / (2.0 * 3.141592653589793)}}]
    puts "FEMORA_EIGENVALUE $mode $lambda $frequency [expr {{1.0 / $frequency}}]"
    for {{set node {first}}} {{$node <= {last}}} {{incr node}} {{
        puts "FEMORA_EIGENVECTOR $mode $node [nodeEigenvector $node $mode]"
    }}
}}
wipeAnalysis
"""

    def get_recorders(
        self,
        model: Model,
        *,
        file_name: Optional[str] = None,
        delta_t: Optional[float] = None,
        responses: Sequence[str] = ("disp", "vel", "accel", "force3D", "localForce3D"),
    ) -> Recorder:
        """Create the recorder that ``get_results`` reads.

        Args:
            model: Assembled model of the bridge.
            file_name: Output file. If None, the name of the bridge.
            delta_t: Recording interval. If None, every step.
            responses: Recorded fields.

        Returns:
            Recorder of the bridge's own nodes and elements. Add it to the
            process before the analysis.

        Raises:
            ValueError: If the model is not assembled yet.
        """
        self._assembled_tags()
        mesh = model.assembled_mesh
        parts = [model.meshpart.get(part.user_name).tag for part in self.parts.values()]
        own = np.isin(np.asarray(mesh.cell_data["MeshPartTag_celldata"]), parts)
        cores = [int(core) for core in np.unique(np.asarray(mesh.cell_data["Core"])[own])]
        regions = [int(tag) for tag in np.unique(np.asarray(mesh.cell_data["Region"])[own])]
        return model.recorder.vtkhdf(
            file_base_name=file_name or f"{self.name}.vtkhdf",
            resp_types=list(responses),
            delta_t=delta_t,
            region=regions[0] if len(regions) == 1 else regions,
            cores=cores[0] if len(cores) == 1 else cores,
        )

    def get_results(self, source: Any) -> BridgeResults:
        """Open the recorded response of the bridge.

        Args:
            source: Output of one recorder of a finished run,
                ``results[recorder]``, or the path of its file.

        Returns:
            The response in the bridge's own directions. Close it, or use it
            in a ``with`` block.

        Raises:
            ValueError: If the model is not assembled yet.
        """
        self._assembled_tags()
        return BridgeResults(self, source)


__all__ = ["Bridge"]

# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Recorded response of a bridge, in the bridge's own directions."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Sequence, Tuple

import numpy as np

from femora.results import RecorderOutput, open_results

if TYPE_CHECKING:
    import pandas as pd

    from femora.tools.bridges.bridge import Bridge

_FORCES = ("N", "Vy", "Vz", "T", "My", "Mz")


class BridgeResults:
    """Response of a bridge read from its recorder.

    Every method returns a pandas table with the recorded times as its rows.
    Displacements are in the bridge's directions: ``"longitudinal"`` is
    positive toward higher stations, ``"vertical"`` is positive upward, and
    ``"transverse"`` is positive to the left when looking along the bridge.

    Note:
        Methods that start with ``cable`` or ``hanger`` need a suspension
        bridge, and return an empty table for other bridges.

    Attributes:
        bridge: Bridge that was recorded.
        raw: The recorder's file as a ``ResultSet``.

    Example:
        ```python
        from femora.tools.bridges import BridgeResults

        # results = model.run()
        # with bridge.get_results(results[recorder]) as response:
        #     print(response.deck_displacement("vertical").min().min())
        print(BridgeResults.__name__)
        ```
    """

    __doc_controls__ = {
        "show_docstring_attributes": True,
        "members": [
            "deck_displacement", "tower_displacement", "joint_opening", "support_reactions", "member_forces",
            "cable_tension", "hanger_tension", "close",
        ],
    }

    def __init__(self, bridge: Bridge, source: Any) -> None:
        """Open a recorder's file and find the bridge in it.

        Args:
            bridge: Assembled bridge that was recorded.
            source: Recorder output of a run, or the path of its file.

        Raises:
            ValueError: If the file does not hold the bridge.
        """
        self.bridge = bridge
        self.raw = source.open(raw=True) if isinstance(source, RecorderOutput) else open_results(Path(source))
        tags = bridge._assembled_tags()
        self._node = {int(tag): node for node, tag in enumerate(tags)}
        self._points: Dict[int, Tuple[int, int]] = {}
        self._cells: Dict[Tuple[int, ...], Tuple[int, int]] = {}
        for partition, reader in enumerate(self.raw.readers):
            recorded = np.asarray(reader.point_frame("nodeTags", 0)).reshape(-1).astype(np.int64)
            for index, tag in enumerate(recorded):
                if int(tag) in self._node:
                    self._points.setdefault(self._node[int(tag)], (partition, index))
            mesh = reader.mesh
            offsets, connectivity = np.asarray(mesh.cell_offsets), np.asarray(mesh.cell_connectivity)
            for cell in range(mesh.n_cells):
                nodes = recorded[connectivity[offsets[cell] : offsets[cell + 1]]]
                if all(int(tag) in self._node for tag in nodes):
                    self._cells.setdefault(tuple(self._node[int(tag)] for tag in nodes), (partition, cell))
        if len(self._points) == 0:
            self.raw.close()
            raise ValueError(f"The file holds no node of {bridge.name}")

    def _table(self, columns: Dict[Any, np.ndarray], names: Sequence[str]) -> pd.DataFrame:
        """Return histories as a table.

        Args:
            columns: History of each column.
            names: Names of the column levels.

        Returns:
            Table indexed by time.
        """
        import pandas as pd

        table = pd.DataFrame(columns, index=pd.Index(self.raw.times, name="time"))
        table.columns = table.columns.set_names(list(names)) if len(columns) else table.columns
        return table

    def _displacement(self, node: int, direction: str) -> np.ndarray:
        """Return the displacement history of a node.

        Args:
            node: Index of the node in the drawing.
            direction: Direction of the bridge.

        Returns:
            Displacement in that direction.
        """
        partition, index = self._points[node]
        history = np.asarray(self.raw.readers[partition].point_history("displacement", index))
        axis = self.bridge.axes[("longitudinal", "transverse", "vertical").index(direction)]
        return history @ axis

    def _force(self, nodes: Tuple[int, ...], response: str) -> np.ndarray:
        """Return the end forces of an element.

        Args:
            nodes: Its nodes in the drawing.
            response: ``"force3D"`` or ``"localForce3D"``.

        Returns:
            Twelve histories, one per row of end forces.
        """
        partition, cell = self._cells[nodes]
        return np.asarray(self.raw.readers[partition].cell_history(response, cell))

    def deck_displacement(self, direction: str = "vertical") -> pd.DataFrame:
        """Return the displacement along the center line of the deck.

        Args:
            direction: ``"longitudinal"``, ``"transverse"`` or ``"vertical"``.

        Returns:
            One column per station.

        Raises:
            ValueError: If the direction has another name.
        """
        self.bridge.degree_of_freedom(direction)
        layout = self.bridge.layout
        columns = {layout.nodes[node][0]: self._displacement(node, direction) for node in layout.deck_line}
        return self._table(columns, ["station"])

    def tower_displacement(self, direction: str = "longitudinal") -> pd.DataFrame:
        """Return the mean displacement of each tower's top.

        Args:
            direction: ``"longitudinal"``, ``"transverse"`` or ``"vertical"``.

        Returns:
            One column per tower.

        Raises:
            ValueError: If the direction has another name.
        """
        self.bridge.degree_of_freedom(direction)
        columns = {
            name: np.mean([self._displacement(node, direction) for node in nodes], axis=0)
            for name, nodes in self.bridge.layout.tower_tops.items()
        }
        return self._table(columns, ["tower"])

    def joint_opening(self) -> pd.DataFrame:
        """Return how far each expansion joint has opened.

        Returns:
            One column per joint. Negative values mean that it has closed.
        """
        columns = {
            name: self._displacement(after, "longitudinal") - self._displacement(before, "longitudinal")
            for name, (before, after) in self.bridge.layout.openings.items()
        }
        return self._table(columns, ["joint"])

    def support_reactions(self) -> pd.DataFrame:
        """Return the forces that the supports put on the bridge.

        They are the forces of the elements that meet at a support, with the
        weight of its nodes when the bridge has a dead load.

        Returns:
            Columns by support and direction.
        """
        layout = self.bridge.layout
        meeting: Dict[int, List[Tuple[Tuple[int, ...], int]]] = {}
        for member in layout.members:
            if member.kind in ("beam", "cable"):
                for end, node in enumerate(member.nodes):
                    meeting.setdefault(node, []).append((member.nodes, end))
        weights = layout.nodal_masses() * (self.bridge.gravity if self.bridge._loaded else 0.0)
        columns: Dict[Tuple[str, str], np.ndarray] = {}
        for name, nodes in layout.supports.items():
            for direction, axis in zip(("longitudinal", "transverse", "vertical"), self.bridge.axes):
                total = np.zeros(len(self.raw.times))
                for support, held in nodes:
                    if held and direction not in held:
                        continue
                    tied = [support] + [
                        joint.master if joint.slave == support else joint.slave
                        for joint in layout.joints
                        if joint.kind == "equal"
                        and support in (joint.master, joint.slave)
                        and direction in joint.directions
                    ]
                    for node in tied:
                        for element, end in meeting.get(node, []):
                            total += self._force(element, "force3D")[:, 6 * end : 6 * end + 3] @ axis
                        if direction == "vertical":
                            total += weights[node]
                columns[(name, direction)] = total
        return self._table(columns, ["support", "direction"])

    def member_forces(self, group: str) -> pd.DataFrame:
        """Return the end forces of all members of one kind.

        Args:
            group: Kind of member, such as ``"floor_beams"``. An unknown name
                raises an error that lists the kinds of this bridge.

        Returns:
            Columns by element, by end (``"i"`` and ``"j"``) and by force:
            ``N``, ``Vy``, ``Vz``, ``T``, ``My`` and ``Mz`` along the
            element's own axes. Elements are named by the station, distance
            across and elevation of their middle.

        Raises:
            ValueError: If the bridge has no such members.
        """
        layout = self.bridge.layout
        members = [m for m in layout.members if m.group == group and m.kind in ("beam", "cable")]
        if not members:
            known = sorted({m.group for m in layout.members if m.kind in ("beam", "cable")})
            raise ValueError(f"{group} is not one of the members {', '.join(known)}")
        columns: Dict[Tuple[str, str, str], np.ndarray] = {}
        for member in members:
            middle = np.mean([layout.nodes[node] for node in member.nodes], axis=0)
            name = " / ".join(f"{value:.2f}" for value in middle)
            forces = self._force(member.nodes, "localForce3D")
            for column in range(12):
                columns[(name, "ij"[column // 6], _FORCES[column % 6])] = forces[:, column]
        return self._table(columns, ["member", "end", "force"])

    def _tension(self, group: str) -> pd.DataFrame:
        """Return the tension of the cables of one kind.

        Args:
            group: Kind of member.

        Returns:
            Columns by distance across the bridge and station of the middle.
        """
        layout = self.bridge.layout
        columns: Dict[Tuple[float, float], np.ndarray] = {}
        for member in layout.members:
            if member.group == group:
                station, across, _ = np.mean([layout.nodes[node] for node in member.nodes], axis=0)
                columns[(float(across), float(station))] = self._force(member.nodes, "localForce3D")[:, 6]
        return self._table(columns, ["cable", "station"])

    def cable_tension(self) -> pd.DataFrame:
        """Return the tension along the main cables.

        Returns:
            Columns by cable, named by its distance from the center line, and
            by station.
        """
        return self._tension("main_cables")

    def hanger_tension(self) -> pd.DataFrame:
        """Return the tension of the hangers.

        Returns:
            Columns by cable, named by its distance from the center line, and
            by station.
        """
        return self._tension("hangers")

    def close(self) -> None:
        """Close the recorder's file."""
        self.raw.close()

    def __enter__(self) -> BridgeResults:
        """Return the open results.

        Returns:
            These results.
        """
        return self

    def __exit__(self, *_: Any) -> None:
        """Close the recorder's file at the end of a ``with`` block.

        Args:
            *_: Error of the block, which is passed on.
        """
        self.close()


__all__ = ["BridgeResults"]

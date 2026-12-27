# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

import os
from collections import Counter

import h5py
import numpy as np
import pytest

from femora.core.model import Model
from femora.tools.bridges import (
    BeamSection,
    Bridge,
    FrameTower,
    GirderDeck,
    GoldenGateBridge,
    SuspensionBridge,
    TrussDeck,
)
from femora.tools.bridges._layout import BridgeLayout
from femora.tools.bridges.suspension._cable import cable_elevations

KIP = 4.4482216
FT = 0.3048

needs_solver = pytest.mark.skipif(not os.environ.get("FEMORA_FEMORAX"), reason="requires FEMORA_FEMORAX")

GIRDER = GirderDeck(BeamSection(area=1.1, Iy=1.9, Iz=90.0, J=4.8), width=28.0, mass=14.0)
CHORD, LIGHT = BeamSection(0.05, 0.006, 0.006, 0.001), BeamSection(0.015, 3e-4, 3e-4, 1e-5)
TRUSSES = TrussDeck(
    8.0, CHORD, post=LIGHT, diagonal=LIGHT, floor_beam=BeamSection(0.06, 0.05, 2e-4, 1e-5), bracing=LIGHT, mass=20.0
)


def small_bridge(deck=GIRDER, **changes):
    """Return a suspension bridge of 1,600 m."""
    values = dict(
        main_span=1000.0, side_spans=(300.0, 300.0), sag=100.0, hanger_spacing=20.0, cable_spacing=28.0,
        tower_height=170.0, deck_elevation=60.0, cable_area=0.30, hanger_area=0.004, deck=deck,
        towers=FrameTower(
            leg=BeamSection(1.0, 6.0, 4.0, 5.0), cross_beam=BeamSection(0.4, 1.5, 0.5, 0.5),
            cross_beam_elevations=(57.0, 112.0, 160.0),
        ),
    )
    return SuspensionBridge(**{**values, **changes})


def assembled(bridge):
    """Build a bridge in a model of its own and hold its supports."""
    model = Model()
    parts = bridge.build(model)
    model.assembler.create_section(meshparts=[part.user_name for part in parts.values()], num_partitions=1)
    model.assembler.assemble(merge_points=True)
    bridge.fix_supports(model)
    return model


def cable_imbalance(bridge):
    """Return the largest force that the drawn cables leave at their own nodes, over the pull."""
    layout = bridge.layout
    nodes = np.array(layout.nodes)
    forces = np.zeros_like(nodes)
    forces[:, 2] -= layout.nodal_masses() * bridge.gravity
    held = {node for member in layout.members if member.kind != "cable" for node in member.nodes}
    held |= {node for support in layout.supports.values() for node, _ in support}
    for member in layout.members:
        if member.kind == "cable":
            i, j = member.nodes
            pull = member.values[1] * (nodes[j] - nodes[i]) / layout.length(i, j)
            forces[i] += pull
            forces[j] -= pull
    towers = {node for tops in layout.tower_tops.values() for node in tops}
    ties = {node for joint in layout.joints for node in (joint.master, joint.slave)}
    beside = {n for member in layout.members if towers & set(member.nodes) for n in member.nodes}
    cables = {node for member in layout.members if member.group == "main_cables" for node in member.nodes}
    free = sorted(cables - held - beside - ties)
    assert len(free) > 20
    return np.abs(forces[free]).max() / bridge.cable_force()["pull"]


def test_a_cable_under_an_even_load_is_a_parabola():
    stations = np.linspace(0.0, 1000.0, 41)
    loads = np.full(41, 25.0 * 10.0)
    elevations, pull = cable_elevations(stations, loads, 0.0, (100.0, 100.0), lowest=(500.0, 0.0))
    assert pull == pytest.approx(10.0 * 1000.0**2 / (8.0 * 100.0), rel=1e-12)
    np.testing.assert_allclose(elevations, 100.0 * ((stations - 500.0) / 500.0) ** 2, atol=1e-9)


def test_a_built_up_section_has_the_values_of_an_i_shape():
    section = BeamSection.built_up([(0.3, 0.02, 0.0, 0.24), (0.3, 0.02, 0.0, -0.24), (0.01, 0.46, 0.0, 0.0)])
    assert section.area == pytest.approx(2 * 0.3 * 0.02 + 0.01 * 0.46)
    assert section.Iy == pytest.approx((0.3 * 0.5**3 - 0.29 * 0.46**3) / 12.0)
    assert section.Iz == pytest.approx((2 * 0.02 * 0.3**3 + 0.46 * 0.01**3) / 12.0)
    assert section.scaled(2.0).area == pytest.approx(2.0 * section.area)


def test_members_meet_where_their_nodes_are_at_one_place():
    layout = BridgeLayout()
    assert layout.node(1.0, 2.0, 3.0) == layout.node(1.0, 2.0, 3.0 + 1e-6)
    with pytest.raises(ValueError, match="meet at station"):
        layout.node(1.0, 2.0, 3.0, new=True)


@pytest.mark.parametrize("deck", [GIRDER, TRUSSES], ids=["girder", "trusses"])
def test_the_cables_are_in_balance_as_drawn(deck):
    bridge = small_bridge(deck)
    assert isinstance(bridge, Bridge)
    assert cable_imbalance(bridge) < 1e-6
    even = (0.5 * deck.mass + bridge.cable_mass) * bridge.gravity * bridge.main_span**2 / (8.0 * bridge.sag)
    assert even < bridge.cable_force()["pull"] < 1.03 * even  # hangers and the cable's slope add a little
    south, north = bridge.cable.towers
    assert bridge.cable_profile()[south:north, 1].min() == pytest.approx(70.0)
    total = bridge.layout.nodal_masses().sum()
    assert total > deck.mass * bridge.length


def test_the_bridge_goes_into_the_model_file(tmp_path):
    bridge = small_bridge(heading=90.0, origin=(100.0, 50.0, 10.0))
    model = assembled(bridge)
    assert set(bridge.parts) == {"deck", "towers", "cables", "hangers"}
    assert bridge.degree_of_freedom("longitudinal") == 2
    points = np.asarray(model.assembled_mesh.points)
    for name, places in bridge.supports.items():
        rows = np.array(bridge.support_nodes(name)) - model.get_start_node_tag()
        np.testing.assert_allclose(points[rows], places, atol=1e-6)
    np.testing.assert_allclose(bridge.supports["south_tower"][:, 1:], [[350.0, 10.0]] * 2)
    model.process.add_step(bridge.create_dead_load(model), "Weight")
    model.process.add_step(model.analysis.gravity(), "Rest")
    path = tmp_path / "bridge.h5"
    model.export(str(path))
    with h5py.File(path) as file:
        types = Counter()
        for group in file["elements"].values():
            kind = group.attrs["type"]
            types[kind.decode() if isinstance(kind, bytes) else kind] += len(group["tags"])
        loads = sum(np.sum(pattern["value"]) for pattern in file["patterns"].values() if "value" in pattern)
    kinds = Counter(member.kind for member in bridge.layout.members)
    assert types["Cable"] == kinds["cable"]
    assert sum(types.values()) == len(bridge.layout.members)
    assert loads == pytest.approx(-bridge.layout.nodal_masses().sum() * bridge.gravity, rel=1e-7)


def test_wrong_values_are_refused():
    with pytest.raises(ValueError, match="multiple of 90"):
        small_bridge(heading=30.0)
    with pytest.raises(ValueError, match="two lengths"):
        small_bridge(side_spans=(300.0,))
    with pytest.raises(ValueError, match="come down to the deck"):
        small_bridge(sag=115.0)
    with pytest.raises(ValueError, match="1937"):
        GoldenGateBridge(condition="1950")
    bridge = small_bridge()
    with pytest.raises(ValueError, match="assemble the model first"):
        bridge.support_nodes("south_tower")
    model = assembled(bridge)
    with pytest.raises(ValueError, match="already built"):
        bridge.build(model)
    with pytest.raises(KeyError, match="pier"):
        bridge.support_nodes("pier")


def test_every_part_has_to_be_assembled():
    model = Model()
    bridge = small_bridge()
    parts = bridge.build(model)
    model.assembler.create_section(meshparts=[parts["cables"].user_name], num_partitions=1)
    with pytest.raises(ValueError, match="Put every part"):
        model.assembler.assemble(merge_points=True)


def test_the_golden_gate_bridge_has_its_published_size_and_forces():
    bridge = GoldenGateBridge()
    layout, force = bridge.layout, bridge.cable_force()
    np.testing.assert_allclose(np.array(bridge.spans) / FT, [1125.41, 4200.0, 1125.41])
    south, north = bridge.cable.towers
    assert np.ptp(bridge.cable_profile()[south:north, 1]) / FT == pytest.approx(470.0)
    # HDR (2013) gives 49,000 kip at mid-span and 56,600 kip at the towers, the report of 1937 52,000 kip on a shaft.
    assert force["pull"] / KIP == pytest.approx(49000.0, rel=0.01)
    assert force["largest_tension"] / KIP == pytest.approx(56600.0, rel=0.01)
    assert force["tower_load"] / KIP == pytest.approx(52000.0, rel=0.03)
    assert cable_imbalance(bridge) < 1e-6
    count = Counter(member.group for member in layout.members)
    assert count["hangers"] == 254 and count["truss_posts"] == 514 and count["stops"] == 4
    assert bridge.assumptions
    masses = {
        part: sum(layout.member_mass(m) for m in layout.members if m.part == part) for part in ("deck", "towers")
    }
    assert masses["towers"] / 0.45359237 == pytest.approx(4 * 22260.0)
    side, main = 1100.0, 4200.0 - 2 * 28.026
    assert masses["deck"] / 0.45359237 == pytest.approx(12.5 * 2 * side + 13.3 * main)


def test_the_bridge_of_1937_is_heavier_and_has_no_bottom_bracing():
    old, new = GoldenGateBridge(condition="1937", stops=False), GoldenGateBridge()
    groups = {member.group for member in old.layout.members}
    assert "bottom_bracing" not in groups and "stops" not in groups
    assert {"bottom_bracing", "track_girders", "stops"} <= {member.group for member in new.layout.members}
    assert old.layout.nodal_masses().sum() > new.layout.nodal_masses().sum()
    np.testing.assert_allclose(old.cable_profile(), new.cable_profile())


@needs_solver
def test_a_bridge_stays_where_it_was_drawn(tmp_path):
    bridge = small_bridge()
    model = assembled(bridge)
    recorder = bridge.get_recorders(model)
    for step in (recorder, bridge.create_dead_load(model), model.analysis.gravity(tolerance=1e-7)):
        model.process.add_step(step, "Step")
    results = model.run(output_dir=str(tmp_path))
    with bridge.get_results(results[recorder]) as response:
        assert response.deck_displacement().iloc[-1].abs().max() < 0.03
        assert response.tower_displacement().iloc[-1].abs().max() < 0.005
        cables = response.cable_tension().iloc[-1]
        assert cables.max() == pytest.approx(bridge.cable_force()["largest_tension"], rel=1e-3)
        reactions = response.support_reactions().iloc[-1].xs("vertical", level="direction").sum()
        assert reactions == pytest.approx(bridge.layout.nodal_masses().sum() * bridge.gravity, rel=1e-4)
        assert (response.hanger_tension().iloc[-1] > 0.0).all()
        with pytest.raises(ValueError, match="is not one of the members"):
            response.member_forces("columns")


@needs_solver
def test_the_golden_gate_bridge_of_1937_stays_where_it_was_drawn(tmp_path):
    bridge = GoldenGateBridge(condition="1937")
    model = assembled(bridge)
    recorder = bridge.get_recorders(model)
    for step in (recorder, bridge.create_dead_load(model), model.analysis.gravity(tolerance=1e-6)):
        model.process.add_step(step, "Step")
    results = model.run(output_dir=str(tmp_path))
    with bridge.get_results(results[recorder]) as response:
        assert response.deck_displacement().iloc[-1].abs().max() < 0.05
        assert response.joint_opening().iloc[-1].abs().max() < 0.01
        reactions = response.support_reactions().iloc[-1].xs("vertical", level="direction").sum()
        assert reactions == pytest.approx(bridge.layout.nodal_masses().sum() * bridge.gravity, rel=1e-4)

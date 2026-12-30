"""Sites: the ground, its bricks, foundations, joints and edges, and the waves that come in."""

import os
from types import SimpleNamespace

import numpy as np
import pytest
import pyvista as pv

from femora import Model
from femora.tools.bridges import GoldenGateBridge
from femora.tools.buildings import ConventionalSteelBracedFrame
from femora.tools.sites import (
    CONCRETE,
    Body,
    Box,
    BrickSize,
    Cylinder,
    Edges,
    Footings,
    GoldenGateSite,
    HeightMap,
    Layers,
    Mat,
    Piles,
    Rock,
    Site,
    Soil,
)
from femora.tools.sites._joints import Finder
from femora.tools.sites._waves import Column, Spectrum, rising_waves
from femora.tools.sites.golden_gate import rock_at

GROUND = Layers([(6, "clay"), (0, "rock")])
MATERIALS = {"clay": Soil(vs=200, density=1900), "rock": Rock(vs=800, density=2200)}


def flat(**options):
    """Return a small flat site."""
    values = dict(size=(40, 40), bottom=-16, ground=GROUND, materials=MATERIALS, fmax=4.0)
    return Site(**{**values, **options})


def volumes(mesh):
    """Return the volume of every material of a ground mesh."""
    sizes = np.abs(np.asarray(mesh.compute_cell_sizes(length=False, area=False).cell_data["Volume"]))
    material = np.asarray(mesh.cell_data["material"])
    return {str(name): sizes[material == k].sum() for k, name in enumerate(mesh.field_data["names"], 1)}


def frame(stories=2):
    """Return a small steel frame."""
    return ConventionalSteelBracedFrame(
        name_prefix="frame",
        num_stories=stories,
        x_bays=[6.0] * 2,
        y_bays=[6.0] * 2,
        story_heights=[3.5] * stories,
        floor_masses=[80.0] * stories,
        column_sections="W14X90",
        beam_sections="W18X35",
    )


# ------------------------------------------------------------------ the ground


def test_a_flat_site_has_its_layers():
    site = flat()
    got, brick = volumes(site.mesh()), site.grid().brick
    area = (40.0 + 2.0 * site.grid().around.strip) ** 2
    assert site.grid().around.shape == "flat" and brick <= 200.0 / 4.0 / 10.0 + 1e-9
    assert got["clay"] == pytest.approx(area * 6.0)
    assert got["rock"] == pytest.approx(area * 10.0)


def test_a_body_takes_the_place_of_the_ground():
    site = flat()
    site.add(Body(Box(x=(-4, 4), y=(-3, 3), z=(-3, 1)), CONCRETE, name="block"))
    got = volumes(site.mesh())
    assert got["block"] == pytest.approx(8 * 6 * 4)
    assert got["clay"] == pytest.approx((40.0 + 2.0 * site.grid().around.strip) ** 2 * 6.0 - 8 * 6 * 3)


def test_a_tunnel_leaves_a_hole():
    site = flat(bottom=-24, brick_size=BrickSize(near=0.7), edges=Edges(shape="flat"))
    site.add(Body(Cylinder(start=(0, -10, -14), end=(0, 10, -14), radius=3), None, name="tunnel"))
    whole = (40.0 + 2.0 * site.grid().around.strip) ** 2 * 24.0
    assert whole - sum(volumes(site.mesh()).values()) == pytest.approx(np.pi * 9.0 * 20.0, rel=0.05)


def test_a_smooth_hill_has_the_volume_of_the_hill():
    hill = dict(surface=lambda x, y: 6.0 * np.exp(-((x / 12) ** 2 + (y / 12) ** 2)), size=(80, 80))
    site = flat(**hill)
    area = (80.0 + 2.0 * site.grid().around.strip) ** 2
    assert sum(volumes(site.mesh()).values()) - 16.0 * area == pytest.approx(6.0 * np.pi * 144.0, rel=0.01)
    assert len(flat(smooth_surface=False, **hill)._ground_mesh().tetrahedra) == 0


def test_the_smooth_mesh_has_no_inside_out_piece():
    site = flat(surface=lambda x, y: 5.0 * np.sin(x / 9.0) * np.cos(y / 7.0), size=(60, 60))
    mesh = site._ground_mesh()
    corners = mesh.points[mesh.tetrahedra]
    volume = np.einsum(
        "ij,ij->i",
        np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]),
        corners[:, 3] - corners[:, 0],
    )
    assert volume.min() > 0.0
    top = np.unique(mesh.tetrahedra)
    high = site.grid().height(mesh.points[top, 0], mesh.points[top, 1])
    assert (mesh.points[top, 2] <= high + 0.15).all()  # a node has the mean height of the bricks around it


def test_a_ridge_has_edges_that_are_a_section():
    site = flat(surface=lambda x, y: 8.0 * np.exp(-((x / 15) ** 2)), size=(120, 40))
    around = site.grid().around
    assert around.shape == "section" and around.along == 0
    y = site.grid().axes[1]
    line = np.linspace(-60, 60, 25)
    for side in (y[0], y[-1]):
        assert site.grid().height(line, np.full(25, side)) == pytest.approx(site.height(line, 0.0), abs=1e-6)


def test_a_layer_that_is_too_thin_for_the_bricks_is_named():
    with pytest.warns(UserWarning, match="No brick of the site lies in clay"):
        flat(ground=Layers([(0.5, "clay"), (0, "rock")])).grid()


def test_layers_can_follow_the_surface_or_lie_level():
    place = [np.zeros(3), np.zeros(3), np.array([9.0, 3.0, -3.0]), np.full(3, 10.0)]
    assert Layers([(6, "clay"), (0, "rock")], follow_surface=True).names(*place).tolist() == ["clay", "rock", "rock"]
    assert Layers([(6, "clay"), (0, "rock")], follow_surface=False).names(*place).tolist() == ["clay", "clay", "clay"]


def test_places_on_the_map():
    site = flat(center=(37.82, -122.48), heading=0.0)
    (x, y), turn = site.on_map((37.821, -122.48), 90.0)
    assert x == pytest.approx(HeightMap.meters_north(37.82, 0.001), rel=1e-3) and abs(y) < 0.1
    assert turn == pytest.approx(-90.0)
    with pytest.raises(ValueError, match="center"):
        flat().on_map((37.8, -122.4), 0.0)


def test_wrong_input_is_named():
    with pytest.raises(ValueError, match="no sand"):
        flat(ground=Layers([(3, "sand"), (0, "rock")]))
    with pytest.raises(ValueError, match="units"):
        flat(units="lbf")
    with pytest.raises(ValueError, match="kind must be"):
        Edges(kind="open")
    with pytest.raises(ValueError, match="joined"):
        flat().add(frame(), at=(0, 0), joined="glued")
    with pytest.raises(TypeError, match="build"):
        flat().add(object())


# ------------------------------------------------- structures and foundations


@pytest.mark.parametrize(
    "foundation, joined",
    [
        (Mat(thickness=1.0), "tied"),
        (Mat(thickness=1.0), "contact"),
        (Footings(width=2, thickness=1), "tied"),
        (Piles(rows=(2, 2), spacing=5, length=8, radius=0.3), "tied"),
        (None, "tied"),
    ],
)
def test_a_frame_stands_on_every_foundation(foundation, joined):
    site, model = flat(brick_size=BrickSize(near=1.0)), Model()
    placed = site.add(frame(), at=(2.0, -1.0), foundation=foundation, joined=joined)
    site.build(model)
    mesh = model.assembled_mesh
    feet = placed.feet()["columns"]
    assert feet[:, :2].mean(0) == pytest.approx((2.0, -1.0))
    if foundation is None:
        assert len(placed.contacts) == 0
    else:
        assert any(kind.owner is not None for kind in site.grid().kinds)
    assert bool(placed.contacts) == (joined == "contact")
    own = [model.meshpart.get(name).tag for name in placed.parts]
    regions = np.asarray(mesh.cell_data["Region"])[np.isin(mesh.cell_data["MeshPartTag_celldata"], own)]
    assert all(model.region.get(int(tag)).damping is not None for tag in np.unique(regions))
    assert sum(name.startswith("frame_pile") for name in placed.parts) == (4 if isinstance(foundation, Piles) else 0)


def test_a_site_is_built_once():
    site, model = flat(), Model()
    site.build(model)
    with pytest.raises(ValueError, match="already built"):
        site.build(Model())
    with pytest.raises(ValueError, match="before build"):
        site.add(frame())


def test_all_absorbing_layers_swallow_at_one_rate():
    """With a rate for every material the motion grows without end beside layered soil."""
    site, model = flat(), Model()
    site.build(model)
    rates = {model.meshpart.get(name).element.Cp for name in site._block.layers}
    assert len(site._block.layers) == 2 and rates == {max(rock.vp for rock in site.rocks)}


# ------------------------------------------------------------------- the waves


def record(step=0.01, length=2.0):
    """Return a smooth displacement in three directions."""
    time = np.arange(0.0, length, step)
    pulse = np.exp(-(((time - 0.8) / 0.12) ** 2)) * np.sin(9.0 * (time - 0.8))
    return step, 0.01 * np.array([pulse, 0.5 * pulse, 0.25 * pulse])


def test_the_motion_comes_back_at_the_measured_place():
    column = Column(0.0, [(6.0, MATERIALS["clay"]), (0.0, MATERIALS["rock"])])
    step, values = record()
    spectrum = Spectrum(step, values, 8.0, 0.5)
    back = rising_waves(spectrum, column, column, [0.0, -6.0], -20.0)
    now, _ = spectrum.sample(back, step, 2.5)
    first = int(round(spectrum.lead / step))
    assert now[0][:, first : first + 200] == pytest.approx(values, abs=2e-5)
    assert np.abs(now[1]).max() < np.abs(now[0]).max()  # the soft layer makes the surface move more


def test_the_edges_ask_for_the_motion_of_few_places():
    site = flat(size=(120, 80), edges=Edges(wave_spacing=20))
    points, inner, soil = site.wave_points()
    ring, _ = site.grid().edge(8).ring()
    assert len(points) < 0.5 * len(ring) and points[:, 2].max() == 0.0 and 0 < inner.sum() < len(inner)
    assert sum(row[0] for row in soil) == pytest.approx(16.0) and soil[0][2] == 200.0
    with pytest.raises(ValueError, match="flat ground at the edges"):
        flat(surface=lambda x, y: 0.2 * x, size=(120, 40)).wave_points()


def test_the_places_between_are_filled_in(tmp_path):
    import h5py

    from femora.tools.sites._sides import write_sides

    site = flat(size=(120, 80), edges=Edges(wave_spacing=12))
    points, _, _ = site.wave_points()
    ring, _ = site.grid().edge(8).ring()
    time = np.arange(0.0, 1.0, 0.02)

    def wave(places):
        phase = 2.0 * np.pi * (3.0 * time - (places @ (0.6, 0.5, 0.7))[:, None] / 150.0)
        return np.stack([np.sin(phase), np.cos(phase), 0.5 * np.sin(phase)], 1)

    motion = SimpleNamespace(points=points, time=time, step=0.02, read=lambda name, rows: wave(points[rows]))
    write_sides(str(tmp_path / "sides.h5drm"), site, motion)
    with h5py.File(tmp_path / "sides.h5drm") as file:
        places, got = file["DRM_Data/xyz"][:], file["DRM_Data/displacement"][:]
    assert len(places) == len(ring)
    assert np.abs(got.reshape(len(places), 3, -1) - wave(places)).max() < 0.01


# ----------------------------------------------------------------- whole runs


def solver():
    """Return whether a solver that can run these models is there."""
    return bool(os.environ.get("FEMORA_FEMORAX"))


@pytest.mark.skipif(not solver(), reason="needs FEMORA_FEMORAX, the solver to test with")
@pytest.mark.parametrize("edges", ["absorbing", "laminar"])
def test_free_ground_moves_as_it_was_told(edges, tmp_path):
    import h5py

    step, values = record()
    motion = SimpleNamespace(
        points=np.zeros((1, 3)), heading=90.0, step=step, is_block=False, read=lambda name, place: values
    )
    site, model = flat(edges=Edges(kind=edges, layers=6), fmax=6.0, brick_size=2.0), Model(model_path=str(tmp_path))
    site.build(model)
    site.shake(model, motion, record=0.02)
    results = model.run(output_dir=str(tmp_path), show_output=False, device="cpu", threads=4)
    with h5py.File(results[site.recorders["ground"]].path) as file:
        group = file["VTKHDF"]
        count, times = int(group["NumberOfPoints"][0]), group["Steps/Values"][:]
        points = group["Points"][:count]
        moves = group["PointData/displacement"][:].reshape(len(times), count, 3)
    middle = np.abs(points[:, :2]).sum(1).argmin()
    got = moves[:, middle] - (0.0 if edges == "absorbing" else moves[-1, middle])
    want = np.array([np.interp(times - site.lead, np.arange(200) * step, row, right=0.0) for row in values]).T
    if edges == "absorbing":
        assert np.abs(got - want).max(0) == pytest.approx(0.0, abs=0.03 * np.abs(want).max())
    assert np.abs(moves - moves[:, middle][:, None]).max() < 0.08 * np.abs(want).max()


@pytest.mark.parametrize("wish", [None, 1.0e-7])
def test_a_structure_can_ask_for_a_better_balance(wish, tmp_path):
    step, values = record()
    motion = SimpleNamespace(
        points=np.zeros((1, 3)), heading=90.0, step=step, is_block=False, read=lambda name, place: values
    )
    site, model, building = flat(brick_size=2.0, edges=Edges(layers=2)), Model(model_path=str(tmp_path)), frame()
    if wish:
        building.rest_tolerance = wish
    site.add(building, at=(0, 0), foundation=Mat(1.0))
    site.build(model)
    site.shake(model, motion)
    rests = [item["component"] for item in model.process if type(item["component"]).__name__ == "GravityStage"]
    assert rests[-1].tolerance == wish


# ------------------------------------------------------------- your own mesh


def shuffled(site, seed=3):
    """Return the ground of a site as another program might give it: other orders, another zero point, names."""
    mesh, rng = site.mesh(), np.random.default_rng(seed)
    order = rng.permutation(mesh.n_points)
    back = np.argsort(order)
    names = np.array(["", *mesh.field_data["names"]])[np.asarray(mesh.cell_data["material"])]
    bricks, pieces = back[mesh.cells_dict[12]], back[mesh.cells_dict[10]]
    turns = ([1, 2, 3, 0, 5, 6, 7, 4], [4, 5, 6, 7, 0, 1, 2, 3], [3, 2, 1, 0, 7, 6, 5, 4], [0, 4, 5, 1, 3, 7, 6, 2])
    for k, turn in enumerate(turns):
        bricks[k::5] = bricks[k::5][:, turn]
    pieces[::2] = pieces[::2][:, [1, 0, 2, 3]]
    out = pv.UnstructuredGrid({12: bricks, 10: pieces}, np.asarray(mesh.points)[order] + [500.0, -90.0, 0.0])
    out.cell_data["material"] = np.concatenate([names[mesh.celltypes == 12], names[mesh.celltypes == 10]])
    return out


def test_a_site_from_a_mesh_is_the_same_site():
    made = flat(size=(48, 40), surface=lambda x, y: 4.0 * np.exp(-((x / 9.0) ** 2 + (y / 9.0) ** 2)))
    own = Site.from_mesh(shuffled(made), MATERIALS, fmax=4.0)
    grid, other = made.grid(), own.grid()
    assert own.bottom == made.bottom and own.size == pytest.approx([np.ptp(axis) for axis in grid.axes[:2]])
    for axis, same in zip(grid.axes, other.axes):
        assert same == pytest.approx(axis[: len(same)], abs=1e-4)  # the lines inside the hill are not at the edges
    a, b = grid.edge(2), other.edge(2)
    for one, two in zip(a.ring(), b.ring()):
        assert two == pytest.approx(one, abs=1e-4)
    kind = a.kind[:, :, : b.kind.shape[2]]
    assert (kind[[0, -1]] == b.kind[[0, -1]]).all() and (kind[:, [0, -1]] == b.kind[:, [0, -1]]).all()
    assert volumes(own.mesh()) == pytest.approx(volumes(made.mesh()))
    assert own.height(18.0, 3.0) == pytest.approx(made.height(18.0, 3.0), abs=0.3)
    layers, same = grid.column(1.0, 1.0).layers, other.column(1.0, 1.0).layers
    assert [thickness for thickness, _ in same] == pytest.approx([thickness for thickness, _ in layers], abs=0.8)
    model = Model()
    own.build(model)
    assert model.assembled_mesh.n_points > other.edge(8).ring()[0].shape[0]


def test_a_mesh_must_be_a_box_outside():
    made = flat(size=(48, 40), surface=lambda x, y: 4.0 * np.exp(-((x / 9.0) ** 2 + (y / 9.0) ** 2)))
    good = shuffled(made)
    with pytest.raises(ValueError, match="materials has no clay"):
        Site.from_mesh(good, {"rock": Rock(vs=800, density=2200)})
    centers = good.cell_centers().points
    hole = good.extract_cells(np.flatnonzero(centers[:, 0] > centers[:, 0].min() + 1.0))
    gap = good.extract_cells(np.arange(1, good.n_cells)[np.argsort(centers[1:, 2])][1:].tolist() + [0])
    assert Site.from_mesh(hole, MATERIALS).size[0] < Site.from_mesh(good, MATERIALS).size[0]
    with pytest.raises(ValueError, match="straight rows"):
        Site.from_mesh(gap, MATERIALS)
    moved = good.copy()
    points = np.array(moved.points)
    points[points[:, 0].argmin(), 2] += 0.4
    moved.points = points
    with pytest.raises(ValueError, match="straight bricks"):
        Site.from_mesh(moved, MATERIALS)
    site = Site.from_mesh(good, MATERIALS, fmax=4.0)
    site.add(frame(), at=(0, 0), foundation=Mat(thickness=1.0))
    with pytest.raises(ValueError, match="your own mesh"):
        site.grid()


def test_the_finder_finds_what_a_full_search_finds():
    mesh = flat(surface=lambda x, y: 0.1 * x, edges=Edges(kind="fixed"))._ground_mesh()
    finder, rng = Finder(mesh), np.random.default_rng(1)
    middle = mesh.points[mesh.bricks].mean(1)
    for k in rng.integers(0, len(middle), 40):
        assert set(finder.corners(middle[k])) <= set(mesh.bricks[k])
        assert finder.corners(middle[k], [mesh.brick_kind[k] + 1]) is None
    assert finder.corners(np.array([0.0, 0.0, 500.0])) is None and finder.corners(np.array([-900.0, 0.0, 0.0])) is None


# ------------------------------------------------------------ the Golden Gate


def test_the_golden_gate_has_its_rocks_sea_floor_and_place():
    site = GoldenGateSite()
    bridge = GoldenGateBridge()
    (x, y), turn = site.on_map(bridge.location, bridge.compass)
    assert (x, y) == pytest.approx((-950.0, 0.0), abs=0.05) and turn == 0.0
    names = rock_at(np.array([-600.0, 100.0, 500.0, 800.0]), np.zeros(4), np.array([-50.0, -150.0, -50.0, -100.0]))
    assert names.tolist() == ["serpentine", "greenstone", "greenstone", "chert"]
    south, middle, north = site.height(np.array([-950.0, 0.0, 1010.0]), np.zeros(3))
    assert -5.0 < south < 20.0 and middle < -80.0 and north > 30.0


def test_the_golden_gate_bridge_brings_its_concrete():
    site = GoldenGateSite(brick_size=BrickSize(near=2.5, far=24), fmax=1.0)
    site.add(GoldenGateBridge())
    solid = volumes(site.mesh())
    drawn = {"south_pier": 111800.0, "north_pier": 17100.0, "south_anchorage": 52360.0, "north_anchorage": 52360.0}
    for name, volume in drawn.items():
        assert solid[f"golden_gate_bridge_{name}"] == pytest.approx(volume, rel=0.05)


def test_the_golden_gate_bridge_stands_on_its_concrete():
    site = GoldenGateSite(brick_size=BrickSize(near=5, far=24), fmax=1.0, edges=Edges(strip=240, layers=2))
    bridge = GoldenGateBridge()
    site.add(bridge)
    model = Model()
    site.build(model)
    points, tags = np.asarray(model.assembled_mesh.points), model.get_start_node_tag()
    leg = points[bridge.support_nodes("south_tower")[0] - tags]
    assert leg == pytest.approx([343.02 - 950.0, -13.716, 13.41], abs=0.3)
    linked = {c.master_node for c in model.constraint.mp if type(c).__name__ == "RigidLink"}
    for support in ("south_tower", "north_tower", "south_anchorage", "north_anchorage"):
        assert set(bridge.support_nodes(support)) <= linked

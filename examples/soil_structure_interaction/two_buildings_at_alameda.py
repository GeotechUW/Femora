"""Two steel buildings on soft mud at Alameda, one on piles and one on a slab, in a scenario earthquake.

The fault plane is made up. It lies close to the Hayward Fault: this is a scenario, not a
forecast. The motion is computed for the whole site, so the waves come from all sides.
It needs an NVIDIA graphics card and about 20 minutes.
"""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:earthquake]
import femora as fm
from femora import waves
from femora.tools.buildings import ConventionalSteelBracedFrame
from femora.tools.sites import Layers, Mat, Piles, Rock, Site, Soil

fault = waves.Fault.straight(center=(37.67, -122.07), direction=144, length=54e3, top=3000)
quake = waves.Earthquake(fault, waves.RandomSlip(magnitude=6.8, seed=1))
# --8<-- [end:earthquake]

# --8<-- [start:buildings]
five_story = ConventionalSteelBracedFrame(
    name_prefix="five_story",
    num_stories=5,
    x_bays=[6.0, 6.0, 6.0],
    y_bays=[6.0, 6.0, 6.0],
    story_heights=[3.5, 3.5, 3.5, 3.5, 3.5],
    floor_masses=[200.0, 200.0, 200.0, 200.0, 200.0],
)
three_story = ConventionalSteelBracedFrame(
    name_prefix="three_story",
    num_stories=3,
    x_bays=[6.0, 6.0, 6.0],
    y_bays=[6.0, 6.0],
    story_heights=[3.5, 3.5, 3.5],
    floor_masses=[150.0, 150.0, 150.0],
)
# --8<-- [end:buildings]

# --8<-- [start:site]
model = fm.Model(model_name="two_buildings_at_alameda")
site = Site(
    ground=Layers([(4, "fill"), (8, "mud"), (48, "clay"), (0, "rock")]),
    materials={
        "fill": Soil(vs=180, density=1800),
        "mud": Soil(vs=100, density=1600, strength=20e3),
        "clay": Soil(vs=300, density=1900),
        "rock": Rock(vs=800, density=2200),
    },
    size=(200, 200),
    bottom=-80,
    center=(37.785, -122.310),
    fmax=2.5,
)
site.add(five_story, at=(-20, 0), foundation=Piles(rows=(3, 3), spacing=4, length=18, radius=0.3))
site.add(three_story, at=(20, 0), foundation=Mat(thickness=1.5))
site.build(model)
# --8<-- [end:site]

# --8<-- [start:shake]
motion = waves.simulate(waves.Crust.bay_area(), quake, site, fmax=2.5, duration=45.0, output="alameda.h5drm")
site.shake(model, motion)
results = model.run()

print("Results of the five-storey building:", results[site.recorders["five_story"]].path)
print("Results of the three-storey building:", results[site.recorders["three_story"]].path)
print("Results of the ground:", results[site.recorders["ground"]].path)
# --8<-- [end:shake]

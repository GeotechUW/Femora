"""An empty tunnel through a hill, with waves that come from below.

It needs an NVIDIA graphics card and about two minutes.
"""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:hill]
import numpy as np

import femora as fm
from femora import waves
from femora.tools.sites import Body, Cylinder, Layers, Rock, Site, Soil


def hill(x, y):
    """Height of the ground: a round hill, 40 m high."""
    return 40.0 * np.exp(-((x / 90.0) ** 2 + (y / 90.0) ** 2))


model = fm.Model(model_name="tunnel_through_a_hill")
site = Site(
    surface=hill,
    ground=Layers([(6, "soil"), (0, "rock")], follow_surface=True),
    materials={"soil": Soil(vs=250, density=1900), "rock": Rock(vs=900, density=2300)},
    size=(400, 400),
    bottom=-60,
    center=(37.86, -122.22),
)
# --8<-- [end:hill]

# --8<-- [start:tunnel]
shape = Cylinder(start=(0, -200, 0), end=(0, 200, 0), radius=5)
site.add(Body(shape, None, name="tunnel"))
site.build(model)
# --8<-- [end:tunnel]

# --8<-- [start:shake]
fault = waves.Fault.straight(center=(37.67, -122.07), direction=144, length=54e3, top=3000)
quake = waves.Earthquake(fault, waves.RandomSlip(magnitude=6.8, seed=1))
place = waves.Stations([(0, 0, 0)], center=site.center)
motion = waves.simulate(waves.Crust.bay_area(), quake, place, fmax=5.0, duration=20.0, output="rock.h5")

site.shake(model, motion)
results = model.run()

print("Results of the ground:", results[site.recorders["ground"]].path)
# --8<-- [end:shake]

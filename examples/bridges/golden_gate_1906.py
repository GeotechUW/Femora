"""The Golden Gate Bridge on its real ground in the San Francisco earthquake of 1906.

Three steps: the fault gives the motion of the rock at the bridge, the site turns it into waves
in the ground, and the bridge stands in that ground. It needs an NVIDIA graphics card with
about 32 GB of memory. The motion takes less than a minute, and the shaking about three hours.
"""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:earthquake]
import femora as fm
from femora import waves
from femora.tools.bridges import GoldenGateBridge
from femora.tools.sites import GoldenGateSite

quake = waves.SanAndreas1906(version=1)


def franciscan(depth):
    """Rock beside the San Andreas Fault (Brocher, 2005), on 100 m of the bridge's serpentine."""
    z = depth / 1000.0
    vp = 2.5 + 1.963 * z - 0.424 * z**2 + 0.043 * z**3 - 0.002 * z**4 + 0.0000335 * z**5
    if z >= 9.0:
        vp = 6.0 + 0.01 * (z - 9.0)
    vs = 0.7858 - 1.2344 * vp + 0.7949 * vp**2 - 0.1238 * vp**3 + 0.0064 * vp**4
    if z < 0.1:
        vp, vs = 2.25, 1.2
    q = -16.0 + 104.13 * vs - 25.225 * vs**2 + 8.2184 * vs**3
    return 1000.0 * vp, 1000.0 * vs, 2670.0, 2.0 * q, q


rock = waves.Crust.from_profile(franciscan, cuts=[0, 100, 250, 500, 1000, 2000, 4000, 9000])
# --8<-- [end:earthquake]

# --8<-- [start:site]
model = fm.Model(model_name="golden_gate_1906")
site = GoldenGateSite()
bridge = GoldenGateBridge()
site.add(bridge)
site.build(model)
# --8<-- [end:site]

# --8<-- [start:shake]
place = waves.Stations([(0, 0, 0)], center=site.center, heading=site.heading)
motion = waves.simulate(rock, quake, place, fmax=5.0, duration=180.0, output="rock.h5")

site.shake(model, motion)
results = model.run()
# --8<-- [end:shake]

# --8<-- [start:results]
with bridge.get_results(results[site.recorders["golden_gate_bridge"]]) as response:
    for direction in ("longitudinal", "transverse", "vertical"):
        deck = response.deck_displacement(direction)
        print("The deck moves up to %.2f m, %s" % ((deck - deck.iloc[0]).abs().max().max(), direction))
# --8<-- [end:results]

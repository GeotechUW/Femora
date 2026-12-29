"""The Golden Gate Bridge in the Loma Prieta earthquake of 1989, as an instrument at the bridge recorded it.

No fault is needed here: the record is turned into the wave from below that gives the recorded
motion at the instrument. It needs an NVIDIA graphics card with about 40 GB of memory and about
half an hour.
"""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:motion]
import femora as fm
from femora import waves
from femora.tools.bridges import GoldenGateBridge
from femora.tools.sites import GoldenGateSite

record = fm.examples.input("motions/golden_gate_1989")
motion = waves.Motion.from_record([record / "north.smc", record / "west.smc", record / "up.smc"])
# --8<-- [end:motion]

# --8<-- [start:site]
model = fm.Model(model_name="golden_gate_1989")
site = GoldenGateSite()
bridge = GoldenGateBridge()
site.add(bridge)
site.build(model)
# --8<-- [end:site]

# --8<-- [start:shake]
# The instrument stood 160 m south of the bridge's zero point, which is 950 m south of the site's middle.
site.shake(model, motion, measured_at=(-1110, 0), duration=26.0)
results = model.run()
# --8<-- [end:shake]

# --8<-- [start:results]
with bridge.get_results(results[site.recorders["golden_gate_bridge"]]) as response:
    for direction in ("longitudinal", "transverse", "vertical"):
        deck = response.deck_displacement(direction)
        print("The deck moves up to %.3f m, %s" % ((deck - deck.iloc[0]).abs().max().max(), direction))
# --8<-- [end:results]

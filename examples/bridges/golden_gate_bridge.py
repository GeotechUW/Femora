"""Build the Golden Gate Bridge and bring it to rest under its own weight."""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:build]
from femora import Model
from femora.tools.bridges import GoldenGateBridge

model = Model(model_name="golden_gate_bridge")

bridge = GoldenGateBridge()
parts = bridge.build(model)
# --8<-- [end:build]

# --8<-- [start:assembly]
names = [part.user_name for part in parts.values()]
model.assembler.create_section(meshparts=names, num_partitions=1)
model.assembler.assemble(merge_points=True)

bridge.fix_supports(model)
# --8<-- [end:assembly]

# --8<-- [start:gravity]
recorder = bridge.get_recorders(model)
weight = bridge.create_dead_load(model)
gravity = model.analysis.gravity()

model.process.add_step(recorder, "Record the bridge")
model.process.add_step(weight, "Weight of the bridge")
model.process.add_step(gravity, "Bring the bridge to rest")

results = model.run()
# --8<-- [end:gravity]

# --8<-- [start:results]
with bridge.get_results(results[recorder]) as response:
    tension = response.cable_tension()
    deck = response.deck_displacement("vertical")
    towers = response.tower_displacement("longitudinal")
    reactions = response.support_reactions()

print("Tension of the main cables: %.0f to %.0f kN" % (tension.iloc[-1].min(), tension.iloc[-1].max()))
print("Deck at mid-span moves up by %.2f m" % deck.iloc[-1].max())
print("South tower top moves %.3f m" % towers["south_tower"].iloc[-1])
print("North tower top moves %.3f m" % towers["north_tower"].iloc[-1])
print("Weight of the bridge: %.0f kN" % reactions.xs("vertical", level="direction", axis=1).iloc[-1].sum())
# --8<-- [end:results]

# --8<-- [start:assumptions]
for assumption in bridge.assumptions:
    print("-", assumption)
# --8<-- [end:assumptions]

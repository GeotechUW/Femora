"""Two faults and two sites: the second fault breaks 8 seconds after the first, and both sites feel both.

The first fault is the San Andreas Fault in 1906, the second one is made up: a scenario, not
a forecast. It needs an NVIDIA graphics card.
"""

# Units are metres, kN, tonnes and seconds.

# --8<-- [start:earthquakes]
import femora as fm
from femora import waves
from femora.tools.sites import Layers, Rock, Site, Soil

first = waves.SanAndreas1906()
fault = waves.Fault.straight(center=(37.67, -122.07), direction=144, length=54e3, top=3000)
second = waves.Earthquake(fault, waves.RandomSlip(magnitude=6.8, seed=1))
both = first + second.delayed(8.0)
# --8<-- [end:earthquakes]

# --8<-- [start:sites]
soft = Site(
    name="soft",
    ground=Layers([(12, "mud"), (48, "clay"), (0, "rock")]),
    materials={
        "mud": Soil(vs=120, density=1600),
        "clay": Soil(vs=300, density=1900),
        "rock": Rock(vs=800, density=2200),
    },
    size=(80, 80),
    bottom=-80,
    center=(37.785, -122.310),
    fmax=2.0,
)
firm = Site(
    name="firm",
    ground=Layers([(10, "gravel"), (0, "rock")]),
    materials={"gravel": Soil(vs=400, density=2000), "rock": Rock(vs=800, density=2200)},
    size=(80, 80),
    bottom=-60,
    center=(37.800, -122.460),
    fmax=2.0,
)
soft_model = fm.Model(model_name="soft_site")
soft.build(soft_model)
firm_model = fm.Model(model_name="firm_site")
firm.build(firm_model)
# --8<-- [end:sites]

# --8<-- [start:motions]
rock = waves.Crust.bay_area()
at_soft, at_firm = waves.simulate(rock, both, [soft, firm], fmax=2.0, duration=180.0, output="both.h5drm")
# --8<-- [end:motions]

# --8<-- [start:shake]
soft.shake(soft_model, at_soft)
soft_results = soft_model.run()

firm.shake(firm_model, at_firm)
firm_results = firm_model.run()

print("Ground at the soft site:", soft_results[soft.recorders["ground"]].path)
print("Ground at the firm site:", firm_results[firm.recorders["ground"]].path)
# --8<-- [end:shake]

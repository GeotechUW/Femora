"""The motion of an earthquake at one place on rock, and its response spectrum.

The fault plane is made up. It lies close to the Hayward Fault: this is a scenario, not a
forecast. It runs on a normal computer in seconds, without a graphics card.
"""

# Units are metres and seconds.

# --8<-- [start:fault]
from femora import waves

fault = waves.Fault.straight(
    center=(37.67, -122.07),
    direction=144,
    length=54e3,
    top=3000,
    bottom=15000,
    dip=90,
    type="right-lateral",
)
# --8<-- [end:fault]

# --8<-- [start:earthquake]
slip = waves.RandomSlip(magnitude=6.8, seed=1)
quake = waves.Earthquake(fault, slip)
# --8<-- [end:earthquake]

# --8<-- [start:crust]
crust = waves.Crust.bay_area()
# --8<-- [end:crust]

# --8<-- [start:motion]
alameda = waves.Stations([(0, 0, 0)], center=(37.785, -122.310), heading=90)
motion = waves.simulate(
    crust,
    quake,
    alameda,
    fmax=2.5,
    duration=45.0,
    output="alameda_rock.h5",
)
# --8<-- [end:motion]

# --8<-- [start:look]
east, north, up = motion.read("acceleration", points=0)
print("Largest acceleration to the east:", round(abs(east).max(), 2), "m/s²")

periods = [0.5, 1.0, 2.0, 4.0]
spectrum_east, spectrum_north, spectrum_up = motion.spectrum(periods, damping=0.05, points=0)
for period, value in zip(periods, spectrum_east):
    print("Period", period, "s:", round(value, 2), "m/s²")
# --8<-- [end:look]

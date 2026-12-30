---
title: Simulate an Earthquake
---

# How to Simulate an Earthquake with Femora

<link rel="stylesheet" href="../../stylesheets/femora-plot.css">
<link rel="stylesheet" href="../../stylesheets/earthquake-figures.css">
<script type="module" src="../../javascripts/femora-plot.js?v=3"></script>
<script type="module" src="../../javascripts/earthquake-figures.js"></script>

<div class="article-byline">
  <img src="https://github.com/amnp95.png?size=96" alt="">
  <div>
    <span><a href="https://github.com/amnp95">Amin Pakzad</a></span>
    <span>Updated 29 December 2026 with the development version of Femora</span>
  </div>
</div>

Many seismic analyses begin with a recorded ground motion at the base of the model. This article begins
earlier, at the fault where the earthquake starts. Femora describes the earthquake, computes how its waves
travel through the rock, and shakes the soil and the building with them.

Such a simulation has five parts. Each part answers one question about the problem, and each one is an object
in Femora.

| Part | What it describes | In Femora |
| --- | --- | --- |
| The fault | Where the ground can break | `Fault` |
| The earthquake | How large the break is and how it spreads | `RandomSlip`, `Earthquake` |
| The crust | The rock between the fault and the site | `Crust` |
| The place | Where the motion is computed | `Stations`, `Site` |
| The building | What stands on the ground | `site.add` |

The example is a site in Alameda, California, 10 km from a fault. The plane of this fault is made up. It lies
close to the Hayward Fault, so the earthquake is a scenario and not a forecast. The first four parts run in
about two seconds on eight processor cores. The last part, a complete model with soil and two buildings, needs
a large computer.

<div class="tutorial-actions" markdown>
[:material-code-braces: Steps 1 to 4](https://github.com/GeotechUW/Femora/blob/main/examples/site_response/earthquake_at_a_place.py){ .tutorial-action .tutorial-action--source target="_blank" rel="noopener" }
[:material-code-braces: Step 5](https://github.com/GeotechUW/Femora/blob/main/examples/soil_structure_interaction/two_buildings_at_alameda.py){ .tutorial-action .tutorial-action--source target="_blank" rel="noopener" }
</div>

!!! note "Version"
    This article uses parts of Femora that are newer than version 0.4.0. The program that computes the waves is
    not in the installed package yet. Until the next release it has to be built from
    [its source code](https://github.com/amnp95/FemoraX/tree/master/waves).

## Step 1. The fault

A fault is a surface in the crust along which two blocks of rock can slide past each other. Most of the time
the two sides are locked. Femora describes a fault as a line on the map with a wall below it.

| Input | Meaning |
| --- | --- |
| `center`, `direction` | The middle of the line, as latitude and longitude, and the compass direction of the line. A direction of 0 is north and 90 is east. |
| `length` | The length of the line. |
| `top`, `bottom` | The depth of the upper and the lower edge of the wall. Below about 15 km most rock is too hot to break suddenly. |
| `dip` | The slope of the wall. A dip of 90° is a vertical wall. |
| `type` | How the two sides move. On a `right-lateral` fault the other side moves to the right, from wherever you look. On a `reverse` fault the block above the wall is pushed up, and on a `normal` fault it sinks. |

The figure shows a block of the crust with the wall inside it. The dark line on the ground is the line on the map.
The small circle shows its compass direction, and the short stroke in the circle points to the side to which the
wall falls. The code below the figure always describes the same fault.

<earthquake-fault>The fault is a vertical wall, 54 km long, between 3 and 15 km depth.</earthquake-fault>

A `Fault` has no magnitude, because the same fault can break in a small earthquake today and in a large one
later. Its area only limits how large the earthquake can be. The figure uses the common rule
$M = 4 + \log_{10} A$, where $A$ is the area in square kilometers [1]. The dimensions of real faults are
published, for example in the Quaternary Fault and Fold Database of the U.S. Geological Survey.

## Step 2. The earthquake

An earthquake begins when the two sides of the fault start to slide. The slip starts at one point, which is
called the hypocenter, and spreads along the fault at two to three kilometers per second. The slip is not the
same everywhere. Some parts of the fault slide by several meters and other parts hardly move.

`RandomSlip` makes an earthquake of a given magnitude. It follows a published recipe that was calibrated with
earthquakes in the western United States [2]. The `seed` is the number of the random earthquake. A different
seed gives a different earthquake of the same magnitude. The same seed gives the same earthquake again, as
long as the highest frequency of the simulation in step 4 stays the same.

<earthquake-break src="../../assets/articles/earthquake-simulation/">The break starts at the hypocenter and needs about 16 seconds to cross the 54 km long fault.</earthquake-break>

The length of the fault in this figure changes with the magnitude, because a larger earthquake needs a larger
fault. If a large magnitude is given to a small fault, the slip becomes too large and the computed motion is
too strong.

Femora cuts the fault into many small points, about 9,000 in this example. Each point sends out its own waves
when the break reaches it. A site therefore does not feel one single shock. It feels the waves of all points,
and each of them arrives at its own time. This is the reason why the shaking lasts much longer than the slip of
any single point.

An earthquake that really happened can be given as a table with `SlipTable`. The San Francisco earthquake of
1906 is ready to use as `SanAndreas1906()`.

## Step 3. The crust

The waves start in hard rock and end in softer rock near the ground. A wave becomes slower when it enters
softer rock, and its amplitude grows. The crust is therefore described by flat layers. Each layer has a
thickness, the speeds of the two kinds of waves, a density and a damping.

```python
--8<-- "examples/site_response/earthquake_at_a_place.py:crust"
```

<femora-plot src="../../assets/articles/earthquake-simulation/results.json" name="crust" size="compact" decimals="1">The shear waves travel at 0.5 km/s at the ground and at 3.4 km/s in 5 km depth.</femora-plot>

`Crust.bay_area()` is a published model of the San Francisco Bay Area. For another region the layers are given
as a list, from the ground down.

```python
crust = waves.Crust([
    # thickness (m), pressure and shear wave speed (m/s), density (kg/m³), damping of both waves (Q)
    (500.0, 2000.0, 1000.0, 2100.0, 200.0, 100.0),
    (4500.0, 5000.0, 2900.0, 2600.0, 600.0, 300.0),
    (0.0, 6200.0, 3600.0, 2700.0, 600.0, 300.0),  # everything below
])
```

A high value of $Q$ means little damping. The damping ratio is $1/(2Q)$.

## Step 4. The motion at a place

`simulate` adds the waves of all points at the place where the motion is needed. `Stations` are single places,
like seismometers.

```python
--8<-- "examples/site_response/earthquake_at_a_place.py:motion"
```

The input `fmax` is the highest frequency of the motion. A higher value needs more points on the fault and more
time. The `duration` must be long enough for the slowest waves to arrive.

The result is read as a time history or as a response spectrum. The spectrum gives the largest acceleration of
buildings with different natural periods.

```python
--8<-- "examples/site_response/earthquake_at_a_place.py:look"
```

The next figure shows the same earthquake as the figure in step 2. Each circle on the map is a place beside the
fault, and a larger circle means a stronger motion. Select a place to see its time history and its spectrum.

<earthquake-motion src="../../assets/articles/earthquake-simulation/">At our site, 9.6 km from the fault, the ground moves at most 21 cm/s.</earthquake-motion>

Three observations are important for engineering practice. The motion becomes weaker with the distance. In the
first earthquake of magnitude 6.8 the largest velocity is 56 cm/s on average in the first row of the map and
7 cm/s in the last row. The direction of the break also matters. In the second row the ground moves with 10 cm/s
beside the hypocenter, but with 43 and 54 cm/s at the two outer places, although these lie farther from the fault.
The break runs towards them, and its waves arrive close together. Finally, the other earthquakes of the same
magnitude give different spectra at the same place. At our site the values at a period of 1 s differ by a factor
of two.

One simulation is therefore only one possible earthquake. A study should use several seeds, in the same way as
a design uses several ground motion records.

## Step 5. The site and the building

The motion of step 4 is the motion of rock. The ground in this example is softer. A layer of fill lies on 8 m of
mud, and stiff clay follows below down to the rock. A `Site` describes these layers, and Femora cuts them into
bricks. `site.add` places a building on the ground and connects its foundation with the soil.

=== "1. Site and foundations"

    ```python
    --8<-- "examples/soil_structure_interaction/two_buildings_at_alameda.py:site"
    ```

=== "2. Buildings"

    ```python
    --8<-- "examples/soil_structure_interaction/two_buildings_at_alameda.py:buildings"
    ```

=== "3. Shaking"

    ```python
    --8<-- "examples/soil_structure_interaction/two_buildings_at_alameda.py:shake"
    ```

![Cut through a part of the model. Fill, mud, clay and rock lie below each other. The five-story building stands on piles that reach through the mud into the clay, the three-story building on a concrete slab.](../assets/articles/earthquake-simulation/model.webp)

The picture shows a part of the model, cut through the middle of the buildings. From top to bottom the layers
are fill, mud, clay and rock. The five-story building stands on nine piles that end in the clay. The
three-story building stands on a concrete slab.

In this step `simulate` receives the site in place of the stations. It computes the motion at all points along
the sides and the bottom of the model, so the waves enter the model from all sides as they do in the ground.
Waves that leave the model are absorbed at its edges.

<div class="plot-row plot-cols-2">
<femora-plot src="../../assets/articles/earthquake-simulation/results.json" name="ground" decimals="1">At a period of 1 s the acceleration on the mud is 8.8 m/s², on rock it is 3.5 m/s².</femora-plot>
<femora-plot src="../../assets/articles/earthquake-simulation/results.json" name="roofs" decimals="1">The roof of the five-story building moves at most 8.1 cm against its foundation.</femora-plot>
</div>

The left figure compares the response spectra on rock and on the soft ground, both to the east. At a period of
1 s the acceleration grows from 3.5 to 8.8 m/s². At 0.5 s it falls from 12.3 to 8.7 m/s². The mud has a small
strength, and soil that yields cannot pass on larger forces. The right figure shows how far the two roofs move
to the east against their foundations. The largest displacement is 8.1 cm for the five-story building and
1.2 cm for the three-story building.

This analysis takes 18 minutes on one NVIDIA H200 and one and a half hours on a computer with 144 processor
cores.

## How far the results can be trusted

The waves were compared with nine recorded earthquakes in the Bay Area with magnitudes from 4.2 to 6.0. With the
sources that the Berkeley Seismological Laboratory publishes, Femora explains 80 to 95 % of the recorded slow
waves, with periods above 20 s. Berkeley's own computations explain 76 to 93 %. The strength of the motion was
compared with four ground motion models that are used in design. For 24 random earthquakes and places within
25 km of the fault, the median spectral accelerations at periods from 1 to 5 s lie between 0.75 and 1.55 times
those of the models. The [complete comparison](https://github.com/amnp95/FemoraX/blob/master/waves/docs/results.md)
is published with the program.

The method also has limits that the user should know.

- The layers of the crust are flat. Hills and valleys can be part of the site, but they do not change the waves on
  their way to it. The motion is too strong at distances above 45 km.
- Waves faster than about 2 Hz are too weak. The results should not be used for stiff buildings with short periods.
- The incoming waves are computed for ground that does not yield. When soft soil yields strongly, the motion at the
  edges of the model is only an approximation.
- A random earthquake shows what is possible. It does not predict what will happen.

## Where to go next

The other examples in the `examples` folder of Femora use the same five parts. They include a
[tunnel in a hill](https://github.com/GeotechUW/Femora/blob/main/examples/soil_structure_interaction/tunnel_through_a_hill.py),
[two faults that break one after the other](https://github.com/GeotechUW/Femora/blob/main/examples/site_response/two_faults_and_two_sites.py)
and the [Golden Gate Bridge in the earthquake of 1906](https://github.com/GeotechUW/Femora/blob/main/examples/bridges/golden_gate_1906.py).
All inputs are described in the reference of [femora.waves](../reference/waves/index.md) and
[femora.tools.sites](../reference/tools/sites/index.md).

## References

1. Hanks, T. C., and Bakun, W. H. (2002). A bilinear source-scaling model for M-log A observations of continental
   earthquakes. *Bulletin of the Seismological Society of America*, 92(5), 1841-1846.
2. Graves, R., and Pitarka, A. (2016). Kinematic ground-motion simulations on rough faults including effects of 3D
   stochastic velocity perturbations. *Bulletin of the Seismological Society of America*, 106(5), 2136-2153.

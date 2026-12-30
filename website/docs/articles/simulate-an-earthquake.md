---
template: article.html
title: How to Simulate an Earthquake with Femora
author: Amin Pakzad
github: amnp95
date: December 29, 2026
description: >-
  From a fault to the motion of the ground. The article explains how an earthquake is described, why the crust is made of
  layers, and how the waves of thousands of small sources are computed and added.
hide:
  - navigation
  - toc
---

<script type="module" src="../../javascripts/femora-plot.js?v=3"></script>
<script type="module" src="../../javascripts/earthquake-figures.js?v=3"></script>
<script type="module" src="../../javascripts/wave-figures.js?v=1"></script>
<link rel="stylesheet" href="../../stylesheets/femora-plot.css">

<div class="abstract" markdown>
**Abstract**
The ground motion of an earthquake can be computed from its source. This article explains the method from the beginning.
It first describes what happens on a fault, and how the slip of the fault is expressed in numbers. It then explains why
the crust of the Earth is modeled by layers, and how waves change on their way through them. The main part shows how the
motion at any place is computed. The waves of a small source are written as a sum of plane waves, each plane wave is
followed through the layers exactly, and the motions of all parts of the fault are added. Every step is shown with its
equations, with the input that controls it in Femora, and with figures that can be changed by the reader.
</div>

## Introduction

Most seismic analyses begin with a recorded ground motion. A record describes one earthquake at one place. For a site
close to a large fault, a record of the earthquake that matters is rarely available, because large earthquakes are rare
and seismometers are far apart. A record also contains the motion of a single point. A three-dimensional model needs the
motion along all of its sides.

The alternative is to compute the motion from the earthquake itself. Such a simulation gives the motion at every point,
and the magnitude, the distance, and the position of the earthquake can be chosen. It can also answer questions that a
record cannot answer, for example how the motion changes when the break starts at the other end of the fault.

The simulation consists of the four parts shown in Figure 1. The fault is the surface on which the rock breaks. The
earthquake describes how the two sides of the fault slide past each other. The crust is the rock through which the waves
travel. The result is the motion of the ground at one or many places. In Femora each part is one object, so that one part
can be exchanged while the others remain unchanged.

<figure>
<svg class="eq-scene" viewBox="0 0 720 292" role="img" aria-label="A fault deep in the crust on the left, waves that spread to the right through layers, and the motion of a place at the ground on the right">
<path class="eq-layer" fill-opacity=".1" d="M8 78H712V112H8z"/><path class="eq-layer" fill-opacity=".2" d="M8 112H712V166H8z"/><path class="eq-layer" fill-opacity=".32" d="M8 166H712V284H8z"/>
<path class="eq-wall" d="M70 128 176 112 176 210 70 226z"/><path class="fig-star" transform="translate(134 176)" d="M0-10 2.8-3.3 10-3 4.4 1.5 6.3 8.8 0 4.6-6.3 8.8-4.4 1.5-10-3-2.8-3.3z"/>
<g class="eq-wave"><path stroke-opacity=".9" d="M196 124A81 81 0 0 1 196 228"/><path stroke-opacity=".78" d="M248 122A126 126 0 0 1 248 230"/><path stroke-opacity=".66" d="M297 118A173 173 0 0 1 297 234"/><path stroke-opacity=".54" d="M346 115A221 221 0 0 1 346 237"/><path stroke-opacity=".42" d="M397 113A270 270 0 0 1 397 239"/><path stroke-opacity=".32" d="M447 112A319 319 0 0 1 447 240"/><path stroke-opacity=".24" d="M496 112A368 368 0 0 1 496 240"/></g>
<path class="eq-tip" d="M619 78l-9-15h18z"/><path class="fig-ours" d="M540 36h28l4-3 4 7 4-13 5 22 5-29 6 33 6-27 6 20 6-14 6 9 6-6 6 4 6-2h52"/>
<g class="eq-guide"><path d="M122 240V222M228 256 206 214"/></g>
<text x="122" y="257" text-anchor="middle">1  Fault</text><text x="222" y="272">2  Earthquake</text>
<text x="400" y="272" text-anchor="middle">3  Crust</text><text x="636" y="73">4  Motion</text>
</svg>
<figcaption><b>Figure 1:</b> The four parts of an earthquake simulation, not to scale.</figcaption>
</figure>

The following sections explain these parts in the same order. The example is an earthquake of magnitude 6.8 on a vertical
plane in the San Francisco Bay Area, and its motion in the city of Alameda. The plane is made up. It lies close to the
Hayward Fault, so the earthquake is a scenario and not a forecast. How the results compare with other programs and with
recorded earthquakes is described in the article
[Verification of the Earthquake Simulations in Femora](earthquake-verification.md).

## The Fault and Its Slip

### What Happens in an Earthquake

The plates of the crust move past each other by a few centimeters every year. Along a fault the two sides are locked by
friction, so the rock near the fault is bent more and more while the plates move on. After the San Francisco earthquake of
1906, [Reid [1910]](#reid1910) compared surveys from before and after the earthquake and concluded that this bending is
the origin of earthquakes. When the stress on the fault becomes larger than its strength, the two sides suddenly slide,
and the bent rock springs back. A part of the stored energy travels away as waves. These waves are the earthquake that is
felt at the ground.

The cause of the slip is therefore the stress in the crust, which cannot be measured at the depth of the fault. For this
reason the simulation does not compute why the fault slips. It begins with the slip itself, which is known from many past
earthquakes, and computes the waves that follow from it. This is called a kinematic description of the earthquake.

### The Fault

A fault is described as a line on the map with a wall below it. The inputs are listed in Table 1, and Figure 2 shows their
effect.

<figure class="table" markdown>
<figcaption><b>Table 1:</b> Inputs of a fault.</figcaption>

| Input | Meaning |
| --- | --- |
| `center`, `direction` | Middle of the line as latitude and longitude, and its compass direction. A direction of 0 is north and 90 is east. |
| `length` | Length of the line. |
| `top`, `bottom` | Depths of the upper and the lower edge. Below about 15 km most rock is too hot to break suddenly. |
| `dip` | Slope of the wall. A dip of 90° is a vertical wall. |
| `type` | Direction of the slip. On a right-lateral fault the other side moves to the right. On a reverse fault the block above the wall is pushed up, and on a normal fault it sinks. |

</figure>

<figure>
<earthquake-fault>The fault is a vertical wall, 54 km long, between 3 and 15 km depth.</earthquake-fault>
<figcaption><b>Figure 2:</b> The fault as a wall in a block of the crust, with the code that describes it. The dark line on the ground is the line on the map. The circle shows its compass direction, and the short stroke in the circle points to the side to which the wall falls.</figcaption>
</figure>

A fault that is not straight is given by the points of its line, `waves.Fault([(lat, lon), ...])`. The dimensions of real
faults are published, for example in the Quaternary Fault and Fold Database of the U.S. Geological Survey.

### Moment and Magnitude

The size of an earthquake follows from three quantities. These are the area $A$ of the fault that breaks, the average slip
$\bar{D}$ between the two sides, and the shear modulus $\mu$ of the rock. Their product is the seismic moment

$$
M_0 = \mu A \bar{D} . \tag{1}
$$

The moment magnitude is a logarithmic measure of it [[Hanks and Kanamori, 1979]](#hanks1979),

$$
M_w = \tfrac{2}{3} \left( \log_{10} M_0 - 9.05 \right) , \tag{2}
$$

with $M_0$ in N m. One unit of magnitude more means a moment that is 32 times larger. A larger earthquake needs a larger
area or a larger slip, and in nature both grow together. For this reason the area alone already gives a good estimate of
the magnitude. For vertical faults along the borders of plates, [Leonard [2014]](#leonard2014) found the relation

$$
M_w = 3.99 + \log_{10} A , \tag{3}
$$

with $A$ in square kilometers. [Hanks and Bakun [2002]](#hanks2002) found nearly the same relation for areas up to
537 km², and slightly larger magnitudes for larger areas.

The fault of the example is 54 km long and 12 km high. Its area of 648 km² corresponds to a magnitude of 6.8. The
moment of this magnitude is $1.8 \times 10^{19}$ N m. With an average shear modulus of 30 GPa, Equation 1 gives an average
slip of 0.9 m. If a large magnitude is given to a small fault, the slip becomes too large and the computed motion is too
strong. Femora prints a warning when the area is less than a third or more than three times the usual one.

### The Spread of the Break

The fault does not slip everywhere at once. The slip begins at one point, the hypocenter, and spreads over the fault as a
front. The front is driven by waves in the rock, and it usually moves at 70 to 80 % of the shear wave speed $\beta$. Let
$T(\mathbf{x})$ be the time when the front reaches the point $\mathbf{x}$ of the fault. A front that moves with the speed
$c(\mathbf{x})$ satisfies the equation

$$
\left| \nabla T \right| = \frac{1}{c(\mathbf{x})} , \qquad T(\mathbf{x}_0) = 0 , \tag{4}
$$

where $\mathbf{x}_0$ is the hypocenter. Femora solves this equation on the cells of the fault with the fast sweeping method
of [Zhao [2005]](#zhao2005). In hard rock with a shear wave speed of 3.4 km/s the front moves at about 2.6 km/s. A fault of
54 km therefore needs 10 to 20 seconds to break, depending on where the break starts.

### The Slip of One Point

When the front arrives, the point begins to slip. It moves quickly at first and comes to rest slowly. The time from the
first to the last movement is called the rise time $\tau$. Figure 3 shows the curve of
[Liu et al. [2006]](#liu2006), which Femora uses. It consists of three pieces of cosine functions and reaches its largest
speed after about a tenth of the rise time.

<figure>
<slip-figure>The slip of 1 m takes 0.9 s. It starts quickly and ends slowly.</slip-figure>
<figcaption><b>Figure 3:</b> Speed of the slip at one point of the fault over time (left) and its Fourier amplitude (right). The total slip is 1 m.</figcaption>
</figure>

The right part of the figure explains why this curve is important. The Fourier amplitude at a frequency shows how strongly
the slip sends out waves of this frequency. Slow waves depend on the total slip only. Fast waves depend on how suddenly the
point starts to move. A long rise time gives a smooth slip and a motion without fast waves. For the example the average rise
time is 0.9 s. It is longer near the ground, where the rock is softer and breaks more slowly.

### A Random Earthquake

The slip of past earthquakes was never even. Some patches of a fault slip by several meters, and others hardly move. The
patches of a future earthquake are unknown, but their statistics are known. [Somerville et al. [1999]](#somerville1999)
and [Mai and Beroza [2002]](#mai2002) studied the slip of many earthquakes and described it as a random field. The object
`RandomSlip` follows the method of [Graves and Pitarka [2016]](#graves2016), which is based on this work and was calibrated
with recorded earthquakes. The method has four steps.

First, a random field with patches of a realistic size is made. Its Fourier amplitude falls with the wavenumbers $k_x$ along
the fault and $k_z$ down the fault,

$$
P(k_x, k_z) \propto \left[ 1 + (a_x k_x)^2 + (a_z k_z)^2 \right]^{-0.875} . \tag{5}
$$

The lengths $a_x$ and $a_z$ set the size of the largest patches. They grow with the magnitude,

$$
a_x = 10^{\,M_w/2 - 2.5} , \qquad a_z = 10^{\,M_w/3 - 1.5} , \tag{6}
$$

in kilometers. For a magnitude of 6.8 they are 7.9 km and 5.8 km. The phases of the field are random numbers.

Second, the field is turned into a slip. It is scaled so that its deviation is 85 % of its average, negative values are set
to zero, and the whole field is multiplied by one number so that the moment agrees with the magnitude.

Third, the start times of Equation 4 are corrected. Parts with a large slip start a little earlier than the front, and parts
with a small slip start a little later.

Fourth, every part receives a rise time and a direction of slip that also vary at random. The rise time is longer where the
slip is large, and its average grows with the cube root of the moment.

The input `seed` is the number of the random earthquake. Another seed gives another earthquake of the same magnitude. The
same seed gives the same earthquake again, as long as the highest frequency of the simulation stays the same. Figure 4
shows nine earthquakes that were made in this way.

<figure>
<earthquake-break src="../../assets/articles/earthquake-simulation/">The break starts at the hypocenter and needs about 16 seconds to cross the 54 km long fault.</earthquake-break>
<figcaption><b>Figure 4:</b> The fault seen from the side during the earthquake. The star marks the hypocenter, blue marks the part that breaks at this moment, and the shades show the slip. The length of the fault changes with the magnitude.</figcaption>
</figure>

An earthquake that really happened can be given as a table of slip and start times with `SlipTable`. The San Francisco
earthquake of 1906 is ready to use as `SanAndreas1906`.

### From the Fault to Small Sources

For the computation the fault is divided into small cells. A cell that is much smaller than the length of the waves acts
like a single point. [Burridge and Knopoff [1964]](#burridge1964) showed that slip on such a small area sends out exactly
the same waves as a certain group of forces in rock without a fault. The group consists of two pairs of forces that turn
against each other, so that neither a force nor a moment remains. It is described by the moment tensor

$$
\mathbf{m} = \mu \, \Delta A \, D \left( \mathbf{n} \otimes \mathbf{d} + \mathbf{d} \otimes \mathbf{n} \right) , \tag{7}
$$

where $\Delta A$ is the area of the cell, $D$ is its slip, $\mathbf{n}$ is the unit vector normal to the fault, and
$\mathbf{d}$ is the unit vector in the direction of the slip. The tensor is symmetric and has six components. After this step
the earthquake is a list of points. Each point has a position, six numbers for the moment, a start time, and a curve of the
slip over time.

The cells must be small enough for the fastest wave. If they are too large, the front jumps from cell to cell, and the
regular jumps add a vibration to the motion that a real fault does not have. Femora makes the cells smaller than a quarter of
the shortest shear wave on the fault. For frequencies up to 2.5 Hz the cells are 250 m wide, and the fault of the example becomes about 9,000 points.

## The Crust

### Waves in Rock

Rock behaves as an elastic solid when the waves of an earthquake pass through it. The motion $\mathbf{u}$ of a uniform
elastic solid with density $\rho$ satisfies

$$
\rho \, \frac{\partial^2 \mathbf{u}}{\partial t^2} =
(\lambda + 2\mu) \, \nabla (\nabla \cdot \mathbf{u}) - \mu \, \nabla \times (\nabla \times \mathbf{u}) + \mathbf{f} , \tag{8}
$$

where $\lambda$ and $\mu$ are the two elastic constants and $\mathbf{f}$ is the force per volume. The equation has two kinds
of waves as its solutions. In a pressure wave the rock moves in the direction in which the wave travels. In a shear wave it
moves across this direction. Their speeds are

$$
\alpha = \sqrt{\frac{\lambda + 2\mu}{\rho}} , \qquad \beta = \sqrt{\frac{\mu}{\rho}} . \tag{9}
$$

The pressure wave is always faster, so it arrives first. The shear wave carries most of the energy of an earthquake, and it
moves the ground mainly sideways when it arrives from below. It is therefore the most important wave for structures. Near
the ground both waves combine into surface waves, which travel along the ground and lose their strength more slowly with
the distance.

### Why the Crust Is Described by Layers

The speed of the waves depends on the rock, and the rock changes mainly with depth. Three processes cause this. The weight
of the rock above closes cracks and pores, so deep rock is stiffer. Sediments were laid down in sheets, one on top of the
other. The rock near the ground is also weakened by water and weather. As a result the shear wave speed typically grows
from a few hundred meters per second at the ground to more than 3 km/s at a depth of 5 km. Over the same distance to the
side it usually changes much less. A stack of flat layers, each with its own uniform rock, describes the main part of this
change with very few numbers.

There are two further reasons for this choice. The layers can be measured. The arrival times of waves at many seismometers
give the speed of each layer, and such models are published for most regions with earthquakes. Moreover, the motion in flat
layers can be computed exactly, as shown in Section 4, without a mesh of the whole region.

Figure 5 shows the layers of the San Francisco Bay Area that are used in the example. They are the model GIL7 of the
University of California, Berkeley [[Stidham et al., 1999]](#stidham1999), which is used there to analyze the earthquakes
of the region. The softer rock in the uppermost 100 m was added by [Gallovič [2016]](#gallovic2016).

<figure>
<femora-plot src="../../assets/articles/earthquake-simulation/crust.json" name="crust" size="compact" decimals="1">The shear waves travel at 0.5 km/s at the ground and at 3.4 km/s in 5 km depth.</femora-plot>
<figcaption><b>Figure 5:</b> Wave speeds in the crust of the San Francisco Bay Area.</figcaption>
</figure>

### What the Layers Do to a Wave

The layers change a wave in three ways. The first change is its direction. A wave that crosses a border between two layers
keeps its speed along the border, because both sides of the border move together. This gives Snell's law,

$$
\frac{\sin \theta_1}{\beta_1} = \frac{\sin \theta_2}{\beta_2} , \tag{10}
$$

where $\theta$ is the angle between the direction of the wave and the vertical. The wave becomes steeper in every softer
layer. Figure 6 follows a shear wave from the fault to the ground. Even a wave that leaves the fault at a low angle arrives
almost vertically.

<figure>
<ray-figure>A shear wave becomes steeper in every softer layer and arrives at the ground almost vertically.</ray-figure>
<figcaption><b>Figure 6:</b> Path of a shear wave from a point at 11 km depth to the ground. The speeds are those of the crust in Figure 5. The dashed line is the vertical.</figcaption>
</figure>

The second change is the size of the wave. The energy that a wave carries through an area per second is proportional to
$\rho \beta v^2$, where $v$ is the velocity of the rock. If no energy is lost, a wave that enters softer rock must therefore
move the rock faster. Between hard rock at 10 km depth and the rock at the ground in Figure 5, the velocity grows by a factor
of

$$
\sqrt{\frac{\rho_1 \beta_1}{\rho_2 \beta_2}} = \sqrt{\frac{2.68 \cdot 3.4}{1.90 \cdot 0.5}} = 3.1 . \tag{11}
$$

This estimate holds for a gradual change. At a sudden border a part of the wave is reflected, which is the third change. A
wave that meets the border from below at a right angle continues with the amplitude

$$
\frac{u_2}{u_1} = \frac{2 \rho_1 \beta_1}{\rho_1 \beta_1 + \rho_2 \beta_2} , \tag{12}
$$

and the rest returns downward. At the ground there is no rock above, so the whole wave is reflected and the motion of the
ground is twice the motion of the wave that arrives. The reflected wave travels down, is reflected again at the border, and
returns. A soft layer therefore traps a part of the wave and shakes for a longer time. Figure 7 shows this for a single
pulse.

<figure>
<pulse-figure>A pulse becomes larger in a soft layer and runs up and down between the ground and the border of the layer.</pulse-figure>
<figcaption><b>Figure 7:</b> A shear wave that arrives from below in rock with a speed of 2000 m/s below one softer layer. Left is the motion at all depths at the chosen time, with the layer shaded. Right is the motion of the surface over time. The thin line shows the same place without the layer.</figcaption>
</figure>

Flat layers do not contain everything. Hills, valleys that are filled with sediments, and faults between different rocks
also change the waves. Waves with a length of many kilometers do not notice such details, while short waves do. The
comparison with recorded earthquakes in the second article shows from which period on this limits the results.

### Damping

Rock is not perfectly elastic. A part of the energy is lost in every cycle of the motion. Seismology describes this loss by
the quality factor $Q$. A wave with the frequency $f$ that travels the distance $x$ is reduced by the factor

$$
\exp \left( - \frac{\pi f x}{Q \beta} \right) . \tag{13}
$$

The damping ratio known from structural dynamics is $\xi = 1 / (2Q)$, so a high value of $Q$ means little damping. In hard
rock with $Q = 300$ and a speed of 3.4 km/s, a shear wave with 1 Hz loses 14 % over 50 km.

In the computation the damping enters through a complex wave speed,

$$
\beta(\omega) = \beta_0 \left[ 1 + \frac{1}{\pi Q} \ln \left( \frac{i \omega}{\omega_0} \right) \right] , \tag{14}
$$

where $\omega = 2 \pi f$ and $\beta_0$ is the speed at the reference frequency $\omega_0$. The imaginary part of the
logarithm gives the loss of Equation 13. Its real part makes fast waves travel slightly faster than slow waves. Both belong
together, because a wave without this difference in speed would arrive before it was sent out
[[Liu et al., 1976]](#liuhp1976).

### The Crust in Femora

A crust is a list of layers from the ground downward, in meters, kilograms, and seconds. The last layer has the thickness 0 and stands for everything below.

```python
crust = waves.Crust([
    # thickness, pressure and shear wave speed, density, Q of both waves
    (500.0, 2000.0, 1000.0, 2100.0, 200.0, 100.0),
    (4500.0, 5000.0, 2900.0, 2600.0, 600.0, 300.0),
    (0.0, 6200.0, 3600.0, 2700.0, 600.0, 300.0),
])
```

The crust of the Bay Area is ready to use as `Crust.bay_area()`. For another region the layers can be taken from the model
that the local seismological network uses to locate earthquakes.

## The Motion at a Place

### The Sum over the Fault

The waves deform the rock only very little, so Equation 8 is linear and the motions of two sources can be added. The motion at a place $\mathbf{x}$ is the sum over all points of the fault,

$$
\mathbf{u}(\mathbf{x}, t) = \sum_{i=1}^{N} \int_0^{t}
\mathbf{G}(\mathbf{x}, \mathbf{x}_i, t - t') : \mathbf{m}_i \, \dot{s}_i(t' - T_i) \, dt' , \tag{15}
$$

where $\mathbf{x}_i$, $\mathbf{m}_i$, and $T_i$ are the position, the moment tensor, and the start time of point $i$. The
function $\dot{s}_i$ is the curve of Figure 3 with an area of one. The function $\mathbf{G}$ is called the Green's function.
It is the motion at $\mathbf{x}$ when the point $\mathbf{x}_i$ slips suddenly by a unit moment. It contains everything that
the layers do to the waves, and it does not depend on the earthquake.

The problem is thus reduced to the motion of a stack of layers in which a single point slips. The rest of this section
describes how this motion is computed.

### Earlier Work

The question has a long history. [Lamb [1904]](#lamb1904) computed the waves of a force on a uniform half-space.
[Thomson [1950]](#thomson1950) and [Haskell [1953]](#haskell1953) described a layer by a matrix that connects the motion and
the stress at its top with those at its bottom, so that a stack of layers became a product of matrices. The
products lose their accuracy for thick layers and fast waves. [Kennett and Kerry [1979]](#kennett1979) avoided this by
working with reflections in place of motions and stresses. [Bouchon and Aki [1977]](#bouchon1977) and
[Bouchon [1981]](#bouchon1981) showed how the integral over the waves can be replaced by a sum without an error in the time of
interest. Programs based on these ideas have been used in seismology for decades. The program of
[Zhu and Rivera [2002]](#zhu2002) is one of the best known, and it is also the core of ShakerMaker
[[Abell et al., 2022]](#abell2022), which computes motions for finite element models.

Femora uses its own program. It follows the same physics and combines the reflections of Kennett and Kerry with the sum of
Bouchon and Aki. Three parts are different. The waves in a layer are described by two shapes that remain accurate for slow
motions, all depths are solved together, and the sums are arranged so that they run fast on graphics cards.

### Plane Waves

The method first takes the motion apart. Any motion over time is a sum of steady vibrations with different frequencies
$\omega$. In the same way, any wave that spreads from a point is a sum of plane waves with different horizontal wavenumbers
$k$. The wavenumber is $2\pi$ divided by the wave length along the ground. For one pair of $\omega$ and $k$ the wave moves
along the ground with the speed

$$
c = \frac{\omega}{k} . \tag{16}
$$

In a flat layer such a wave is very simple. Its dependence on the depth $z$ is an exponential function. For a shear wave that
moves the rock horizontally, the motion in a layer is

$$
u(z) = D \, e^{-\nu z} + E \, e^{\nu z} , \qquad \nu = \sqrt{k^2 - \frac{\omega^2}{\beta^2}} , \tag{17}
$$

where $D$ is the amplitude of the wave that goes down and $E$ is the amplitude of the wave that goes up. If the speed $c$ is
larger than $\beta$, the number $\nu$ is imaginary and the wave travels through the layer. If $c$ is smaller than $\beta$, the
number $\nu$ is real and the motion fades with the depth. Slow waves can therefore exist in the soft upper layers only. They
are the surface waves.

Figure 8 shows how strongly each of these plane waves moves the ground. For a shallow source the picture is dominated by
narrow curves. Along these curves the waves that run up and down in the upper layers strengthen each other. For a deep source
the slow waves have faded before they reach the ground.

<figure>
<plane-wave-figure>Every point of this field is one plane wave with its own frequency and its own speed along the ground.</plane-wave-figure>
<figcaption><b>Figure 8:</b> Strength of the horizontal shear waves at the ground for every frequency and every speed along the ground, in the crust of Figure 5. Each frequency is scaled by its strongest wave. A strong color means a strong wave, and no color means a hundredth of the strongest or less.</figcaption>
</figure>

### Through the Layers

The amplitudes $D$ and $E$ of all layers follow from simple conditions. At every border the two sides move together and carry
the same stress. At the ground the stress is zero. Below the deepest border no wave comes back up. At the depth of the
source the stress or the motion jumps by a known amount, which follows from the moment tensor.

These conditions can be solved layer by layer. Let $R_{j+1}$ be the reflection of everything below layer $j+1$, that is the
ratio $E/D$ at its top when all layers below are included. At the border between layer $j$ and layer $j+1$ alone, a wave would
be reflected by

$$
r_j = \frac{\mu_j \nu_j - \mu_{j+1} \nu_{j+1}}{\mu_j \nu_j + \mu_{j+1} \nu_{j+1}} . \tag{18}
$$

Together with the layers below, and seen from the top of layer $j$ with the thickness $h_j$, the reflection is

$$
R_j = e^{-2 \nu_j h_j} \, \frac{r_j + R_{j+1}}{1 + r_j R_{j+1}} . \tag{19}
$$

The computation starts at the bottom, where $R = 0$, and moves upward with Equation 19 to the ground. A second pass moves
downward from the ground and collects the reflection of everything above. At the depth of a source the two results meet and
give the motion. All waves that run up and down between the borders, as in Figure 7, are contained in this result. No
reflection is left out.

Pressure waves and shear waves with vertical motion are coupled, because each of them creates the other one at a border. For
them the numbers in Equation 19 become matrices with two rows and two columns, and the procedure remains the same.

Two properties make this procedure reliable. The exponential functions in Equation 19 only decrease, so the numbers cannot
grow without limit. In addition, the program does not work with the pressure wave and the shear wave themselves when the
motion is slow. At low frequencies both have nearly the same shape, and their difference would be lost in the rounding of the
computer. The program uses their scaled difference as the second shape. With it the result is accurate to 13 digits even for
wavenumbers that are 100,000 times larger than those of the waves.

### Back to the Ground

The motion at the distance $r$ from the source is the sum of all plane waves. In polar coordinates it is an integral over the
wavenumber,

$$
u(r, \omega) = \int_0^{\infty} U(k, \omega) \, J_m(k r) \, k \, dk , \tag{20}
$$

where $U$ is the result of the last section and $J_m$ is the Bessel function of order $m$. Only the
orders from 0 to 3 are needed, because the pattern of a small source repeats at most twice around the source. A computer replaces the integral by a sum with steps
$\Delta k$. This has a clear physical meaning [[Bouchon and Aki, 1977]](#bouchon1977). The sum is the exact motion of the
source together with rings of further sources around it, with the distance

$$
L = \frac{2\pi}{\Delta k} \tag{21}
$$

between the rings. The waves of the rings are wrong, but they arrive late. The steps only have to be small enough that
these waves arrive after the time of interest. The error of the sum then does not reach the result. Femora chooses the
steps in this way. It uses small steps for the fast waves and larger steps for the slow waves, which need more time to arrive.

One more detail is needed. A sum over frequencies repeats itself in time, so late waves would appear again at the beginning.
[Bouchon and Aki [1977]](#bouchon1977) avoided this with a frequency that has a small imaginary part, $\omega - i\sigma$. The
motion is then multiplied by $e^{-\sigma t}$ and has almost vanished at its end. After the sum over the frequencies the
factor is divided out again.

### Adding All Sources

The function $U$ depends on the depth of the source and on the depth of the place, but not on their horizontal position. The
example has 9,000 points on the fault, but only 48 different depths. Femora therefore computes the integral of Equation 20
once for each depth and stores it in a table over the distance. For every pair of a point on the fault and a place on the
ground, the program reads the table at their distance, applies the moment tensor and the start time, and adds the result.
At the end the sum over the frequencies gives the motion over time.

Figure 9 shows this sum for the place in Alameda. The fault of the example is divided into nine parts of 6 km, and the parts
are added in the order in which they break. No single part gives more than 11 cm/s, but together they give 21 cm/s. The
break runs toward the place, so the later parts lie closer to it. The last part begins 12 s after the first one, but its
largest waves arrive only 7 s later. The waves of the whole fault are therefore pressed into a short time and add up.

<figure>
<sum-figure src="../../assets/articles/earthquake-simulation/parts.json">The motions of all parts of the fault add up to the motion at the place.</sum-figure>
<figcaption><b>Figure 9:</b> Velocity in Alameda across the direction of the fault. The thin gray lines are the motions of the single parts, and the blue line is their sum. The part that was added last is shown in blue in the upper picture.</figcaption>
</figure>

## The Simulation in Femora

The complete simulation of the example consists of the four parts of Figure 1.

```python
--8<-- "examples/site_response/earthquake_at_a_place.py:fault"

--8<-- "examples/site_response/earthquake_at_a_place.py:earthquake"

--8<-- "examples/site_response/earthquake_at_a_place.py:crust"

--8<-- "examples/site_response/earthquake_at_a_place.py:motion"
```

The function `simulate` performs all steps of Section 4. Its most important inputs are listed in Table 2. The example takes a
few seconds on a normal computer.

<figure class="table" markdown>
<figcaption><b>Table 2:</b> Inputs of the simulation.</figcaption>

| Input | Meaning |
| --- | --- |
| `fmax` | Highest frequency of the motion. The fault needs smaller cells for a higher frequency. Twice the frequency means four times as many points on the fault. |
| `duration` | Length of the motion. It must be long enough for the break and for the slowest waves. |
| `step` | Time between two values of the motion. If it is left out, it follows from `fmax`. |
| `accuracy` | Error of the sums over the wavenumbers, relative to the motion. |
| `output` | File for the motion. |

</figure>

`Stations` are single places, like seismometers. The same function can compute the motion at all points around a block of
ground. This motion is the input of a finite element model of the block with the domain reduction method of
[Bielak et al. [2003]](#bielak2003).

## The Motion around the Fault

### Response Spectra

The result is the displacement, the velocity, and the acceleration of the ground in three directions over time. Engineers
often need the effect of the motion on structures. The response spectrum describes it with a mass on a spring that has the
natural period $T_n$ and the damping ratio $\xi$,

$$
\ddot{z} + 2 \xi \omega_n \dot{z} + \omega_n^2 z = - \ddot{u}_g(t) , \qquad
S_a(T_n) = \omega_n^2 \max_t \left| z(t) \right| , \tag{22}
$$

where $\omega_n = 2\pi / T_n$ and $\ddot{u}_g$ is the acceleration of the ground. The value $S_a$ is the largest force in the
spring divided by the mass. In Femora it is computed by `motion.spectrum(periods, damping=0.05)`.

### Results

Figure 10 shows the motion at 29 places around the fault for the earthquake that is chosen in Figure 4.

<figure>
<earthquake-motion src="../../assets/articles/earthquake-simulation/">In Alameda, 9.6 km from the fault, the ground moves at most 21 cm/s.</earthquake-motion>
<figcaption><b>Figure 10:</b> Map of the places beside the fault, and the velocity and the response spectrum at the chosen place. A larger mark means a larger velocity. The thin gray lines are the other two earthquakes of the same magnitude.</figcaption>
</figure>

Three observations are important for engineering practice. First, the motion becomes weaker with the distance. In the first
earthquake of magnitude 6.8 the largest velocity is 56 cm/s on average in the first row of the map, 5 km from the line of the
fault, and 7 cm/s in the last row at 40 km. The waves spread over a larger area, and the damping of the rock takes a part of
their energy.

Second, the direction of the break matters. In the second row the ground moves with 10 cm/s beside the hypocenter, but with
43 and 54 cm/s at the two outer places, although these lie farther from the fault. The break runs toward them, and its waves
arrive close together, as in Figure 9. This effect is called directivity. It was found in recorded motions by
[Somerville et al. [1997]](#somerville1997), and in the simulation it follows from Equation 15 without any further
assumption.

Third, other earthquakes of the same magnitude give different motions at the same place. In Alameda the spectral
accelerations at a period of 1 s are 2.1, 1.6, and 1.1 m/s² for the three seeds. One simulation is therefore only one possible
earthquake. A study should use several seeds, in the same way as a design uses several ground motion records.

## Limitations

The method has limits that follow from its assumptions.

The layers are flat and endless. Waves are not trapped in valleys, and they are not scattered by hills. At distances above
about 45 km the computed motion is too strong, because flat layers lose less energy than the real crust.

The slip of the fault is given. The waves do not change the slip, and the simulation cannot tell whether an earthquake of
this size is possible on the fault.

Waves faster than about 2 Hz are too weak. The surfaces of real faults are rough, and the roughness creates fast waves. The
complete method of Graves and Pitarka contains this effect, but it is not part of Femora yet. The results should therefore not
be used for stiff structures with short periods.

The crust remains elastic. Soft soil that yields during the earthquake has to be modeled in a finite element model.

Finally, a random earthquake shows what is possible. It does not predict what will happen.

<h2 class="unnumbered">References</h2>

<div class="references" markdown>

Abell, J. A., Crempien, J. G. F., and Recabarren, M. (2022). ShakerMaker: A framework that simplifies the simulation of
seismic ground-motions. *SoftwareX*, 17, 100911.
{ #abell2022 }

Bielak, J., Loukakis, K., Hisada, Y., and Yoshimura, C. (2003). Domain reduction method for three-dimensional earthquake
modeling in localized regions, Part I: Theory. *Bulletin of the Seismological Society of America*, 93(2), 817-824.
{ #bielak2003 }

Bouchon, M. (1981). A simple method to calculate Green's functions for elastic layered media. *Bulletin of the
Seismological Society of America*, 71(4), 959-971.
{ #bouchon1981 }

Bouchon, M., and Aki, K. (1977). Discrete wave-number representation of seismic-source wave fields. *Bulletin of the
Seismological Society of America*, 67(2), 259-277.
{ #bouchon1977 }

Burridge, R., and Knopoff, L. (1964). Body force equivalents for seismic dislocations. *Bulletin of the Seismological
Society of America*, 54(6), 1875-1888.
{ #burridge1964 }

Gallovič, F. (2016). Modeling velocity recordings of the Mw 6.0 South Napa, California, earthquake: Unilateral event with
weak high-frequency directivity. *Seismological Research Letters*, 87(1), 2-14.
{ #gallovic2016 }

Graves, R., and Pitarka, A. (2016). Kinematic ground-motion simulations on rough faults including effects of 3D stochastic
velocity perturbations. *Bulletin of the Seismological Society of America*, 106(5), 2136-2153.
{ #graves2016 }

Hanks, T. C., and Bakun, W. H. (2002). A bilinear source-scaling model for M-log A observations of continental
earthquakes. *Bulletin of the Seismological Society of America*, 92(5), 1841-1846.
{ #hanks2002 }

Hanks, T. C., and Kanamori, H. (1979). A moment magnitude scale. *Journal of Geophysical Research*, 84(B5), 2348-2350.
{ #hanks1979 }

Haskell, N. A. (1953). The dispersion of surface waves on multilayered media. *Bulletin of the Seismological Society of
America*, 43(1), 17-34.
{ #haskell1953 }

Kennett, B. L. N., and Kerry, N. J. (1979). Seismic waves in a stratified half space. *Geophysical Journal of the Royal
Astronomical Society*, 57(3), 557-583.
{ #kennett1979 }

Lamb, H. (1904). On the propagation of tremors over the surface of an elastic solid. *Philosophical Transactions of the
Royal Society of London, Series A*, 203, 1-42.
{ #lamb1904 }

Leonard, M. (2014). Self-consistent earthquake fault-scaling relations: Update and extension to stable continental
strike-slip faults. *Bulletin of the Seismological Society of America*, 104(6), 2953-2965.
{ #leonard2014 }

Liu, H.-P., Anderson, D. L., and Kanamori, H. (1976). Velocity dispersion due to anelasticity; implications for seismology
and mantle composition. *Geophysical Journal of the Royal Astronomical Society*, 47(1), 41-58.
{ #liuhp1976 }

Liu, P., Archuleta, R. J., and Hartzell, S. H. (2006). Prediction of broadband ground-motion time histories: Hybrid
low/high-frequency method with correlated random source parameters. *Bulletin of the Seismological Society of America*,
96(6), 2118-2130.
{ #liu2006 }

Mai, P. M., and Beroza, G. C. (2002). A spatial random field model to characterize complexity in earthquake slip. *Journal
of Geophysical Research*, 107(B11), 2308.
{ #mai2002 }

Reid, H. F. (1910). The mechanics of the earthquake. *The California Earthquake of April 18, 1906, Report of the State
Earthquake Investigation Commission*, Volume II. Carnegie Institution of Washington.
{ #reid1910 }

Somerville, P. G., Irikura, K., Graves, R., Sawada, S., Wald, D., Abrahamson, N., Iwasaki, Y., Kagawa, T., Smith, N., and
Kowada, A. (1999). Characterizing crustal earthquake slip models for the prediction of strong ground motion.
*Seismological Research Letters*, 70(1), 59-80.
{ #somerville1999 }

Somerville, P. G., Smith, N. F., Graves, R. W., and Abrahamson, N. A. (1997). Modification of empirical strong ground motion
attenuation relations to include the amplitude and duration effects of rupture directivity. *Seismological Research
Letters*, 68(1), 199-222.
{ #somerville1997 }

Stidham, C., Antolik, M., Dreger, D., Larsen, S., and Romanowicz, B. (1999). Three-dimensional structure influences on the
strong-motion wavefield of the 1989 Loma Prieta earthquake. *Bulletin of the Seismological Society of America*, 89(5),
1184-1202.
{ #stidham1999 }

Thomson, W. T. (1950). Transmission of elastic waves through a stratified solid medium. *Journal of Applied Physics*, 21(2),
89-93.
{ #thomson1950 }

Zhao, H. (2005). A fast sweeping method for eikonal equations. *Mathematics of Computation*, 74(250), 603-627.
{ #zhao2005 }

Zhu, L., and Rivera, L. A. (2002). A note on the dynamic and static displacements from a point source in multilayered media.
*Geophysical Journal International*, 148(3), 619-627.
{ #zhu2002 }

</div>

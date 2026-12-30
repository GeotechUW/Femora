---
template: article.html
title: Verification of the Earthquake Simulations in Femora
author: Amin Pakzad
github: amnp95
date: December 29, 2026
description: >-
  The computed motions of earthquakes are compared with exact solutions, with other programs, with recorded earthquakes, and
  with the simulations of the San Francisco earthquake of 1906 by four research teams.
hide:
  - navigation
  - toc
---

<script type="module" src="../../javascripts/record-figures.js?v=1"></script>

<div class="abstract" markdown>
**Abstract**
A computed ground motion is useful only if its errors are known. This article compares the earthquake simulations of Femora
with four kinds of evidence. The motion of a small source in layered rock is compared with exact solutions, with published
benchmark records, and with two other methods. The motion of nine recorded earthquakes in the San Francisco Bay Area is
computed at the seismometers that recorded them. The San Francisco earthquake of 1906 is computed and compared with the
simulations of four research teams. The strength of random earthquakes is compared with the ground motion models that are used
in design. The comparisons show that the equations are solved correctly, and they show for which periods and distances the
assumption of flat layers gives a realistic motion.
</div>

## Introduction

The article [How to Simulate an Earthquake with Femora](simulate-an-earthquake.md) describes how the motion of the ground is
computed from the slip of a fault in a crust of flat layers. Two different questions have to be asked about such a
computation. The first question is whether the equations are solved correctly. It is answered by verification, that is the
comparison with exact solutions and with other programs that solve the same equations. The second question is whether the
equations describe a real earthquake well enough. It is answered by validation, that is the comparison with recorded motions.
A program can pass the first test and still fail the second one, because the real crust is not made of flat layers.

Two records $a(t)$ and $b(t)$ are compared with two numbers. The correlation

$$
C = \frac{\sum a \, b}{\sqrt{\sum a^2 \sum b^2}} \tag{1}
$$

is 1 if both records have the same shape, and 0 if they have nothing in common. It does not depend on the size of the records.
The variance reduction

$$
V = 1 - \frac{\sum (a - b)^2}{\sum a^2} \tag{2}
$$

also contains the size. It is 100 % if the computed record $b$ is equal to the recorded one $a$. It is used in seismology to
judge how much of a record is explained by a computation.

Sections 2 to 5 go from the simplest case to the most complete one. They begin with a single small source in layered rock.
Recorded earthquakes, the earthquake of 1906, and the average strength of many random earthquakes follow. The
method is the same in all comparisons, and nothing in it was adjusted to the records.

## A Small Source in Layered Rock

### Exact Solutions

In rock without layers the motion of a small source is known as a formula. The computed motion agrees with it within 0.003 %
of the largest value. The permanent movement of the ground after an earthquake in uniform rock is given by the equations of
[Okada [1985]](#okada1985). For three faults and 441 places the largest difference is 0.11 %.

With layers, no formula exists. The motion was therefore compared with a second program that was written only for this test
and solves the same equations in a different and much slower way. In nine crusts with random layers, the median difference is
0.005 % of the largest value and the largest one is 0.024 %. In addition, the source and the place can be exchanged. For a
linear elastic solid this must not change the motion, whatever the layers are. The two motions differ by 0.12 % at most.

### Published Benchmarks

The Pacific Earthquake Engineering Research Center tested several programs for waves in three dimensions with a set of common
problems [[Day et al., 2001]](#day2001). Two of the problems have flat layers and are still used today. LOH.1 has a layer of
softer rock, 1 km thick, on hard rock, with a small source at 2 km depth. LOH.3 is the same problem with damping. The left
buttons in Figure 1 show the published records and the records of Femora at a distance of 10 km. The correlations are between
0.9989 and 0.9999.

The third case is a complete fault. The Broadband Platform of the Southern California Earthquake Center (SCEC) is a
collection of programs with which methods for ground motions are tested [[Maechling et al., 2015]](#maechling2015). One of its test cases is the Whittier
Narrows earthquake of 1987 with a magnitude of 5.9, a fault of 2,500 points, and 15 layers. At five stations between 31 and
80 km the correlation is between 0.9986 and 0.9998, and the size differs by less than 4 %.

<figure>
<record-figure src="../../assets/articles/earthquake-verification/programs.json" case-name="problem" place-name="distance">The records of Femora lie on the published records.</record-figure>
<figcaption><b>Figure 1:</b> Velocity of the ground from other programs (wide line) and from Femora (thin line). The first three problems are published benchmarks. The last two compare Femora with SW4.</figcaption>
</figure>

### A Program with a Different Method

SW4 is a program of the Lawrence Livermore National Laboratory for waves in three dimensions
[[Sjögreen and Petersson, 2012]](#sjogreen2012). It divides the whole crust into a grid and does not need flat layers. It
therefore shares no step with the method of Femora. Both programs were compared at about 100 places in two crusts, for
frequencies between 0.1 and 2 Hz.

In the crust of LOH.1 the median correlation is 0.9999 for one position of the source and 0.9997 for the other. In a crust with
three softer layers it is 0.996 for a source at 6 km depth, but only 0.92 for a source at 500 m depth. The difference in the
last case is large enough to ask which of the two programs is right. The uppermost layer of this crust is 200 m thick and has
a shear wave speed of 750 m/s, and SW4 used a grid of 25 m. A border between two layers can lie anywhere between two points of
the grid. When the first border was moved down by 12.5 m in Femora, which is half a cell of the grid, the difference to SW4
fell to about one half. This indicated that the grid is the reason, but it did not prove it.

### Finite Elements

The question was answered with a third method. The same crust was modeled with brick elements, with the source inside the
mesh, and solved in time by the finite element solver of Femora. The model was computed three times with smaller and smaller
elements. Table 1 shows the difference to the layered solution.

<figure class="table" markdown>
<figcaption><b>Table 1:</b> Difference between the finite element model and the layered solution at seven places. The values are the root mean square of the difference in displacement, relative to the motion.</figcaption>

| Element size | Elements | Smallest | Median | Largest |
| ---: | ---: | ---: | ---: | ---: |
| 100 m | 1,509,200 | 1.60 % | 6.72 % | 19.2 % |
| 50 m | 12,073,600 | 0.41 % | 1.70 % | 5.04 % |
| 33 m | 40,748,400 | 0.21 % | 0.75 % | 2.26 % |
| Limit | | 0.11 % | 0.18 % | 0.31 % |

</figure>

Half the element size reduces the difference to a quarter, as expected for these elements. The last row is the limit for ever
smaller elements, which is found by extrapolation. It lies within 0.31 % of the layered solution at every place. The finite
elements therefore approach the motion that Femora computes with the layers. The same test in the crust of the Bay Area gave
0.11 % at most.

These comparisons answer the first question. For flat layers the equations are solved correctly, and the errors are far
smaller than all other uncertainties of an earthquake.

## Recorded Earthquakes

### Nine Earthquakes in the Bay Area

The Berkeley Seismological Laboratory determines the source of every larger earthquake in the Bay Area. It computes the motion
of a small source in the layered crust GIL7 and searches for the mechanism that fits the recorded motions best
[[Pasyanos et al., 1996]](#pasyanos1996). The source, the crust, the stations, and the period range are published for each
earthquake. For nine earthquakes with magnitudes between 4.2 and 6.0, the motion was computed again with Femora from these
values. Waves with periods between 20 and 50 s or between 20 and 100 s were compared.

<figure>
<record-figure src="../../assets/articles/earthquake-verification/recorded.json" case-name="earthquake" place-name="distance">The computed records follow the records of the seismometers.</record-figure>
<figcaption><b>Figure 2:</b> Displacement of the ground recorded by seismometers (wide line) and computed by Femora (thin line) for nine earthquakes in the San Francisco Bay Area.</figcaption>
</figure>

Femora explains between 80 and 95 % of the recorded motion in the sense of Equation 2, and the program of Berkeley explains
between 76 and 93 %. At the 40 stations for which Berkeley publishes a value, the two values differ by 1.5 points in the
median. This is not a prediction, because the source was chosen to fit these records. It shows that Femora gives the motion
that seismologists use in their daily work.

### The South Napa Earthquake of 2014

A prediction needs a source that was found without the recorded waves. For the South Napa earthquake with a magnitude of 6.0,
the U.S. Geological Survey determined the slip on the fault from the permanent movement of the ground, which was measured with
GPS and with radar satellites [[Barnhart et al., 2015]](#barnhart2015). The motion was computed from this slip. Two values are not known from such measurements and were assumed. The break
spreads with 2.8 km/s, and each point slips for 1 s.

<figure>
<record-figure src="../../assets/articles/earthquake-verification/napa.json" place="3">The computed motion has the size of the recorded one.</record-figure>
<figcaption><b>Figure 3:</b> The South Napa earthquake of 2014. Velocity of the ground with periods between 5 and 20 s, recorded by seismometers (wide line) and predicted by Femora (thin line). The place can be chosen on the map. The thick line on the map is the fault.</figcaption>
</figure>

At 42 stations within 45 km the median ratio between the computed and the recorded peak velocity is 1.01. For two thirds of
the stations the ratio is between 0.72 and 1.59. The size of the motion is thus predicted without a systematic error, while the
motion of a single place can be wrong by a factor of 1.5. The flat layers do not
contain the valleys of this region and their soft sediments, which change the motion of single stations.

### Shorter Periods

The waves of the first comparison are more than 60 km long. Such long waves do not notice hills and valleys. Shorter waves do,
so the agreement must become worse for shorter periods. Four of the nine earthquakes were used to find out where this happens.
Table 2 shows the median correlation, and Figure 4 shows one station.

<figure class="table" markdown>
<figcaption><b>Table 2:</b> Median correlation between the recorded and the computed motion for waves of different periods, at stations up to 120 km from the earthquake.</figcaption>

| Earthquake | Stations | 20 to 50 s | 10 to 20 s | 5 to 10 s | 3 to 5 s | 1 to 3 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Berkeley 2018 | 13 | 0.93 | 0.84 | 0.68 | 0.51 | 0.35 |
| Pleasant Hill 2019 | 18 | 0.94 | 0.86 | 0.48 | 0.36 | 0.08 |
| Berkeley 2025 | 34 | 0.94 | 0.86 | 0.39 | 0.21 | 0.12 |
| Byron 2019 | 18 | 0.92 | 0.84 | 0.34 | 0.20 | 0.08 |

</figure>

<figure>
<record-figure src="../../assets/articles/earthquake-verification/periods.json" case-name="period">The agreement of the records becomes worse for shorter periods.</record-figure>
<figcaption><b>Figure 4:</b> The Byron earthquake of 2019 at a station at 43 km, for waves of different periods. The wide line is the seismometer, and the thin line is Femora.</figcaption>
</figure>

Down to a period of 10 s the computed records follow the recorded ones. Below 5 s they no longer do. The size of the motion
remains realistic at all periods. The ratio between the computed and the recorded size is between 0.7 and 2.1.

This result defines how the simulations should be used. A computed motion with short periods is not the record that a
seismometer would write at this place. It is a motion with a realistic size, duration, and frequency content. This is the same
information that an engineer takes from a set of recorded motions which were selected from other sites.

## The San Francisco Earthquake of 1906

### The Simulation of Four Teams

For the hundredth anniversary of the San Francisco earthquake, the U.S. Geological Survey organized a simulation of this
earthquake by several research teams [[Aagaard et al., 2008]](#aagaard2008). The teams used the same description of the slip
and the same model of the crust, which contains the valleys, the sediments, and the different rocks on both sides of the
fault. Their programs were different. The slip was derived by [Song et al. [2008]](#song2008) from the surveys and the
seismograms of 1906. The slip and the computed records are published [[Aagaard et al., 2009]](#aagaard2009).

This is the most demanding comparison in this article, because the fault is 468 km long and the break lasts about 90 s.
Figure 5 shows the slip in Femora. The break starts near the Golden Gate and spreads in both directions.

<figure>
<rupture-figure src="../../assets/articles/earthquake-verification/rupture.json">The break of 1906 starts near the Golden Gate and spreads over 468 km of the San Andreas Fault.</rupture-figure>
<figcaption><b>Figure 5:</b> The San Andreas Fault in the earthquake of 1906, seen from the side. The star marks the hypocenter, blue marks the part that breaks at this moment, and the shades show the slip.</figcaption>
</figure>

The simulation in Femora used the version of the source with a magnitude of 7.8. The slip and the start times were read from
the figures of the report, and the fault was divided into 24,000 points. The layers are those of the Franciscan rock around
the Golden Gate after [Brocher [2005]](#brocher2005). With the average layers of the whole Bay Area the waves arrived about 1 s
too late, because the rock at this place is stiffer than the average.

### Comparison

<figure>
<record-figure src="../../assets/articles/earthquake-verification/teams.json">Femora follows the first strong pulse of the four teams.</record-figure>
<figcaption><b>Figure 6:</b> Velocity of the ground in 1906 for waves with periods longer than 2 s, computed by the teams of Aagaard, Graves, Larsen, and Petersson (light lines) and by Femora (dark thin line). The place can be chosen on the map.</figcaption>
</figure>

The records of the teams are not equal, although the source and the crust were the same. The median correlation between two
teams is between 0.87 and 0.91 at the 40 stations nearest to the Golden Gate Bridge. The correlation of Femora with a single
team is between 0.83 and 0.89. The difference between Femora and the teams is thus nearly as small as the difference among the
teams. At the 21 stations within 20 km of the bridge the largest velocity is 1.13 times the average of the teams, which is
also the value of the strongest team.

The agreement is best for the first strong pulse. After it the records differ, because the later waves in the simulations of
the teams were trapped in the valleys around the bay. Flat layers do not contain these waves.

## The Average Strength of Random Earthquakes

The last comparison concerns the size of the motion only. Ground motion models give the average response spectrum for a given
magnitude, distance, and soil. They are based on thousands of records and are used in design. The simulations were compared
with the average of four models of the NGA-West2 project [[Bozorgnia et al., 2014]](#bozorgnia2014).

For each of the magnitudes 6.0, 6.5, and 7.0 eight random earthquakes on vertical faults were computed at 48 places beside
the fault, on ground with a shear wave speed of 500 m/s. Table 3 shows the median ratio between the simulations and the
models.

<figure class="table" markdown>
<figcaption><b>Table 3:</b> Median ratio between the simulated response spectra and the average of four ground motion models, for four periods and for the peak ground velocity (PGV).</figcaption>

| Magnitude | Distance | 1 s | 2 s | 3 s | 5 s | PGV |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 6.0 | up to 3.5 km | 0.92 | 0.78 | 0.79 | 0.77 | 0.84 |
| | 12 to 25 km | 1.10 | 0.97 | 1.17 | 1.36 | 1.11 |
| | 45 to 60 km | 1.65 | 1.15 | 1.40 | 2.19 | 1.41 |
| 6.5 | up to 3.5 km | 1.13 | 0.88 | 0.84 | 0.75 | 1.03 |
| | 12 to 25 km | 1.54 | 1.06 | 1.05 | 1.18 | 1.55 |
| | 45 to 60 km | 2.37 | 1.68 | 1.48 | 1.78 | 1.90 |
| 7.0 | up to 3.5 km | 1.35 | 1.25 | 1.23 | 1.00 | 1.30 |
| | 12 to 25 km | 1.40 | 1.00 | 1.06 | 1.27 | 1.14 |
| | 45 to 60 km | 2.03 | 1.49 | 1.58 | 1.26 | 1.55 |

</figure>

Within 25 km the ratio is between 0.75 and 1.55. This is within the usual scatter of recorded motions, where a single record
often differs from the average by a factor of two. Beyond 45 km the simulated motion is up to 2.4 times too strong. In flat
layers the waves stay together, while in the real crust they are scattered by every irregularity on their way.

The simulations contain waves up to 2 Hz. For faster waves they are too weak. In the simulation of 1906, the spectral
acceleration at a period of 0.2 s was only 0.38 times the value of a method that includes the fast waves. At 1 s the ratio was
1.13.

## Conclusions

The comparisons lead to four conclusions.

1. The equations for flat layers are solved correctly. The errors against exact solutions are below 0.2 %, and finite element
   models approach the same motion when their elements become smaller.
2. For periods longer than 10 s the simulations follow the records of real earthquakes. For shorter periods they give a motion
   of realistic size and duration, but not the record of a particular place.
3. The strength of the motion agrees with recorded earthquakes up to a distance of about 45 km. Farther away the simulated
   motion is too strong.
4. Waves faster than about 2 Hz are too weak. The simulations should not be used for structures with natural periods below
   about 0.5 s.

The method is therefore suitable for sites close to a fault and for structures with medium and long natural periods. As with
recorded motions, one simulation is not enough, and several random earthquakes should be used.

<h2 class="unnumbered">References</h2>

<div class="references" markdown>

Aagaard, B. T., Brocher, T. M., Dolenc, D., Dreger, D., Graves, R. W., Harmsen, S., Hartzell, S., Larsen, S., McCandless, K.,
Nilsson, S., Petersson, N. A., Rodgers, A., Sjögreen, B., and Zoback, M. L. (2008). Ground-motion modeling of the 1906 San
Francisco earthquake, Part II: Ground-motion estimates for the 1906 earthquake and scenario events. *Bulletin of the
Seismological Society of America*, 98(2), 1012-1046.
{ #aagaard2008 }

Aagaard, B. T., Barall, M., Brocher, T. M., Dolenc, D., Dreger, D., Graves, R. W., Harmsen, S., Hartzell, S., Larsen, S.,
McCandless, K., Nilsson, S., Petersson, N. A., Rodgers, A., Sjögreen, B., and Zoback, M. L. (2009). Data files for ground motion
simulations of the 1906 San Francisco earthquake and scenario earthquakes on the northern San Andreas Fault. *U.S. Geological
Survey Data Series 413*.
{ #aagaard2009 }

Barnhart, W. D., Murray, J. R., Yun, S.-H., Svarc, J. L., Samsonov, S. V., Fielding, E. J., Brooks, B. A., and Milillo, P.
(2015). Geodetic constraints on the 2014 M 6.0 South Napa earthquake. *Seismological Research Letters*, 86(2A), 335-343.
{ #barnhart2015 }

Bozorgnia, Y., et al. (2014). NGA-West2 research project. *Earthquake Spectra*, 30(3), 973-987.
{ #bozorgnia2014 }

Brocher, T. M. (2005). Compressional and shear wave velocity versus depth in the San Francisco Bay Area, California: Rules for
USGS Bay Area velocity model 05.0.0. *U.S. Geological Survey Open-File Report 2005-1317*.
{ #brocher2005 }

Day, S. M., Bielak, J., Dreger, D., Graves, R., Larsen, S., Olsen, K. B., and Pitarka, A. (2001). Tests of 3D elastodynamic
codes: Final report for Lifelines Project 1A01. *Pacific Earthquake Engineering Research Center*, Berkeley, California.
{ #day2001 }

Maechling, P. J., Silva, F., Callaghan, S., and Jordan, T. H. (2015). SCEC Broadband Platform: System architecture and software
implementation. *Seismological Research Letters*, 86(1), 27-38.
{ #maechling2015 }

Okada, Y. (1985). Surface deformation due to shear and tensile faults in a half-space. *Bulletin of the Seismological Society of
America*, 75(4), 1135-1154.
{ #okada1985 }

Pasyanos, M. E., Dreger, D. S., and Romanowicz, B. (1996). Toward real-time estimation of regional moment tensors. *Bulletin of
the Seismological Society of America*, 86(5), 1255-1269.
{ #pasyanos1996 }

Sjögreen, B., and Petersson, N. A. (2012). A fourth order accurate finite difference scheme for the elastic wave equation in
second order formulation. *Journal of Scientific Computing*, 52(1), 17-48.
{ #sjogreen2012 }

Song, S. G., Beroza, G. C., and Segall, P. (2008). A unified source model for the 1906 San Francisco earthquake. *Bulletin of the
Seismological Society of America*, 98(2), 823-831.
{ #song2008 }

</div>

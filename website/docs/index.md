# Femora Documentation

Femora stands for **Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis**.
It is an open-source Python platform for building modular 3D OpenSees workflows from reusable model parts.

[Install Femora](installation.md){ .md-button .md-button--primary }
[Getting Started](getting_started.md){ .md-button }

## The Problem

Large OpenSees models are often difficult to build, maintain, and extend.
In real research workflows, the soil, structure, interfaces, loading, partitioning, and recording logic are usually developed by different people and then stitched together manually.
That makes it hard to:

- reuse model components across studies
- inspect intermediate assemblies while coding
- control domain decomposition for large parallel runs
- attach recorders and postprocessing to the right parts of the model
- scale from a simple model to a full soil-structure interaction workflow

## How Femora Solves It

Femora treats the model as a collection of reusable modules instead of one monolithic script.
Geotechnical components, structural components, interfaces, loading patterns, and recorder strategies can be implemented separately and assembled into one coherent 3D OpenSees model.

With Femora you can:

- build headlessly in Python for reproducible and HPC-ready workflows
- inspect mesh parts, assembly sections, and the final assembled mesh during coding
- combine soil, topography, foundation, pile, and structural systems in one workflow
- use embedding and interface strategies such as embedded nodes, beams, and piles
- control partition-aware assembly for research-scale runs
- generate or consume DRM-related workflows when the analysis requires them

## Start Here

<div class="grid cards" markdown>

-   :material-rocket-launch-outline: **Getting Started**

    Begin with installation, setup, and the first Femora workflow.

    [Open guide](getting_started.md)

-   :material-school-outline: **Tutorials**

    Follow complete, guided modeling workflows in a deliberate learning sequence.

    [Open tutorial gallery](tutorials/index.md)

-   :material-api: **API Reference**

    Browse the generated reference for managers, classes, and methods.

    [Open API reference](reference/)

-   :material-cog-outline: **Installation**

    Set up the environment, dependencies, and local documentation workflow.

    [Open installation](installation.md)

</div>

## Suggested Workflow

1. Read the getting started guide.
2. Complete a tutorial, then explore a model close to your use case in the example gallery.
3. Use the API reference when you need exact class and method behavior.
4. Return to the website for the broader product overview and modeling tools.

## Acknowledgments

<div class="femora-partners">
  <a href="https://www.washington.edu/">
    <img src="assets/logos/uw.png#only-light" alt="University of Washington">
    <img src="assets/logos/uw-white.png#only-dark" alt="University of Washington">
  </a>
  <a class="femora-partners__wide" href="https://simcenter.designsafe-ci.org/">
    <img src="assets/logos/simcenter.png#only-light" alt="NSF NHERI SimCenter">
    <img src="assets/logos/simcenter-dark.png#only-dark" alt="NSF NHERI SimCenter">
  </a>
  <a class="femora-partners__wide" href="https://www.designsafe-ci.org/">
    <img src="assets/logos/designsafe.png#only-light" alt="NSF NHERI DesignSafe">
    <img src="assets/logos/designsafe-dark.png#only-dark" alt="NSF NHERI DesignSafe">
  </a>
  <a href="https://tacc.utexas.edu/">
    <img src="assets/logos/tacc.svg#only-light" alt="TACC">
    <img src="assets/logos/tacc-white.svg#only-dark" alt="TACC">
  </a>
</div>

Femora was developed at the University of Washington by Amin Pakzad and Pedro Arduino, as part
of Amin Pakzad's doctoral research. It began as a tool for the NHERI SimCenter's
[EE-UQ](https://simcenter.designsafe-ci.org/research-tools/ee-uq-application/) application,
which uses Femora to build and run large soil-structure interaction models in its uncertainty
quantification workflows. Femora is released as open-source software for the research community.

The NHERI SimCenter is supported by the U.S. National Science Foundation under awards 1612843 and
2131111. Femora was developed and verified on the Texas Advanced Computing Center's (TACC) CPU and
GPU systems through the computing allocations of NHERI DesignSafe and the SimCenter. Any opinions,
findings and conclusions are those of the authors and do not necessarily reflect the views of the
National Science Foundation.

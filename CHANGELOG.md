# Release Notes

What changed in each version of Femora, newest first. `pip install -U femora` installs the latest
version, and `fm.info()` shows the installed one.

## Unreleased

### Added

- Cables: `model.element.beam.cable` makes main cables, hangers, stays and tie-downs that move and
  turn without limit, carry tension only and go slack (OpenSees `corotTruss`). A cable may start
  under tension or loose.
- Links between two nodes: `model.element.special.link` puts springs in chosen directions, for
  bearings that slide, dampers that slip or yield, and elastic ties (OpenSees `twoNodeLink`).
- Steel plates that yield: `model.material.nd.plastic_steel`, as layers of
  `model.section.shell.layered` (OpenSees `J2PlateFibre`).
- `model.material.uniaxial.elastic_pp`: elastic, then a constant force, for friction and slip.
- The VTKHDF responses `force3D` and `localForce3D` give the end forces of cables and links.
- Gaps and stops between two nodes, with friction: `model.element.special.node_contact`, for
  expansion joints, pounding decks and stops. It has no stiffness to choose and does not make
  the time step of an explicit analysis smaller.
- Bridges: `femora.tools.bridges` with `SuspensionBridge`, which works out the shape and the pull of
  the cables from the spans, the sag and the weight, and `GoldenGateBridge`, the suspension spans of
  the Golden Gate Bridge member by member, as it is now or as it opened in 1937.
- Earthquakes: `femora.waves` computes the motion of the ground from a fault, on a graphics card or on
  processors: any number of faults, random or published earthquakes, `SanAndreas1906()` ready to use, for
  single places or for all sides of a site. A real record gives the same kind of motion.
- Sites: `femora.tools.sites.Site` cuts any ground into bricks, flat or with hills, with layers or a rule
  of your own, puts structures on it with `Mat`, `Footings`, `Piles` or a contact that slides and lifts
  off, and turns a motion into the wave at its edges, from below or from all sides. `Site.from_mesh`
  takes your own mesh.
- `GoldenGateSite`: the land, the sea floor and the rocks under the Golden Gate Bridge. With
  `site.add(GoldenGateBridge())` the bridge brings its own piers, anchorages and pylons.
- Articles in the documentation, with figures that move. The first two explain how Femora computes the
  waves of an earthquake, and how the results compare with other programs and with real earthquakes.
- `solved=True` in a contact `model.interface.node_interface` does the same for foundations that
  slide and lift off: the contact works without the springs `Kn` and `Kt`.

## 0.4.0 (2026-12-26)

### Added

- `fm.examples`: the examples and their input files are installed with Femora, so they run after
  `pip install femora`, in Google Colab and in TACC's Jupyter. `fm.examples.list()` lists them,
  `fm.examples.copy(name)` copies an example with the files it needs, and
  `fm.examples.input(path)` gives the path of an installed input file.
- Five more soil materials run with `model.run()`: `DruckerPrager`, `J2CyclicBoundingSurface`,
  `PressureDependMultiYield02`, `PressureDependMultiYield03` and `ManzariDafalias`, with errors of
  their OpenSees versions corrected. `model.material.nd.pressure_depend_multi_yield02`,
  `pressure_depend_multi_yield03` and `manzari_dafalias` create the last three.
- Shells for walls, slabs, tanks and tunnel linings: `model.element.shell.four_node` and
  `three_node` (OpenSees `ASDShellQ4` and `ASDShellT3`), and the mesh parts
  `model.meshpart.surface.rectangle` and `cylinder`. Their section forces are recorded with the
  VTKHDF response `shellForce8`. Uniform damping (`model.damping.uniform`) acts on them too.
- Reinforced concrete walls and slabs that crack, yield and crush:
  `model.section.shell.layered` stacks layers of `model.material.nd.plastic_damage_concrete`
  (from the concrete's strength, or by points; OpenSees `ASDConcrete3D`) and of
  `model.material.nd.smeared_rebar` (OpenSees `PlateRebar`).
- Tetrahedra for shapes that bricks cannot mesh: `model.element.tetrahedron.ten_node` and
  `four_node`. The rectangular volume mesh parts cut their boxes into them, and
  `model.meshpart.general.external_mesh` takes meshes made elsewhere.
- `Ep_mod` in `model.section.shell.elastic_membrane_plate`: a softer stiffness in bending alone,
  for cracked slabs.

### Changed

- Analyses run much faster, above all explicit ones with soils that yield. A run with a million
  bricks of yielding sand (gravity, then 2 s of shaking) takes 9 s instead of 124 s on an NVIDIA
  H200, and one with 216,000 bricks takes 11 s instead of 41 s on 72 CPU cores.
- `fm.info()` shows where analyses run (the CPU and its threads, or the GPU) and the thread
  pinning. The build details are shown with `fm.info(details=True)`.
- The boundary absorber shows one progress bar that redraws in place in Jupyter and Colab, like
  Femora's other progress bars.
- The installation guide is rewritten: installing, NVIDIA GPUs, upgrading, checking the
  installation, and running in Google Colab and at TACC.

### Removed

- Femora no longer installs OpenSees in Google Colab. `runtime.setup("colab")` raises an error
  that says how to use an OpenSees you have installed, and the Colab-only options of
  `runtime.setup()` (`install_dir`, `release_url`, `force`, `timeout`) are removed.
- The `ZeroLengthContactASDimplex` element and its factory,
  `model.element.special.zero_length_contact()`. `embedded_node_contact()` stays.

## 0.3.0 (2026-12-22)

### Added

- Analyses on NVIDIA GPUs:
  `pip install "femora[cuda]" --extra-index-url https://femora.io/whl/`, on Linux (x86-64 and
  ARM) and Windows. It needs an NVIDIA driver of version 580 or newer and no CUDA installation.
  The program that matches the card is chosen automatically.
- `model.run(device=...)`: `"auto"` (the default) uses the GPU when it can and the CPU otherwise,
  `"gpu"` requires the GPU and `"cpu"` runs on the CPU.
- `fm.info()` names the device a run will use, and why a GPU is not used.

## 0.2.1 (2026-12-22)

### Added

- Windows (x86-64): `pip install femora` installs the solver, which uses every physical core by
  default. `model.run(threads=N)` sets the number of threads.
- The documentation has two versions, the released one and the development one, with a menu to
  switch between them.

### Changed

- `model.run()` shows the run as a tree: the model's size, then each analysis stage with a
  progress bar while it runs and its summary when it ends. The solver's complete messages are kept
  in the run's `run.log`.
- Assembly prints the logo once per model and a one-line summary.
- Femora requires Python 3.10 or newer.
- On Windows the `metis` partitioner is not available. The default `kd-tree` partitioner and the
  other partitioners work.
- The NHERI SimCenter (EE-UQ) components are an option: `pip install "femora[simcenter]"`.

### Fixed

- Every module imports on every supported Python version.
- The EE-UQ custom building works with Python 3.10 and 3.11.
- Femora works with PyVista 0.49 and newer.

## 0.2.0 (2026-12-20)

The first release on PyPI with the solver: `pip install femora` installs Femora and its solver on
Linux (x86-64 and ARM) and macOS (Apple silicon). Highlights since 0.1.0.7-alpha:

### Added

- `model.run()` runs a model and returns its results. `fm.info()` shows the hardware and where
  analyses run.
- Analysis stages by purpose: `model.analysis.gravity()`, `model.analysis.static()` and
  `model.analysis.dynamic()`.
- Construction in stages: `model.actions.activate()` and `model.actions.deactivate()`.
- VTKHDF recorders of nodes and of elements, read back with `femora.results`.
- Frequency-independent (Uniform) damping, Concrete02 and Steel02 uniaxial materials, section
  trusses, PML absorbing layers, and the modes of buildings.
- New tutorials and an examples gallery with interactive figures.

### Deprecated

- The node and MPCO recorders, which still work for OpenSees runs. Use VTKHDF recorders instead.

### Removed

- The graphical user interface.
- The SSPquad element (`model.element.quad`) and the circular O-grid surface mesh part.
- The LinearElasticGGmax material.

## Earlier versions

The alpha versions (0.1.0.x) are described by the
[commit history](https://github.com/GeotechUW/Femora/commits/v0.1.0.7-alpha).

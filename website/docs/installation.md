# Installation

Femora is installed from PyPI with `pip`. It needs Python 3.10 or newer; a
virtual environment of its own is recommended, since Femora brings packages such
as VTK and PyVista.

## Install

```bash
python -m venv femora-env
source femora-env/bin/activate      # Windows: femora-env\Scripts\activate
pip install femora
```

On most computers this also installs Femora's solver, which runs analyses on
your computer:

| System | Solver |
|---|---|
| Linux, x86-64 and ARM | Included |
| macOS, Apple silicon | Included |
| Windows, x86-64 | Included |
| Other systems, such as macOS on Intel | Not included: Femora builds models and can [export them for OpenSees](#opensees-export-optional) |

With conda, create the environment with conda and install Femora with `pip`:

```bash
conda create -n femora python=3.12
conda activate femora
pip install femora
```

### NVIDIA GPUs

Femora can run analyses on NVIDIA GPUs, on Linux (x86-64 and ARM) and Windows (x86-64).
The GPU solver is too large for PyPI, so it comes from Femora's own package index:

```bash
pip install "femora[cuda]" --extra-index-url https://femora.io/whl/
```

With `uv`, the same command is `uv pip install "femora[cuda]" --extra-index-url https://femora.io/whl/`.
You need the NVIDIA driver 580 or newer (`nvidia-smi` shows its version); CUDA itself does not
need to be installed. On a cluster, install on a login node: the compute nodes use the same
installation.

Analyses then run on the GPU when the card is supported, and on the CPU otherwise, with a line
saying why. An analysis can also be kept on the CPU, or made to require the GPU; the
[API Reference](reference/index.md) describes the options for running a model. The
[installation check](#check-the-installation) shows whether the GPU is used.

| Platform | Cards |
|---|---|
| Linux x86-64 | T4, RTX 20 · A100, A10, A40, L4, L40, RTX 30, RTX 40 · H100, H200 · B200, B300 · RTX 50, RTX PRO 6000 |
| Linux ARM | GH200 · GB200 · DGX Spark |
| Windows x86-64 | RTX 20 · RTX 30, RTX 40 and their workstation cards · RTX 50, RTX PRO 6000 |

A card newer than all of these runs too: the driver prepares the solver for it on the first run,
which can take several minutes; later runs reuse it.

## Upgrade

`pip install` keeps a Femora that is already installed, even an older version.
Add `-U` to upgrade:

```bash
pip install -U femora
pip install -U "femora[cuda]" --extra-index-url https://femora.io/whl/   # with the GPU solver
```

In a notebook, restart the kernel after upgrading (in Colab: Runtime, Restart
session), so that Python loads the new version.

## Check the Installation

```python
import femora as fm

fm.info()
```

The first section describes the computer: its CPU cores and any NVIDIA GPU. The
second shows where Femora's solver runs analyses. On a Linux computer with 144
cores and no GPU, it reads:

```text
  Runs on        CPU · 144 threads
  Thread pinning off
```

The `Runs on` line shows how many threads an analysis uses. To use fewer, set
`OMP_NUM_THREADS` before starting Python; an analysis can also choose its own
thread count when it is run.

**Thread pinning** keeps each thread on one CPU core. It is off by default,
which suits laptops, workstations and computers that run several analyses at
once. On a large server that runs one analysis at a time, pinning is usually
faster: set `OMP_PROC_BIND=spread` and `OMP_PLACES=threads` before starting
Python. macOS does not support pinning.

With the GPU solver on a GH200, it reads:

```text
  Runs on        GPU · NVIDIA GH200 120GB
```

When the GPU solver is installed but cannot run on the computer, a `GPU` line
says why. `fm.info(details=True)` adds how the solver was built, which helps
when reporting a problem.

## Where You Run

### Your Computer

Install as above. [Running the Examples](tutorials-and-examples/running-examples.md)
shows how to copy and run an example.

### Google Colab

Install Femora in the first cell. On a CPU runtime:

```python
%pip install -q femora
```

On a GPU runtime (Runtime, Change runtime type):

```python
%pip install -q "femora[cuda]" --extra-index-url https://femora.io/whl/
```

Then run the [installation check](#check-the-installation); on a T4, its
`Runs on` line reads `GPU · Tesla T4`. If the session already had Femora, add
`-U` and restart the session before importing it.

### TACC

On Vista, Stampede3 and Lonestar6, install into a virtual environment on
`$WORK`, from a login node; batch jobs and Jupyter sessions then use the same
installation. Load a Python module of version 3.10 or newer first
(`module avail python` lists them; for example `module load gcc/13.2.0 python3/3.11.8`
on Vista and `module load python/3.12.11` on Stampede3 and Lonestar6), then:

```bash
python3 -m venv $WORK/femora-env
source $WORK/femora-env/bin/activate
pip install femora
```

For the GPU nodes, install `femora[cuda]` instead, as in
[NVIDIA GPUs](#nvidia-gpus); the [installation check](#check-the-installation)
on a GPU node shows whether the GPU is used. In a job script, load the same module and activate the
environment before running Python. For a Jupyter session on a TACC system,
register the environment as a kernel once, then choose `femora` as the
notebook's kernel:

```bash
pip install ipykernel
python -m ipykernel install --user --name femora
```

The home directory on TACC is small: downloaded example data belongs on `$WORK`
as well ([Running the Examples](tutorials-and-examples/running-examples.md#on-tacc)).

## Optional Extras

### Jupyter Support

For interactive 3D views in notebooks:

```bash
pip install "femora[jupyter]"
```

### NHERI SimCenter (EE-UQ) Components

Femora's NHERI SimCenter (EE-UQ) tools need `meshlib` to build their foundations and
the `trame` packages for their browser view:

```bash
pip install "femora[simcenter]"
```

### METIS Partitioning

METIS partitioning (`pymetis`) is included on Linux and macOS. `pymetis` is not
built for Windows, so there Femora installs without it: METIS partitioning is
then unavailable, and Femora's other partitioners work as everywhere. To use
METIS on Windows, install `pymetis` from conda-forge:

```bash
conda install -c conda-forge pymetis
```

### Everything

Jupyter support and the SimCenter components at once:

```bash
pip install "femora[all]"
```

## OpenSees Export (Optional)

Femora can also write a model as an OpenSees Tcl script, for those who want to
run it with OpenSees.

!!! warning "Use the OpenSees export with caution"
    The export is offered as it is, and it is not developed further. Some of
    Femora's features have no OpenSees counterpart, and others work differently
    in OpenSees, so not every model or example can be exported, and an exported
    model can give different results. Check an exported model before relying on
    its OpenSees results.

To run exported scripts from Femora, register your OpenSees executable:

```python
import femora as fm

runtime = fm.runtime.setup(
    "local",
    executable=r"D:\path\to\OpenSees.exe",
)
print(runtime.version)
```

You can instead set `FEMORA_OPENSEES` or place OpenSees on `PATH` and call
`fm.runtime.setup("local")` without `executable`.

## Install From Source

To work on Femora itself, or to use the code on `main` before a release:

```bash
git clone https://github.com/GeotechUW/Femora.git
cd Femora
pip install -e .
```

`pip install -e ".[all]"` adds the optional extras. An editable install picks up
changes to the source without reinstalling. The
[contributing guide](https://github.com/GeotechUW/Femora/blob/main/CONTRIBUTING.md)
describes the tests and the local documentation build.

## Next Steps

1. Read the [Getting Started](getting_started.md) guide.
2. Run an example: [Running the Examples](tutorials-and-examples/running-examples.md).
3. Follow the [Tutorials](tutorials/index.md).
4. Use the [API Reference](reference/index.md) for the exact behavior of managers, classes and methods.

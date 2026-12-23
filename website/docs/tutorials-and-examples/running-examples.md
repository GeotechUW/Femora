---
title: Running the Examples
icon: material/play-circle-outline
---

# Running the Examples

Femora installs its examples with the package: the scripts, and the small files
they read, such as ground motions and measured data. An example therefore runs
the same way in a clone of the repository, after `pip install femora`, in
Google Colab, and in a Jupyter session or a job on TACC. Code copied from a page
of this website runs as it is, because the scripts find their input files with
`fm.examples.input`.

## The Functions

| Call | What it does |
|---|---|
| `fm.examples.list()` | Prints the examples and their titles. |
| `fm.examples.copy(name)` | Copies an example script, with the files it needs, into the current folder. |
| `fm.examples.input(name)` | Returns the path of an input file, such as `"motions/kobe.acc"`. |
| `fm.examples.datasets()` | Prints the large datasets that examples download, and which are downloaded. |
| `fm.examples.download(name)` | Downloads a large dataset once and returns its path. |

An example's name is its folder and file name, such as
`soil_structure_interaction/rotated_two_pile_bent`; the file name alone works
when only one example has it. The same functions run from a terminal:

```bash
femora examples list
femora examples copy tutorials/elastic_cantilever
femora examples datasets
femora examples download NAME
```

## On Your Computer

```python
import femora as fm

fm.examples.list()
fm.examples.copy("tutorials/elastic_cantilever")
```

Then run the copied script with `python elastic_cantilever.py`, or open it in
an editor first. A script that already exists with other content is not
replaced unless you pass `overwrite=True`.

## In Google Colab

```python
%pip install -q femora

import femora as fm

fm.examples.copy("tutorials/elastic_cantilever")
%run elastic_cantilever.py
```

On a GPU runtime, install `femora[cuda]` as
[Installation](../installation.md#nvidia-gpus) describes. Colab erases its disk
when the session ends. To keep downloaded datasets between sessions, put the
data folder on Google Drive before the first download:

```python
import os

from google.colab import drive

drive.mount("/content/drive")
os.environ["FEMORA_DATA_DIR"] = "/content/drive/MyDrive/femora_data"
```

## On TACC

In a Jupyter session or a batch job, the examples run as on your computer.
Large datasets go to Femora's cache folder in your home directory, which is
small on TACC. Set `FEMORA_DATA_DIR` to a folder on `$WORK` once, in
`~/.bashrc`; a research group can share one folder:

```bash
export FEMORA_DATA_DIR=$WORK/femora_data
```

To have a dataset ready before a job starts, download it on a login node:

```bash
femora examples download NAME
sbatch job.sbatch
```

## Large Datasets

Some examples need files too large to install with Femora, such as the wave
fields of the Domain Reduction Method. `fm.examples.download` fetches such a
file once into the data folder, checks its checksum, and returns its path;
later calls return the file at once. `fm.examples.datasets()` lists the
datasets and shows the data folder. This version of Femora registers none yet:
the basin examples read their wave fields from a folder named in the script.

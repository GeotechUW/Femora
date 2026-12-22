"""Local execution through the FemoraX command-line interface."""

from __future__ import annotations

from collections import deque
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import weakref

import h5py
from tqdm.auto import tqdm

from femora.results.run import RunResults, load
from femora.runtime import _DIAGNOSTIC, RuntimeExecutionError, RuntimeSetupError, _ProgressBars
from femora.utils.banner import show_logo


def _package_executable() -> Path | None:
    """Return the program of the installed ``femorax`` package, if there is one."""
    try:
        import femorax
    except ImportError:
        return None
    try:
        path = Path(femorax.executable())
    except FileNotFoundError:
        return None
    return path if os.access(path, os.X_OK) else None


def _executable() -> Path:
    """Find an explicit override, the femorax package, packaged binary, sibling build or PATH command."""
    name = "femorax.exe" if os.name == "nt" else "femorax"
    override = os.environ.get("FEMORA_FEMORAX")
    if override:
        resolved = shutil.which(os.path.expanduser(override))
        if not resolved:
            raise RuntimeSetupError(f"FEMORA_FEMORAX is not executable: {override}")
        return Path(resolved).resolve()

    packaged = _package_executable()
    if packaged is not None:
        return packaged

    package = Path(__file__).resolve().parents[1]
    candidates = [package / "bin" / name]
    # Only look outside the package in a source checkout.
    if package.parent.name == "src" and (package.parents[1] / "pyproject.toml").is_file():
        build = package.parents[2] / "FemoraX" / "build"
        for preset in ("macos-openmp", "macos", "cpu-release", "cpu-debug"):
            candidates.append(build / preset / "src" / "app" / name)
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return path
    system = shutil.which(name)
    if system:
        return Path(system).resolve()
    raise RuntimeSetupError(
        "FemoraX was not found. Install it with 'pip install femorax' (Linux x86-64 and ARM, "
        "Apple Silicon macOS) or set FEMORA_FEMORAX to a development executable."
    )


def _prepare(model, model_file: Path):
    """Read only exported recorder attributes and resolve external motion paths."""
    outputs = {}
    names = {}
    paths = set()
    root = model_file.parent
    with h5py.File(model_file, "r+") as source:
        for pattern in source.get("patterns", {}).values():
            if pattern.attrs["type"] == "H5DRM":
                motion = Path(pattern.attrs["file"])
                if not motion.is_absolute():
                    pattern.attrs["file"] = str(motion.resolve())
        for tag, group in source.get("recorders", {}).items():
            recorder = model.recorder.get(int(tag))
            attrs = group.attrs
            raw = attrs["file"]
            path = (root / raw.replace("$pid", "0")).resolve()
            if not path.is_relative_to(root):
                raise ValueError(f"Use a relative recorder path inside the run directory: {raw}")
            name = getattr(recorder, "name", None) or Path(raw).stem.removesuffix("$pid")
            if not name or name in outputs:
                raise ValueError(f"Each active recorder needs a unique name: {name!r}")
            if path in paths or path in (model_file, root / "run.log", root / "results.json"):
                raise ValueError(f"Conflicting recorder file: {path}")
            paths.add(path)
            names[recorder] = name
            outputs[name] = {
                "format": attrs["type"].lower(),
                "path": path.relative_to(root).as_posix(),
                "responses": attrs.get("responses", attrs.get("response", "")).split(),
            }
        # Write only the structural index. No response files are opened here.
        for recorder, name in names.items():
            building = getattr(recorder, "_building", None)
            if building is None:
                continue
            from femora.results.building import write_building_metadata
            index = root / f"building-{recorder.tag}.structure.h5"
            if index in paths:
                raise ValueError(f"Recorder path conflicts with building metadata: {index}")
            metadata = building._results_metadata(
                model, recording=recorder._building_spec, units=recorder._building_units,
            )
            write_building_metadata(index, metadata)
            outputs[name]["building"] = dict(name=building.name_prefix, metadata=index.name)
    return outputs, names


def _thread_environment(solver, threads):
    if threads is None:
        return None
    if type(threads) is not int or threads < 1:
        raise ValueError("threads must be a positive integer")
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC="FALSE")
    try:
        report = subprocess.run(
            [str(solver), "info"], env=env, capture_output=True, text=True,
            check=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeSetupError(f"Could not check FemoraX CPU threads: {exc}") from exc
    match = re.search(r"^default space: (OpenMP|Serial) \(concurrency (\d+)", report.stdout, re.M)
    if not match or int(match[2]) != threads or (threads > 1 and match[1] != "OpenMP"):
        raise RuntimeSetupError(
            f"FemoraX cannot use {threads} CPU threads. Check fm.info(), the OpenMP "
            "solver and your CPU allocation."
        )
    return env


def _step_kind(component) -> tuple[str, bool]:
    """Return a short description of a process step's component and whether it is an analysis."""
    from femora.components.analysis.analysis import Analysis
    from femora.components.analysis.stages import DynamicStage, GravityStage, StaticStage
    from femora.core.action_base import Action
    from femora.core.pattern_base import Pattern
    from femora.core.recorder_base import Recorder

    if isinstance(component, GravityStage):
        return ("gravity, elastic then plastic" if component.plastic else "gravity, elastic"), True
    if isinstance(component, StaticStage):
        solution = ", dynamic relaxation" if component.solution == "relaxation" else ""
        return f"static, {component.steps} load steps{solution}", True
    if isinstance(component, DynamicStage):
        return f"dynamic, {component.scheme}, to {component.final_time:g} s", True
    if isinstance(component, Analysis):
        span = (f"to {component.final_time:g} s" if component.final_time is not None
                else f"{component.num_steps} steps")
        return f"{component.analysis_type.lower()}, {span}", True
    if isinstance(component, Pattern):
        return "load pattern", False
    if isinstance(component, Recorder):
        return "recorder", False
    name = type(component).__name__
    if isinstance(component, Action):
        name = name.removesuffix("Action")
    return re.sub(r"(?<!^)(?=[A-Z])", " ", name).lower(), False


def _process_tree(model) -> tuple[list[str], dict[int, int]]:
    """Return the process as the lines of a tree and the stage number of each analysis step.

    Args:
        model: Model whose process is shown.

    Returns:
        tuple[list[str], dict[int, int]]: The tree's lines, and the stage number
        (from 1) of each step that runs an analysis, keyed by the step's position
        in the process (the process step the solver's progress records name).
    """
    steps = []
    for step in model.process:
        component = step["component"]
        component = component() if isinstance(component, weakref.ref) else component
        kind, analysis = _step_kind(component)
        steps.append((step["description"] or "", kind, analysis))
    total = sum(analysis for _, _, analysis in steps)
    numbers, names = {}, []
    for index, (description, kind, analysis) in enumerate(steps):
        if analysis:
            numbers[index] = len(numbers) + 1
        prefix = f"[{numbers[index]}/{total}] " if analysis else ""
        names.append((prefix + (description or kind), kind if description else ""))
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        "\u251c\u2500\u2514".encode(encoding)
        middle, last = "\u251c\u2500 ", "\u2514\u2500 "
    except (LookupError, UnicodeEncodeError):
        middle, last = "|- ", "`- "
    width = min(max((len(name) for name, _ in names), default=0), 48)
    lines = ["Process"]
    for index, (name, kind) in enumerate(names):
        branch = last if index == len(names) - 1 else middle
        lines.append(f"{branch}{name:<{width}}  {kind}".rstrip())
    return lines, numbers


def run_model(model, *, threads=None, output_dir=None, show_output=True) -> RunResults:
    """Export and run in a fresh directory, publishing metadata only on success.

    Args:
        threads: Optional CPU thread count for this run only.
        model: Assembled model with a process.
        output_dir: Optional parent folder for the run.
        show_output: Show the run's process, the solver's messages and a progress
            bar for each stage. False shows the progress bars, warnings and
            errors only.

    Returns:
        RunResults: A lightweight index of the completed run.
    """
    solver = _executable()
    env = _thread_environment(solver, threads)
    parent = Path(output_dir or model.model_path or ".").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="femora-", dir=parent))
    model_file = root / "model.femorax.h5"
    log = root / "run.log"
    tree, stage_numbers = _process_tree(model)
    if show_output:
        show_logo(model)
        print(f"Femora run: {model.model_name}" if model.model_name else "Femora run")
        print(f"Folder: {root}")
        print(f"Solver: {solver}")
        print("\n".join(tree), flush=True)
    model.export(str(model_file))
    outputs, names = _prepare(model, model_file)

    def describe(name, step):
        number = stage_numbers.get(int(step)) if step and step.isdigit() else None
        return f"[{number}/{len(stage_numbers)}] {name}" if number else name

    progress = _ProgressBars(describe)
    tail = deque(maxlen=20)  # the solver's last messages, for an error
    start = time.monotonic()
    with log.open("w", encoding="utf-8", buffering=1) as stream:
        try:
            with subprocess.Popen(
                [str(solver), "run", model_file.name, "--progress"], cwd=root, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            ) as process:
                for line in process.stdout:
                    stream.write(line)
                    text = line.rstrip("\r\n")
                    if progress.handle(text):
                        continue
                    tail.append(text)
                    if show_output or _DIAGNOSTIC.search(text):
                        tqdm.write(text)
        except OSError as exc:
            raise RuntimeExecutionError(f"Could not run {solver}: {exc}. See {log}") from exc
        finally:
            progress.close()
    elapsed = time.monotonic() - start
    if process.returncode or progress.error:
        summary = progress.error or f"FemoraX failed (exit {process.returncode})"
        messages = "\n".join(tail)
        raise RuntimeExecutionError(f"{summary}. See {log}" + (f"\n{messages}" if messages else ""))
    for name, entry in outputs.items():
        if not (root / entry["path"]).is_file():
            raise RuntimeExecutionError(f"No output for recorder {name!r}. See {log}")

    manifest = root / "results.json"
    data = {
        "version": 1,
        "status": "completed",
        "solver": "FemoraX",
        "model_file": model_file.name,
        "log_file": log.name,
        "elapsed_time": elapsed,
        "recorders": outputs,
    }
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    result = load(manifest)
    result._names.update(names)
    if show_output:
        print(f"Femora run finished in {elapsed:.1f} s: {root}", flush=True)
    return result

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
from femora.runtime import _BAR_FORMATS, _DIAGNOSTIC, RuntimeExecutionError, RuntimeSetupError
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
        "Apple Silicon macOS, Windows x86-64) or set FEMORA_FEMORAX to a development executable."
    )


GPU_INSTALL = 'pip install "femora[cuda]" --extra-index-url https://femora.io/whl/'


def _gpu_choice():
    """Return the GPU solver's program choice for this machine's card.

    The GPU solver is installed with ``femora[cuda]``. It holds one program per NVIDIA GPU
    generation and asks the driver which card the machine has.

    Returns:
        The choice (its ``program``, or the ``reason`` none runs here), or None when the
        GPU solver is not installed.
    """
    try:
        import femorax_cuda
    except ImportError:
        return None
    try:
        return femorax_cuda.select()
    except (OSError, ValueError, KeyError) as exc:  # an incomplete installation
        return femorax_cuda.Selection(None, None, reason=f"the GPU solver's installation is incomplete ({exc})")


def _solver(device: str = "auto") -> tuple[Path, str | None, bool]:
    """Choose the program that runs a model: the GPU program for the card, or the CPU one.

    Args:
        device: ``"auto"`` runs on the GPU when the GPU solver is installed and supports the
            card, otherwise on the CPU. ``"gpu"`` requires the GPU, ``"cpu"`` the CPU.
            ``FEMORA_FEMORAX`` overrides all three.

    Returns:
        The program, a line on the choice for the run's output (None when there is nothing
        to say), and whether the program runs on the GPU.

    Raises:
        ValueError: device is not ``"auto"``, ``"gpu"`` or ``"cpu"``.
        RuntimeSetupError: No program is installed, or device is ``"gpu"`` and no GPU
            program runs on this machine.
    """
    if device not in ("auto", "gpu", "cpu"):
        raise ValueError(f"device must be 'auto', 'gpu' or 'cpu', not {device!r}")
    if os.environ.get("FEMORA_FEMORAX") or device == "cpu":
        return _executable(), None, False
    choice = _gpu_choice()
    if choice is None:
        if device == "gpu":
            raise RuntimeSetupError(f"The GPU solver is not installed. Install it with: {GPU_INSTALL}")
        return _executable(), None, False
    if choice.program is not None:
        return Path(choice.program), f"GPU: {choice.describe()}", True
    if device == "gpu":
        raise RuntimeSetupError(f"The GPU solver cannot run here: {choice.reason}.")
    return _executable(), f"GPU solver not used: {choice.reason}. Running on the CPU.", False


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
    # OpenMP on Linux and macOS, Threads on Windows: both take their count from OMP_NUM_THREADS.
    match = re.search(r"^default space: (OpenMP|Threads|Serial) \(concurrency (\d+)", report.stdout, re.M)
    if not match or int(match[2]) != threads:
        raise RuntimeSetupError(
            f"FemoraX cannot use {threads} CPU threads. Check fm.info() and your CPU allocation."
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


def _branches() -> tuple[str, str, str]:
    """Return a tree's branch, last branch and continuation, in characters standard output can show."""
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        "\u251c\u2500\u2514\u2502".encode(encoding)
    except (LookupError, UnicodeEncodeError):
        return "|- ", "`- ", "|  "
    return "\u251c\u2500 ", "\u2514\u2500 ", "\u2502  "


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
    middle, last, _ = _branches()
    width = min(max((len(name) for name, _ in names), default=0), 48)
    lines = ["Process"]
    for index, (name, kind) in enumerate(names):
        branch = last if index == len(names) - 1 else middle
        lines.append(f"{branch}{name:<{width}}  {kind}".rstrip())
    return lines, numbers


# Stage bars by unit, after the tree's prefix: simulated seconds, a balance's percent
# (dynamic relaxation) and load steps.
_STAGE_BARS = {
    "s": "{percentage:3.0f}%|{bar}| {n:.4g}/{total:.4g} s [{elapsed}<{remaining}]",
    "%": "{percentage:3.0f}%|{bar}| [{elapsed}<{remaining}]",
    "step": "{percentage:3.0f}%|{bar}| {n_fmt}/{total_fmt} steps [{elapsed}<{remaining}]",
}


def _record_fields(items) -> dict[str, str]:
    """Return a progress record's ``key=value`` fields as a dictionary."""
    return dict(item.split("=", 1) for item in items if "=" in item)


def _count(number: int, word: str) -> str:
    """Return a count with its noun, singular or plural."""
    return f"{number:,} {word}{'' if number == 1 else 's'}"


def _wall_time(seconds: float) -> str:
    """Return a wall time in milliseconds below one second, in seconds above."""
    return f"{seconds * 1e3:.3g} ms" if seconds < 1.0 else f"{seconds:.3g} s"


def _run_summary(fields: dict[str, str]) -> str:
    """Return the run tree's first line from the solver's ``MODEL`` record."""
    if not fields:
        return "Run"
    memory = float(fields.get("memory", 0))
    size = f"{memory / 1e9:.3g} GB" if memory >= 1e9 else f"{memory / 1e6:.3g} MB"
    threads = int(fields.get("threads", 0))
    device = (f"CPU with {_count(threads, 'thread')}"
              if fields.get("device") in ("OpenMP", "Threads", "Serial") else "GPU")
    return (f"Run: {_count(int(fields.get('elements', 0)), 'element')}, "
            f"{_count(int(fields.get('equations', 0)), 'equation')}, {size} of memory, {device}")


def _stage_summary(fields: dict[str, str]) -> str:
    """Return a stage's summary line from the numbers of its ``END`` record."""
    method = fields.get("method")
    steps = int(fields.get("steps", 0))
    seconds = float(fields.get("seconds", 0))
    each = f", {_wall_time(seconds / steps)} each" if steps else ""
    if method == "explicit":
        text = (f"{_count(steps, 'explicit step')} of {float(fields['dt']) * 1e3:.3g} ms "
                f"(stable {float(fields['stable']) * 1e3:.3g} ms){each}")
        shortened = int(fields.get("shortened", 0))
        if shortened:
            text += (f"; the step was shortened {_count(shortened, 'time')} as the stable step "
                     f"fell, to {float(fields['min_dt']) * 1e3:.3g} ms")
        return text
    if method == "implicit":
        scheme = fields.get("scheme", "")
        text = _count(steps, "load step" if scheme == "LoadControl" else f"{scheme} step")
        if fields.get("algorithm") != "Linear":
            text += f", {float(fields['newton']):.3g} {fields['algorithm']} iterations a step"
        text += each
        retries, substepped = int(fields.get("retries", 0)), int(fields.get("substepped", 0))
        if retries or substepped:
            text += (f"; {retries:,} {'retry' if retries == 1 else 'retries'}, "
                     f"{_count(substepped, 'step')} in substeps")
        return text
    if method == "relaxation":
        text = (f"{_count(steps, 'load step')} by dynamic relaxation, "
                f"{_count(int(fields['pseudo_steps']), 'pseudo step')}")
        pieces = int(fields.get("pieces", steps))
        if pieces > steps:
            text += f" in {pieces:,} pieces"
        return (text + f"; unbalanced force {float(fields['ratio']):.2g} of the load "
                f"(tolerance {float(fields['tolerance']):.2g}), {_wall_time(seconds)}")
    return ""


class _RunTree:
    """Show the solver's output as a tree: the run, its setup messages and one branch per stage.

    Reads the lines ``femorax run --progress`` prints: its progress records
    (``MODEL``, ``START``, ``UPDATE``, ``END``, ``DONE``, ``LOG``) and its own
    messages. ``MODEL`` opens the tree, and messages printed before it are held
    until then. Each stage is a branch with its progress bar and its summary
    under it; messages printed during a stage go under that stage, and a
    warning between stages goes under the message before it. ``LOG`` records
    stand for the solver's summary lines, which the tree replaces: they are
    kept for the log only, as are the solver's machine events.

    Args:
        describe: Function of a stage name and the process step its record
            names (``None`` when it names none) that returns the stage's label.
        tree: Draw the tree. False shows a progress bar for each stage,
            warnings and errors only.
    """

    def __init__(self, describe, tree: bool = True):
        self.done: dict[str, str] = {}
        self._describe = describe
        self._tree = tree
        self._middle, self._last, self._pipe = _branches()
        # Notebook bars are widgets that show their own text: no tree prefix there.
        from tqdm.notebook import tqdm as notebook_tqdm
        self._bar_prefix = "" if issubclass(tqdm, notebook_tqdm) else self._pipe + self._middle
        self._opened = False
        self._held: list[str] = []
        self._group: tuple[str, list[str]] | None = None
        self._bar = None
        self._stage = ""

    def handle(self, line: str) -> str | None:
        """Apply one output line, without its line break.

        Args:
            line (str): A line of solver output.

        Returns:
            logged (str | None): The text the run's log keeps for the line:
            the line itself, the solver's line a ``LOG`` record carries, or
            None for the other progress records.
        """
        if not line.startswith("FEMORA_PROGRESS|"):
            self._message(line)
            return line
        fields = line.split("|")
        event = fields[1]
        if event == "LOG":
            return line.split("|", 2)[2] if len(fields) > 2 else ""
        if event == "MODEL":
            self._open(_record_fields(fields[2:]))
        elif event == "START" and len(fields) > 3:
            self._start(fields)
        elif event in ("UPDATE", "END") and self._bar is not None and len(fields) > 5:
            self._bar.update(max(0, (float if fields[5] == "s" else int)(fields[3]) - self._bar.n))
            if event == "END":
                self._end(_record_fields(fields[6:]))
        elif event == "DONE":
            self.done = _record_fields(fields[2:])
        return None

    def close(self) -> None:
        """Close an open bar and show the messages still held."""
        if self._bar is not None:
            self._bar.close()
            self._bar = None
        self._flush()
        if self._tree and not self._opened and self._held:
            self._open({})

    def finish(self, text: str) -> None:
        """End the tree with its last branch.

        Args:
            text (str): The run's outcome.
        """
        if self._tree:
            if not self._opened:
                self._open({})
            tqdm.write(self._last + text)

    def _message(self, line: str) -> None:
        if line.startswith(("femorax-event|", "femorax-trace:")):
            return
        text = line.removeprefix("femorax: ")
        if not self._tree:
            if _DIAGNOSTIC.search(text):
                tqdm.write(text)
        elif self._bar is not None:
            text = text.removeprefix(f"stage {self._stage}: ").removeprefix(f"{self._stage} | ")
            tqdm.write(self._pipe + self._middle + text)
        elif text.startswith("warning:") and self._group is not None:
            self._group[1].append(text)
        else:
            self._flush()
            self._group = (text, [])

    def _flush(self) -> None:
        """Show the message waiting for its warnings, with them under it."""
        if self._group is None:
            return
        text, warnings = self._group
        self._group = None
        lines = [self._middle + text] + [
            self._pipe + (self._last if index == len(warnings) - 1 else self._middle) + warning
            for index, warning in enumerate(warnings)
        ]
        if self._opened:
            for line in lines:
                tqdm.write(line)
        else:
            self._held.extend(lines)

    def _open(self, fields: dict[str, str]) -> None:
        if not self._tree or self._opened:
            return
        self._flush()
        tqdm.write(_run_summary(fields))
        for line in self._held:
            tqdm.write(line)
        self._held.clear()
        self._opened = True

    def _start(self, fields: list[str]) -> None:
        if self._bar is not None:
            self._bar.close()
        self._flush()
        self._stage = fields[2]
        unit = fields[4] if len(fields) > 4 else "step"
        value = float if unit == "s" else int
        label = self._describe(self._stage, fields[6] if len(fields) > 6 else None)
        if self._tree:
            self._open({})
            tqdm.write(self._middle + label)
            options = dict(bar_format=self._bar_prefix + _STAGE_BARS.get(unit, _STAGE_BARS["step"]))
        else:
            options = dict(desc=label, unit=unit, bar_format=_BAR_FORMATS.get(unit))
        self._bar = tqdm(
            total=value(fields[3]),
            initial=value(fields[5]) if len(fields) > 5 else 0,
            dynamic_ncols=True,
            **options,
        )

    def _end(self, fields: dict[str, str]) -> None:
        self._bar.close()
        self._bar = None
        summary = _stage_summary(fields)
        if self._tree and summary:
            tqdm.write(self._pipe + self._last + summary)


def run_model(model, *, threads=None, device="auto", output_dir=None, show_output=True) -> RunResults:
    """Export and run in a fresh directory, publishing metadata only on success.

    Args:
        threads: Optional CPU thread count for this run only. A run on the GPU ignores it.
        device: ``"auto"``, ``"gpu"`` or ``"cpu"`` (``_solver``).
        model: Assembled model with a process.
        output_dir: Optional parent folder for the run.
        show_output: Show the process and the run as trees (``_RunTree``).
            False shows a progress bar for each stage, warnings and errors only.

    Returns:
        RunResults: A lightweight index of the completed run.
    """
    solver, choice, on_gpu = _solver(device)
    if on_gpu:
        if threads is not None and (type(threads) is not int or threads < 1):
            raise ValueError("threads must be a positive integer")
        env = None
    else:
        env = _thread_environment(solver, threads)
    notes = [choice] if choice else []
    if on_gpu and threads is not None:
        notes.append(f"threads={threads} applies to CPU runs; this run uses the GPU.")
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
        for note in notes:
            print(note)
        print("\n".join(tree), flush=True)
    else:
        for note in notes:
            if not note.startswith("GPU: "):
                print(note, flush=True)
    model.export(str(model_file))
    outputs, names = _prepare(model, model_file)

    def describe(name, step):
        number = stage_numbers.get(int(step)) if step and step.isdigit() else None
        return f"[{number}/{len(stage_numbers)}] {name}" if number else name

    view = _RunTree(describe, tree=show_output)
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
                    logged = view.handle(line.rstrip("\r\n"))
                    if logged is not None:
                        stream.write(logged + "\n")
                        tail.append(logged)
        except OSError as exc:
            raise RuntimeExecutionError(f"Could not run {solver}: {exc}. See {log}") from exc
        finally:
            view.close()
    elapsed = time.monotonic() - start
    if process.returncode:
        view.finish(f"Failed after {elapsed:.1f} s")
        summary = f"FemoraX failed (exit {process.returncode})"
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
    records = int(view.done.get("records", 0))
    view.finish(f"Done in {elapsed:.1f} s: {_count(records, 'record')} in {root}")
    return result

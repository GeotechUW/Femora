"""Local hardware and FemoraX execution diagnostics."""

import os
import platform
import re
import subprocess

from .io.run_model import _executable, _gpu_choice
from .runtime import RuntimeSetupError


def _query(*command):
    try:
        return subprocess.check_output(
            command, text=True, errors="replace", stderr=subprocess.DEVNULL, timeout=4
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _physical_cores():
    if platform.system() == "Darwin":
        return _query("sysctl", "-n", "hw.physicalcpu") or "unknown"
    if platform.system() == "Linux":
        rows = _query("lscpu", "-p=SOCKET,CORE").splitlines()
        return len({row for row in rows if re.fullmatch(r"\d+,\d+", row)}) or "unknown"
    if platform.system() == "Windows":
        return _query("powershell.exe", "-NoProfile", "-Command",
                      "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum") or "unknown"
    return "unknown"


def _solver_summary(output: str, details: bool = False, card: str | None = None) -> str:
    """Summarize the solver's configuration from the output of its ``info`` command.

    The summary names where an analysis runs: the CPU with its thread count, or
    the GPU. It also gives the thread pinning, and on Windows how the thread
    count is chosen, since both can be changed by the user. With ``details``,
    it adds how the solver was built: its CPU and GPU backends, MPI support and
    the backend and process count of a run.

    Args:
        output: Text printed by the solver's ``info`` command.
        details: Whether to add how the solver was built.
        card: Name of the NVIDIA card the GPU program runs on, shown on the
            ``Runs on`` line, or None when it is not known.

    Returns:
        str: The solver section of the report, or one line saying the output
            was not recognized.
    """
    version = re.search(r"^FemoraX (\S+)", output, re.M)
    spaces = re.search(r"^execution spaces: (.+)$", output, re.M)
    current = re.search(r"^default space: (\S+) \(concurrency (\d+)", output, re.M)
    if not (version and spaces and current):
        return "FemoraX returned an unrecognized configuration. Check the solver version."

    backend, count = current.groups()
    enabled = spaces[1].split()
    gpu = [name for name in enabled if name.lower() in {"cuda", "hip", "sycl"}]
    mpi = re.search(r"^MPI: (enabled|disabled)$", output, re.M)
    pinning = re.search(r"^thread pinning: ([^(\n]+?)(?: \(.*\))?$", output, re.M)
    # OpenMP on Linux and macOS; Kokkos' Threads backend on Windows.
    threads = re.search(r"^threads: \d+ \((.+)\)$", output, re.M)
    cpu = "Serial only" if "Serial" in enabled else "No CPU backend"
    if "OpenMP" in enabled:
        cpu = "OpenMP enabled"
    elif "Threads" in enabled:
        cpu = "Threads enabled"
    if backend in ("Serial", "OpenMP", "Threads"):
        runs_on = f"CPU · {count} thread{'s' if count != '1' else ''}"
    else:
        runs_on = f"GPU · {card}" if card else "GPU"
    if details:
        runs_on += f" ({backend}) · 1 process"
    lines = [f"FemoraX {version[1]}", f"  Runs on        {runs_on}"]
    if pinning:
        lines.append(f"  Thread pinning {pinning[1]}")
    if threads:
        lines.append(f"  Thread count   {threads[1]}")
    if details:
        lines += [
            f"  CPU threads    {cpu}",
            f"  GPU backend    {', '.join(gpu) or 'None in this build'}",
            f"  MPI support    {mpi[1] if mpi else 'unknown'}",
        ]
    return "\n".join(lines)


def info(details: bool = False) -> None:
    """Print this computer's hardware and where Femora's solver runs analyses.

    The first section gives the CPU cores and any NVIDIA GPU. The second asks
    the installed solver, without building or running a model, and gives where
    analyses run: the CPU with its thread count, or the GPU and its card. It
    also gives the thread pinning, and why the GPU is not used when the GPU
    solver is installed (``femora[cuda]``) but cannot run on this computer.
    Hardware counts describe the computer and may exceed a job's CPU
    allocation.

    Args:
        details: Whether to add how the solver was built: its CPU and GPU
            backends, MPI support, and the GPU program chosen for the card.

    Returns:
        None. The report is printed to standard output.

    Example:
        ```python
        import femora as fm

        fm.info()
        fm.info(details=True)
        ```
    """
    system = platform.system()
    print(f"Femora · {'macOS' if system == 'Darwin' else system} {platform.machine()}")
    print(f"  Physical cores {_physical_cores()}")
    print(f"  Logical CPUs   {os.cpu_count() or 'unknown'}")
    if system == "Darwin" and platform.machine() == "arm64":
        print("  Apple GPU      Unsupported by FemoraX")
    else:
        devices = _query("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
        print(f"  NVIDIA GPU     {', '.join(devices.splitlines()) or 'Not detected or driver query unavailable'}")
    print()
    gpu = None if os.environ.get("FEMORA_FEMORAX") else _gpu_choice()
    try:
        solver = gpu.program if gpu is not None and gpu.program else _executable()
        result = subprocess.run(
            [str(solver), "info"], capture_output=True, text=True, errors="replace",
            timeout=15, check=True,
        )
    except RuntimeSetupError as error:
        print(f"FemoraX unavailable. {error}")
    except subprocess.TimeoutExpired:
        print("FemoraX did not respond within 15 seconds.")
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or error.stdout or "").strip().splitlines()
        print(f"FemoraX failed to start (exit {error.returncode}).")
        if detail:
            print(detail[-1])
    except OSError as error:
        print(f"FemoraX could not start. {error}")
    else:
        card = gpu.card.name if gpu is not None and gpu.program and gpu.card else None
        print(_solver_summary(result.stdout, details=details, card=card))
    if gpu is None:
        return
    if not gpu.program:
        print(f"  GPU            not used: {gpu.reason}")
    elif details:
        print(f"  GPU solver     {gpu.describe()}")
    elif gpu.ptx:
        print("  First run      the driver prepares the solver for this card, "
              "which can take several minutes")

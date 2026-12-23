"""Check the public hardware report without requiring a solver installation."""

import io
import os
import subprocess
import unittest
from types import SimpleNamespace
from contextlib import redirect_stdout
from unittest.mock import patch

import femora as fm
from femora._info import _solver_summary
from femora.runtime import RuntimeSetupError


class InfoTests(unittest.TestCase):
    def test_serial_legacy(self):
        output = "FemoraX 1\nexecution spaces: Serial\ndefault space: Serial (concurrency 1, SIMD width 1)"
        self.assertIn("Runs on        CPU · 1 thread", _solver_summary(output))
        report = _solver_summary(output, details=True)
        self.assertIn("Runs on        CPU · 1 thread (Serial) · 1 process", report)
        self.assertIn("MPI support    unknown", report)

    def test_openmp(self):
        output = (
            "FemoraX 1\nexecution spaces: Serial OpenMP\n"
            "default space: OpenMP (concurrency 4, SIMD width 1)\nMPI: disabled"
        )
        report = _solver_summary(output)
        self.assertEqual(report, "FemoraX 1\n  Runs on        CPU · 4 threads")
        report = _solver_summary(output, details=True)
        self.assertIn("Runs on        CPU · 4 threads (OpenMP) · 1 process", report)
        self.assertIn("CPU threads    OpenMP enabled", report)
        self.assertIn("GPU backend    None in this build", report)
        self.assertIn("MPI support    disabled", report)

    def test_thread_pinning(self):
        output = (
            "FemoraX 1\nexecution spaces: Serial OpenMP\n"
            "default space: OpenMP (concurrency 4, SIMD width 1)\nMPI: disabled\n"
        )
        report = _solver_summary(
            output + "thread pinning: off (for the best speed on large servers: "
            "OMP_PROC_BIND=spread OMP_PLACES=threads)"
        )
        self.assertIn("  Thread pinning off", report.splitlines())
        report = _solver_summary(output + "thread pinning: spread, places threads")
        self.assertIn("  Thread pinning spread, places threads", report.splitlines())
        self.assertNotIn("Thread pinning", _solver_summary(output))

    def test_windows_threads(self):
        output = (
            "FemoraX 1\nexecution spaces: Serial Threads\n"
            "default space: Threads (concurrency 4, SIMD width 1)\nMPI: disabled\n"
            "threads: 4 (every physical core; OMP_NUM_THREADS sets the count)"
        )
        report = _solver_summary(output)
        self.assertIn("Runs on        CPU · 4 threads\n", report)
        self.assertIn("Thread count   every physical core; OMP_NUM_THREADS sets the count", report)
        self.assertNotIn("CPU threads", report)
        report = _solver_summary(output, details=True)
        self.assertIn("CPU threads    Threads enabled", report)
        self.assertIn("4 threads (Threads)", report)

    def test_cuda(self):
        output = (
            "FemoraX 1\nexecution spaces: OpenMP Cuda\n"
            "default space: Cuda (concurrency 65536, SIMD width 1)\nMPI: enabled"
        )
        report = _solver_summary(output)
        self.assertEqual(report, "FemoraX 1\n  Runs on        GPU")
        self.assertEqual(_solver_summary(output, card="NVIDIA H200"), "FemoraX 1\n  Runs on        GPU · NVIDIA H200")
        report = _solver_summary(output, details=True, card="NVIDIA H200")
        self.assertIn("Runs on        GPU · NVIDIA H200 (Cuda) · 1 process", report)
        self.assertIn("GPU backend    Cuda", report)
        self.assertIn("MPI support    enabled", report)
        self.assertNotIn("65536", report)

    def test_unknown_output(self):
        self.assertIn("unrecognized", _solver_summary("unexpected"))

    @patch("femora._info._query", return_value="")
    def test_missing_solver(self, query):
        with patch("femora._info._executable", side_effect=RuntimeSetupError("missing")):
            with redirect_stdout(io.StringIO()) as out:
                fm.info()
        self.assertIn("Logical CPUs", out.getvalue())
        self.assertIn("FemoraX unavailable", out.getvalue())

    @patch("femora._info._query", return_value="")
    def test_timeout(self, query):
        with patch("femora._info._executable", return_value="solver"):
            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("solver", 15)):
                with redirect_stdout(io.StringIO()) as out:
                    fm.info()
        self.assertIn("did not respond", out.getvalue())

    @staticmethod
    def _gpu_report(ptx=False, details=False):
        choice = SimpleNamespace(program="gpu-program", card=SimpleNamespace(name="NVIDIA L4"), ptx=ptx,
                                 describe=lambda: "NVIDIA L4 (compute capability 8.9): the program for 8.0")
        report = subprocess.CompletedProcess(
            ["gpu-program", "info"], 0,
            "FemoraX 0.3.0\nexecution spaces: Serial Cuda\n"
            "default space: Cuda (concurrency 1, SIMD width 32)\nMPI: disabled\n", "")
        with patch.dict(os.environ), patch("femora._info._gpu_choice", return_value=choice), \
                patch("femora._info._executable", side_effect=AssertionError("the CPU solver")), \
                patch("subprocess.run", return_value=report) as run:
            os.environ.pop("FEMORA_FEMORAX", None)
            with redirect_stdout(io.StringIO()) as out:
                fm.info(details=details)
        return run.call_args[0][0], out.getvalue()

    @patch("femora._info._query", return_value="")
    def test_gpu_solver(self, query):
        command, out = self._gpu_report()
        self.assertEqual(command, ["gpu-program", "info"])
        self.assertIn("Runs on        GPU · NVIDIA L4\n", out)
        self.assertNotIn("GPU solver", out)
        self.assertNotIn("First run", out)
        command, out = self._gpu_report(details=True)
        self.assertIn("Runs on        GPU · NVIDIA L4 (Cuda) · 1 process", out)
        self.assertIn("GPU solver     NVIDIA L4 (compute capability 8.9): the program for 8.0", out)

    @patch("femora._info._query", return_value="")
    def test_gpu_solver_first_run(self, query):
        command, out = self._gpu_report(ptx=True)
        self.assertIn("First run      the driver prepares the solver for this card", out)

    @patch("femora._info._query", return_value="")
    def test_gpu_solver_not_used(self, query):
        choice = SimpleNamespace(program=None, reason="no NVIDIA driver found (nvidia-smi is not on the PATH)")
        with patch.dict(os.environ), patch("femora._info._gpu_choice", return_value=choice), \
                patch("femora._info._executable", side_effect=RuntimeSetupError("missing")):
            os.environ.pop("FEMORA_FEMORAX", None)
            with redirect_stdout(io.StringIO()) as out:
                fm.info()
        self.assertIn("GPU            not used: no NVIDIA driver found", out.getvalue())

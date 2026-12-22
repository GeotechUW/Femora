"""Local execution and bounded access to recorder data."""

import json
import shutil
import sys
from pathlib import Path

import h5py
import numpy as np
import pytest

import femora as fm
from femora.io.run_model import _executable
from femora.runtime import RuntimeExecutionError, RuntimeSetupError


def cantilever(tmp_path):
    model = fm.Model(model_path=str(tmp_path))
    section = model.section.beam.elastic(
        user_name="section", E=200e9, A=0.04, Iz=1.333333333e-4, Iy=1.333333333e-4,
        G=76.923e9, J=2.25e-4,
    )
    axes = model.transformation.transformation3d(
        transf_type="Linear", vecxz_x=0.0, vecxz_y=0.0, vecxz_z=1.0,
    )
    beam = model.element.beam.disp(ndof=6, section=section, transformation=axes, numIntgrPts=2)
    model.meshpart.line.single_line(
        user_name="beam", element=beam, x0=0., y0=0., z0=0., x1=4., y1=0., z1=0., number_of_lines=4,
    )
    model.assembler.create_section(["beam"], num_partitions=0, merge_points=True)
    model.assembler.assemble(merge_points=True, progress_callback=lambda *_: None)
    model.constraint.sp.fix_x(xCoordinate=0., dofs=[1]*6, tol=1e-9)
    tip = model.mask.nodes.near_point(point=(4., 0., 0.), radius=1e-9)
    load = model.pattern.plain(time_series=model.time_series.linear(factor=1.))
    load.add_load.node(node_mask=tip, values=[0., 0., -1000., 0., 0., 0.])
    model.process.add_step(load)
    return model


@pytest.fixture
def solver():
    try:
        return _executable()
    except RuntimeSetupError as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("count", [0, 1, 2])
def test_real_run(tmp_path, solver, count):
    model = cantilever(tmp_path)
    model.set_results_folder("records")
    beam = model.recorder.vtkhdf(file_base_name="beam.vtkhdf", resp_types=["disp"])
    station = model.recorder.vtkhdf(name="tip", resp_types=["disp"], nodes=[5], delta_t=0.2)
    for recorder in (beam, station)[:count]:
        model.process.add_step(recorder)
    model.process.add_step(model.analysis.static(steps=10))
    run = model.run()
    assert run.model_file.is_file() and run.log_file.is_file()
    assert run.output_dir.parent == tmp_path.resolve()
    assert run.elapsed_time > 0 and run.solver == "FemoraX"
    assert len(run) == count
    assert str(tmp_path) not in run.manifest.read_text()
    assert model.get_results_folder() == "records"
    if count != 1:
        with pytest.raises(ValueError):
            run.open()
    if count:
        assert run[beam] is run["beam"]
        with run[beam].open() as response:
            assert response.number_of_steps == 10
            tip = response.nearest_point((4., 0., 0.))
            uz = response.point_history("displacement", tip, "z")
            np.testing.assert_allclose(uz, -8.000000002e-4 * response.times, rtol=1e-9)
            assert response.readers[0]._mesh is None
    if count == 1:
        assert run.single is run[beam]
        with run.open() as data:
            assert data.number_of_steps == 10
        with pytest.raises(KeyError):
            run[station]
    if count == 2:
        with run[station].open() as data:
            assert data.number_of_steps < 10
            assert data.readers[0].number_of_points == 1
        second = model.run()
        assert second.output_dir != run.output_dir
        moved = tmp_path / "moved"
        shutil.move(run.output_dir, moved)
        with fm.results.load(moved)["tip"].open() as data:
            assert data.point_history("displacement", node_tag=5, component="z")[-1] < 0


def test_external_manifest_is_lazy(tmp_path):
    data = dict(version=1, solver="external", status="completed", model_file="input",
                log_file="log", elapsed_time=0, recorders={
                    "domain": dict(format="visit", path="domain.visit"),
                    "parts": dict(format="custom", paths=["a", "b"]),
                })
    file = tmp_path / "results.json"
    file.write_text(json.dumps(data))
    run = fm.results.load(file)
    assert run["domain"].path == tmp_path / "domain.visit"
    assert len(run["parts"].paths) == 2
    with pytest.raises(FileNotFoundError):
        run["domain"].open()
    run["domain"].path.touch()
    with pytest.raises(fm.results.ResultFormatError):
        run["domain"].open()
    data["version"] = 2
    file.write_text(json.dumps(data))
    with pytest.raises(fm.results.ResultFormatError):
        fm.results.load(file)


def test_sparse_large_output(tmp_path):
    # The logical frame exceeds 2^31 rows. HDF5 only allocates written chunks.
    n = 2**31 + 7
    path = tmp_path / "sparse.vtkhdf"
    with h5py.File(path, "w") as f:
        v = f.create_group("VTKHDF")
        v.create_dataset("Points", shape=(n, 3), chunks=(64, 3), dtype="f8")
        v["NumberOfPoints"] = [n]
        v["Steps/Values"] = [0., 1.]
        v["Steps/PointDataOffsets/displacement"] = [0, n]
        field = v.create_dataset("PointData/displacement", shape=(2*n, 3), chunks=(64, 3), dtype="f8")
        field[-1, 2] = 42.
    with fm.results.open(path) as data:
        blocks = list(data.iter_blocks("displacement", start=n-5, chunk_size=2, component="z"))
        assert [len(a) for a in blocks] == [2, 2, 1]
        assert blocks[-1][0] == 42.
        assert data.readers[0]._mesh is None
        with pytest.raises(ValueError):
            list(data.iter_blocks("displacement", chunk_size=0))


def test_duplicate_output(tmp_path, monkeypatch):
    monkeypatch.setenv("FEMORA_FEMORAX", sys.executable)
    model = cantilever(tmp_path)
    for key in ("a", "b"):
        model.process.add_step(model.recorder.vtkhdf(name=key, file_base_name="same", resp_types=["disp"]))
    with pytest.raises(ValueError, match="Conflicting recorder"):
        model.run()


def test_failure_leaves_no_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("FEMORA_FEMORAX", sys.executable)
    with pytest.raises(RuntimeExecutionError, match="run.log"):
        cantilever(tmp_path).run()
    assert not list(tmp_path.rglob("results.json"))


def test_missing_output_never_reuses_previous_run(tmp_path, monkeypatch):
    from femora.io import run_model

    model = cantilever(tmp_path)
    model.process.add_step(model.recorder.vtkhdf(name="beam", resp_types=["disp"]))
    model.process.add_step(model.analysis.static(steps=10))
    (tmp_path / "beam0.vtkhdf").touch()
    monkeypatch.setattr(run_model, "_executable", lambda: Path(sys.executable))
    # Simulate a successful exit without writing any files.
    from subprocess import Popen

    def no_output(command, **kwargs):
        return Popen([sys.executable, "-c", "pass"], **kwargs)

    monkeypatch.setattr(run_model.subprocess, "Popen", no_output)
    with pytest.raises(RuntimeExecutionError, match="No output"):
        model.run()
    assert not list(tmp_path.rglob("results.json"))


def test_process_tree_numbers_the_analysis_stages(tmp_path):
    from femora.io.run_model import _process_tree

    model = cantilever(tmp_path)
    model.process.add_step(model.recorder.vtkhdf(name="beam", resp_types=["disp"]), "Record the beam")
    model.process.add_step(model.analysis.static(steps=10), "Push the tip")
    model.process.add_step(model.actions.load_const())
    model.process.add_step(model.analysis.dynamic(final_time=2.0), "Let it swing")
    lines, numbers = _process_tree(model)
    assert numbers == {2: 1, 4: 2}
    assert lines[0] == "Process"
    assert len(lines) == 6
    assert "[1/2] Push the tip" in lines[3] and lines[3].endswith("static, 10 load steps")
    assert "load const" in lines[4]
    assert "[2/2] Let it swing" in lines[5] and lines[5].endswith("dynamic, explicit, to 2 s")


def test_failure_shows_the_solvers_last_messages(tmp_path, monkeypatch, capsys):
    from femora.io import run_model

    model = cantilever(tmp_path)
    model.process.add_step(model.analysis.static(steps=10), "Push the tip")
    monkeypatch.setattr(run_model, "_executable", lambda: Path(sys.executable))
    commands = []
    from subprocess import Popen

    def failing_solver(command, **kwargs):
        commands.append(command)
        lines = [
            "femorax: 4 elements, 24 equations",
            "FEMORA_PROGRESS|START|Push the tip|10|step|0|000001",
            "FEMORA_PROGRESS|UPDATE|Push the tip|3|10|step",
            "model.femorax.h5: stage Push the tip: step 4 did not converge",
        ]
        script = f"print({chr(10).join(lines)!r}); raise SystemExit(4)"
        return Popen([sys.executable, "-c", script], **kwargs)

    monkeypatch.setattr(run_model.subprocess, "Popen", failing_solver)
    with pytest.raises(RuntimeExecutionError, match="exit 4") as failure:
        model.run()
    assert commands[0][-1] == "--progress"
    assert "step 4 did not converge" in str(failure.value)
    assert "FEMORA_PROGRESS" not in str(failure.value)
    shown = capsys.readouterr().out
    assert "[1/1] Push the tip" in shown
    assert "step 4 did not converge" in shown
    assert not list(tmp_path.rglob("results.json"))


def test_run_shows_the_solvers_output_as_a_tree(tmp_path, monkeypatch, capsys):
    from femora.io import run_model

    model = cantilever(tmp_path)
    model.process.add_step(model.analysis.static(steps=10), "Push the tip")
    monkeypatch.setattr(run_model, "_executable", lambda: Path(sys.executable))
    from subprocess import Popen

    def solver(command, **kwargs):
        lines = [
            "femorax: Pile interface piles: 8 points tie 2 pile nodes to 8 soil nodes",
            "femorax: warning: pile interface piles: 3 beam DOFs are fixed",
            "FEMORA_PROGRESS|MODEL|elements=4|equations=24|memory=98152|free=0|device=OpenMP|threads=2",
            "FEMORA_PROGRESS|LOG|femorax: 4 elements, 24 equations, force kernel flat (saved)",
            "FEMORA_PROGRESS|START|Push the tip|10|step|0|000001",
            "femorax: stage Push the tip: a message during the stage",
            "femorax-event|RETRY|Push the tip|1|3|0.05|0.35",
            "FEMORA_PROGRESS|UPDATE|Push the tip|3|10|step",
            "FEMORA_PROGRESS|END|Push the tip|10|10|step|method=implicit|scheme=LoadControl"
            "|algorithm=Newton|steps=10|newton=2.5|krylov=30|solver=cg|retries=1|substepped=0"
            "|seconds=0.5",
            "FEMORA_PROGRESS|LOG|femorax: stage Push the tip: LoadControl, Newton, 10 steps",
            "FEMORA_PROGRESS|DONE|seconds=0.6|records=12",
        ]
        script = f"print({chr(10).join(lines)!r})"
        return Popen([sys.executable, "-c", script], **kwargs)

    monkeypatch.setattr(run_model.subprocess, "Popen", solver)
    result = model.run()
    middle, last, pipe = run_model._branches()
    shown = capsys.readouterr().out.splitlines()
    start = shown.index("Run: 4 elements, 24 equations, 0.0982 MB of memory, CPU with 2 threads")
    assert shown[start + 1:start + 7] == [
        middle + "Pile interface piles: 8 points tie 2 pile nodes to 8 soil nodes",
        pipe + last + "warning: pile interface piles: 3 beam DOFs are fixed",
        middle + "[1/1] Push the tip",
        pipe + middle + "a message during the stage",
        pipe + last + "10 load steps, 2.5 Newton iterations a step, 50 ms each; 1 retry, 0 steps in substeps",
        last + f"Done in {result.elapsed_time:.1f} s: 12 records in {result.output_dir}",
    ]
    log = (result.output_dir / "run.log").read_text(encoding="utf-8")
    assert "FEMORA_PROGRESS" not in log
    assert "femorax: 4 elements, 24 equations" in log
    assert "femorax-event|RETRY" in log


@pytest.mark.parametrize("fields, summary", [
    (dict(method="explicit", scheme="ExplicitDifference", steps="1894", dt="0.000105597",
          stable="0.000117343", smallest="0.000117343", shortened="0", min_dt="0", seconds="7.88"),
     "1,894 explicit steps of 0.106 ms (stable 0.117 ms), 4.16 ms each"),
    (dict(method="explicit", scheme="ExplicitDifference", steps="1", dt="0.0001", stable="0.0002",
          smallest="0.0001", shortened="1", min_dt="0.0001", seconds="2.5"),
     "1 explicit step of 0.1 ms (stable 0.2 ms), 2.5 s each; the step was shortened 1 time as "
     "the stable step fell, to 0.1 ms"),
    (dict(method="implicit", scheme="Newmark", algorithm="Linear", steps="200", newton="1",
          krylov="12", solver="cg", retries="0", substepped="0", seconds="3"),
     "200 Newmark steps, 15 ms each"),
    (dict(method="relaxation", steps="1", pseudo_steps="15130", pieces="8", ratio="8.1e-06",
          tolerance="1e-05", seconds="34"),
     "1 load step by dynamic relaxation, 15,130 pseudo steps in 8 pieces; unbalanced force "
     "8.1e-06 of the load (tolerance 1e-05), 34 s"),
])
def test_stage_summaries(fields, summary):
    from femora.io.run_model import _stage_summary

    assert _stage_summary(fields) == summary


def test_named_external_reader_and_partition_selection(tmp_path):
    from femora.results.registry import ResultReaderRegistry

    (tmp_path / "local").touch()
    data = dict(version=1, solver="external", status="completed", model_file="input",
                log_file="log", elapsed_time=0, recorders={
                    "stations": dict(format="test_reader", paths=["absent", "local"]),
                })
    (tmp_path / "results.json").write_text(json.dumps(data))
    run = fm.results.load(tmp_path)
    registry = ResultReaderRegistry()

    class ExternalReader:
        def __init__(self, path):
            self.path = path

        def close(self):
            pass

    registry.register("test_reader", ExternalReader)
    with run.open(partition=1, registry=registry) as data:
        assert data.paths == (tmp_path / "local",)


def test_tag_history_and_cell_blocks(tmp_path):
    path = tmp_path / "sample.vtkhdf"
    with h5py.File(path, "w") as f:
        root = f.create_group("VTKHDF")
        root["Points"] = np.zeros((2, 3))
        root["NumberOfPoints"] = [2]
        root["NumberOfCells"] = [2]
        root["Steps/Values"] = [0., 1.]
        root["Steps/PointDataOffsets/nodeTags"] = [0, 0]
        root["Steps/PointDataOffsets/displacement"] = [0, 2]
        root["Steps/CellDataOffsets/stress3D6"] = [0, 2]
        root["PointData/nodeTags"] = [123, 2**40]
        root["PointData/displacement"] = np.arange(12).reshape(4, 3)
        root["CellData/stress3D6"] = np.arange(24).reshape(4, 6)
    with fm.results.open(path) as result:
        assert list(result.point_history("displacement", node_tag=2**40, component="z")) == [5, 11]
        blocks = result.iter_blocks("stress3D6", location="cell", chunk_size=1, component=5)
        assert np.concatenate(list(blocks)).tolist() == [17, 23]
        with pytest.raises(KeyError):
            result.point_history("displacement", node_tag=456)


class _GpuChoice:
    """A stand-in for the GPU solver's choice (femorax_cuda.Selection)."""

    def __init__(self, program=None, reason=None):
        self.program = program
        self.reason = reason

    def describe(self):
        return "NVIDIA L4 (compute capability 8.9): the program for 8.0" if self.program else self.reason


def _gpu_solver(monkeypatch, choice):
    """Install a stand-in GPU solver whose select() returns choice (None: not installed)."""
    import types

    if choice is None:
        monkeypatch.setitem(sys.modules, "femorax_cuda", None)  # import raises ImportError
        return
    module = types.ModuleType("femorax_cuda")
    module.Selection = _GpuChoice
    module.select = lambda: choice
    monkeypatch.setitem(sys.modules, "femorax_cuda", module)


def test_solver_without_the_gpu_solver(monkeypatch):
    from femora.io import run_model

    monkeypatch.delenv("FEMORA_FEMORAX", raising=False)
    monkeypatch.setattr(run_model, "_executable", lambda: Path("cpu-solver"))
    _gpu_solver(monkeypatch, None)
    assert run_model._gpu_choice() is None
    assert run_model._solver() == (Path("cpu-solver"), None, False)
    with pytest.raises(RuntimeSetupError, match=r'femora\[cuda\]'):
        run_model._solver("gpu")
    with pytest.raises(ValueError, match="device"):
        run_model._solver("cuda")


def test_solver_uses_the_gpu_program_for_the_card(monkeypatch, tmp_path):
    from femora.io import run_model

    monkeypatch.delenv("FEMORA_FEMORAX", raising=False)
    monkeypatch.setattr(run_model, "_executable", lambda: Path("cpu-solver"))
    program = tmp_path / "sm_80" / "femorax"
    _gpu_solver(monkeypatch, _GpuChoice(program=str(program)))
    path, note, on_gpu = run_model._solver()
    assert (path, on_gpu) == (program, True)
    assert note == "GPU: NVIDIA L4 (compute capability 8.9): the program for 8.0"
    assert run_model._solver("gpu")[0] == program
    assert run_model._solver("cpu") == (Path("cpu-solver"), None, False)
    monkeypatch.setenv("FEMORA_FEMORAX", sys.executable)  # an explicit solver (_executable's) wins
    assert run_model._solver() == (Path("cpu-solver"), None, False)


def test_solver_falls_back_to_the_cpu_and_says_why(monkeypatch):
    from femora.io import run_model

    monkeypatch.delenv("FEMORA_FEMORAX", raising=False)
    monkeypatch.setattr(run_model, "_executable", lambda: Path("cpu-solver"))
    _gpu_solver(monkeypatch, _GpuChoice(reason="no NVIDIA driver found (nvidia-smi is not on the PATH)"))
    path, note, on_gpu = run_model._solver()
    assert (path, on_gpu) == (Path("cpu-solver"), False)
    assert note == ("GPU solver not used: no NVIDIA driver found (nvidia-smi is not on the PATH). "
                    "Running on the CPU.")
    with pytest.raises(RuntimeSetupError, match="cannot run here: no NVIDIA driver"):
        run_model._solver("gpu")


def test_run_on_the_gpu(tmp_path, monkeypatch, capsys):
    from femora.io import run_model

    model = cantilever(tmp_path)
    model.process.add_step(model.analysis.static(steps=10), "Push the tip")
    monkeypatch.delenv("FEMORA_FEMORAX", raising=False)
    monkeypatch.setattr(run_model, "_executable", lambda: pytest.fail("the CPU solver was asked for"))
    _gpu_solver(monkeypatch, _GpuChoice(program=sys.executable))
    calls = []
    from subprocess import Popen

    def solver(command, **kwargs):
        calls.append((command, kwargs["env"]))
        lines = [
            "FEMORA_PROGRESS|MODEL|elements=4|equations=24|memory=98152|free=0|device=Cuda|threads=1",
            "FEMORA_PROGRESS|DONE|seconds=0.1|records=0",
        ]
        return Popen([sys.executable, "-c", f"print({chr(10).join(lines)!r})"], **kwargs)

    monkeypatch.setattr(run_model.subprocess, "Popen", solver)
    model.run(threads=4)  # the thread count does not apply on the GPU: no CPU check, no error
    shown = capsys.readouterr().out.splitlines()
    assert calls[0][0][0] == sys.executable and calls[0][1] is None
    assert "GPU: NVIDIA L4 (compute capability 8.9): the program for 8.0" in shown
    assert "threads=4 applies to CPU runs; this run uses the GPU." in shown
    assert "Run: 4 elements, 24 equations, 0.0982 MB of memory, GPU" in shown

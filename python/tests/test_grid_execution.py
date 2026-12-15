"""Independent analytical controls for measured grids, checkpoints and MCP recovery."""
import asyncio
import json
from pathlib import Path
import shutil

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError
from xpplab.studies import _save_grid, read_grid, run_grid


LOGISTIC = """par r=1,cap=2
x'=r*x*(1-x/cap)
init x=.5
@ total=4,dt=.03125,meth=rungekutta
done
"""
RATE = ("r", 1, -.5, 5)
START = ("X", .125, 1.5, 3)
LINE = "par k=0\nx'=k\n@ total=2,dt=.125,bound=3\ndone\n"


def logistic(tmp_path, **kwargs):
    return run_grid(LOGISTIC, RATE, START, "X", measure="final", workdir=tmp_path, **kwargs)


def test_progress_recovery_and_exact_replay_after_moving_only_json(tmp_path, monkeypatch):
    baseline = logistic(tmp_path)
    rates = np.linspace(*RATE[1:])
    initial = np.linspace(*START[1:])[:, None]
    exact = 2 / (1 + (2 / initial - 1) * np.exp(-4 * rates))
    # RK4 with h <= 1/32, followed by XPPAUT's binary32 observation storage.
    np.testing.assert_allclose(baseline.values, exact, atol=2e-7, rtol=0)
    progress = []
    source = tmp_path / "logistic.ode"
    data = b"# \xe9\r\n" + LOGISTIC.encode().replace(b"\n", b"\r\n")
    source.write_bytes(data)
    study = run_grid(source, RATE, START, "X", measure="final", workdir=tmp_path,
                     progress=progress.append, cancelled=lambda: len(progress) == 7, checkpoint_every=2)
    assert study.stop == "cancelled" and study.completed == 7 and not study.complete
    assert np.count_nonzero(study.status == "unrun") == 8
    for i, event in enumerate(progress):
        assert (event.index, event.total, event.row, event.column) == (i + 1, 15, i // 5, i % 5)
        assert (event.x, event.y) == (rates[i % 5], initial[i // 5, 0])
        assert event.path == study.path and event.value == study.values.flat[i]
        assert event.status == "measured"
    assert study.source == data and study.replay().compare(study)["same_results"]
    source.unlink()
    copied = tmp_path / "relocated.json"
    shutil.copyfile(study.path, copied)
    moved = read_grid(copied)
    before = copied.read_bytes()
    actual_runs = []
    original = xs.Model.run

    def counted(self, **kw):
        actual_runs.append((self.get("r"), self.get("x")))
        return original(self, **kw)

    monkeypatch.setattr(xs.Model, "run", counted)
    more = moved.resume(progress=progress.append, max_trials=3)
    assert more.stop == "budget" and more.completed == 10 and more.path != moved.path
    assert copied.read_bytes() == before and more.source == moved.source
    complete = more.resume(progress=progress.append)
    assert complete.complete and complete.completed == 15
    assert [event.index for event in progress] == list(range(1, 16))
    assert actual_runs == [(event.x, event.y) for event in progress[7:]]
    np.testing.assert_array_equal(complete.values, baseline.values)
    comparison = complete.compare(baseline)
    assert comparison["same_results"] and not comparison["same_source"]
    assert comparison["changed_software"] == [] and comparison["changed_settings"] == []
    assert complete.replay().compare(complete)["same_results"]


def test_numpy_inputs_produce_executable_standalone_python(tmp_path):
    session = Session(workdir=tmp_path)
    try:
        result = session.sweep_grid(LOGISTIC, "r", np.float64(1), np.float32(-.5),
                                    "X", np.float64(.125), np.float64(1.5), "X",
                                    steps=np.int64(5), steps2=np.int32(3), transient=np.float32(.5),
                                    values={"total": np.float64(4), "nout": np.int64(1)},
                                    max_trials=np.int32(3), checkpoint_every=np.int64(1), workers=np.int32(1))
        ns = {}
        exec(result["python"], ns)
        try:
            np.testing.assert_array_equal(ns["measurements"], read_grid(result["study"]).values.flat[:3])
        finally:
            ns["m"].close()
        resume = session.grid_study(result["study"], "resume", max_trials=np.int64(2))
        ns = {}
        exec(resume["python"], ns)
        assert ns["study"].completed == 5
    finally:
        session.close()


OSCILLATOR = "par r=1\nx'=y\ny'=-r*r*x\ninit x=.5,y=0\n@ total=2,dt=.03125\ndone\n"


def test_symplectic_pairs_converge_and_replay_at_each_step(tmp_path):
    target = np.array([[.5], [1.]]) * np.cos(2 * np.linspace(.5, 1.5, 4))
    errors = []
    for dt in (.125, .0625):
        study = run_grid(OSCILLATOR, ("r", .5, 1.5, 4), ("X", .5, 1., 2), "X", measure="final",
                         values={"meth": "ymp", "dt": dt}, workdir=tmp_path)
        assert study.complete and study.replay().compare(study)["same_results"]
        errors.append(np.max(np.abs(study.values - target)))
    assert errors[1] < errors[0] / 6
    assert errors[1] < 1e-5


def test_engine_method_refusal_propagates_through_recovery(tmp_path, monkeypatch):
    from xpplab import _engine
    call = _engine.Engine.call

    def refuse(engine, operation, *args, **kwargs):
        if operation == "xppe_run":
            raise xs.EngineError("Symplectic method refused by engine", _engine.ERR_RANGE)
        return call(engine, operation, *args, **kwargs)

    monkeypatch.setattr(_engine.Engine, "call", refuse)
    with pytest.raises(ToolError, match="method refused"):
        run_grid(OSCILLATOR, ("r", .5, 1.5, 4), ("X", .5, 1., 2), "X",
                 values={"meth": "ymp"}, workdir=tmp_path)
    path, = tmp_path.glob("*-sweep_grid-*.json")
    stopped = read_grid(path)
    assert not stopped.complete and stopped.completed == 0
    assert np.all(stopped.status == "unrun")
    with pytest.raises(xs.EngineError, match="method refused"):
        stopped.resume()
    session = Session(workdir=tmp_path)
    try:
        with pytest.raises(ToolError, match="method refused"):
            session.grid_study(str(path), "resume")
    finally:
        session.close()


def test_map_matches_exact_five_iterates_after_resume(tmp_path):
    source = "par r=1\nx(t+1)=r*x\ninit x=.5\n@ total=5,meth=discrete\ndone\n"
    part = run_grid(source, ("r", .5, 1.5, 3), ("X", .5, 1, 2), "X", measure="final",
                    max_trials=2, workdir=tmp_path)
    full = part.resume()
    exact = np.array([[.5], [1.]]) * np.array([.5, 1., 1.5]) ** 5
    np.testing.assert_array_equal(full.values, exact)
    assert all(d["output_coordinate"] == "iteration" and d["samples"] == 6
               for d in full.record["diagnostics"])
    assert full.compare(full.replay())["same_results"]


def test_final_uses_actual_stored_time_when_output_stride_overshoots(tmp_path):
    study = run_grid(LINE, ("k", .5, 1.5, 3), ("X", .25, .5, 2), "X", measure="final",
                     values={"total": 1., "nout": 3}, workdir=tmp_path)
    # Three output intervals at 3 * dt = 3/8 reach 9/8, not 1.
    observed = np.array([[.25], [.5]]) + np.array([.5, 1., 1.5]) * (9 / 8)
    np.testing.assert_array_equal(study.values, observed)
    for diagnostics in study.record["diagnostics"]:
        assert diagnostics["requested_end_time"] == 1
        assert diagnostics["last_sample_time"] == diagnostics["solver_time"] == 9 / 8
    assert study.compare(study.replay())["same_results"]


def test_checkpoint_survives_callback_failure_and_preserves_partial_prefix(tmp_path):
    events = []
    def interrupt(event):
        events.append(event)
        if event.index == 2:
            checkpoint = read_grid(event.path)
            assert checkpoint.stop == "checkpoint" and checkpoint.completed == 2
        if event.index == 3:
            raise RuntimeError("interrupted callback")

    with pytest.raises(RuntimeError, match="interrupted callback"):
        logistic(tmp_path, progress=interrupt, checkpoint_every=2)
    interrupted = read_grid(events[-1].path)
    assert interrupted.stop == "checkpoint" and interrupted.completed == 3
    assert interrupted.resume().compare(logistic(tmp_path))["same_results"]


def test_interrupt_between_trials_keeps_exactly_the_accepted_prefix(tmp_path):
    events = []

    def interrupted():
        if len(events) == 3:
            raise KeyboardInterrupt
        return False

    with pytest.raises(KeyboardInterrupt):
        logistic(tmp_path, progress=events.append, cancelled=interrupted)
    study = read_grid(events[-1].path)
    assert study.stop == "checkpoint" and study.completed == 3
    assert study.resume().compare(logistic(tmp_path))["same_results"]


def test_progress_can_read_every_published_result(tmp_path):
    def assert_visible(event):
        checkpoint = read_grid(event.path)
        assert checkpoint.completed == event.index
        assert checkpoint.complete == (event.index == event.total)
        assert checkpoint.status[event.row, event.column] == event.status
    assert logistic(tmp_path, progress=assert_visible, checkpoint_every=1).complete


def test_cancel_before_first_trial_can_resume_and_replay(tmp_path):
    stopped = logistic(tmp_path, progress=lambda _: pytest.fail("unexpected trial"), cancelled=lambda: True)
    assert stopped.stop == "cancelled" and not stopped.completed and np.all(stopped.status == "unrun")
    assert stopped.replay().compare(stopped)["same_results"]
    assert stopped.resume().complete


def test_period_failure_after_resume_cannot_be_treated_as_an_endpoint(tmp_path):
    events = []
    paused = run_grid(LINE, ("k", 0, 2, 3), ("X", 0, 2, 2), "X", measure="period",
                      workdir=tmp_path, progress=events.append, max_trials=1)
    with pytest.warns(RuntimeWarning, match="bounds"):
        failed = paused.resume(progress=events.append)
    assert [e.status for e in events] == ["unresolved", "unresolved", "failed"]
    assert [e.index for e in events] == [1, 2, 3]
    assert failed.status.tolist() == [["unresolved", "unresolved", "failed"], ["unrun"] * 3]
    assert np.isnan(failed.values).all() and failed.completed == 2
    error = failed.record["failed_trial"]
    assert error["values"] == {"k": 2, "X": 0} and error["index"] == 3
    assert error["message"].startswith("Sweep trial 3 ") and "after 2 measured" in error["message"]
    assert error["diagnostics"]["status"] == "bound"
    assert error["diagnostics"]["solver_time"] < error["diagnostics"]["requested_end_time"]
    with pytest.warns(RuntimeWarning, match="bounds"):
        repeat = failed.replay()
    assert repeat.compare(failed)["same_results"]
    with pytest.raises(ValueError, match="failed trial"):
        failed.resume()
    # The earlier /1 format stored no whole-record digest or explicit stop.
    original = read_grid(failed.path).record
    del original["record_sha256"], original["stop"], original["settings"]["engine_sha256"]
    del original["execution"]
    failed.path.write_text(json.dumps(original))
    old = read_grid(failed.path)
    with pytest.warns(RuntimeWarning, match="bounds"):
        assert old.compare(old.replay())["same_results"]


def test_refuse_changed_binary_inputs_and_numerical_replay(tmp_path):
    study = logistic(tmp_path, max_trials=4)
    changed = read_grid(study.path).record
    changed["settings"]["engine_sha256"] = "0" * 64
    _save_grid(study.path, changed)
    with pytest.raises(ValueError, match="changed since"):
        study.resume()
    with pytest.raises(ValueError, match="same engine"):
        read_grid(study.path).resume()
    changed = study.record
    changed["settings"]["options"]["DT"] /= 2
    _save_grid(study.path, changed)
    with pytest.raises(ValueError, match="options differ"):
        read_grid(study.path).resume()
    changed["settings"]["options"]["DT"] *= 2
    changed["values"][0] += .125
    _save_grid(study.path, changed)
    with pytest.raises(ValueError, match="replay differs"):
        read_grid(study.path).replay()


@pytest.mark.parametrize("line", ["x'=r+ran(1)", "x'=r+normal(0,1)", "x'=r\nglobal 1 x-.5 {r=r+1}"])
def test_stateful_models_keep_sequential_results_only(tmp_path, line):
    source = f"par r=1\n{line}\n@ total=.25,dt=.125\ndone\n"
    partial = run_grid(source, RATE, START, "X", workdir=tmp_path, max_trials=2)
    assert partial.completed == 2
    for operation in (partial.replay, partial.resume):
        with pytest.raises(ValueError, match="independent trials"):
            operation()


@pytest.mark.parametrize("dependency", ["#include helpers.inc", "table f curve.dat",
                                        "wiener noise", "x(0)=sin(t)", "global 1 x-1 {r=r+1}"])
def test_unsupported_dependencies_are_rejected_before_loading_model(tmp_path, monkeypatch, dependency):
    import hashlib
    study = logistic(tmp_path, max_trials=1)
    changed = study.record
    changed["source_latin1"] = dependency + "\n" + changed["source_latin1"]
    changed["source_sha256"] = hashlib.sha256(changed["source_latin1"].encode("latin-1")).hexdigest()
    _save_grid(study.path, changed)
    monkeypatch.setattr(xs.Model, "_from_source_bytes", lambda *a, **k: pytest.fail("model opened"))
    with pytest.raises(ValueError, match="independent trials"):
        read_grid(study.path).resume()


@pytest.mark.parametrize("name", ["hopf", "HOPF"])
def test_named_set_numeric_and_method_overrides_round_trip(tmp_path, name):
    study = run_grid("lecar.ode", ("iapp", .2, 0., 3), ("V", -.2, -.1, 2), "cur",
                     parameter_set=name, values={"total": 1., "dt": .125, "meth": "euler"},
                     measure="min", max_trials=2, workdir=tmp_path)
    completed = study.resume()
    expected = np.tile(np.linspace(.2, 0., 3).astype(np.float32), (2, 1))
    np.testing.assert_array_equal(completed.values, expected)
    assert completed.record["settings"]["parameter_set"] == name
    assert completed.compare(completed.replay())["same_results"]


@pytest.mark.parametrize("kw", [{"max_trials": 0}, {"max_trials": False}, {"max_trials": 401},
                                {"checkpoint_every": -1}, {"progress": []}, {"cancelled": True}])
def test_control_validation_precedes_integration(tmp_path, kw, monkeypatch):
    monkeypatch.setattr(xs.Model, "run", lambda *a, **k: pytest.fail("invalid grid ran"))
    with pytest.raises(ToolError, match=next(iter(kw))):
        logistic(tmp_path, **kw)


@pytest.mark.parametrize("kw", [{"transient": False}, {"values": {"dt": float("inf")}},
                                {"values": {"r": float("nan")}}])
def test_bad_grid_settings_do_not_reach_the_engine(tmp_path, monkeypatch, kw):
    monkeypatch.setattr(xs.Model, "run", lambda *a, **k: pytest.fail("invalid grid ran"))
    with pytest.raises(ToolError, match="finite"):
        logistic(tmp_path, **kw)


def test_session_archive_round_trip_and_checked_source_replay(tmp_path):
    session = Session(workdir=tmp_path, cwd=tmp_path)
    model = tmp_path / "population.ode"
    model.write_bytes(LOGISTIC.encode())
    try:
        initial = session.sweep_grid(str(model), "r", 1, -.5, "x", .125, 1.5, "X", steps=5,
                                     steps2=3, measure="final", max_trials=4)
        assert initial["stop"] == "budget" and initial["unrun"] == 11 and initial["runs"] == 4
        assert not initial["complete"] and "failed_trial" not in initial
        variables = {}
        exec(initial["python"], variables)
        try:
            np.testing.assert_array_equal(variables["measurements"], read_grid(initial["study"]).values.flat[:4])
        finally:
            variables["m"].close()
        model.write_bytes(LOGISTIC.replace("cap=2", "cap=3").encode())
        with pytest.raises(ValueError, match="source has changed"):
            exec(initial["python"], {})
        files = set(tmp_path.iterdir())
        inspect = session.grid_study(Path(initial["study"]).name)
        assert inspect["runs"] == 4 and inspect["stop"] == "budget"
        assert set(tmp_path.iterdir()) == files
        next_part = session.grid_study(initial["study"], "resume", max_trials=3)
        final = session.grid_study(next_part["study"], "resume")
        assert next_part["runs"] == 7 and final["runs"] == 15 and final["complete"]
        replay = session.grid_study(final["study"], "replay")
        assert replay["comparison"]["same_results"]
        assert Path(replay["csv"]).read_bytes() == Path(final["csv"]).read_bytes()
        comparison = session.grid_study(initial["study"], "compare", other=final["study"])
        assert comparison["comparison"]["changed_status"] == 11
        for result in (inspect, next_part, final, replay, comparison):
            json.dumps(result, allow_nan=False)
            scope = {}
            exec(result["python"], scope)
            assert scope["study"].completed == result["runs"]
            if "comparison" in result:
                assert scope["comparison"] == result["comparison"]
        shutil.copyfile(final["study"], initial["study"])
        with pytest.raises(ValueError, match="archive has changed"):
            exec(next_part["python"], {})
        with pytest.raises(ToolError, match="only to resume"):
            session.grid_study(initial["study"], "replay", max_trials=1)
        with pytest.raises(ToolError, match="other"):
            session.grid_study(initial["study"], "compare")
        with pytest.raises(ToolError, match="failed trial"):
            session.grid_study(final["study"], "resume")
    finally:
        session.close()


def test_grid_study_over_mcp(tmp_path):
    pytest.importorskip("mcp")
    from xpplab.mcp import create_server
    session = Session(workdir=tmp_path)
    server = create_server(session)

    async def invoke(name, **kwargs):
        response = await server.call_tool(name, kwargs)
        content = response[0] if isinstance(response, tuple) else response
        blocks = content if isinstance(content, list) else content.content
        return json.loads(blocks[0].text)

    async def run():
        part = await invoke("sweep_grid", model=LOGISTIC, parameter="r", start=1., stop=-.5,
                            parameter2="x", start2=.125, stop2=1.5, variable="X",
                            steps=5, steps2=3, max_trials=4, workers=2)
        assert part["execution"]["workers"] == 2
        resumed = await invoke("grid_study", path=part["study"], action="resume", workers=2)
        assert resumed["execution"]["workers"] == 2
        replay = await invoke("grid_study", path=resumed["study"], action="replay")
        assert part["runs"] == 4 and resumed["complete"] and replay["comparison"]["same_results"]
    try:
        asyncio.run(run())
    finally:
        session.close()


def test_parallel_cancel_resume_and_serial_verification(tmp_path):
    reference = logistic(tmp_path)
    events = []
    part = logistic(tmp_path, workers=2, progress=events.append,
                    cancelled=lambda: len(events) == 5, checkpoint_every=2)
    assert part.stop == "cancelled" and part.completed == 5
    assert part.record["execution"] == dict(workers=2, restored=0, submitted=6, accepted=5)
    assert np.all(part.status.flat[5:] == "unrun")
    assert part.replay().compare(part)["same_results"]
    more = part.resume(workers=2, progress=events.append, max_trials=7)
    assert more.stop == "budget" and more.completed == 12
    assert more.record["execution"] == dict(workers=2, restored=5, submitted=7, accepted=7)
    full = more.resume(workers=2, progress=events.append)
    assert full.record["execution"] == dict(workers=2, restored=12, submitted=3, accepted=3)
    assert [event.index for event in events] == list(range(1, 16))
    assert [event.value for event in events] == reference.values.ravel().tolist()
    assert full.compare(reference)["same_results"]
    assert full.replay().compare(full)["same_results"]


def test_parallel_stops_at_first_ordered_failure_and_suppresses_later_results(tmp_path):
    paused = run_grid(LINE, ("k", 0, 3, 4), ("X", 0, 2, 2), "X", measure="period",
                      workdir=tmp_path, max_trials=1)
    events = []
    # Both k=2 and k=3 violate the bound. Only k=2 belongs to the accepted prefix.
    with pytest.warns(RuntimeWarning, match="bounds") as warnings:
        failed = paused.resume(workers=2, progress=events.append)
    assert len(warnings) == 1
    assert [event.status for event in events] == ["unresolved", "failed"]
    assert failed.record["execution"] == dict(workers=2, restored=1, submitted=3, accepted=2)
    assert failed.status.tolist() == [["unresolved", "unresolved", "failed", "unrun"], ["unrun"] * 4]
    with pytest.warns(RuntimeWarning, match="bounds"):
        assert failed.replay().compare(failed)["same_results"]


def test_parallel_callback_interrupt_preserves_only_acknowledged_cells(tmp_path):
    events = []

    def interrupted(event):
        events.append(event)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        logistic(tmp_path, workers=2, progress=interrupted)
    study = read_grid(events[0].path)
    assert study.stop == "checkpoint" and study.completed == 1
    assert study.record["execution"] == dict(workers=2, restored=0, submitted=2, accepted=1)
    assert study.resume().compare(logistic(tmp_path))["same_results"]


def test_worker_loss_preserves_readable_retry_point(tmp_path, monkeypatch):
    from xpplab import _grid_workers

    def broken(**kwargs):
        raise _grid_workers.BrokenProcessPool("worker lost")

    monkeypatch.setattr(_grid_workers, "ProcessPoolExecutor", broken)
    with pytest.raises(ToolError, match="worker exited unexpectedly"):
        logistic(tmp_path, workers=2)
    checkpoint, = tmp_path.glob("*-sweep_grid-*.json")
    part = read_grid(checkpoint)
    assert part.stop == "checkpoint" and part.completed == 0
    assert part.resume().compare(logistic(tmp_path))["same_results"]


def test_cancellation_and_ineligible_models_never_start_workers(tmp_path, monkeypatch):
    from xpplab import _grid_workers
    monkeypatch.setattr(_grid_workers, "ProcessPoolExecutor", lambda **kw: pytest.fail("worker started"))
    assert logistic(tmp_path, workers=2, cancelled=lambda: True).stop == "cancelled"
    for line in ("x'=r+ran(1)", "x'=r\nglobal 1 x-.5 {r=r+1}"):
        with pytest.raises(ToolError, match="independent trials"):
            run_grid(f"par r=1\n{line}\n@ total=.25,dt=.125\ndone\n", RATE, START,
                     "X", workers=2, workdir=tmp_path)


@pytest.mark.parametrize("workers", [0, -1, 2.5, True, 9])
def test_bad_worker_counts_do_not_reach_the_engine(tmp_path, workers, monkeypatch):
    monkeypatch.setattr(xs.Model, "run", lambda *a, **k: pytest.fail("invalid grid ran"))
    with pytest.raises(ToolError, match="workers"):
        logistic(tmp_path, workers=workers)


@pytest.mark.parametrize("change", [{"restored": 3}, {"submitted": 5}, {"accepted": False}, {"workers": 0}])
def test_archive_rejects_inconsistent_execution_counts(tmp_path, change):
    study = logistic(tmp_path, max_trials=1)
    study.record["execution"].update(change)
    _save_grid(study.path, study.record)
    with pytest.raises(ValueError, match="execution counts"):
        read_grid(study.path)

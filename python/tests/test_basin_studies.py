"""Independent finite-time controls for candidate sinks and basin archives."""
import csv
import json
from pathlib import Path
import shutil

import numpy as np
import pytest

from xpplab.basins import read_basins, run_basins
from xpplab.studies import _save_grid


CURVED = (Path(__file__).resolve().parents[2] / "examples/studies/curved-basins/curved.ode").read_text()
LINEAR = "x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n"
AXES = {"x": [-1., 0., 1.], "y": [-.5, 0., .5]}
TARGETS = [{"x": -1, "y": 0}, {"x": 1, "y": 0}]


def run(folder, **kw):
    args = dict(model=CURVED, axes=AXES, guesses=TARGETS, radii=[.02, .02], dwell=1, workdir=folder)
    return run_basins(**{**args, **kw})


def test_curved_separatrix_unresolved_states_and_two_independent_refinements(tmp_path):
    axes = {"x": np.linspace(-1., 1., 17), "y": np.linspace(-1., 1., 9)}
    study = run(tmp_path, axes=axes, guesses=None, starts=16, seed=17)
    assert study.complete and study.stop == "completed"
    attempts = study.record["search"]
    assert len(attempts) == 16 and {row["origin"] for row in attempts} == {"sampled"}
    assert {row["status"] for row in attempts} == {"unstable", "sink", "duplicate"}
    sinks = [row for row in attempts if row["status"] == "sink"]
    np.testing.assert_allclose([row["state"] for row in sinks], [[-1, 0], [1, 0]], atol=1e-10)
    for row in sinks:
        assert row["rhs_max_abs"] <= 1e-10
        np.testing.assert_allclose(sorted(z[0] for z in row["eigenvalues"]), [-2, -1], atol=1e-5)

    # In transformed coordinates u=x-y^2, u'=u-u^3 and y'=-y.
    x, y = np.meshgrid(*axes.values())
    u0 = x - y**2
    exact_labels = np.where(u0 < 0, 1, np.where(u0 > 0, 2, 0))
    assert np.count_nonzero(u0 == 0) == 5
    errors = []
    for stage, dt, stride, total, unresolved in zip(study.record["stages"],
                                                     [1/32, 1/64, 1/64], [2, 4, 4], [5, 5, 10], [13, 13, 5]):
        options = stage["options"]
        assert (options["dt"], options["nout"], options["total"]) == (dt, stride, total)
        last = np.array([cell["final"] for cell in stage["cells"]]).reshape(*x.shape, 2)
        v = y * np.exp(-total)
        u = u0 / np.sqrt(u0**2 + (1 - u0**2) * np.exp(-2 * total))
        errors.append(np.max(np.abs(last - np.stack((u + v**2, v), axis=2))))
        labels = np.array([cell["label"] for cell in stage["cells"]]).reshape(x.shape)
        assert np.count_nonzero(labels == 0) == unresolved
        np.testing.assert_array_equal(labels[labels > 0], exact_labels[labels > 0])
    # At equal duration, RK4 refinement should reduce the leading error
    # approximately sixteenfold. Perturbations on the separatrix then grow.
    assert errors[0] < 8e-6 and errors[1] < errors[0] / 12 and errors[2] < 8e-5
    assert not study.step_changed.any() and np.count_nonzero(study.horizon_changed) == 8
    assert study.counts["consistent"] == 140 and study.counts["unresolved"] == 13
    assert np.all(study.status[study.horizon_changed | (u0 == 0)] == "unresolved")
    np.testing.assert_array_equal(study.labels[study.labels > 0], exact_labels[study.labels > 0])
    with study.path.with_suffix(".csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == x.size
    assert sum(row["horizon_changed"] == "1" for row in rows) == 8
    assert sum(row["status"] == "unresolved" for row in rows) == 13


def test_recover_after_moving_only_json_without_repeating_stages(tmp_path, monkeypatch):
    from xpplab import _basin
    source = tmp_path / "curved.ode"
    data = b"# \xe9\r\n" + CURVED.encode().replace(b"\n", b"\r\n")
    source.write_bytes(data)
    study = run(tmp_path, model=source, max_stages=1)
    source.unlink()
    assert study.stop == "budget" and not study.complete and study.source == data
    assert np.all(study.labels == -1) and study.counts["pending"] == 9
    copy = tmp_path / "portable.json"
    shutil.copyfile(study.path, copy)
    original = copy.read_bytes()
    stage = _basin._stage
    calls = []

    def counted(path, record, index):
        calls.append(index)
        return stage(path, record, index)

    with monkeypatch.context() as patches:
        patches.setattr(_basin, "_stage", counted)
        patches.setattr(_basin, "_discover", lambda *a: pytest.fail("search repeated"))
        second = read_basins(copy).resume(max_stages=1)
        assert second.stop == "budget" and len(second.record["stages"]) == 2
        full = second.resume()
    assert calls == [1, 2] and copy.read_bytes() == original
    assert full.complete and full.source == data and full.path != second.path
    assert full.compare(full.replay())["same_results"]
    assert full.compare(run(tmp_path))["same_results"]
    assert not full.compare(run(tmp_path, guesses=TARGETS[::-1]))["same_targets"]
    with pytest.raises(ValueError, match="unfinished"):
        full.resume()
    with pytest.raises(FileExistsError):
        full.to_csv(copy)


def test_interrupted_stage_leaves_a_verified_prefix(tmp_path, monkeypatch):
    from xpplab import _basin
    stage = _basin._stage

    def stop_after_first(path, record, index):
        if index:
            raise KeyboardInterrupt
        return stage(path, record, index)

    with monkeypatch.context() as patches:
        patches.setattr(_basin, "_stage", stop_after_first)
        with pytest.raises(KeyboardInterrupt):
            run(tmp_path)
    archive, = tmp_path.glob("basins-*.json")
    part = read_basins(archive)
    assert part.stop == "checkpoint" and len(part.record["stages"]) == 1
    assert part.replay().compare(part)["same_results"]
    assert part.resume().compare(run(tmp_path))["same_results"]


def test_invalid_new_stage_cannot_replace_last_verified_snapshot(tmp_path, monkeypatch):
    from xpplab import _basin
    stage = _basin._stage

    def missing_sample(path, record, index):
        result = stage(path, record, index)
        if index == 1:
            result["cells"].pop()
        return result

    monkeypatch.setattr(_basin, "_stage", missing_sample)
    with pytest.raises(ValueError, match="Incomplete"):
        run(tmp_path)
    archive, = tmp_path.glob("basins-*.json")
    assert len(read_basins(archive).record["stages"]) == 1


def test_candidate_outcomes_and_neutral_or_missing_sinks(tmp_path):
    guesses = [TARGETS[0], TARGETS[0], TARGETS[1], {"x": 0, "y": 0}]
    study = run(tmp_path, guesses=guesses, max_stages=1)
    assert [(row["status"], row["label"]) for row in study.record["search"]] == [
        ("sink", 1), ("duplicate", 1), ("sink", 2), ("unstable", None)]
    neutral = run(tmp_path, model="x'=-x^3\ny'=-y\ndone\n", guesses=[{"x": 0, "y": 0}])
    assert not neutral.complete and neutral.stop == "no_targets"
    assert neutral.record["search"][0]["status"] == "unresolved"
    assert not neutral.record["stages"] and np.all(neutral.status == "no_targets")
    assert neutral.replay().compare(neutral)["same_results"]


def test_no_targets_can_mean_newton_failure_or_an_unstable_root_with_a_stable_cycle(tmp_path):
    import xpplab as xs

    guess = [{"x": 0, "y": 0}]
    drift = run(tmp_path, model="x'=1\ny'=-y\ndone\n", guesses=guess)
    assert drift.stop == "no_targets"
    rejected = drift.record["search"][0]
    assert rejected["status"] == "failed" and rejected["message"]

    # r'=r(1-r^2), theta'=1. The sole equilibrium repels and the unit circle attracts.
    source = "x'=x*(1-x^2-y^2)-y\ny'=y*(1-x^2-y^2)+x\n@ total=8,dt=.015625\ndone\n"
    cycle = run(tmp_path, model=source, guesses=guess)
    assert cycle.stop == "no_targets" and not cycle.record["stages"]
    assert cycle.record["search"][0]["status"] == "unstable"
    assert np.all(cycle.labels == -1)
    with xs.Model.from_text(source) as model:
        trajectory = model.run(x=.5, y=0)
        observed = np.hypot(trajectory["X"], trajectory["Y"])
        expected = 1 / np.sqrt(1 + 3 * np.exp(-2 * trajectory.t))
        np.testing.assert_allclose(observed, expected, atol=1e-7, rtol=0)


def test_nonzero_initial_time_preserves_physical_endpoints(tmp_path):
    study = run(tmp_path, model=LINEAR, guesses=[{"x": 0, "y": 0}], radii=[.1, .1],
                values={"t0": 2.})
    assert study.complete
    for stage, time in zip(study.record["stages"], (6, 6, 10)):
        assert all(cell["time"] == time for cell in stage["cells"])


def test_sparse_and_failed_or_incomplete_trajectories_never_acquire_labels(tmp_path):
    axes = {"y": np.linspace(-1., 1., 5), "x": np.linspace(-1., 1., 5)}
    kwargs = dict(model=LINEAR, guesses=[{"x": 0, "y": 0}], radii={"x": .1, "y": .1})
    sparse = run(tmp_path, axes=axes, refine=True, **kwargs)
    assert sparse.counts["consistent"] == 9 and sparse.counts["unsampled"] == 16
    assert np.all(sparse.labels[sparse.status == "unsampled"] == -1)
    assert sparse.step_checked.sum() == sparse.horizon_checked.sum() == 9
    with sparse.path.with_suffix(".csv").open(newline="") as stream:
        assert sum(row["step_changed"] == "" for row in csv.DictReader(stream)) == 16
    for stage in sparse.record["stages"]:
        assert sum(c["diagnostics"] is None for c in stage["cells"]) == 16
    incomplete = run(tmp_path, values={"nout": 6}, **kwargs)
    assert incomplete.stop == "failed" and incomplete.counts["incomplete_output"] == 9
    assert np.all(incomplete.labels == 0)
    assert not incomplete.step_checked.any() and not incomplete.horizon_checked.any()
    with pytest.warns(RuntimeWarning, match="bounds"):
        stopped = run(tmp_path, values={"bound": .5}, **kwargs)
    assert stopped.stop == "failed" and stopped.counts["failed"] > 0
    assert np.all(stopped.labels[stopped.status == "failed"] == 0)
    with pytest.warns(RuntimeWarning, match="bounds"):
        assert stopped.replay().compare(stopped)["same_results"]


def test_read_compare_and_plot_without_loading_any_engine(tmp_path, monkeypatch):
    from xpplab import _engine
    study = run(tmp_path)
    monkeypatch.setattr(_engine, "Engine", lambda *a, **k: pytest.fail("archive executed a model"))
    saved = read_basins(study.path)
    assert saved.compare(study.path)["same_results"]
    json.dumps(saved.compare(study), allow_nan=False)
    pytest.importorskip("matplotlib")
    from matplotlib.figure import Figure
    ax = saved.plot(Figure().subplots())
    assert sum(len(group.get_offsets()) for group in ax.collections) == 9


def test_basin_digest_and_internal_consistency_checks(tmp_path):
    study = run(tmp_path, max_stages=1)
    record = read_basins(study.path).record
    record["stages"][0]["cells"][0]["label"] = 2
    study.path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="record hash"):
        read_basins(study.path)
    _save_grid(study.path, record)
    with pytest.raises(ValueError, match="sink box"):
        read_basins(study.path)
    record = study.record
    record["settings"]["engine_sha256"] = "0" * 64
    _save_grid(study.path, record)
    with pytest.raises(ValueError, match="same engine"):
        read_basins(study.path).resume()
    record["search"][0]["eigenvalues"][0][0] = 0.
    _save_grid(study.path, record)
    with pytest.raises(ValueError, match="Unverified"):
        read_basins(study.path)


@pytest.mark.parametrize("changes", [
    {"refine": True, "axes": {"x": [0, 1], "y": [0, 1]}},
    {"axes": {"x": np.arange(21), "y": np.arange(20)}},
    {"guesses": [{"x": 0}]}, {"guesses": [], "starts": 0}, {"starts": 399},
    {"seed": True}, {"radii": [.1, 0]}, {"radii": [2, 2]}, {"max_stages": 4},
    {"dwell": 6}, {"extended_total": 5}, {"values": {"dt": -1}}, {"values": {"nout": 1.5}},
    {"values": {"meth": "euler"}}, {"values": {"delay": .5}}, {"model": "x'=t-x\ny'=-y\ndone\n"},
])
def test_bad_basin_controls_or_models(tmp_path, changes):
    with pytest.raises(ValueError):
        run(tmp_path, **changes)


def test_mcp_session_returns_complete_counts_and_reproducible_python(tmp_path):
    from xpplab.mcp import Session, ToolError

    session = Session(workdir=tmp_path, cwd=tmp_path)
    try:
        initial = session.equilibrium_basins(CURVED, AXES, {"x": .02, "y": .02}, 1,
                                             guesses=TARGETS, starts=4, seed=17, max_stages=1)
        assert not initial["complete"] and initial["completed_stages"] == 1
        assert initial["search_counts"]["sink"] == 2 and initial["newton_starts"] == 6
        assert sum(initial["search_counts"].values()) == 6
        assert initial["counts"]["pending"] == 9
        before = set(tmp_path.iterdir())
        info = session.basin_study(Path(initial["study"]).name)
        assert info["stop"] == "budget" and set(tmp_path.iterdir()) == before
        resumed = session.basin_study(initial["study"], "resume")
        assert resumed["complete"] and resumed["counts"]["consistent"] == 8
        assert resumed["counts"]["unresolved"] == 1
        repeated = session.basin_study(resumed["study"], "replay")
        assert repeated["comparison"]["same_results"]
        assert Path(resumed["csv"]).read_bytes() == Path(repeated["csv"]).read_bytes()
        comparison = session.basin_study(initial["study"], "compare", other=resumed["study"])
        assert comparison["comparison"]["changed_status"] == 9
        for result in (initial, info, resumed, repeated, comparison):
            json.dumps(result, allow_nan=False)
            values = {}
            exec(result["python"], values)
            assert values["study"].counts == result["counts"]
            if "comparison" in result:
                assert values["comparison"] == result["comparison"]
        with pytest.raises(ToolError, match="only to resume"):
            session.basin_study(initial["study"], "inspect", max_stages=1)
        with pytest.raises(ToolError, match="other"):
            session.basin_study(initial["study"], "compare")
        shutil.copyfile(resumed["study"], initial["study"])
        with pytest.raises(ValueError, match="archive has changed"):
            exec(initial["python"], {})
    finally:
        session.close()

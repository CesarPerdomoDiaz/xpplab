"""Independent calibration controls, start-level recovery and data-only validation."""
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import xpplab as xs
from xpplab import recover
from xpplab.calibration import read_calibration, run_calibration
from xpplab.identification import Observation, estimate_parameters
from xpplab.studies import _digest


scipy = pytest.importorskip("scipy")

SOURCE = b"# \xe9\r\nx'=a+b\ny'=a-b\npar a=1,b=1\n@ total=2,dt=.125\ndone\n"
DATA = Observation(np.array([.5, 1.]), {"y": [.5, 1.], "x": [1., 2.]},
                   sigma={"x": [.02, .01], "y": .04})
HELD = Observation([.75, 1.5], {"y": [2.75, 5.]}, initial={"y": 2.}, sigma={"y": .5})
BASE = dict(observations=[DATA], bounds={"B": [-1, 3], "a": [-2, 5]},
            starts=[{"a": 1.5, "b": .5}, {"a": 1., "b": .2}, {"a": 2., "b": -.25}],
            known_noise=True, held_out=[HELD])


def run(folder, **changes):
    source = folder / "rates.ode"
    source.write_bytes(SOURCE)
    return run_calibration(source, workdir=folder, **{**BASE, **changes})


def cli(capsys, *args, code=0):
    got = recover.main(list(map(str, args)))
    captured = capsys.readouterr()
    assert got == code, captured.out
    return json.loads(captured.out, parse_constant=pytest.fail)


def write(target, record):
    record["record_sha256"] = _digest(record)
    target.write_text(json.dumps(record))
    return target


def check_fit(study):
    """Through-origin slope estimates of u=a+b and v=a-b are independent."""
    fit = study.estimate
    assert study.stop == "completed" and study.counts["unrun"] == 0
    assert list(fit.parameters) == ["b", "a"]
    assert fit.parameters == {"b": .5, "a": 1.5}
    assert fit.identifiability["measurement_count"] == 4
    assert fit.identifiability["resolved_rank"] == 2 and fit.identifiability["best_start_index"] == 0
    assert not fit.uncertainty["withheld"]
    # Physical parameter order b, a and state order y, x are both deliberate.
    np.testing.assert_array_equal(fit.weighted_jacobian, [[-12.5, 12.5], [-25., 25.], [25., 25.], [100., 100.]])
    u = 1 / ((.5 / .02)**2 + (1 / .01)**2)
    v = .04**2 / (.5**2 + 1.)
    covariance = np.array([[u + v, u - v], [u - v, u + v]]) / 4
    np.testing.assert_allclose(fit.uncertainty["covariance"], covariance, rtol=1e-13)
    np.testing.assert_array_equal(fit.held_out[0]["y"], [2.75, 3.5])
    assert fit.held_out[0]["y"][-1] != HELD.values["y"][-1]
    assert list(fit.predictions[0]) == ["y", "x"]
    return fit


def test_weights_held_out_prediction_and_explicit_column_order(tmp_path, monkeypatch):
    s = run(tmp_path, settings={"method": "rk4", "nout": np.int64(1)})
    fit = check_fit(s)
    direct = estimate_parameters(tmp_path / "rates.ode", **BASE, settings={"method": "rk4", "nout": 1})
    for key in ("parameters", "attempts", "identifiability", "uncertainty", "provenance"):
        assert getattr(fit, key) == getattr(direct, key)
    for key in ("weighted_jacobian", "scaled_singular_values", "correlation"):
        np.testing.assert_array_equal(getattr(fit, key), getattr(direct, key))
    assert s.record["source_latin1"].encode("latin-1") == SOURCE
    original = s.path.with_suffix(".csv")
    with original.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["state"] for row in rows] == ["y", "y", "x", "x", "y", "y"]
    assert rows[-1]["set"] == "held_out" and rows[-1]["weighted_d_b"] == ""
    assert float(rows[-1]["standardized_residual"]) == -3.
    with pytest.raises(FileExistsError):
        s.to_csv(original)

    # Reformatting with sort_keys can reverse two scientifically meaningful orders.
    other = tmp_path / "ordered.json"
    other.write_text(json.dumps(s.record, sort_keys=True))
    moved = read_calibration(other)
    assert moved.fingerprint == s.fingerprint
    check_fit(moved)
    assert moved.compare(moved.replay())["same_results"]
    assert moved.to_csv(tmp_path / "new.csv").read_bytes() == original.read_bytes()

    monkeypatch.setitem(sys.modules, "scipy", None)
    monkeypatch.setattr(xs.Model, "__init__", lambda *a, **k: pytest.fail("passive read executed a model"))
    view = read_calibration(other)
    assert view.compare(s.path)["same_results"]
    detached = view.estimate
    detached.uncertainty["standard_errors"].clear()
    detached.weighted_jacobian.fill(0.)
    check_fit(view)
    with pytest.raises(ImportError, match="SciPy"):
        view.replay()


def test_pause_cancel_skip_and_final_assessment_are_separate(tmp_path, monkeypatch):
    import scipy.optimize

    progress = []
    first = run(tmp_path, cancelled=lambda: True)
    assert first.stop == "cancelled" and first.estimate is None and first.counts["unrun"] == 3
    assert first.compare(first.replay())["same_results"]
    second = first.resume(progress=progress.append, cancelled=lambda: len(progress) == 1)
    assert second.stop == "cancelled" and second.estimate is None
    assert progress[0].index == 1 and progress[0].success and progress[0].cost == 0.
    third = second.resume(max_starts=1, progress=progress.append)
    assert third.stop == "budget" and third.counts["unrun"] == 1
    assert third.record["restored"] == 1 and not third.path.with_suffix(".csv").exists()
    with pytest.raises(ValueError, match="completed"):
        third.to_csv(tmp_path / "early.csv")
    assert third.replay().compare(third)["same_results"]

    def after_final_start(event):
        progress.append(event)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        third.resume(progress=after_final_start)
    assert [item.index for item in progress] == [1, 2, 3]
    assert [item.total for item in progress] == [3]*3
    checkpoint = read_calibration(progress[-1].path)
    assert checkpoint.stop == "checkpoint" and checkpoint.counts["unrun"] == 0
    assert checkpoint.estimate is None
    assert checkpoint.compare(checkpoint.replay())["same_results"]
    with monkeypatch.context() as patch:
        patch.setattr(scipy.optimize, "least_squares",
                      lambda *a, **k: pytest.fail("re-optimized an accepted start"))
        final = checkpoint.resume()
    assert final.record["restored"] == 3
    check_fit(final)
    assert final.compare(run(tmp_path))["same_results"]
    with pytest.raises(ValueError, match="paused"):
        final.resume()


# Terminate inside the second start after one real integration, bypassing
# Python exception handlers and leaving no optimizer state to restore.
KILL = r"""
import json, os, sys
from pathlib import Path
import xpplab as xs
from xpplab.calibration import run_calibration
from xpplab.identification import Observation

folder = Path(sys.argv[1])
model = folder / "rate.ode"
model.write_text("x'=rate\npar rate=1\n@ total=1,dt=.125\ndone\n")
events = []
run = xs.Model.run
def interrupt(self, **kw):
    trajectory = run(self, **kw)
    if events:
        event = events[0]
        print(json.dumps([str(event.path), event.index, kw["rate"], trajectory.diagnostics["solver_time"]]),
              flush=True)
        os._exit(79)
    return trajectory
xs.Model.run = interrupt
run_calibration(model, [Observation([.5, 1.], {"x":[.75,1.5]}, sigma={"x":.01})],
                bounds={"rate": (0, 3)}, starts=[{"rate":1.5}, {"rate":.25}, {"rate":2.5}],
                held_out=[Observation([1.], {"x":[3.5]}, initial={"x":2.})],
                workdir=folder, known_noise=True, progress=events.append)
"""


def test_process_death_mid_start_and_recovery_from_json_alone(tmp_path, capsys, monkeypatch):
    import scipy.optimize

    child = tmp_path / "abandoned"
    child.mkdir()
    env = dict(os.environ, TMP=str(child), TEMP=str(child), TMPDIR=str(child),
               XPPLAB_ENGINE=str(xs.find_engine_library().resolve()),
               PYTHONPATH=str(Path(xs.__file__).resolve().parents[1]))
    proc = subprocess.run([sys.executable, "-c", KILL, str(child)], cwd=child,
                          capture_output=True, timeout=120, env=env)
    assert proc.returncode == 79, (proc.stdout, proc.stderr)
    path, completed, interrupted_guess, time = json.loads(proc.stdout)
    assert (completed, interrupted_guess, time) == (1, .25, 1.)
    parent = tmp_path / "calibration-recovered.json"
    parent.write_bytes(Path(path).read_bytes())
    original = parent.read_bytes()
    item, = cli(capsys, tmp_path)["records"]
    assert item["stop"] == "checkpoint" and item["actions"]["resume"] == "candidate"
    assert item["stored"]["completed"] == 1 and item["stored"]["unit"] == "start"
    assert item["counts"] == {"failed": 0, "converged": 1, "unrun": 2}
    assert not item["fit_available"] and item["resolved_rank"] is None
    assert item["held_out_records"] == 1 and item["software"]["scipy"] == scipy.__version__
    assert cli(capsys, "--replay", parent, "--trust-model")["comparison"]["same_results"]

    attempted = []
    optimize = scipy.optimize.least_squares

    def counted(fun, x0, **kw):
        attempted.append(x0.tolist())
        return optimize(fun, x0, **kw)

    monkeypatch.setattr(scipy.optimize, "least_squares", counted)
    more = cli(capsys, "--resume", parent, "--trust-model", "--expect", item["fingerprint"], "--limit", 1)
    assert more["restored"] == 1 and more["result"]["stop"] == "budget" and attempted == [[.25]]
    end = cli(capsys, "--resume", more["result"]["path"], "--trust-model")
    assert end["restored"] == 2 and attempted == [[.25], [2.5]]
    assert end["result"]["resolved_rank"] == 1 and end["result"]["uncertainty_withheld"] == []
    s = read_calibration(end["result"]["path"])
    fit = s.estimate
    assert fit.parameters == {"rate": 1.5} and fit.held_out[0]["x"].tolist() == [3.5]
    assert fit.uncertainty["covariance"][0][0] == pytest.approx(.01**2/1.25, rel=1e-13)
    assert cli(capsys, "--replay", s.path, "--trust-model")["comparison"]["same_results"]
    assert attempted[2:] == [[1.5], [.25], [2.5]]
    assert original == parent.read_bytes() == Path(path).read_bytes()


def test_failed_starts_and_failed_held_out_run_never_claim_success(tmp_path, capsys):
    p = tmp_path / "linear.ode"
    p.write_text("x'=a\npar a=1\n@ total=1,dt=.125,bound=3\ndone\n")
    inputs = dict(path=p, observations=[Observation([1.], {"x": [1.]})],
                  bounds={"a": (0., 10.)}, workdir=tmp_path)
    with pytest.warns(RuntimeWarning, match="bounds"):
        paused = run_calibration(**inputs, starts=[{"a": 9}, {"a": 1}], max_starts=1)
    assert paused.counts == {"failed": 1, "converged": 0, "unrun": 1}
    assert paused.estimate is None and paused.record["active_masks"] == [None]
    final = paused.resume()
    assert final.estimate.identifiability["best_start_index"] == 1
    assert final.counts["failed"] == final.counts["converged"] == 1
    assert final.estimate.attempts[0]["success"] is False
    with pytest.warns(RuntimeWarning, match="bounds"):
        assert final.compare(final.replay())["same_results"]
        none = run_calibration(**inputs, starts=[{"a": 9}])
        held = run_calibration(**inputs, starts=[{"a": 1}],
                               held_out=[Observation([1.], {"x": [3.5]}, initial={"x": 2.5})])
    for study, stage in ((none, "selection"), (held, "assessment")):
        assert study.stop == "failed" and study.estimate is None and not study.path.with_suffix(".csv").exists()
        assert cli(capsys, study.path, code=1)["failure_stage"] == stage
        with pytest.raises(ValueError, match="paused"):
            study.resume()
        with pytest.warns(RuntimeWarning, match="bounds"):
            assert study.replay().compare(study)["same_results"]
    assert held.counts["converged"] == 1 and held.counts["failed"] == 0
    assert "cover observation times" in held.record["failure"]["message"]


@pytest.mark.parametrize("loss", ["linear", "huber", "soft_l1"])
def test_unresolved_directions_and_robust_estimates_are_preserved(tmp_path, loss):
    ambiguous = run(tmp_path, observations=[Observation([1], {"x": [2.]}, sigma={"x": .01})],
                    loss=loss, max_starts=1).resume()
    assert ambiguous.stop == "completed" and ambiguous.estimate.correlation is None
    d = ambiguous.estimate.identifiability
    assert d["resolved_rank"] == d["numerical_rank"] == 1
    assert d["measurement_count"] == 1
    assert "numerical_rank_deficient" in ambiguous.estimate.uncertainty["withheld"]
    if loss != "linear":
        assert "robust_loss" in ambiguous.estimate.uncertainty["withheld"]
    assert ambiguous.compare(ambiguous.replay())["same_results"]
    # Also exercise a nonzero residual across both branches of a robust objective.
    measured = Observation([.25, .5, 1.], {"x": [.5, 1., 3.], "y": [.25, .5, 1.]},
                           sigma={"x": .05, "y": .05})
    robust = run(tmp_path, observations=[measured], loss=loss, max_starts=1).resume()
    assert robust.estimate.attempts[0]["cost"] > 0
    assert robust.compare(robust.replay())["same_results"]


def test_restored_fit_wins_tie_and_keeps_its_active_bounds(tmp_path):
    p = tmp_path / "active.ode"
    p.write_text("x'=a*a\npar a=1\n@ total=1,dt=.125\ndone\n")
    part = run_calibration(p, [Observation([1.], {"x": [4.]}, sigma={"x": .1})],
                           bounds={"a": (-1, 1)}, starts=[{"a": -.75}, {"a": .75}],
                           known_noise=True, max_starts=1, workdir=tmp_path)
    finished = part.resume()
    fit = finished.estimate
    assert fit.attempts[0]["cost_delta"] == fit.attempts[1]["cost_delta"] == 0.
    assert fit.identifiability["best_start_index"] == 0
    assert fit.identifiability["active_bounds"] == {"a": "lower"}
    assert fit.uncertainty["withheld"] == ["active_bounds"]
    assert fit.uncertainty["covariance"] is None
    assert finished.compare(finished.replay())["same_results"]


def test_held_out_error_direction_and_scale_change_the_comparison(tmp_path):
    options = dict(starts=BASE["starts"][:1])
    fit = run(tmp_path, **options)
    opposite = Observation(HELD.times, {"y": [2.75, 2.]}, initial=HELD.initial, sigma=HELD.sigma)
    shifted = run(tmp_path, **options, held_out=[opposite])
    assert fit.record["result"] == shifted.record["result"]
    report = fit.compare(shifted)
    assert not report["same_results"] and not report["same_inputs"]
    assert report["same_validation_residuals"] is False
    np.testing.assert_allclose(report["validation_standardized_rms"], [3/np.sqrt(2)]*2)
    doubled = Observation(HELD.times, HELD.values, initial=HELD.initial, sigma={"y": .25})
    report = fit.compare(run(tmp_path, **options, held_out=[doubled]))
    np.testing.assert_allclose(report["validation_standardized_rms"], [3/np.sqrt(2), 6/np.sqrt(2)])
    assert not report["same_results"] and not report["same_validation_residuals"]
    none = run(tmp_path, **options, held_out=[])
    assert none.compare(none)["same_validation_residuals"] is None
    assert none.compare(none)["validation_standardized_rms"] == [None, None]
    assert none.compare(none)["same_results"]


def test_reject_edited_evidence_even_with_new_digest(tmp_path, monkeypatch):
    s = run(tmp_path)
    p = tmp_path / "changed.json"
    monkeypatch.setattr(xs.Model, "__init__", lambda *a, **k: pytest.fail("opened model"))
    p.write_text(json.dumps({**s.record, "restored": 1}))
    with pytest.raises(ValueError, match="hash"):
        read_calibration(p)
    p.write_text('{"format":"other",' + json.dumps(s.record)[1:])
    with pytest.raises(ValueError, match="Duplicate field"):
        read_calibration(p)
    for keys, value in [
        (("source_latin1",), "bad"),
        (("recipe", "parameter_order"), ["a", "b"]),
        (("recipe", "observations", 0, "columns"), ["x", "x"]),
        (("recipe", "observations", 0, "sigma", "x"), [.01, .01, .01]),
        (("recipe", "observations", 0, "times"), [0., 0.]),
        (("recipe", "starts", 0, "a"), 1.55),
        (("recipe", "held_out", 0, "initial"), {"absent": 2}),
        (("recipe", "held_out", 0, "sigma", "y"), 1e-320),
        (("recipe", "known_noise"), 1),
        (("attempts", 0, "success"), False),
        (("attempts", 0, "cost_delta"), .25),
        (("attempts", 0, "coefficients"), [.25, 1.5]),
        (("active_masks", 0), [1, 0]),
        (("residual_sha256", 0), "0"*64),
        (("restored",), 5),
        (("stop",), "budget"),
        (("result", "parameters", "b"), .75),
        (("result", "predictions", 0, "x", 0), .99),
        (("result", "held_out"), []),
        (("result", "weighted_jacobian"), [[1.]]),
        (("result", "identifiability", "best_start_index"), 1),
        (("result", "identifiability", "resolved_rank"), 0),
        (("result", "uncertainty", "withheld"), ["active_bounds"]),
        (("result", "uncertainty", "standard_errors", "b"), 5.),
    ]:
        changed = deepcopy(s.record)
        current = changed
        for key in keys[:-1]:
            current = current[key]
        current[keys[-1]] = value
        with pytest.raises(ValueError):
            read_calibration(write(p, changed))
    s.record["attempts"][0]["coefficients"] = [5., 25.]
    with pytest.raises(ValueError, match="hash"):
        _ = s.estimate


@pytest.mark.parametrize("name", ["numpy", "xpplab", "scipy", "engine_sha256"])
def test_resume_requires_matching_runtime_but_replay_can_compare(tmp_path, name):
    s = run(tmp_path, max_starts=1)
    record = deepcopy(s.record)
    if name == "engine_sha256":
        record["settings"][name] = "0"*64
    else:
        record[name] = "other"
    changed = read_calibration(write(tmp_path / "changed.json", record))
    with pytest.raises(ValueError, match="identical engine"):
        changed.resume()
    replayed = changed.replay()
    report = changed.compare(replayed)
    assert report["same_results"] and report["changed_software"] == [name]
    s.path.write_bytes(changed.path.read_bytes())
    with pytest.raises(ValueError, match="changed"):
        s.resume()


@pytest.mark.parametrize("changes", [
    {"known_noise": 1}, {"starts": [{"a": 1}]}, {"starts": [{"a": 1, "b": 10}]},
    {"settings": {"meth": "rk4", "method": "rk4"}}, {"settings": {"nout": 1.1}},
    {"max_starts": 0}, {"max_starts": 1.5}, {"max_starts": True}, {"progress": 0},
    {"observations": [Observation([0, 1], {"x": [0., 1.]})]},
    {"observations": [Observation([0, 1], {"x": [0., 1.]}, sigma={"x": [1., True]})]},
    {"observations": [Observation([1.], {"x": [1.], "X": [2.]}, sigma={"x": .5, "X": .5})]},
    {"observations": [Observation([1.], {"x": [1.]}, sigma={"x": np.nan})]},
    {"bounds": {"a": (-1, 1), "A": (0, 1)}}, {"starts": []}, {"loss": "other"},
])
def test_bad_requests_do_not_publish_any_outcome(tmp_path, changes):
    with pytest.raises(ValueError):
        run(tmp_path, **changes)
    assert not list(tmp_path.glob("calibration-*.json"))

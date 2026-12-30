"""Visit identity, endpoint precision and safe recovery for ordered parameter studies."""
from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab import _sweep
from xpplab.mcp import ToolError
from xpplab.studies import _digest, grid_measure
from xpplab.sweeps import read_sweep, run_sweep


SOURCE = "par k=0\nx'=k\ninit x=.2\n@ total=1,dt=.125\ndone\n"
COORDS = [0., .1, .2]


def path(folder, **kw):
    return run_sweep(SOURCE, "k", COORDS, "X", workdir=folder,
                     **dict(dict(continue_runs=True, round_trip=True), **kw))


def rows(study):
    return list(csv.DictReader(StringIO(study.to_csv())))


def amended(study, folder, **changes):
    record = dict(study.record, **changes)
    record["record_sha256"] = _digest(record)
    output = folder / "edited.json"
    output.write_text(json.dumps(record), encoding="utf-8")
    return output


@pytest.mark.parametrize("carry", [True, False])
@pytest.mark.parametrize("measure", ["min", "max", "peak_to_peak", "final", "period"])
def test_matches_uninterrupted_range_and_full_precision_states(tmp_path, carry, measure):
    study = path(tmp_path, continue_runs=carry, measure=measure)
    assert study.complete and study.completed == 5
    with xs.Model.from_text(SOURCE) as model:
        reference, diagnostics = model.sweep(
            "k", [0., .1, .2, .1, 0.], continue_runs=carry, with_diagnostics=True,
            measure=lambda s: grid_measure(s, "X", measure))
    np.testing.assert_array_equal(reference, study.values)
    trials = study.record["trials"]
    assert [r["diagnostics"] for r in trials] == diagnostics
    assert trials[1]["end"]["X"] != np.float32(.3).item()
    assert trials[2]["initial"]["X"] == (trials[1]["end"]["X"] if carry else .2)
    assert study.legs == ("outbound", "outbound", "outbound", "return", "return")
    if measure == "period":
        assert study.counts["unresolved"] == 5
        assert np.isnan(study.return_gaps).all()
        assert all(not row["period_X"] and not row["return_minus_outbound"] for row in rows(study))
    else:
        expected = reference[[-1, -2]] - reference[:2]
        np.testing.assert_array_equal(study.return_gaps, expected)
        assert [float(row["return_minus_outbound"]) for row in rows(study)[-2:]] == list(expected[::-1])
        if not carry:
            assert np.all(study.return_gaps == 0.)
    assert study.compare(study.replay())["same_results"]


def test_repeated_coordinates_have_distinct_visits_and_time_resets(tmp_path):
    source = "par a=.5\nx'=t+a\n@ total=1,dt=.125,t0=2\ndone\n"
    s = run_sweep(source, "a", np.array([.5, .5, .5]), "x", workdir=tmp_path, continue_runs=True)
    np.testing.assert_array_equal(s.values, [3, 6, 9])
    assert [trial["diagnostics"]["start_time"] for trial in s.record["trials"]] == [2] * 3
    with pytest.raises(ValueError, match="round trip"):
        _ = s.return_gaps


def test_map_and_reverse_first_trajectory(tmp_path):
    model = "par a=0\nx(t+1)=.5*x+a\n@ meth=discrete,total=2,dt=1\ndone\n"
    s = run_sweep(model, "a", [1., 0., -1.], "X", workdir=tmp_path,
                  continue_runs=True, round_trip=True)
    expected = []
    x = 0.
    for a in [1., 0., -1., 0., 1.]:
        x = .25*x + 1.5*a
        expected.append(x)
    np.testing.assert_array_equal(expected, s.values)
    assert all(t["diagnostics"]["output_coordinate"] == "iteration" for t in s.record["trials"])


def test_period_resolves_only_with_a_sufficient_time_window(tmp_path):
    model = "par w=0\nx'=y\ny'=-w*w*x\ninit x=1\n@ total=32,dt=.03125\ndone\n"
    result = run_sweep(model, "w", [0., .25, 1., 2.], "X", measure="period",
                       workdir=tmp_path, round_trip=True)
    assert result.status.tolist() == ["unresolved", "unresolved", "measured", "measured",
                                      "measured", "unresolved", "unresolved"]
    np.testing.assert_allclose(result.values[2:5], [2*np.pi, np.pi, 2*np.pi], rtol=0, atol=1e-4)
    np.testing.assert_array_equal(result.return_gaps, [np.nan, np.nan, 0.])


@pytest.mark.parametrize(("values", "actual"), [({"nout": 3}, 1.125), ({"dt": .3}, .9),
                                                 ({"dt": -.3}, -.9), ({"t0": 1e6, "total": .99}, 1e6+1)])
def test_wrong_endpoint_cannot_propagate_to_later_visits(tmp_path, values, actual):
    study = path(tmp_path, values=values)
    assert study.stop == "failed" and study.completed == 0
    assert study.status.tolist() == ["failed"] + ["unrun"] * 4
    failure = study.record["failed_trial"]
    assert failure["diagnostics"]["status"] == "completed"
    assert failure["diagnostics"]["solver_time"] == pytest.approx(actual, abs=1e-10)
    assert "requested endpoint" in failure["message"]
    assert all(not row["final_X"] and not row["return_minus_outbound"] for row in rows(study))
    with pytest.raises(ValueError, match="cannot be skipped"):
        study.resume()
    assert study.compare(study.replay())["same_results"]


def test_no_observation_after_transient_stops_immediately(tmp_path):
    s = path(tmp_path, transient=2.)
    assert s.stop == "failed" and "transient" in s.record["failed_trial"]["message"]
    assert s.completed == 0 and s.counts["unrun"] == 4


def test_bound_failure_after_resume_keeps_only_the_prior_visits(tmp_path):
    interrupted = path(tmp_path, values={"bound": .36}, max_trials=2)
    events = []
    with pytest.warns(RuntimeWarning, match="bound"):
        result = interrupted.resume(progress=events.append)
    assert result.status.tolist() == ["measured", "measured", "failed", "unrun", "unrun"]
    assert [e.verifying for e in events] == [True, True, False]
    assert events[-1].index == 3 and events[-1].status == "failed" and events[-1].value is None
    failure = result.record["failed_trial"]
    assert failure["index"] == 3 and failure["values"] == {"k": .2}
    assert failure["diagnostics"]["status"] == "bound"
    assert failure["diagnostics"]["samples"] > 0 and "trial 3" in failure["message"]
    assert np.isnan(result.values[2:]).all()
    assert result.compare(interrupted)["measured_pairs"] == 2
    with pytest.warns(RuntimeWarning, match="bound"):
        assert result.compare(result.replay())["same_results"]


def test_partial_return_path_and_exclusive_csv_export(tmp_path):
    s = path(tmp_path, max_trials=4)
    assert np.isnan(s.return_gaps[0]) and np.isfinite(s.return_gaps[1])
    table = rows(s)
    assert len(table) == 5 and table[-1]["leg"] == "return" and table[-1]["status"] == "unrun"
    assert not table[-1]["return_minus_outbound"] and not table[-1]["end_X"]
    assert table[-2]["return_minus_outbound"] and table[-2]["end_X"]
    output = s.to_csv(tmp_path / "out.csv")
    assert s.path.with_suffix(".csv").read_bytes() == output.read_bytes()
    with pytest.raises(FileExistsError):
        s.to_csv(output)
    s.values[:] = np.inf
    s.status[:] = "unrun"
    assert s.to_csv() == output.read_text(encoding="utf-8")


def test_portable_resume_rechecks_prefix_before_new_trials(tmp_path):
    events = []
    p = path(tmp_path, progress=events.append, cancelled=lambda: len(events) == 3)
    assert p.stop == "cancelled" and [e.index for e in events] == [1, 2, 3]
    assert all(not e.verifying and e.path == p.path for e in events)
    original = p.path.read_bytes()
    destination = tmp_path / "moved.json"
    destination.write_bytes(original)
    events.clear()
    r = read_sweep(destination).resume(max_trials=1, progress=events.append, workdir=tmp_path / "other")
    assert r.completed == 4 and r.stop == "budget" and r.record["verified"] == 3
    assert [e.verifying for e in events] == [True, True, True, False]
    assert events[-1].leg == "return" and events[-1].coordinate == .1
    assert r.compare(r.replay())["same_results"]
    assert r.resume().compare(path(tmp_path))["same_results"]
    assert original == destination.read_bytes() == p.path.read_bytes()


def test_cancel_before_work_and_during_verification(tmp_path):
    empty = path(tmp_path, cancelled=lambda: True)
    assert empty.completed == 0 and empty.stop == "cancelled" and empty.counts["unrun"] == 5
    assert empty.compare(empty.replay())["same_results"]
    part = empty.resume(max_trials=3)
    events = []
    again = part.resume(progress=events.append, cancelled=lambda: len(events) == 1)
    assert again.stop == "cancelled" and again.completed == 3
    assert again.record["restored"] == 3 and again.record["verified"] == 1
    assert again.record["trials"] == part.record["trials"]
    assert again.resume().compare(path(tmp_path))["same_results"]


def test_callback_exception_keeps_prefix_even_between_checkpoints(tmp_path):
    def interrupted(event):
        if event.index == 2:
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        path(tmp_path, progress=interrupted, checkpoint_every=20)
    checkpoint, = tmp_path.glob("sweep-path-*.json")
    saved = read_sweep(checkpoint)
    assert saved.stop == "checkpoint" and saved.completed == 2
    assert saved.replay().compare(saved)["same_results"]
    assert saved.resume().compare(path(tmp_path))["same_results"]


def test_failed_atomic_publication_preserves_previous_snapshot(tmp_path, monkeypatch):
    from xpplab import studies
    original = studies.os.replace

    def fail(source, target):
        if str(target).endswith(".json") and Path(target).name.startswith("sweep-path-"):
            if len(json.loads(Path(source).read_bytes())["trials"]) == 2:
                raise OSError("disk not writable")
        return original(source, target)

    with monkeypatch.context() as context:
        context.setattr(studies.os, "replace", fail)
        with pytest.raises(OSError, match="disk not writable"):
            path(tmp_path, checkpoint_every=1)
    checkpoint, = tmp_path.glob("sweep-path-*.json")
    saved = read_sweep(checkpoint)
    assert saved.completed == 1 and saved.stop == "checkpoint"
    assert saved.resume().compare(path(tmp_path))["same_results"]


def test_altered_sub_sample_endpoint_is_detected_before_new_work(tmp_path):
    p = path(tmp_path, max_trials=2)
    trials = deepcopy(p.record["trials"])
    # The binary32 stored value is unchanged, and the altered last state
    # has no following visit against which to check it on passive read.
    trials[-1]["end"]["X"] += 1e-12
    tampered = read_sweep(amended(p, tmp_path, trials=trials))
    events = []
    with pytest.raises(ValueError, match="prefix differs at trial 2"):
        tampered.resume(progress=events.append, workdir=tmp_path / "other")
    assert len(events) == 1 and events[0].verifying
    assert not list((tmp_path / "other").glob("*.json"))
    with pytest.raises(ValueError, match="differs from"):
        tampered.replay()


@pytest.mark.parametrize("field", ["shape", "coordinate", "samples", "state_chain", "last", "failed", "null", "reordered",
                                   "message", "sensor", "status", "verify", "repeat", "source"])
def test_reader_rejects_rehashed_impossible_evidence(tmp_path, field):
    p = path(tmp_path, max_trials=2)
    r = deepcopy(p.record)
    if field == "shape":
        r["trials"][0]["undocumented"] = None
    elif field == "coordinate":
        r["trials"][0]["coordinate"] = .1
    elif field == "samples":
        r["trials"][0]["diagnostics"]["samples"] = 20
    elif field == "state_chain":
        r["trials"][1]["initial"]["X"] = .7
    elif field == "last":
        r["trials"][1]["end"]["X"] = 10.
    elif field == "failed":
        r["stop"] = "failed"
    elif field == "null":
        r["trials"][0]["value"] = None
    elif field == "reordered":
        r["axes"][0]["values"][-1] = 2.
    elif field == "message":
        r["trials"][0]["diagnostics"]["message"] = "not integrated"
    elif field == "sensor":
        r["trials"][0]["diagnostics"]["solver_time"] = 2
    elif field == "status":
        r["trials"][1]["diagnostics"]["status"] = "bound"
    elif field == "verify":
        r.update(restored=2, verified=1)
    elif field == "repeat":
        r.update(round_trip=1)
    elif field == "source":
        r["source_latin1"] += " "
    with pytest.raises(ValueError):
        read_sweep(amended(p, tmp_path, **r))


def test_stale_file_duplicate_key_and_changed_software_are_refused(tmp_path):
    p = path(tmp_path, max_trials=2)
    foreign = dict(p.record["settings"], engine_sha256="7" * 64)
    altered = read_sweep(amended(p, tmp_path, settings=foreign))
    assert p.compare(altered)["changed_software"] == ["engine_sha256"]
    with pytest.raises(ValueError, match="same engine"):
        altered.resume()
    overwritten = altered.path.read_text(encoding="utf-8")
    p.path.write_text(overwritten, encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        p.resume()
    p.path.write_text('{"stop":"completed",' + overwritten[1:], encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate field"):
        read_sweep(p.path)


def test_compare_pairs_by_index_and_inspection_is_passive(tmp_path, monkeypatch):
    a = path(tmp_path, max_trials=3)
    b = path(tmp_path, continue_runs=False)
    c = run_sweep(SOURCE, "k", COORDS[::-1], "X", round_trip=True, workdir=tmp_path)
    monkeypatch.setattr(_sweep, "Model", None)
    comparison = read_sweep(a.path).compare(read_sweep(b.path))
    assert a.compare(b.path) == a.compare(str(b.path)) == comparison
    assert comparison["measured_pairs"] == 3 and comparison["changed_statuses"] == 2
    assert comparison["changed_settings"] == ["continue_runs"] and not comparison["same_results"]
    with pytest.raises(ValueError, match="ordered sweep path"):
        a.compare(c)
    a.record["trials"][0]["value"] = .8
    with pytest.raises(ValueError, match="hash mismatch"):
        a.to_csv()


@pytest.mark.parametrize("args", [
    {"at": []}, {"at": [[1.]]}, {"at": [0., np.nan]}, {"at": [True]}, {"at": [10**400]}, {"at": list(range(401))},
    {"at": [1., 0., 2.], "round_trip": True}, {"at": [1., 1.], "round_trip": True},
    {"at": list(range(201)), "round_trip": True}, {"at": [1.], "round_trip": True},
    {"continue_runs": 1}, {"round_trip": "False"}, {"measure": "typo"}, {"transient": -1},
    {"values": {"dt": False}}, {"values": {"dt": 1, "DT": .1}}, {"values": {"nout": 1.1}},
    {"parameter": "x"}, {"variable": "not_a_state"}, {"parameter_set": 3}, {"max_trials": 0},
    {"checkpoint_every": None}, {"progress": True}, {"cancelled": True},
    {"model": "par k=1\nx'=ran(1)+k\ndone\n"},
    {"model": "par k=1\nx'=k\n@ poimap=section,poivar=x,poipln=.9,poisgn=1\ndone\n"},
])
def test_bad_inputs_or_nonportable_models_never_start(tmp_path, args):
    request = dict(model=SOURCE, parameter="k", at=COORDS, variable="X", workdir=tmp_path)
    with pytest.raises(ToolError):
        run_sweep(**dict(request, **args))
    assert not list(tmp_path.glob("sweep-path-*.json"))

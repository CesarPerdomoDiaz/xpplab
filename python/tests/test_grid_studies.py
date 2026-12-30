"""Engine-independent checks for measurement, provenance and failed-cell display."""
import json
import os

import numpy as np
import pytest

from xpplab import Trajectory
from xpplab.studies import _write_grid, grid_measure, read_grid


@pytest.mark.parametrize("direction", [1, -1])
def test_grid_measures_use_the_stored_window(direction):
    t = direction * np.linspace(0, 7, 701)
    x = np.cos(2 * np.pi * t)
    x[0] = 100
    run = Trajectory({"T": t, "X": x})
    for measure, target in [("min", -1), ("max", 1), ("peak_to_peak", 2),
                            ("period", 1), ("final", 1)]:
        assert grid_measure(run, "X", measure, transient=.25) == pytest.approx(target)
    assert np.isnan(grid_measure(run, "X", "period", transient=6))


@pytest.fixture
def partial(tmp_path):
    path = tmp_path / "study.json"
    settings = dict(model="a.ode", parameters={"a": 1.}, initial_conditions={"X": 1.},
                    backend="c", engine="test", api=30, options={"DT": .1},
                    parameter_set=None, overrides={})
    axes = [dict(name="a", values=[3, 2, 1]), dict(name="X", values=[0, 1])]
    failure = dict(index=4, values={"a": 3, "X": 1}, message="Stopped")
    _write_grid(path, "# é\r\nx'=0\r\ndone", settings, axes, "X", "period", .25,
                [1, None, 2], [{}] * 3, failure)
    return path


def test_partial_grid_round_trip_and_uninterpolated_plot(partial):
    study = read_grid(partial)
    assert study.source == b"# \xe9\r\nx'=0\r\ndone"
    assert study.status.tolist() == [["measured", "unresolved", "measured"], ["failed", "unrun", "unrun"]]
    np.testing.assert_array_equal(np.isfinite(study.values), study.status == "measured")
    pytest.importorskip("matplotlib")
    from matplotlib.figure import Figure
    ax = study.plot(Figure().subplots())
    assert ax.images[0].get_interpolation() == "none"
    np.testing.assert_array_equal(ax.images[0].get_array().mask, study.status != "measured")
    assert len(ax.patches) == 4 and len({p.get_hatch() for p in ax.patches}) == 3
    assert [t.get_text() for t in ax.get_xticklabels()] == ["3", "2", "1"]


@pytest.mark.parametrize("change", [{"format": "future"}, {"source_latin1": "changed"},
                                    {"failed_trial": None}, {"diagnostics": []},
                                    {"values": [1, 2, float("inf")]},
                                    {"failed_trial": {"index": 4, "values": {"a": 2, "X": 1}}}])
def test_reject_inconsistent_study(partial, change):
    partial.write_text(json.dumps({**json.loads(partial.read_text()), **change}))
    with pytest.raises(ValueError):
        read_grid(partial)


def _legacy(path):
    record = json.loads(path.read_text())
    record.pop("stop")
    record.pop("record_sha256")
    return record


def test_pre_checkpoint_archives_remain_readable_without_an_engine(partial, monkeypatch):
    from xpplab import _engine
    monkeypatch.setattr(_engine, "Engine", lambda *a, **k: pytest.fail("reader opened the engine"))
    legacy = _legacy(partial)
    partial.write_text(json.dumps(legacy))
    stopped = read_grid(partial)
    assert stopped.stop == "failed" and stopped.completed == 3 and not stopped.complete
    assert stopped.status[1].tolist() == ["failed", "unrun", "unrun"]
    legacy.update(failed_trial=None, values=legacy["values"] + [1., 0.5, None], diagnostics=[None] * 6)
    partial.write_text(json.dumps(legacy))
    full = read_grid(partial)
    assert full.complete and full.completed == 6 and full.status[1, 2] == "unresolved"
    report = stopped.compare(full)
    assert not report["same_results"] and report["changed_status"] == 3
    assert report["measured_pairs"] == 2 and report["max_abs_difference"] == 0
    assert report["stop"] == ["failed", "completed"] and report["same_source"]
    assert report["coverage"] == [
        dict(measured=2, unresolved=1, failed=1, unrun=2),
        dict(measured=4, unresolved=2, failed=0, unrun=0),
    ]
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("change", [
    {"values": [True, None, 2]}, {"axes": [{"name": "a", "values": [1, True, 2]},
                                          {"name": "X", "values": [0, 1]}]},
    {"diagnostics": [{"samples": 0}, None, None]},
    {"diagnostics": [{"last_sample_time": None}, None, None]},
    {"diagnostics": [None, "bad", {}]}, {"diagnostics": [None, {"status": "bound"}, {}]},
    {"diagnostics": [{"message": "failed"}, {}, {}]}, {"diagnostics": [{"dt": float("nan")}, {}, {}]},
    {"failed_trial": None}, {"failed_trial": {"index": 4, "values": {"a": 3, "X": 1}}},
    {"stop": "budget"}, {"stop": "completed"}, {"stop": "cancelled"}, {"stop": "unknown"},
    {"settings": []}, {"transient": False},
])
def test_legacy_schema_cannot_turn_a_bad_trial_into_a_measurement(partial, change):
    partial.write_text(json.dumps({**_legacy(partial), **change}))
    with pytest.raises(ValueError):
        read_grid(partial)


def test_archive_rejects_duplicate_fields_and_result_or_diagnostic_edits(partial):
    initial = partial.read_text()
    record = json.loads(initial)
    for edits in ({"values": [1., None, 2.01]}, {"diagnostics": [{}, {}, {"samples": 41}]}):
        partial.write_text(json.dumps({**record, **edits}))
        with pytest.raises(ValueError, match="record hash"):
            read_grid(partial)
    record.pop("record_sha256")
    partial.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="record hash"):
        read_grid(partial)
    partial.write_text('{"format":"deceptive",' + initial[1:])
    with pytest.raises(ValueError, match="Duplicate field"):
        read_grid(partial)


def test_compare_measured_pairs_and_reject_misaligned_coordinates(partial):
    left = read_grid(partial)
    right = _legacy(partial)
    right["values"] = [3., 1., None]
    right["settings"]["options"]["DT"] /= 2
    partial.write_text(json.dumps(right))
    report = left.compare(partial)
    assert report["measured_pairs"] == 1 and report["max_abs_difference"] == 2.
    assert report["changed_status"] == 2 and report["changed_values"] == 1
    assert report["changed_settings"] == ["options"] and not report["same_results"]
    right["values"] = [None] * 3
    partial.write_text(json.dumps(right))
    report = left.compare(partial)
    assert report["measured_pairs"] == 0 and report["max_abs_difference"] is None
    right["axes"][0]["values"][1] = 2.5
    partial.write_text(json.dumps(right))
    with pytest.raises(ValueError, match="axes"):
        left.compare(partial)


def test_failed_atomic_publication_preserves_previous_snapshot(partial, monkeypatch):
    from xpplab import studies
    original = partial.read_bytes()
    record = read_grid(partial).record
    record.update(failed_trial=None, stop="checkpoint")
    def interrupted(*args):
        raise OSError("interrupted publication")
    monkeypatch.setattr(studies.os, "replace", interrupted)
    with pytest.raises(OSError, match="interrupted publication"):
        studies._save_grid(partial, record)
    assert partial.read_bytes() == original and os.listdir(partial.parent) == [partial.name]

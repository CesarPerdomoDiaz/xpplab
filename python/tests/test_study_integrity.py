"""Defensive consistency checks independent of a JSON record's checksum."""

from copy import deepcopy
import hashlib
import os

import numpy as np
import pytest

import xpplab as xs
from xpplab.basins import read_basins, run_basins
from xpplab.mcp import Session, ToolError
from xpplab.studies import _save_grid, read_grid, run_grid


LINE = "x'=k\npar k=0\n@ dt=.125,total=1\ndone\n"
X, Y = ("k", 1, 2, 2), ("X", 0, 1, 2)
SINK = "x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n"
AXES = {"X": [-1, 1], "Y": [-1, 1]}
SINK_OPTIONS = dict(starts=2, seed=17, radii=[.1, .1], dwell=1)


@pytest.fixture(scope="module")
def grid(tmp_path_factory):
    return run_grid(LINE, X, Y, "X", workdir=tmp_path_factory.mktemp("line"), max_trials=1)


@pytest.fixture(scope="module")
def basins(tmp_path_factory):
    return run_basins(SINK, AXES, workdir=tmp_path_factory.mktemp("sink"), **SINK_OPTIONS)


@pytest.fixture
def no_engine(monkeypatch):
    from xpplab import _engine
    monkeypatch.setattr(_engine, "Engine", lambda *a, **k: pytest.fail("unnecessary model execution"))


def check_rejected(tmp_path, record, reader, tool):
    path = tmp_path / "changed.json"
    _save_grid(path, record)
    with pytest.raises(ValueError):
        reader(path)
    session = Session(cwd=tmp_path, workdir=tmp_path)
    try:
        with pytest.raises(ToolError):
            getattr(session, tool)(path.name)
    finally:
        session.close()
    assert os.listdir(tmp_path) == [path.name]


@pytest.mark.parametrize("change", [
    None, {}, {"event": 1}, {"status": "event"}, {"status": "section"},
    {"status": "bound", "message": None}, {"samples": False}, {"nout": True},
    {"output_coordinate": "return_interval"}, {"output_coordinate": "iteration"},
    {"start_time": .75}, {"method": "adams"}, {"solver_time": None},
    {"requested_end_time": .125}, {"last_sample_time": None}, {"dt": 0.},
    {"solver_time": .125}, {"last_sample_time": -.125},
])
def test_bad_grid_diagnostic_is_never_a_measurement(grid, tmp_path, no_engine, change):
    record = deepcopy(grid.record)
    if change:
        record["diagnostics"][0].update(change)
    else:
        record["diagnostics"][0] = change
    check_rejected(tmp_path, record, read_grid, "grid_study")


@pytest.mark.parametrize("change", ["different_axis", "duplicate", "absent_binary", "bad_binary"])
def test_grid_settings_are_unambiguous(grid, tmp_path, no_engine, change):
    record = deepcopy(grid.record)
    if change == "different_axis":
        record["axes"][0]["name"] = "missing"
    elif change == "duplicate":
        record["settings"]["overrides"] = {"dt": .125, "DT": .25}
    elif change == "absent_binary":
        del record["settings"]["engine_sha256"]
    else:
        record["settings"]["engine_sha256"] = "z" * 64
    check_rejected(tmp_path, record, read_grid, "grid_study")


@pytest.mark.parametrize("values", [{"x": 1, "X": 2}, {"x ": 1}, {"x": "nan"},
                                   {"k": None}, {"method": "euler", "meth": "rk4"},
                                   {"nout": 1.5}, {"maxstor": 2**31}])
def test_conflicting_grid_inputs_are_rejected_before_loading(tmp_path, no_engine, values):
    with pytest.raises(ToolError):
        run_grid(LINE, X, Y, "X", workdir=tmp_path, values=values)


def test_failed_raw_measurement_cannot_replace_the_last_usable_grid(tmp_path, monkeypatch):
    calls = []
    original = xs.Model.run

    def missing(self, **kw):
        run = original(self, **kw)
        calls.append(run)
        if len(calls) == 2:
            run.diagnostics = None
        return run

    monkeypatch.setattr(xs.Model, "run", missing)
    with pytest.raises(ToolError, match="diagnostics"):
        run_grid(LINE, X, Y, "X", workdir=tmp_path, checkpoint_every=1)
    archive, = tmp_path.glob("*.json")
    partial = read_grid(archive)
    assert partial.stop == "checkpoint" and partial.completed == 1
    assert partial.status.tolist() == [["measured", "unrun"], ["unrun", "unrun"]]
    assert partial.resume().complete


@pytest.mark.parametrize("kind", ["grid", "basins"])
def test_interrupted_flush_preserves_old_json_and_cleans_temporary_output(
        grid, basins, kind, tmp_path, monkeypatch):
    from xpplab import studies
    study = grid if kind == "grid" else basins
    path = tmp_path / "archive.json"
    before = study.path.read_bytes()
    path.write_bytes(before)

    def interrupted(fd):
        raise KeyboardInterrupt

    monkeypatch.setattr(studies.os, "fsync", interrupted)
    with pytest.raises(KeyboardInterrupt):
        _save_grid(path, dict(study.record, xpplab="changed"))
    assert path.read_bytes() == before and os.listdir(tmp_path) == [path.name]


def test_nul_bytes_cannot_go_back_to_a_model_parser(grid, basins, tmp_path, no_engine):
    for study, reader in [(grid, read_grid), (basins, read_basins)]:
        path = tmp_path / "study.json"
        record = deepcopy(study.record)
        record["source_latin1"] += "\x00"
        record["source_sha256"] = hashlib.sha256(record["source_latin1"].encode("latin-1")).hexdigest()
        _save_grid(path, record)
        with pytest.raises(ValueError, match="null bytes"):
            reader(path).replay()


@pytest.mark.parametrize("change", [
    {"last_sample_time": .125}, {"solver_time": .125}, {"start_time": 1},
    {"nout": True}, {"samples": 2}, {"event": 1}, {"output_coordinate": "iteration"},
])
def test_incomplete_basin_times_or_counts_cannot_confirm_a_sink(basins, tmp_path, no_engine, change):
    record = deepcopy(basins.record)
    cell = record["stages"][0]["cells"][0]
    assert cell["label"] == 1 and cell["time"] == 4.
    cell["diagnostics"].update(change)
    check_rejected(tmp_path, record, read_basins, "basin_study")


@pytest.mark.parametrize("change", ["bound", "nonintegral_stride", "rejected_target", "duplicate"])
def test_basin_controls_and_newton_evidence_must_match(basins, tmp_path, no_engine, change):
    record = deepcopy(basins.record)
    if change == "bound":
        record["stages"][0]["options"]["bound"] *= 2
    elif change == "nonintegral_stride":
        record["settings"]["options"]["NOUT"] = 1.5
    elif change == "rejected_target":
        record["search"][0]["message"] = "Unresolved"
    else:
        assert record["search"][1]["status"] == "duplicate"
        record["search"][1]["state"][0] += 1e-5
    check_rejected(tmp_path, record, read_basins, "basin_study")


def test_two_requested_durations_must_give_distinct_stored_endpoints(tmp_path):
    longer = np.nextafter(4., 5.)
    assert longer > 4 and np.float32(longer) == np.float32(4.)
    with pytest.raises(ValueError, match="distinct durations"):
        run_basins(SINK, AXES, workdir=tmp_path, extended_total=longer, **SINK_OPTIONS)


def test_backward_sparse_and_nonzero_start_clocks_are_preserved(tmp_path):
    reverse = run_grid(LINE, X, Y, "X", values={"dt": -.125, "nout": 3},
                       measure="final", workdir=tmp_path)
    assert reverse.complete and reverse.values[0, 0] == -1.125
    forward = run_basins(SINK, AXES, workdir=tmp_path, values={"t0": .1, "dt": .1},
                          **SINK_OPTIONS)
    assert forward.counts["consistent"] == 4
    first = forward.record["stages"][0]["cells"][0]
    assert first["time"] == np.float32(first["diagnostics"]["solver_time"])


def test_label_differences_require_two_consistent_measurements(basins, tmp_path):
    paused = run_basins(SINK, AXES, workdir=tmp_path, max_stages=1, **SINK_OPTIONS)
    report = paused.compare(basins)
    assert report["changed_status"] == 4 and report["classified_pairs"] == 0
    assert report["changed_labels"] == 0
    assert basins.compare(basins.path)["classified_pairs"] == 4


def test_edited_views_cannot_masquerade_as_observations(grid, basins, tmp_path, no_engine):
    changed = read_grid(grid.path)
    changed.status[1, 0] = "measured"
    changed.values[1, 0] = 123.
    with pytest.raises(ValueError, match="edited"):
        changed.compare(grid)
    with pytest.raises(ValueError, match="edited"):
        changed.plot()

    edited = read_basins(basins.path)
    edited.labels[0, 0] = 0
    with pytest.raises(ValueError, match="edited"):
        basins.compare(edited)
    with pytest.raises(ValueError, match="edited"):
        edited.to_csv(tmp_path / "edited.csv")
    assert not (tmp_path / "edited.csv").exists()
    with pytest.raises(ValueError, match="edited"):
        edited.plot()


@pytest.mark.parametrize("kind,value", [("period", 0), ("period", 1), ("peak_to_peak", -1)])
def test_extrema_and_period_require_physically_possible_observations(grid, tmp_path, no_engine,
                                                                    kind, value):
    record = deepcopy(grid.record)
    record["measure"] = kind
    record["values"][0] = value
    record["diagnostics"][0]["samples"] = 5
    check_rejected(tmp_path, record, read_grid, "grid_study")


def test_collapsed_output_times_are_not_a_zero_period():
    from xpplab.studies import grid_measure
    # At this origin even consecutive integer times can collapse in binary32.
    t = (2**30 + np.arange(6)).astype(np.float32).astype(float)
    assert np.unique(t).size == 1
    run = xs.Trajectory({"T": t, "X": np.tile([-1., 1.], 3)})
    assert np.isnan(grid_measure(run, "X", "period"))
    assert grid_measure(run, "X", "peak_to_peak") == 2.

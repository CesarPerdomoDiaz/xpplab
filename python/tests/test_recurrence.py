"""Reference dynamics and negative controls for finite-time basin follow-ups."""

from copy import deepcopy
import csv
from types import SimpleNamespace

import numpy as np
import pytest

from xpplab import Trajectory, _returns
from xpplab.basins import run_basins
from xpplab.recurrence import read_returns, run_returns
from xpplab.studies import _save_grid


RADIAL = """# Two radius scales and a rotating field
r2=x*x+y*y
g=(r2-.25)*(1-r2)
x'=g*x-y
y'=g*y+x
init x=.1,y=0
@ total=64,dt=.03125,nout=1,maxstor=10000
done
"""
SHIFTED = """u=(x-2)/2
v=(y+1)/.5
s=u*u+v*v
g=(s-.25)*(1-s)
x'=2*(g*u-w*v)
y'=.5*(g*v+w*u)
par w=1.5
init x=2,y=-1
@ total=48,dt=.015625,nout=2,maxstor=16000,t0=.125
done
"""
SPIRAL = """x'=-a*x-y
y'=x-a*y
par a=.01
@ total=64,dt=.03125,maxstor=10000
done
"""
SMALL = {"x": [0., .5, 1.], "y": [0., .125]}
OUTER = {"x": [.75, 1.], "y": [0., .125]}
OPTIONS = dict(radii=[.005, .005], dwell=1., guesses=[dict(x=0., y=0.)])
SECTION = dict(axis="y", min_speed=.2, min_excursion=.1,
               state_tolerance={"x": .001, "y": .001}, time_tolerance=.001)


@pytest.fixture(scope="module")
def basin(tmp_path_factory):
    return run_basins(RADIAL, SMALL, workdir=tmp_path_factory.mktemp("radial"), **OPTIONS)


@pytest.fixture(scope="module")
def study(basin):
    return run_returns(basin, workdir=basin.path.parent, **SECTION)


def test_radial_attractor_and_unstable_circle_stay_distinct_from_basin_labels(basin, study):
    # dr/dt=r(r^2-1/4)(1-r^2) and dtheta/dt=1, with r=1/2 unstable.
    assert basin.status.tolist() == [["consistent", "unresolved", "unresolved"]] * 2
    assert study.record["basins"] == basin.record and study.stop == "completed"
    assert study.counts == dict(repeatable=3, unresolved=1, failed=0, excluded=2, unrun=0)
    assert [c["index"] for c in study.record["cells"]] == [1, 2, 4, 5]
    boundary, *outside = study.record["cells"]
    assert boundary["summary"]["mean_return_time"] is None
    assert boundary["summary"]["status"] == "unresolved"
    assert all(boundary["summary"]["reasons"])
    for item in outside:
        j, i = divmod(item["index"], len(SMALL["x"]))
        phase = np.arctan2(SMALL["y"][j], SMALL["x"][i])
        summary = item["summary"]
        assert summary["status"] == "repeatable"
        assert summary["mean_return_time"] == pytest.approx(2*np.pi, abs=2e-6)
        for stage, dt, total in zip(item["stages"], [1/32, 1/64, 1/64], [64, 64, 128]):
            assert stage["ordinary"]["dt"] == dt
            assert stage["ordinary"]["samples"] == 1 + total/dt
            assert stage["section"]["poincare_mode"] == 1
            assert stage["sampled_count"] == stage["section"]["samples"]
            assert len(stage["hits"]) == 5 and len(stage["excursions"]) == 4
            for hit in stage["hits"]:
                t, x, y = hit["crossing"]
                assert t >= total/2
                assert abs(np.sin(t + phase)) < 1e-5 and np.cos(t + phase) > 0
                assert abs(x-1) < dt**2 / 7 and abs(y) < 1e-7
                assert hit["speed"] == pytest.approx(x, abs=1e-7)
                assert hit["left"][0] <= t <= hit["right"][0]
    with study.path.with_suffix(".csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 6 and rows[0]["return_status"] == "excluded"
    assert rows[1]["mean_return_time"] == "" and rows[1]["return_status"] == "unresolved"
    assert rows[2]["basin_status"] == "unresolved" and rows[2]["return_status"] == "repeatable"
    assert abs(float(rows[2]["mean_return_time"]) - 2*np.pi) < 2e-6


def test_falling_section_with_shifted_axes_and_nonzero_start(tmp_path):
    # Reversed basin axes, anisotropic coordinates, angular speed 1.5.
    axes = {"y": [-1., -.875], "x": [3.5, 4.]}
    initial = run_basins(SHIFTED, axes, workdir=tmp_path,
                         **dict(OPTIONS, guesses=[dict(x=2., y=-1.)]))
    settings = dict(SECTION, axis="x", level=2., direction="falling",
                    state_tolerance={"x": .002, "y": .002})
    checked = run_returns(initial.path, workdir=tmp_path, **settings)
    assert checked.counts["repeatable"] == 4
    for cell in checked.record["cells"]:
        assert cell["summary"]["mean_return_time"] == pytest.approx(2*np.pi/1.5, abs=2e-6)
        for stage in cell["stages"]:
            assert stage["ordinary"]["start_time"] == .125
            assert stage["section"]["poincare_variable"] == 1
            for point in stage["hits"]:
                _, y, x = point["crossing"]
                assert abs(y+.5) < .00005 and x == 2.
                assert point["speed"] == pytest.approx(-3., abs=.0003)


@pytest.mark.parametrize("rate,expected", [(.01, "state_drift"), (.00002, "duration"),
                                            (.000005, "repeatable")])
def test_exact_spiral_exposes_drift_and_the_limit_of_a_finite_check(rate, expected, tmp_path):
    # All three systems approach the origin. A very weakly damped transient
    # can pass every finite tolerance in the protocol.
    initial = run_basins(SPIRAL, OUTER, workdir=tmp_path, **OPTIONS, values={"a": rate})
    result = run_returns(initial, workdir=tmp_path, max_cells=1,
                         **dict(SECTION, min_speed=.001, min_excursion=.001))
    cell, = result.record["cells"]
    summary = cell["summary"]
    if expected == "repeatable":
        assert summary["status"] == expected
        assert summary["mean_return_time"] == pytest.approx(2*np.pi, abs=2e-6)
    else:
        assert summary["status"] == "unresolved" and summary["mean_return_time"] is None
        if expected == "duration":
            assert summary["disagreement"] == "duration" and not any(summary["reasons"])
        else:
            assert summary["reasons"] == [expected] * 3
    for stage in cell["stages"]:
        for event in stage["hits"]:
            t, x, _ = event["crossing"]
            assert x == pytest.approx(.75*np.exp(-rate*t), abs=1.2e-4)
    assert result.record["basins"] == initial.record and initial.counts["unresolved"] == 4


@pytest.mark.parametrize("change,reason", [
    ({"time_tolerance": 1e-8}, "storage_precision"),
    ({"min_speed": 1.1}, "low_transverse_speed"),
    ({"min_excursion": 1.1}, "small_excursion"),
    ({"intervals": 6}, "insufficient_late_returns"),
    ({"intervals": 12}, "insufficient_returns"),
    ({"level": 1.}, "insufficient_returns"),
])
def test_resolution_grazing_and_partial_windows_do_not_give_a_time(basin, tmp_path, change, reason):
    result = run_returns(basin, workdir=tmp_path, max_cells=2, **dict(SECTION, **change))
    positive_radius = result.record["cells"][1]["summary"]
    assert positive_radius["reasons"][0] == reason
    assert positive_radius["mean_return_time"] is None
    assert not result.counts["repeatable"]


def test_exact_hits_need_an_isolated_forward_crossing():
    plain = {"samples": 5, "dt": .125, "start_time": 0., "requested_end_time": .5}
    hit = dict(left=[.125, 1., -.125], right=[.25, 1., 0.], index=1, speed=1.,
               following=.125, crossing=[.25, 1., 0.])
    opts = dict(SECTION, direction="rising", level=0.)
    limits = np.array([.001]*3)
    assert _returns._event_check(hit, plain, 2, opts, limits) is None
    # The RHS speed alone cannot override an unresolved sampled slope.
    slow = dict(hit, left=[.125, 1., -.001])
    assert _returns._event_check(slow, plain, 2, opts, limits) == "low_transverse_speed"
    for following in (0., -.125):
        issue = _returns._event_check(dict(hit, following=following), plain, 2, opts, limits)
        assert issue == "grazing_or_unconfirmed"


def test_resume_and_replay_work_from_the_copied_archive_alone(basin, study, tmp_path):
    source = basin.path.read_bytes()
    early = run_returns(basin, workdir=tmp_path, max_cells=1, **SECTION)
    assert early.stop == "budget" and early.counts["unrun"] == 3
    with early.path.with_suffix(".csv").open(newline="") as file:
        table = list(csv.DictReader(file))
    assert table[2]["return_status"] == "unrun" and not table[2]["baseline_section_crossings"]
    moved = tmp_path / "elsewhere" / "portable.json"
    moved.parent.mkdir()
    original = early.path.read_bytes()
    moved.write_bytes(original)
    first = read_returns(moved)
    resumed = first.resume(max_cells=2)
    assert resumed.stop == "budget" and resumed.counts["unrun"] == 1
    assert resumed.path.parent == moved.parent
    complete = resumed.resume()
    assert complete.compare(study)["same_results"]
    assert first.compare(complete)["same_results"] is False
    assert first.replay().compare(first)["same_results"]
    assert complete.replay().compare(complete)["same_results"]
    assert moved.read_bytes() == original and basin.path.read_bytes() == source
    with pytest.raises(ValueError, match="paused"):
        complete.resume()
    with pytest.raises(FileExistsError):
        complete.to_csv(moved)
    assert moved.read_bytes() == original


def test_interrupted_second_cell_leaves_the_first_as_a_usable_checkpoint(
        basin, study, tmp_path, monkeypatch):
    original = _returns._observe

    def interrupt(model, basins, index, stage, request):
        if index == 2 and stage == 1:
            raise KeyboardInterrupt
        return original(model, basins, index, stage, request)

    monkeypatch.setattr(_returns, "_observe", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_returns(basin, workdir=tmp_path, **SECTION)
    path, = list(tmp_path.iterdir())
    first = read_returns(path)
    assert first.stop == "checkpoint" and first.counts["unrun"] == 3
    monkeypatch.setattr(_returns, "_observe", original)
    assert first.resume().compare(study)["same_results"]


@pytest.mark.parametrize("failure", ["off", "section", "endpoint", "sample_count"])
def test_failed_or_changed_trajectory_has_no_accepted_section_result(
        basin, tmp_path, monkeypatch, failure):
    original = _returns._run

    def alter(model, mode, opts):
        run = original(model, mode, opts)
        if mode == failure:
            return SimpleNamespace(diagnostics=dict(run.diagnostics, status="bound", message="out of bounds"))
        if mode == "off" and failure == "endpoint":
            run["X"][-1] += .125
        if mode == "section" and failure == "sample_count":
            # Simulate one section event hidden by rounding in ordinary output.
            data = Trajectory({name: run[name][:-1] for name in run.columns})
            data.diagnostics = dict(run.diagnostics, samples=len(data), last_sample_time=float(data.t[-1]))
            return data
        return run

    monkeypatch.setattr(_returns, "_run", alter)
    result = run_returns(basin, workdir=tmp_path, **SECTION)
    expected = "unresolved" if failure == "sample_count" else "failed"
    assert result.counts[expected] == 4
    assert result.stop == ("completed" if expected == "unresolved" else "failed")
    for cell in result.record["cells"]:
        assert cell["summary"]["mean_return_time"] is None
        assert all(not stage["hits"] for stage in cell["stages"])


@pytest.mark.parametrize("change", ["speed", "state", "time", "missing", "interval", "index",
                                    "bracket", "excursion", "orientation", "nout", "step", "total",
                                    "false_mean", "parent", "unsampled", "stop"])
def test_untrusted_or_changed_evidence_is_rejected_without_running_a_model(
        study, tmp_path, monkeypatch, change):
    record = deepcopy(study.record)
    cell = record["cells"][1]
    stage = cell["stages"][0]
    hit = stage["hits"][0]
    if change == "speed":
        hit["speed"] = -.01
    elif change == "state":
        hit["crossing"][1] = .5
    elif change == "time":
        hit["crossing"][0] += .1
    elif change == "missing":
        stage["hits"].pop()
    elif change == "interval":
        stage["excursions"].pop()
    elif change == "index":
        hit["index"] += 1
    elif change == "bracket":
        hit["left"][2] = .01
    elif change == "excursion":
        stage["excursions"][0] = [-.02, .02]
    elif change == "orientation":
        stage["section"]["poincare_sign"] = -1
    elif change == "nout":
        stage["ordinary"]["nout"] = True
    elif change == "step":
        stage["ordinary"]["dt"] *= 2.
    elif change == "total":
        stage["section"]["solver_time"] = 1.
    elif change == "false_mean":
        cell["summary"]["mean_return_time"] = 1.
    elif change == "parent":
        record["basins"]["source_latin1"] += "# changed"
    elif change == "unsampled":
        record["cells"][0]["index"] = 0
    else:
        record["cells"].pop()
    path = tmp_path / "changed.json"
    _save_grid(path, record)
    monkeypatch.setattr(_returns, "Model", lambda *a, **k: pytest.fail("opened model"))
    assert read_returns(study.path).compare(study)["same_results"]
    with pytest.raises(ValueError):
        read_returns(path)


@pytest.mark.parametrize("change", [
    {"min_speed": 0.}, {"min_excursion": np.nan}, {"state_tolerance": {"x": 1.}},
    {"state_tolerance": {"x": .1, "X": .1, "y": .1}}, {"time_tolerance": -.01},
    {"intervals": True}, {"intervals": 2}, {"direction": "either"}, {"axis": "z"},
    {"level": None}, {"max_cells": 0}, {"max_cells": True},
])
def test_malformed_requests_do_not_start_a_study(basin, tmp_path, change):
    with pytest.raises(ValueError):
        run_returns(basin, workdir=tmp_path, **dict(SECTION, **change))
    assert not list(tmp_path.iterdir())


def test_edited_arrays_and_pending_basins_cannot_be_substituted(basin, tmp_path):
    paused = run_basins(RADIAL, SMALL, max_stages=1, workdir=tmp_path, **OPTIONS)
    with pytest.raises(ValueError, match="No unresolved"):
        run_returns(paused, workdir=tmp_path, **SECTION)
    from xpplab.basins import read_basins
    altered = read_basins(basin.path)
    altered.status[0, 0] = "unresolved"
    with pytest.raises(ValueError, match="edited"):
        run_returns(altered, workdir=tmp_path, **SECTION)


def test_versions_and_snapshots_must_match_to_resume(basin, tmp_path):
    early = run_returns(basin, max_cells=1, workdir=tmp_path, **SECTION)
    old = deepcopy(early.record)
    old["numpy"] = "previous"
    _save_grid(early.path, old)
    with pytest.raises(ValueError, match="changed"):
        early.resume()
    previous = read_returns(early.path)
    with pytest.raises(ValueError, match="same engine"):
        previous.resume()
    rerun = previous.replay()
    comparison = previous.compare(rerun)
    assert comparison["same_results"] and not comparison["same_software"]

def test_consistent_and_targetless_runs_are_ineligible_without_execution(tmp_path, monkeypatch):
    axes = {"x": [-1, 1], "y": [-1, 1]}
    sink = run_basins("x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n", axes, workdir=tmp_path,
                      **dict(OPTIONS, radii=[.1, .1]))
    center = run_basins("x'=-y\ny'=x\n@ total=4,dt=.125\ndone\n", axes, workdir=tmp_path, **OPTIONS)
    assert sink.counts["consistent"] == 4 and center.counts["no_targets"] == 4
    monkeypatch.setattr(_returns, "Model", lambda *a, **k: pytest.fail("unexpected engine load"))
    for source in (sink, center):
        with pytest.raises(ValueError, match="No unresolved"):
            run_returns(source.path, workdir=tmp_path, **SECTION)


def test_comparison_does_not_conflate_different_tolerances(basin, study, tmp_path):
    changed = run_returns(basin, workdir=tmp_path, **dict(SECTION, time_tolerance=.002))
    assert changed.counts == study.counts
    report = changed.compare(study)
    assert report["same_basins"] and not report["same_request"] and not report["same_results"]

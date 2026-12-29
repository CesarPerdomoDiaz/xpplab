"""Negative controls for the optional import replay. No Java or SBML download."""

from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from xpplab import Trajectory


@pytest.fixture(autouse=True)
def tool_path(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))


def trajectory(**changes):
    info = dict(backend="native", method="cvode", status="completed", event=0, message=None,
                samples=3, requested_end_time=1, solver_time=1, last_sample_time=1,
                effective_rtol=1e-10, effective_atol=1e-12)
    return Trajectory({"T": np.array([0, .5, 1]), "X": np.array([1., 2., 3.])}, diagnostics=info | changes)


@pytest.mark.parametrize("changes", [
    {"status": "bound"}, {"event": 1}, {"message": "stopped"}, {"samples": 2},
    {"method": "rungekutta"}, {"solver_time": .5}, {"last_sample_time": .5},
    {"backend": "rust"}, {"requested_end_time": 2},
])
def test_complete_looking_output_cannot_hide_a_failed_run(changes):
    from import_observations import require_trajectory

    with pytest.raises(ValueError):
        require_trajectory(trajectory(**changes), np.array([0, .5, 1]), backend="native",
                           method="cvode", atol=1e-7)


def test_sbml_observations_and_tolerances(tmp_path):
    from sbml_conformance import compare_case

    (tmp_path / "test-settings.txt").write_text(
        "start: 0\nduration: 1\nsteps: 2\nvariables: x\namount: x\nconcentration:\n"
        "absolute: 0.001\nrelative: 0.0001\n")
    (tmp_path / "test-results.csv").write_text("time,x\n0,1\n0.5,2\n1,3\n")
    translated = SimpleNamespace(source="", amounts={"x": "X"})
    report = {}
    assert compare_case(tmp_path, "test", translated, lambda *_: trajectory(), report=report) == 0
    assert report == dict(samples=3, observations=3, variables=["x"], first_time=0, last_time=1,
                          method="cvode", termination="completed")
    with pytest.raises(ValueError, match="integration tolerances"):
        compare_case(tmp_path, "test", translated, lambda *_: trajectory(effective_atol=1e-5))
    for column, value, message in [("X", np.nan, "nonfinite"), ("T", .4, "grid"), ("X", 2.01, "allowed")]:
        run = trajectory()
        run[column][1] = value
        with pytest.raises(ValueError, match=message):
            compare_case(tmp_path, "test", translated, lambda *_: run)


def test_jlems_needs_each_time_and_state():
    from compare_neuroml_iaf import reference_grid

    trace = np.array([[0, .05, .1], [-.06, -.055, -.05]])
    np.testing.assert_array_equal(reference_grid(trace, 50, False), [0, 50, 100])
    early = trace.copy()
    early[0, -1] -= 1e-9  # A point just short of 100 ms would trigger extrapolation.
    for damaged in (trace[:, :-1], trace[:, [0, 0, 2]], trace[:1], trace + np.nan, early):
        with pytest.raises(ValueError, match="jLEMS"):
            reference_grid(damaged, 50, False)
    with pytest.raises(ValueError, match="jLEMS"):
        reference_grid(trace, 50, True)


@pytest.mark.parametrize("lines", [["1 .025"], ["0 .1 0"], ["0 nan"], ["0 .11"],
                                   ["0 -.025"], ["0 .02", "0 .01"], ["0 .02", "0 .02"]])
def test_jlems_rejects_malformed_or_unordered_spikes(lines):
    from compare_neuroml_iaf import spike_times

    np.testing.assert_array_equal(spike_times(["0\t.025", "", "0 .075"]), [25, 75])
    with pytest.raises(ValueError, match="jLEMS"):
        spike_times(lines)


def test_suite_digest_covers_tolerances_observations_and_refusals(tmp_path):
    from qualify_imports import suite_digest

    case = tmp_path / "00001"
    case.mkdir()
    files = [case / f"00001-{suffix}" for suffix in ("settings.txt", "results.csv", "sbml-l3v2.xml")]
    for path in files:
        path.write_bytes(b"pinned\n")
    original = suite_digest(tmp_path)
    for path in files:
        path.write_bytes(b"pinned\r\n")
        assert suite_digest(tmp_path) == original
        path.write_bytes(b"changed\n")
        assert suite_digest(tmp_path) != original
        path.write_bytes(b"pinned\n")


def test_partial_or_replaced_report_cannot_pass(tmp_path, monkeypatch):
    from qualify_imports import main, neuroml_totals, rust_totals, sbml_totals, SUITE_REVISION

    with pytest.raises(ValueError, match="SBML inventory"):
        sbml_totals({"pinned_mismatches": [], "counts": {}, "cases": {}})
    with pytest.raises(ValueError, match="jLEMS"):
        neuroml_totals({"cases": []})
    with pytest.raises(ValueError, match="Rust"):
        rust_totals({"suite_revision": SUITE_REVISION, "binaries": {}, "sbml": {}}, {}, {})

    output = tmp_path / "previous.json"
    output.write_text("previous")
    monkeypatch.setattr(sys, "argv", ["qualify_imports", "--suite", str(tmp_path), "--jar", "absent",
                                     "--engine", "absent", "--output", str(output)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2 and output.read_text() == "previous"

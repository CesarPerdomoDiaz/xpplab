"""Cellwise archive comparisons, from direct use through MCP and desktop."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from xpplab._study_view import snapshot
from xpplab.basins import run_basins
from xpplab.mcp import Session, ToolError
from xpplab.studies import _grid_record, _save_grid, compare_cells, read_grid


def grid(tmp_path, name, values, *, source="closed", x=(2., 2., 1.), transient=0):
    path = tmp_path / (name + ".json")
    settings = dict(model="grid.ode", parameters={"K": 1.}, initial_conditions={"X": 1.},
                    backend="c", engine="test", api=30, options={"DT": .1},
                    parameter_set=None, overrides={})
    axes = [dict(name="K", values=list(x)), dict(name="X", values=[0., .125])]
    record = _grid_record(source, settings, axes, "X", "final", transient)
    record.update(values=values, diagnostics=[{}]*len(values), stop="budget")
    _save_grid(path, record)
    return read_grid(path)


@pytest.fixture
def pair(tmp_path):
    return (grid(tmp_path, "A", [0., 4., None, 2.]),
            grid(tmp_path, "B", [-0., 1., None, None, 5.], source="different"))


def test_repeated_axes_signed_zero_and_partial_coverage(pair, tmp_path):
    a, b = pair
    delta = compare_cells(a, b)
    assert delta.summary == a.compare(b) and not delta.summary["same_source"]
    assert delta.summary["changed_values"] == 2 and delta.summary["changed_status"] == 2
    assert [r[8] for r in delta.rows] == [
        "value_changed", "value_changed", "no_pair", "status_changed", "status_changed", "no_pair"]
    assert [r[9] for r in delta.rows] == [0., -3., None, None, None, None]
    assert np.signbit(delta.rows[0][7])
    assert delta.rows[3][6:8] == (2., None) and delta.rows[4][6:8] == (None, 5.)
    file = tmp_path / "aligned.csv"
    delta.to_csv(file)
    assert delta.to_csv().encode("utf-8") == file.read_bytes()
    with pytest.raises(FileExistsError):
        delta.to_csv(file)
    header, *rows = csv.reader(delta.to_csv().splitlines())
    assert header[:4] == ["row", "column", "x(K)", "y(X)"]
    assert [r[1] for r in rows] == ["1", "2", "3"]*2
    assert all(r[-1] == "" for r in rows[2:])
    payload = snapshot(b.path, a.path, a.fingerprint)
    assert payload.startswith(f"XPPLAB-COMPARE/1\t{b.fingerprint}\t")
    assert a.fingerprint in payload.splitlines()[0] and "model source" in payload.splitlines()[1]
    assert payload.endswith(delta.to_csv())
    with pytest.raises(ValueError, match="changed on disk"):
        snapshot(b.path, a.path, b.fingerprint)


def test_comparison_refuses_bad_archive_misalignment_and_overflow(pair, tmp_path):
    first, second = pair
    with pytest.raises(ValueError, match="different axes"):
        compare_cells(first, grid(tmp_path, "other", [0.], x=(2., 1., 1.)))
    with pytest.raises(ValueError, match="different transient"):
        compare_cells(first, grid(tmp_path, "another", [2.], transient=.1))
    with pytest.raises(ValueError, match="binary64"):
        compare_cells(grid(tmp_path, "large", [1e308]), grid(tmp_path, "small", [-1e308]))
    with pytest.raises(ValueError, match="two GridStudy"):
        compare_cells(first, second.path)
    first.values[0, 0] = 50
    with pytest.raises(ValueError, match="edited"):
        compare_cells(first, second)
    changed = second.record
    changed["values"][0] = .2
    second.path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        snapshot(second.path, first.path, first.fingerprint)


def compare_through_mcp(session, path, other, method):
    out = method(str(path), "compare", other=str(other))
    namespace = {}
    exec(out["python"], namespace)
    assert namespace["comparison"] == out["comparison"]
    assert namespace["comparison_csv"].encode() == Path(out["comparison_csv"]).read_bytes()
    return out


def test_grid_mcp_binds_both_archives(pair, tmp_path):
    first, second = pair
    session = Session(tmp_path)
    try:
        result = compare_through_mcp(session, first.path, second.path, session.grid_study)
        assert result["comparison"]["changed_status"] == 2
        second.record["values"][1] = .2
        _save_grid(second.path, second.record)
        with pytest.raises(ValueError, match="archive has changed"):
            exec(result["python"], {})
        with pytest.raises(ToolError, match="different axes"):
            session.grid_study(str(first.path), "compare",
                               other=str(grid(tmp_path, "mixed", [0.], x=(0., 1., 2.)).path))
    finally:
        session.close()


def test_basin_numbers_require_identical_ordered_targets(tmp_path):
    source = "x'=x-x^3\ny'=-y\n@ total=5,dt=.125\ndone\n"
    guesses = [{"x": -1, "y": 0}, {"x": 1, "y": 0}]

    def basin(guesses, **kw):
        return run_basins(source, {"x": [-1, 0, 1], "y": [-1, 1]}, guesses=guesses,
                          radii=[.1, .1], dwell=1, workdir=tmp_path, **kw)

    a, b = basin(guesses), basin(guesses[::-1])
    comparison = compare_cells(a, b)
    assert [r[8] for r in comparison.rows] == ["different_targets", "no_pair", "different_targets"]*2
    assert comparison.summary["changed_labels"] is None
    assert all(r[9] is None for r in comparison.rows)
    same = compare_cells(a, a)
    assert [r[8] for r in same.rows] == ["same", "no_pair", "same"]*2
    part = basin(guesses, max_stages=1)
    assert all(r[8] == "status_changed" for r in compare_cells(part, a).rows)
    with pytest.raises(ValueError, match="two GridStudy"):
        compare_cells(a, grid(tmp_path, "not-basins", [0.]))
    payload = snapshot(b.path, a.path, a.fingerprint)
    assert "labels not comparable" in payload.splitlines()[1]
    assert payload.endswith(comparison.to_csv())
    session = Session(tmp_path)
    try:
        result = compare_through_mcp(session, a.path, b.path, session.basin_study)
        assert not result["comparison"]["same_targets"]
    finally:
        session.close()


def test_overflow_rejected_even_without_hardware_exception_flags(tmp_path, monkeypatch):
    from contextlib import nullcontext

    near_limit = np.finfo(float).max
    a = grid(tmp_path, "max", [1., near_limit, 3.])
    b = grid(tmp_path, "min", [2., -near_limit, 4.])
    zero = grid(tmp_path, "zero", [0., 0., 0.])
    with np.errstate(over="ignore"):
        # Simulate the missing floating-point status flags seen under Valgrind.
        monkeypatch.setattr(np, "errstate", lambda **kw: nullcontext())
        for first, second in ((a, b), (b, a)):
            with pytest.raises(ValueError, match="binary64"):
                first.compare(second)
            with pytest.raises(ValueError, match="binary64"):
                compare_cells(first, second)
        assert compare_cells(zero, a).rows[1][-1] == near_limit

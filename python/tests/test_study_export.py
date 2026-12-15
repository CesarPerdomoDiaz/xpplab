"""Lossless, data-only interchange with the desktop study viewer."""
import csv
import json
import math
import sys

import numpy as np
import pytest

from xpplab._study_view import main, snapshot
from xpplab.studies import _save_grid, _write_grid, read_grid


@pytest.fixture
def grid(tmp_path):
    path = tmp_path / "estudio á.json"
    settings = dict(model="archive.ode", parameters={"K": 1.}, initial_conditions={"X": 1.},
                    backend="c", engine="test", api=30, options={"DT": .1},
                    parameter_set=None, overrides={})
    axes = [dict(name="K", values=[3., math.nextafter(1., 2.), -4.25]),
            dict(name="X", values=[0., .125])]
    failure = dict(index=4, values={"K": 3., "X": .125}, message="Stopped\nAt\tX")
    _write_grid(path, "never run this model", settings, axes, "X", "period", .125,
                [-0., None, math.pi], [{}] * 3, failure)
    return path


def test_status_is_distinct_from_the_value_and_source_is_not_transferred(grid, tmp_path):
    study = read_grid(grid)
    payload = snapshot(grid)
    header, reason, data = payload.split("\n", 2)
    assert header.split("\t") == ["XPPLAB-STUDY/1", study.fingerprint, "failed", "3", "2",
                                   "K", "X", "period", "X", "0.125"]
    assert reason == "Stopped At X" and "never run this model" not in payload
    assert data == study.to_csv()
    output = tmp_path / "cells.csv"
    assert study.to_csv(output) is None
    assert output.read_bytes() == data.encode()
    with pytest.raises(FileExistsError):
        study.to_csv(output)
    with pytest.raises(FileExistsError):
        study.to_csv(grid)
    assert read_grid(grid).fingerprint == study.fingerprint
    title, *rows = csv.reader(data.splitlines())
    assert title == ["row", "column", "x(K)", "y(X)", "status", "period(X)", "transient"]
    assert [r[4] for r in rows] == ["measured", "unresolved", "measured", "failed", "unrun", "unrun"]
    assert [r[5] for r in rows] == ["-0", "", format(math.pi, ".17g"), "", "", ""]
    assert [float(r[2]) for r in rows] == [3., math.nextafter(1., 2.), -4.25] * 2
    assert np.signbit(float(rows[0][5]))


def test_export_detects_edits_and_replay_binds_the_whole_artifact(grid):
    study = read_grid(grid)
    before = study.fingerprint
    study.values[0, 0] = 50
    with pytest.raises(ValueError, match="edited"):
        study.to_csv()
    study = read_grid(grid)
    study.status[1, 0] = "measured"
    with pytest.raises(ValueError, match="edited"):
        study.to_csv()
    study.record["diagnostics"][0]["samples"] = 25
    assert study.fingerprint != before
    with pytest.raises(ValueError, match="hash mismatch"):
        study.to_csv()


def test_payload_rejects_control_labels_and_bad_hashes(grid, capsys, monkeypatch):
    record = read_grid(grid).record
    record["variable"] = "output\nforged"
    _save_grid(grid, record)
    with pytest.raises(ValueError, match="column name"):
        snapshot(grid)
    record["values"][0] = 40
    grid.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["_study_view", str(grid)])
    assert main() == 1
    output = capsys.readouterr()
    assert not output.out and "hash mismatch" in output.err


def _basins(tmp_path, **options):
    from xpplab.basins import run_basins
    defaults = dict(model="x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n",
                    axes={"y": [-1., -.5, 0., .5, 1.], "x": [-1., -.5, 0., .5, 1.]},
                    guesses=[{"x": 0, "y": 0}], radii=[.1, .1], dwell=1., workdir=tmp_path)
    return run_basins(**{**defaults, **options})


@pytest.mark.parametrize("options, expected", [
    ({"refine": True}, {"consistent": 9, "unsampled": 16}),
    ({"max_stages": 1}, {"pending": 25}),
    ({"values": {"nout": 6}}, {"incomplete_output": 25}),
    ({"model": "x'=x\ny'=-y\n@ total=4,dt=.125\ndone\n"}, {"no_targets": 25}),
])
def test_basin_snapshot_keeps_ambiguity_and_every_window(tmp_path, monkeypatch, options, expected):
    from xpplab import Model
    from xpplab.basins import read_basins
    study = _basins(tmp_path, **options)
    monkeypatch.setattr(Model, "__init__", lambda *a, **k: pytest.fail("The viewer opened a model"))
    data = snapshot(study.path)
    header, reason, *rows = data.split("\n")
    header = header.split("\t")
    assert header[:7] == ["XPPLAB-BASIN/1", study.fingerprint, study.stop, "5", "5", "Y", "X"]
    assert header[7:] == [str(len(study.record["stages"])), "0" if "no_targets" in expected else "1", "1"]
    assert "Sampled windows checked" in reason and "total=4" not in data
    cells = [r.split("\t") for r in rows[int(header[8]):int(header[8])+25]]
    assert all(len(c) == 9 for c in cells)
    assert {s: sum(c[2] == s for c in cells) for s in expected} == expected
    for cell in cells:
        if cell[2] == "consistent":
            assert cell[3:6] == ["1", "0", "0"]
            assert all("samples" in summary for summary in cell[6:])
        else:
            assert cell[3:6] == ["", "-", "-"]
    assert data.endswith(study.to_csv())
    csv_path = tmp_path / "view.csv"
    assert study.to_csv(csv_path) == csv_path
    assert csv_path.read_bytes() == study.to_csv().encode("utf-8")
    assert read_basins(study.path).fingerprint == study.fingerprint
    with pytest.raises(FileExistsError):
        study.to_csv(csv_path)
    study.labels[0, 0] = 4
    with pytest.raises(ValueError):
        study.to_csv()


def test_basin_snapshot_marks_legacy_windows_and_checks_evidence(tmp_path):
    study = _basins(tmp_path)
    before = study.fingerprint
    legacy = study.record["stages"][0]
    del legacy["dwell_evidence"]
    for row in legacy["cells"]:
        del row["dwell"]
    _save_grid(study.path, study.record)
    assert study.fingerprint != before
    text = snapshot(study.path)
    assert "Legacy windows without bounds: 25" in text
    assert text.count("window unavailable") == 25
    assert text.endswith(study.to_csv())
    study.record["stages"][1]["cells"][0]["dwell"]["samples"] = 1
    _save_grid(study.path, study.record)
    with pytest.raises(ValueError):
        snapshot(study.path)

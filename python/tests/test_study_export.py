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

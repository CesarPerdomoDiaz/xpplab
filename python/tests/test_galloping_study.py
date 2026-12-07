import csv
import json
import runpy
from pathlib import Path

import numpy as np
import pytest


def test_galloping_study(tmp_path):
    pytest.importorskip("scipy")
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")
    script = Path(__file__).resolve().parents[2] / "examples/studies/square-prism-galloping/study.py"
    runpy.run_path(str(script))["study"](tmp_path)
    record = json.loads((tmp_path / "record.json").read_text())
    assert len(record["auto_folds"]) == 2
    orbits = record["shooting_at_wind"]
    assert [row["multiplier"] < 1 for row in orbits] == [True, False, True]
    with (tmp_path / "settled.csv").open() as stream:
        traces = list(csv.DictReader(stream))
    for q0, orbit in zip((6, 11), (orbits[0], orbits[2])):
        peaks = [float(row["q"]) for row in traces if float(row["initial_q"]) == q0]
        np.testing.assert_allclose(max(peaks), orbit["amplitude"], atol=.006, rtol=0)

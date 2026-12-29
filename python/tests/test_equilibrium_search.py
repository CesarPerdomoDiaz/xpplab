"""Independent checks for the same-grid Newton and attraction experiment."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
import pytest

from xpplab import recover
from xpplab.basins import read_basins
from xpplab.equilibria import read_equilibria


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/equilibrium-search/study.py"


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    code = runpy.run_path(str(SCRIPT))
    report = code["study"](tmp_path_factory.mktemp("search bundle"))
    folder = report.parent
    data = json.loads(report.read_bytes())
    for name, digest in data["sha256"].items():
        assert Path(name).name == name
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    assert (folder / "study.py").read_bytes() == SCRIPT.read_bytes()
    assert data["software"]["backend"] == "c" and data["software"]["api"] >= 33
    return folder, data, code


def test_portable_archives_cover_each_experiment_and_replay(published, capsys):
    folder, record, _ = published
    model = record["sha256"]["wells.ode"]
    assert recover.main([str(folder)]) == 0
    reports = json.loads(capsys.readouterr().out)
    assert not reports["truncated"] and len(reports["records"]) == 9
    for name in ("wide", "narrow", "targeted", "basins"):
        run = record[name]
        read = read_basins if name == "basins" else read_equilibria
        original, copy = read(folder / run["study"]), read(folder / run["replay"])
        assert original.record["source_sha256"] == copy.record["source_sha256"] == model
        assert original.fingerprint == run["record_sha256"]
        assert copy.fingerprint == run["replay_sha256"]
        assert original.compare(copy)["same_results"] and original.compare(copy)["same_inputs"]
        if name in ("wide", "narrow"):
            assert original.counts["recorded_attempts"] is None
            assert original.record["request"]["seed"] == 17
            assert original.record["request"]["guesses"] == 200
            assert original.record["csv_sha256"] == record["sha256"][run["csv"]]
            found = {tuple(round(x) for x in e.evidence.point) for e in original.roots}
            all_roots = {(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)}
            assert all_roots - found == {tuple(p) for p in run["missing"]}
    assert record["narrow"]["missing"] == [] and record["narrow"]["counts"]["stable"] == 4
    targets = record["targeted"]["counts"]
    assert targets["failed"] == 0 and targets["grouped"] == 72 and targets["roots"] == 9
    stages = record["basins"]["stages"]
    assert [s["false_labels"] for s in stages] == [0, 0, 0]
    assert max(max(s["endpoint_error"], s["dwell_extrema_error"]) for s in stages) < 2e-6
    assert record["basins"]["dwell_evidence"] == {"checked": 243, "unavailable": 0}
    assert read_basins(folder / record["basins"]["checkpoint"]).counts["pending"] == 81


def test_physical_limit_and_newton_limit_have_different_signs(published):
    folder, record, _ = published
    data = read_equilibria(folder / record["targeted"]["study"]).record

    def predicted(x):
        # On this grid every |x| <= 1/4 converges to zero. At |x| = 1/2
        # the very first Newton update lands on the opposite root.
        if abs(x) <= .25:
            return 0
        return int(np.sign(x)) * (-1 if abs(x) == .5 else 1)

    with (folder / "comparison.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert [(float(r["x0"]), float(r["y0"])) for r in rows] == [
        (x, y) for y in record["axis"] for x in record["axis"]]
    checks = Counter()
    for row in rows:
        x, y = float(row["x0"]), float(row["y0"])
        limit = (np.sign(x), np.sign(y))
        newton = (predicted(x), predicted(y))
        assert (int(row["newton_x"]), int(row["newton_y"])) == newton
        attempt = data["attempts"][int(row["attempt"])]
        measured = attempt.get("candidate", data["roots"][attempt["index"]])
        assert float(row["raw_residual_inf"]) == measured["evidence"]["raw_residual_inf"]
        assert float(row["residual_inf"]) == measured["evidence"]["residual_inf"]
        np.testing.assert_allclose(measured["state"], newton, rtol=0., atol=1e-5)
        if not x*y:
            assert row["basin_status"] == "unresolved" and int(row["basin_label"]) == 0
            assert row["sink_x"] == row["sink_y"] == ""
            expected = "axis"
        else:
            assert row["basin_status"] == "consistent"
            assert (int(row["sink_x"]), int(row["sink_y"])) == limit
            expected = "same_sink" if newton == limit else "wrong_sink" if all(newton) else "non_sink"
        checks[expected] += 1
        assert row["comparison"] == expected
    assert checks == record["comparison"] == dict(axis=17, non_sink=28, wrong_sink=20, same_sink=16)
    circled = next(r for r in rows if float(r["x0"]) == float(r["y0"]) == .5)
    assert (circled["newton_x"], circled["newton_y"]) == ("-1", "-1")
    assert (circled["sink_x"], circled["sink_y"]) == ("1", "1")


def test_closed_form_control_rejects_bad_dwell_and_label(published):
    folder, record, code = published
    study = read_basins(folder / record["basins"]["study"])
    first = study.record["stages"][0]["cells"][0]
    first["label"] = 0
    with pytest.raises(AssertionError, match="Incorrect dwell assignments"):
        code["verify_flow"](study)
    first["dwell"]["maximum"][0] += .001
    with pytest.raises(AssertionError, match="dwell error"):
        code["verify_flow"](study)

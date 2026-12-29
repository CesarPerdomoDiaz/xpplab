"""Independent checks for calibration, late prediction and interrupted recovery."""

import csv
import hashlib
import json
import math
from pathlib import Path
import runpy

import numpy as np
import pytest

from xpplab import recover
from xpplab.calibration import read_calibration
from xpplab.mcp import Session
from xpplab.sweeps import read_sweep


scipy = pytest.importorskip("scipy.optimize")
SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/ordered-calibration/study.py"


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    study = runpy.run_path(str(SCRIPT))["study"]
    report = study(tmp_path_factory.mktemp("archived fit"), simulate_exit=True)
    folder, record = report.parent, json.loads(report.read_bytes())
    for name, digest in record["sha256"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    assert (folder / "study.py").read_bytes() == SCRIPT.read_bytes()
    assert record["software"]["source_sha256"] == record["sha256"]["relax.ode"]
    assert record["software"]["backend"] == "c"
    return folder, record


def test_only_durable_starts_resume_and_all_files_are_readable(published, capsys):
    folder, record = published
    meta = record["calibration"]
    checkpoint = read_calibration(folder / meta["checkpoint"])
    assert checkpoint.stop == "checkpoint" and checkpoint.counts["unrun"] == 2
    assert meta["interruption"] == dict(child_exit=79, saved=1, rate=2.5, time=2.)
    assert checkpoint.compare(folder / meta["checkpoint_replay"])["same_results"]
    assert len(checkpoint.record["attempts"]) == 1
    assert meta["added_starts"] == [2, 3]
    study = read_calibration(folder / meta["resumed"])
    assert study.record["restored"] == 1 and study.counts["converged"] == 3
    assert study.record["residual_sha256"][:1] == checkpoint.record["residual_sha256"]
    assert study.compare(folder / meta["replay"])["same_results"]
    assert recover.main([str(folder)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert not listed["truncated"] and len(listed["records"]) == 15
    for item in listed["records"]:
        assert item["source_sha256"] == record["sha256"]["relax.ode"]
    assert len({Path(r["path"]) for r in listed["records"]}) == 15


def test_closed_form_release_inverse_and_held_out_control(published, tmp_path):
    folder, record = published
    meta = record["calibration"]
    study = read_calibration(folder / meta["resumed"])
    training = study.record["recipe"]["observations"]
    assert len(training) == 2 and len(study.record["recipe"]["held_out"]) == 1
    t, x, data, sigma = np.array([(time, r["initial"]["x"], y, r["sigma"]["x"]) for r in training
                                  for time, y in zip(r["times"], r["values"]["x"])]).T

    def gradient(rate):
        predicted = x*np.exp(-rate*t)
        return (predicted-data) @ (-t*predicted/sigma**2)

    root = scipy.brentq(gradient, .25, 3.)
    assert abs(root-meta["reference"]["rate"]) < 1e-12
    assert abs(root-study.estimate.parameters["rate"]) < 2e-6
    sensitivity = -t*x*np.exp(-root*t)/sigma
    np.testing.assert_allclose(study.estimate.weighted_jacobian[:, 0], sensitivity, rtol=2e-5)
    assert meta["standard_error"] == pytest.approx(1/np.linalg.norm(sensitivity), rel=5e-6)
    assert abs(record["true_rate"]-root) < 2*meta["standard_error"]

    shifted = read_calibration(folder / meta["validation_control"])
    assert study.record["result"] == shifted.record["result"]
    summary = study.compare(shifted)
    assert not summary["same_inputs"] and not summary["same_results"]
    assert summary["validation_standardized_rms"] == pytest.approx([1.00639, 50.29907], abs=2e-4)
    session = Session(cwd=folder, workdir=tmp_path)
    try:
        report = session.calibration_study(meta["resumed"], "compare", other=meta["validation_control"])
        assert report["comparison"] == summary
        assert report["held_out"]["measurements"] == 8 and report["training"]["measurements"] == 16
        assert not list(session.workdir.iterdir())
    finally:
        session.close()


def test_predict_carried_visits_and_joint_uncertainty_by_convolution(published):
    folder, record = published
    meta, pred = record["calibration"], record["prediction"]
    fine = read_sweep(folder / pred["paths"]["fine"]["study"])
    assert fine.record["verified"] == fine.record["restored"] == 11
    assert read_sweep(folder / pred["path_checkpoint"]).completed == 11
    assert fine.compare(folder / pred["path_replay"])["same_results"]
    assert fine.record["settings"]["parameters"]["rate"] == meta["rate"]
    assert fine.record["settings"]["initial_conditions"]["X"] == -.5
    with (folder / "prediction.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len(fine.coordinates) == 17
    # Sum all previous inputs explicitly instead of recurring from the previous visit.
    hold = .5
    q = math.exp(-hold*meta["rate"])
    derivative = []
    for n, row in enumerate(rows, 1):
        powers = np.arange(n-1, -1, -1)
        terms = q**powers * fine.coordinates[:n]
        x = -.5*q**n + (1-q)*sum(terms)
        dx = hold*(.5*n*q**n + q*sum(terms) - (1-q)*(terms @ powers))
        derivative.append(dx)
        assert abs(float(row["exact_at_fit"])-x) < 1e-15
        assert abs(float(row["derivative"])-dx) < 1e-15
        assert abs(float(row["local_standard_error"])-abs(dx)*meta["standard_error"]) < 1e-15
        assert abs(float(row["endpoint"])-x) < 4e-9
        assert float(row["stored"]) == fine.values[n-1]
    dgap = derivative[12]-derivative[4]
    assert pred["center_gap_derivative"] == pytest.approx(dgap)
    assert pred["center_gap_standard_error"] == pytest.approx(abs(dgap)*meta["standard_error"])
    assert pred["max_sensitivity_error"] < 2e-8
    assert 0 < pred["center_gap_at_fitted_rate"]-pred["center_gap_at_true_rate"] < .001
    assert all(16 < ratio < 18 for ratio in pred["error_ratios"])
    assert pred["paths"]["reset"]["max_abs_gap"] == 0.
    assert pred["paths"]["fine"]["center_gap"] > .25
    assert pred["paths"]["settled"]["max_abs_gap"] < 1e-8

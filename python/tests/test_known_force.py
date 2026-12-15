"""Independent acceptance checks for the known-force calibration experiment."""

import csv
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
import pytest

from xpplab.mcp import Session


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/known-force-identification/study.py"


@pytest.fixture(scope="module")
def example():
    pytest.importorskip("scipy")
    return runpy.run_path(str(SCRIPT))


@pytest.fixture(scope="module")
def saved(example, tmp_path_factory):
    path = example["study"](tmp_path_factory.mktemp("force"), seed=17)
    return path.parent, json.loads(path.read_text(encoding="utf-8"))


def test_response_matches_the_three_state_matrix_exponential(example):
    from scipy.linalg import expm

    truth = example["TRUTH"]
    for theta in (truth, [.5, 1.8, 8.], [2.4, .2, 48.]):
        m, c, k = theta
        matrix = np.array([[0, 1, 0], [-k/m, -c/m, 1/m], [0, 0, 0]])
        for initial in example["INITIAL"]:
            series = example["exact"](theta, initial)
            x0 = [initial["x"], initial["v"], initial["force"]]
            for i in [0, 1, 37, 97, 160]:
                expected = expm(matrix * example["TIMES"][i])[0] @ x0
                assert series[i] == pytest.approx(expected, abs=1e-13)
    free, weak, strong, _ = example["INITIAL"]
    exact = example["exact"]
    np.testing.assert_allclose(exact(truth, free), exact(1.5 * truth, free), atol=1e-14, rtol=0.)
    np.testing.assert_allclose(exact(truth, weak), exact(truth, strong) / 1000, atol=1e-14, rtol=0.)
    assert np.max(abs(exact(truth, strong) - exact(1.5 * truth, strong))) > .03


def test_free_scale_direction_and_poorly_informative_nonzero_load(saved, example):
    _, record = saved
    assert record["format"] == "xpplab.known-force-identification/1"
    result, = record["results"]
    assert result["seed"] == 17
    for key in ("free", "weak", "strong"):
        fit = result[key]
        diagnostics = fit["identifiability"]
        assert diagnostics["measurement_count"] == (161 if key == "free" else 322)
        assert diagnostics["parameter_order"] == ["mass", "drag", "spring"]
        assert 2 <= diagnostics["numerical_rank"] <= 3
        assert diagnostics["storage_rank"] == diagnostics["resolved_rank"]
        assert diagnostics["resolved_rank"] == fit["tangents"]["reference_rank"]
        assert fit["tangents"]["relative_operator_error"] < 1e-6
        assert len(fit["attempts"]) == 3 and all(a["success"] for a in fit["attempts"])
        assert fit["validation_max_solver_error_m"] < 2e-8
        assert fit["refinement_max_change_m"] < 2e-8
        assert fit["refined_max_solver_error_m"] < 2e-8
        best = fit["attempts"][diagnostics["best_start_index"]]
        assert abs(fit["validation_rms_m"] - best["exact_validation_rms_m"]) < 2e-8
        assert record["summary"][key]["successful_starts"] == 3

    free, weak, strong = (result[k] for k in ("free", "weak", "strong"))
    assert free["identifiability"]["resolved_rank"] == 2 and free["correlation"] is None
    assert free["uncertainty"]["covariance"] is None
    assert weak["uncertainty"]["withheld"] == ["near_bounds"]
    assert strong["uncertainty"]["withheld"] == []
    assert strong["uncertainty"]["standard_errors"]["mass"] == pytest.approx(.000354, rel=.02)
    assert strong["tangents"]["relative_qr_covariance_error"] < 1e-6
    summary = record["summary"]
    assert summary["free"]["ideal_known_ratios_mass_sd_kg"] is None
    assert summary["weak"]["ideal_known_ratios_mass_sd_kg"] == pytest.approx(
        1000 * summary["strong"]["ideal_known_ratios_mass_sd_kg"])
    assert summary["strong"]["median_issued_standard_error"] == strong["uncertainty"]["standard_errors"]
    assert summary["weak"]["covariances_issued"] == 0
    assert summary["strong"]["covariances_issued"] == 1
    assert summary["strong"]["sample_sd"] is None
    assert free["tangents"]["relative_scale_response"] < 1e-12
    assert free["tangents"]["scale_direction_cosine"] > .99999
    assert np.ptp([row["coefficients"][0] for row in free["attempts"]]) > .8
    assert max(a["cost_delta"] for a in free["attempts"]) < .01
    assert weak["identifiability"]["resolved_rank"] == strong["identifiability"]["resolved_rank"] == 3
    assert weak["tangents"]["relative_scale_response"] < .001
    assert strong["tangents"]["relative_scale_response"] > .01
    assert abs(weak["parameters"]["mass"] - 1.25) > .3
    np.testing.assert_allclose([strong["parameters"][k] for k in example["NAMES"]],
                               example["TRUTH"], rtol=.01)
    assert weak["validation_rms_m"] > .005 and strong["validation_rms_m"] < .00004


def test_archive_keeps_paired_noise_inputs_validation_and_exact_scale_scan(saved, example):
    folder, record = saved
    for name, digest in record["sha256"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    assert record["provenance"]["source_sha256"] == record["sha256"]["oscillator.ode"]
    assert record["settings"]["paired_noise"] == ["weak", "strong"]
    replay = runpy.run_path(str(folder / "study.py"))
    truth, data, _ = replay["observations"](17)
    times = example["TIMES"]
    np.testing.assert_allclose(data[1].values["x"] - truth[1], data[2].values["x"] - truth[2],
                               atol=1e-16, rtol=0.)
    with (folder / "observations.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 4 * len(times)
    for i, label in enumerate(["free", "weak", "strong", "validation"]):
        chosen = [r for r in rows if r["record"] == label]
        np.testing.assert_array_equal([float(r["time_s"]) for r in chosen], times)
        np.testing.assert_array_equal([float(r["generated_m"]) for r in chosen], truth[i])
        if i < 3:
            np.testing.assert_array_equal([float(r["observed_m"]) for r in chosen], data[i].values["x"])
        else:
            assert all(not r["observed_m"] for r in chosen)
        for key, indices in example["DESIGNS"].items():
            values = [r[f"{key}_prediction_m"] for r in chosen]
            if i in indices or i == 3:
                assert np.isfinite(np.array(values, float)).all()
            else:
                assert not any(values)
    profile = np.loadtxt(folder / "scale.csv", delimiter=",", skiprows=1)
    np.testing.assert_array_equal(profile, replay["scale_check"](data))
    assert profile.shape == (181, 4)
    assert np.ptp(profile[:, 1]) < 1e-12
    assert np.ptp(profile[:, 2]) < .2 and np.ptp(profile[:, 3]) > 100


def test_mcp_archive_and_script_reproduce_the_weak_load_fit(tmp_path, saved, example):
    _, record = saved
    expected = record["results"][0]["weak"]
    _, data, held = example["observations"](17)

    def convert(row):
        return dict(times=row.times.tolist(), values={"x": row.values["x"].tolist()},
                    initial=row.initial, sigma=row.sigma)

    session = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        result = session.estimate_parameters(
            model=str(example["MODEL"]), observations=[convert(row) for row in data[:2]],
            bounds=example["BOUNDS"], starts=example["STARTS"], held_out=[convert(held)], known_noise=True)
    finally:
        session.close()
    assert result["training"]["measurements"] == 322
    assert result["held_out"]["measurements"] == 161
    assert result["held_out"]["standardized_rms"] == pytest.approx(expected["validation_rms_m"])
    assert result["identifiability"]["resolved_rank"] == 3
    assert result["uncertainty"]["withheld"] == expected["uncertainty"]["withheld"]
    assert result["parameters"] == pytest.approx(expected["parameters"], rel=1e-6)
    replay = runpy.run_path(result["script"])["fit"]
    assert replay.parameters == pytest.approx(expected["parameters"], rel=1e-6)
    assert replay.identifiability["storage_rank"] == 3
    assert replay.uncertainty["withheld"] == ["near_bounds"]

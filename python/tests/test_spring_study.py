"""Numerical acceptance for the independently observed stiffness experiment."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

import numpy as np
import pytest


def test_spring_study_recovers_stiffness_and_predicts_held_out_release(tmp_path):
    pytest.importorskip("scipy")
    pytest.importorskip("matplotlib")
    script = Path(__file__).resolve().parents[2] / "examples/studies/nonlinear-spring/study.py"
    runpy.run_path(str(script))["study"](tmp_path, noise_std=0., seed=17)
    record = json.loads((tmp_path / "record.json").read_text())
    for fit in record["fits"]:
        assert fit["success"]
        np.testing.assert_allclose(fit["coefficients"], [2., 1.5], rtol=2e-5)
    assert record["validation_rms_m"] < 2e-6
    assert record["refinement_max_change_m"] < 2e-6
    conditioning = record["interval_scaled_identifiability"]
    assert conditioning["parameter_order"] == ["alpha", "beta"]
    assert conditioning["parameter_widths"] == [3.5, 2.9]
    assert conditioning["measurement_count"] == 82
    assert conditioning["numerical_rank"] == conditioning["storage_rank"] == 2
    assert conditioning["resolved_rank"] == 2 and not conditioning["weak_directions"]
    coarse, fine = record["independent_tangent_check"]
    assert [r["step_fraction_of_width"] for r in (coarse, fine)] == [1e-4, 1e-5]
    assert fine["relative_reference_change"] < 1e-6
    assert fine["relative_operator_error"] < 1e-6
    np.testing.assert_allclose(fine["reference_singular_values"],
                               conditioning["scaled_spectrum"], rtol=2e-6)
    singular = record["relative_parameter_singular_values"]
    def condition(values):
        return values[0] / values[-1]
    assert condition(singular["low_amplitude"]) > 50 * condition(singular["combined"])
    for name, checksum in record["sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == checksum


@pytest.mark.skipif(not shutil.which("git"), reason="Git provenance check")
def test_spring_study_records_only_tracked_unchanged_sources(tmp_path):
    pytest.importorskip("scipy")
    pytest.importorskip("matplotlib")
    script = Path(__file__).resolve().parents[2] / "examples/studies/nonlinear-spring/study.py"
    revision = runpy.run_path(str(script))["source_revision"]
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "--allow-empty", "-qm", "empty"], check=True)
    for name in ("study.py", "spring.ode"):
        shutil.copyfile(script.with_name(name), tmp_path / name)
    assert revision(tmp_path) is None
    subprocess.run([*git, "add", "study.py", "spring.ode"], check=True)
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "study"], check=True)
    assert revision(tmp_path) == subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    with (tmp_path / "spring.ode").open("a") as out:
        out.write("# modified input\n")
    assert revision(tmp_path) is None

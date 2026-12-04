"""Numerical acceptance for the independently observed stiffness experiment."""
import hashlib
import json
from pathlib import Path
import runpy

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
    singular = record["relative_parameter_singular_values"]
    def condition(values):
        return values[0] / values[-1]
    assert condition(singular["low_amplitude"]) > 50 * condition(singular["combined"])
    for name, checksum in record["sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == checksum

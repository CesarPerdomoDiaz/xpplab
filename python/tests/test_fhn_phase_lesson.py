"""Reproduce the detuned relaxation-oscillator exercise from its public script."""
from pathlib import Path
import runpy

import pytest


def test_fhn_phase_reduction_against_full_system():
    pytest.importorskip("scipy.integrate")
    script = Path(__file__).resolve().parents[2] / "docs/learn/files/coupled-fhn.py"
    report = runpy.run_path(str(script))["experiment"]()
    assert report["period"] == pytest.approx(39.4744, abs=.0001)
    assert abs(report["period"] - report["native_period"]) < .00002
    weak, strong = report["weak"], report["strong"]
    for pair in (weak, strong):
        assert abs(pair["predicted"] - pair["coarse"]) < .0001
        assert pair["spread"] < .0001
        assert .44 < pair["unstable"] < .46
    assert weak["predicted"] == pytest.approx(strong["predicted"], abs=1e-10)
    assert abs(weak["predicted"] - weak["observed"]) < .002
    assert .006 < abs(strong["predicted"] - strong["observed"]) < .012
    assert strong["amplitude"] + .005 < weak["amplitude"] < report["isolated_voltage_range"]
    assert report["below"] < -.04 and report["above"] > .15
    drift = report["slipping"]
    assert drift["turns"] >= 3
    assert drift["predicted_rate"] == pytest.approx(drift["observed_rate"], rel=.005)

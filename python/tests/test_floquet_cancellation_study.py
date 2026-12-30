"""Independent checks for determinant cancellation and a moving two-mode basis."""

from hashlib import sha256
import math
from pathlib import Path
import runpy
import shutil

import numpy as np
import pytest

import xpplab as xs


SOURCE = Path(__file__).resolve().parents[2] / "examples/studies/floquet-cancellation/pulses.ode"
AUDIT = runpy.run_path(str(SOURCE.with_name("audit.py")))


def test_same_determinant_can_hide_opposite_signs():
    # The two observed modes have identical decay. Their product is exact.
    par = dict(rate=-1e-6, bias=2e-6)
    target, status = AUDIT["reference"](par)
    assert status == "unstable" and target[2] > 1 > target[3]
    modes = np.exp(math.tau*np.array([0., -.5, -1e-6, -1e-6]))
    check = AUDIT["errors"](modes, par)
    assert abs(check["log_det_error"]) < 1e-14
    assert check["max_mode_error"] > 1e-5
    # A perfect multiset can still have the wrong multiplier in slot zero.
    swapped = AUDIT["errors"](target[[2, 1, 0, 3]], par)
    assert swapped["max_mode_error"] == 0.
    assert swapped["closest_to_one"] == 2 and swapped["phase_locked_error"] > 6e-6


def test_rotating_return_is_resolved_by_fine_integration():
    with xs.load(SOURCE) as model:
        model.set(gain=5.03, angle=.37, twist=1.)
        result = AUDIT["transverse_return"](model, 4096)
    assert result["max_entry_error"] < 2e-7
    expected = np.exp(math.tau*np.array([-3e-6, 1e-6]))
    np.testing.assert_allclose(np.sort(np.linalg.eigvals(result["matrix"])), expected, atol=2e-7, rtol=0.)


@pytest.mark.parametrize("name,override,phase,intervals,truth", [
    ("moving", dict(angle=.37, twist=1.), 0., 32, "unstable"),
    ("moving", dict(angle=.37, twist=1.), 0., 128, "unstable"),
    ("attracting", dict(angle=.37, twist=1., rate=-1e-5, bias=0.), 0., 128, "stable"),
    ("neutral", dict(rate=0., bias=0.), 0., 128, "neutral"),
    ("quarter-turn", AUDIT["SINGLE"], math.pi/2, 32, "unstable"),
])
def test_labelled_mode_evidence_survives_reload(tmp_path, name, override, phase, intervals, truth):
    source = shutil.copyfile(SOURCE, tmp_path / SOURCE.name)
    run = AUDIT["continuation"](source, name, override, phase, intervals)
    assert sha256((tmp_path / run["archive"]).read_bytes()).hexdigest() == run["sha256"]
    assert run["termination"] == "step_limit" and run["orbit_error"] < 2e-6
    anchor, *rows = run["rows"]
    assert anchor["measured"] is None and anchor["raw_mismatch"] is None
    assert rows[-1]["label"] and len(rows) == 3
    for row in rows:
        assert row["reference"] == truth
        assert row["raw_stable"] == (row["point"] < 0)
        assert sorted(row["assignment"]) == [0, 1, 2, 3]
        assert row["phase_locked_error"] >= row["max_mode_error"]
        if row["phase_error"] >= .01:
            assert "phase_error" in row["issues"] and row["description"] == "unknown"
    # Check convergence on a fine mesh without requiring a coarse-mesh mistake.
    if intervals == 128:
        assert rows[-1]["max_mode_error"] < 1e-6
        if truth == "neutral":
            assert rows[-1]["description"] == "unknown"
        else:
            assert not rows[-1]["raw_mismatch"]


def test_nested_time_dependence_is_outside_the_autonomous_screen():
    text = SOURCE.read_text(encoding="utf-8").replace("r2=x*x", "fn(w)=w+0*sin(t)\nr2=x*x")
    text = text.replace("pulse=gain*", "pulse=fn(gain)*")
    with xs.Model.from_text(text) as m:
        m.run(dt=math.tau/512, total=math.tau, nout=1)
        branch = m.auto.start("periodic", "gain", ntst=32, **AUDIT["AUTO"])
        assert all("unsupported_cycle" in p.floquet.issues for p in branch)
        assert all(p.stability_description == "unknown" for p in branch)

import math
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


ROOT = Path(__file__).resolve().parents[2]
CLOCK = ROOT / "tests/models/sync_clock.ode"
PAIR = ROOT / "docs/learn/files/coupled-clocks.ode"


def test_symmetric_and_single_coordinate_coupling(tmp_path):
    period = 2 * math.pi / 1.5
    with xs.load(CLOCK) as clock:
        clock.run(total=period, dt=period / 400)
        clock.adjoint()
        symmetric = clock.phase_model({"x": "x'-x", "y": "y'-y"})
        with xs.load(PAIR) as pair:
            full = pair.run(kappa=0.024, dw=0.036)
            result = clock.phase_comparison(
                symmetric, full, strength=0.024, detuning=0.036 / (2 * math.pi),
                amplitudes=("RADIUS1", "RADIUS2"),
            )
        assert np.max(np.abs(result["phase_error"])) < 2e-6
        assert result["reduced"][-1] == pytest.approx(math.asin(0.75) / (2 * math.pi), abs=3e-5)
        locks = clock.phase_locks(symmetric, strength=0.024, detuning=0.036 / (2 * math.pi))
        finite = np.isfinite(locks["locked"])
        np.testing.assert_array_equal(locks["stability"][finite], [1, -1])
        assert locks["locked"][0] == pytest.approx(full["LAG"][-1], abs=3e-5)
        np.testing.assert_array_equal(result["amplitude_1"], full["RADIUS1"])

        model = tmp_path / "coupled-x-only.ode"
        model.write_text(PAIR.read_text(encoding="utf-8")
                         .replace("+kappa*(y2-y1)", "")
                         .replace("+kappa*(y1-y2)", ""), encoding="utf-8")
        x_only = clock.phase_model({"x": "x'-x"})
        errors = []
        with xs.load(model) as pair:
            for strength in (0.024, 0.4):
                full = pair.run(kappa=strength, dw=0)
                result = clock.phase_comparison(x_only, full, strength=strength)
                errors.append(np.max(np.abs(result["phase_error"])))
        assert errors[0] < 0.006
        assert 0.035 < errors[1] < 0.075
        assert np.min(full["RADIUS1"]) < 0.9

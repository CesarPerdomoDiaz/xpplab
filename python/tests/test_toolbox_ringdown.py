from pathlib import Path
import runpy
from types import SimpleNamespace

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
ringdown = runpy.run_path(str(ROOT / "examples/toolboxes/vibration-ringdown/xpplab_vibration_ringdown.py"))["ringdown"]


def stored(time, displacement):
    return SimpleNamespace(last_run=lambda: {"T": time, "X": displacement})


@pytest.mark.parametrize("ratio", [0.08, 0.02, -0.02])
def test_analytic_ringdown_with_nonuniform_sampling(ratio):
    omega = 3.
    t = np.arange(0., 22., .007)
    t += .001 * np.sin(np.arange(len(t)))
    wd = omega * np.sqrt(1 - ratio**2)
    y = 2.4 + np.exp(-ratio * omega * t) * np.cos(wd * t)
    result = ringdown(stored(t, y), "X", 2.4, .001)
    assert len(result) >= 8
    np.testing.assert_allclose(result["natural_frequency_rad_s"], omega, rtol=2e-5)
    np.testing.assert_allclose(result["damping_ratio"], ratio, atol=2e-6)
    np.testing.assert_allclose(result["period"], 2*np.pi / wd, rtol=2e-5)


@pytest.mark.parametrize(("signal", "message"), [
    ([0, 1, 1, 0, 1, 0, 1, 0], "flat peak"),
    ([0, 1, 0], "two successive"),
    ([0, np.nan, 0], "finite")])
def test_unresolved_peaks(signal, message):
    with pytest.raises(ValueError, match=message):
        ringdown(stored(np.arange(len(signal)), signal), "X", 0., 0.)

"""Check the downloadable lesson against independent equilibrium and cycle equations."""
from pathlib import Path
import runpy

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def lesson():
    return runpy.run_path(str(ROOT / "docs/learn/files/gene-circuits.py"))


def test_toggle_hysteresis(lesson):
    np.testing.assert_allclose([lesson[key]["X"][-1] for key in ("low", "high")],
                               2 + np.array([-1, 1]) * np.sqrt(3), atol=1e-5)
    saddle = lesson["saddle"]
    assert saddle["X"] == pytest.approx(1.379, abs=.0005)
    assert saddle["X"] == pytest.approx(saddle["Y"])
    assert saddle["X"] + saddle["X"]**3 == pytest.approx(4)
    assert np.prod(saddle.eigenvalues).real < 0
    folds = sorted(lesson["folds"], key=lambda p: p.value)
    assert [p.value for p in folds] == pytest.approx([3.229, 5.796], abs=.0005)
    # The fold condition is (1+s)^3 + 16*(1-3*s) = 0 for s=x^2.
    # Compare coordinates directly: the derivative residual near the upper
    # fold amplifies an error in AUTO's x-coordinate by a factor of about 20.
    squared = np.roots([1, 3, -45, 17])
    expected_x = sorted(np.sqrt(squared[squared > 0]), reverse=True)
    for point, root in zip(folds, expected_x):
        x, y = point.u0["X"], point.u0["Y"]
        assert x == pytest.approx(root, abs=1e-5)
        assert point.value == pytest.approx(root * (1 + 16/(1 + root*root)**2), abs=1e-6)
        assert y == pytest.approx(4 / (1 + x*x))
        assert point.value == pytest.approx(x * (1 + y*y))


def test_ring_hopf_and_developed_orbit(lesson):
    hopf, cycles = lesson["hopf"], lesson["cycles"]
    assert hopf.value == pytest.approx(3*np.cbrt(2), abs=1e-4)
    np.testing.assert_allclose(sorted(hopf.u0.values()), [np.cbrt(2)]*3, atol=1e-5)
    np.testing.assert_allclose(sorted(hopf.eigenvalues, key=lambda e: e.imag),
                               [-1j*np.sqrt(3), -3, 1j*np.sqrt(3)], atol=5e-5)
    assert cycles[0].period == pytest.approx(2*np.pi/np.sqrt(3), abs=1e-4)
    assert all(p.stable for p in cycles if p.value > 3.9)
    cycle, sol = lesson["cycle"], lesson["trajectory"]
    t, x = sol.t[sol.t > 120], sol["X"][sol.t > 120]
    peaks = np.nonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:]))[0] + 1
    assert len(peaks) >= 5
    assert np.diff(t[peaks]).mean() == pytest.approx(cycle.period, abs=.007)
    assert [x.min(), x.max()] == pytest.approx([cycle.umin["X"], cycle.umax["X"]], abs=.001)

"""Numerical behavior of the oscillator-returns reference toolbox."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import xpplab as xs


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/toolboxes/oscillator-returns/xpplab_oscillator_returns.py"
spec = importlib.util.spec_from_file_location("reference_returns", SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def stored(time, signal):
    return SimpleNamespace(last_run=lambda: {"T": np.asarray(time), "X": np.asarray(signal)})


@pytest.mark.parametrize("ascending", [False, True])
def test_harmonic_returns(ascending):
    # x'' = -4x has period pi. Deliberately sample off the crossing grid.
    with xs.Model.from_text("x'=v\nv'=-4*x\ninit x=1\n@ total=22,dt=.037,meth=rungekutta\ndone\n") as m:
        m.run()
        result = module.return_intervals(m, "X", 0.1, ascending)
    assert 5 <= len(result) <= 7
    np.testing.assert_allclose(result["return_interval"], np.pi, rtol=0, atol=6e-5)
    phase = (2 * np.pi - np.arccos(.1)) if ascending else np.arccos(.1)
    np.testing.assert_allclose(result["crossing_time"],
                               (phase / 2) + np.arange(1, len(result) + 1) * np.pi,
                               rtol=0, atol=6e-5)


def test_sampled_tangencies_and_plateaus():
    m = stored(np.arange(12), [-1, 0, -1, 0, 0, 1, 0, 1, -1, 0, 1, 0])
    table = module.return_intervals(m, "X", 0, True)
    assert table["crossing_time"].tolist() == [9]
    assert table["return_interval"].tolist() == [6]


@pytest.mark.parametrize(("time", "signal", "message"), [
    ([0, 1], [-1, 1], "two crossings"),
    ([0, 0, 1], [-1, 0, 1], "increasing"),
    ([0, 1, 2], [-1, float("nan"), 1], "finite"),
])
def test_insufficient_or_invalid_samples(time, signal, message):
    with pytest.raises(ValueError, match=message):
        module.return_intervals(stored(time, signal), "X", 0, True)

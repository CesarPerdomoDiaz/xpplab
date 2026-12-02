import numpy as np
import pytest

import xpplab as xs


@pytest.fixture(scope="module")
def model():
    with xs.Model.from_text("x'=-x\ndone\n") as m:
        yield m


def interaction(values, period=2.0):
    """Make a time-unit phase grid with the periodic endpoint repeated."""
    return xs.Table({"phase": np.linspace(0, period, len(values) + 1),
                     "H_odd": np.r_[values, values[0]]})


def check_locks(result, phases, stability, atol=1e-12):
    assert result.columns == ["phase", "drift", "locked", "stability"]
    count = len(phases)
    np.testing.assert_allclose(result["locked"][:count], phases, atol=atol, rtol=0)
    np.testing.assert_array_equal(result["stability"][:count], stability)
    assert np.isnan(result["locked"][count:]).all()
    assert np.isnan(result["stability"][count:]).all()


def test_sine_interaction(model):
    # T=2, positive unit strength gives d(lag)/dt = detuning - sin(2*pi*lag).
    phase = np.arange(64) / 64
    sine = np.sin(2 * np.pi * phase)
    reduction = interaction(sine)
    result = model.phase_locks(reduction, strength=1, detuning=0.5)
    check_locks(result, [1 / 12, 5 / 12], [1, -1], atol=3e-6)
    np.testing.assert_array_equal(result["phase"], np.r_[phase, 1])
    np.testing.assert_allclose(result["drift"], 0.5 - np.r_[sine, sine[0]], atol=1e-15)

    reversed_pair = model.phase_locks(reduction, strength=-1, detuning=-0.5)
    check_locks(reversed_pair, [1 / 12, 5 / 12], [-1, 1], atol=3e-6)
    np.testing.assert_array_equal(reversed_pair["drift"], -result["drift"])


def test_lock_at_seam_and_tiny_strength(model):
    reduction = interaction([0, 1, 0, -1])
    for strength in [1.0, 1e-180]:
        result = model.phase_locks(reduction, strength=strength)
        check_locks(result, [0.0, 0.5], [1, -1])
    seam_tangency = model.phase_locks(interaction([1, 0, -1, 0]), strength=1, detuning=1)
    check_locks(seam_tangency, [0.0], [0])


def test_two_interior_locks_merge_then_disappear(model):
    # Between knots 1 and 2, the cubic is H = 1 + s*(1-s)/2.
    # Both samples lie below all three detunings, including the two-root case.
    reduction = interaction([0, 1, 1, 0])
    ordinary = model.phase_locks(reduction, strength=1, detuning=1 + 3 / 32)
    check_locks(ordinary, [1.25 / 4, 1.75 / 4], [1, -1])
    tangent = model.phase_locks(reduction, strength=1, detuning=1.125)
    check_locks(tangent, [1.5 / 4], [0])
    above = model.phase_locks(reduction, strength=1, detuning=1.125 + 1e-8)
    check_locks(above, [], [])
    assert np.all(above["drift"] > 0)


def test_cubic_with_three_crossings_in_one_interval(model):
    # At local coordinate s in [0,1], the central segment interpolating
    # -1 to 1 with slopes 11 is (2*s-1)*(9*s**2-9*s+1).
    result = model.phase_locks(interaction([-21, -1, 1, 21]), strength=1)
    offset = np.sqrt(5) / 6
    check_locks(result, [(1.5 - offset) / 4, 1.5 / 4, (1.5 + offset) / 4, 3.5 / 4],
                [1, -1, 1, -1])


def test_uncoupled_and_degenerate_drift(model):
    reduction = interaction([0, 1, 0, -1])
    for detuning in (0, -0.5):
        result = model.phase_locks(reduction, strength=0, detuning=detuning)
        check_locks(result, [], [])
        np.testing.assert_array_equal(result["drift"], detuning)
    constant = model.phase_locks(interaction([2, 2, 2, 2]), strength=1, detuning=2)
    check_locks(constant, [], [])
    np.testing.assert_array_equal(constant["drift"], 0)
    with pytest.raises(xs.EngineError):
        model.phase_locks(interaction([0, 0, 0, 0, 1]), strength=1)


def test_invalid_interaction(model):
    with pytest.raises(xs.EngineError):
        model.phase_locks(interaction([0, np.nan, 0, -1]), strength=1)
    with pytest.raises(xs.EngineError):
        model.phase_locks(interaction([0, 1, 0, -1]), strength=np.inf)
    with pytest.raises(xs.EngineError):
        model.phase_locks(interaction([0, 1, 0, -1]), strength=1, detuning=np.nan)

    bad_grids = [
        (np.arange(5)[:, None], np.arange(5)),
        (np.arange(5), np.arange(5)[:, None]),
        (np.arange(5), np.arange(4)),
        ([0, 1, 1.5, 3, 4], np.arange(5)),
        (np.zeros(5), np.arange(5)),
    ]
    for phase, h in bad_grids:
        with pytest.raises(ValueError):
            model.phase_locks(xs.Table({"phase": phase, "H_odd": h}), strength=1)

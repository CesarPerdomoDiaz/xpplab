import math
import os
import sys
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np
import pytest

import xpplab as xs


@pytest.fixture(scope="module", params=["c", "rust"] if os.environ.get("XPPLAB_RUST_LIBRARY") else ["c"])
def model(request):
    with xs.Model.from_text("x'=-x\ndone\n", backend=request.param) as m:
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


@pytest.mark.parametrize("strength", [math.ulp(0.0), -math.ulp(0.0),
                                     sys.float_info.max, -sys.float_info.max])
def test_scale_boundaries_keep_seam_and_half_cycle_locks(model, strength):
    reduction = interaction([0, 1, 0, -1])
    locks = model.phase_locks(reduction, strength=strength)
    stability = [1, -1] if strength > 0 else [-1, 1]
    check_locks(locks, [0, 0.5], stability)
    np.testing.assert_array_equal(locks["drift"], [0, -strength, 0, strength, 0])


@pytest.mark.parametrize("detuning", [1e-25, 1e-100, 1e-300, math.ulp(0.0)])
def test_weak_detuning_resolves_near_seam_root(model, detuning):
    locks = model.phase_locks(interaction([0, 1, 0, -1]), strength=1, detuning=detuning)
    # H' at zero is four per cycle. The quadratic correction here is smaller
    # than a binary64 ulp of the root. The very last case rounds to phase 0.
    expected = detuning / 4
    assert abs(locks["locked"][0] - expected) <= math.ulp(expected)
    check_locks(locks, [expected, .5], [1, -1])


@pytest.mark.parametrize("multiplicity,grid", [(2, [0, 1, 0, 1]), (3, [0, 1, 6, 1])])
@pytest.mark.parametrize("units", [1, 3, 5])
def test_subnormal_detuning_resolves_grazing_seam(model, multiplicity, grid, units):
    detuning = units * math.ulp(0.)
    with localcontext() as context:
        context.prec = 200
        delta = Decimal.from_float(detuning)
        if multiplicity == 2:
            # H(p) = 48*p² - 128*p³. The cubic correction to this
            # root is smaller than one binary64 ulp for these detunings.
            expected = float((delta / 48).sqrt())
        else:
            # This grid has H(p) = (4*p)³ on the first segment.
            expected = float(context.power(delta, Decimal(1)/3) / 4)
    for sign in [-1, 1]:
        for scale in [1., 2.**600]:
            locks = model.phase_locks(interaction(grid), strength=sign*scale,
                                      detuning=sign*scale*detuning)
            assert abs(locks["locked"][0] - expected) <= math.ulp(expected)
            assert locks["stability"][0] == sign
            if multiplicity == 2:
                # The two roots around .5 share its binary64 coordinate.
                # The last root is reported inside the half-open cycle.
                np.testing.assert_array_equal(locks["locked"][1:4],
                                              [.5, .5, math.nextafter(1., 0.)])
                np.testing.assert_array_equal(locks["stability"][1:4], [-sign, sign, -sign])


def test_interaction_scale_outside_binary64_with_finite_physical_drift(model):
    # 2*strength/period exceeds DBL_MAX but the product with H is finite.
    maximum = sys.float_info.max
    locks = model.phase_locks(interaction([0, .25, 0, -.25], period=.5), strength=maximum)
    np.testing.assert_array_equal(locks["drift"], [0, -maximum, 0, maximum, 0])
    check_locks(locks, [0, .5], [1, -1])


def test_hidden_locks_at_detuned_threshold_are_invariant_to_rescaling(model):
    # Exactly representable binary settings on both sides of a tangency.
    for scale in [1.0, math.ldexp(1.0, -1068), math.ldexp(1.0, 1022)]:
        grid = interaction([0, 1, 1, 0])
        for detuning, phases, stability in [(1 + 3/32, [1.25/4, 1.75/4], [1, -1]),
                                           (1.125, [1.5/4], [0]), (1.15625, [], [])]:
            locks = model.phase_locks(grid, strength=scale, detuning=scale*detuning)
            check_locks(locks, phases, stability)
    for ulps in [1, 3, 300]:
        separation = ulps * math.ulp(1.125)
        below = model.phase_locks(grid, strength=1, detuning=1.125 - separation)
        offset = math.sqrt(2 * separation) / 4
        check_locks(below, [.375 - offset, .375 + offset], [1, -1], atol=math.ulp(.375))
    above = model.phase_locks(grid, strength=1, detuning=math.nextafter(1.125, 2.0))
    check_locks(above, [], [])


def test_nonzero_drift_below_sample_resolution(model):
    tiny = math.ulp(0.0)
    # All exported velocities round to zero. The normalised cubic still has
    # the same isolated zeros and opposite slopes as a unit-amplitude wave.
    grid = interaction([0, .25, 0, -.25])
    locks = model.phase_locks(grid, strength=tiny)
    np.testing.assert_array_equal(locks["drift"], 0)
    check_locks(locks, [0, .5], [1, -1])
    # A uniform nonzero drift too small for the table cannot be reported as
    # an all-neutral result. A genuinely zero coupling remains neutral.
    constant = interaction([.25] * 4)
    with pytest.raises(xs.EngineError, match="too small"):
        model.phase_locks(constant, strength=tiny)
    neutral = model.phase_locks(constant, strength=0)
    check_locks(neutral, [], [])
    np.testing.assert_array_equal(neutral["drift"], 0)
    with pytest.raises(xs.EngineError, match="range"):
        model.phase_comparison(constant, {"T": [0, 1], "LAG": [0, 0]}, strength=tiny)


def test_cancellation_of_almost_equal_products(model):
    # Both binary64 products round to one, but their exact difference is
    # 2**-54. Compare against an independent rational oracle.
    delta = 2.0**-27
    h, strength, detuning = 1 - delta, 1 + delta, 1.0
    expected = float(Fraction(detuning) - Fraction(strength)*Fraction(h))
    assert expected == 2.0**-54
    locks = model.phase_locks(interaction([h]*4), strength=strength, detuning=detuning)
    np.testing.assert_array_equal(locks["drift"], expected)
    check_locks(locks, [], [])

    # A non-power-of-two period also requires carrying the product residual
    # through the division. These hexadecimal fixtures specify binary64 inputs.
    strength, period, h, detuning = map(float.fromhex, [
        "0x1.418409cd076cdp+0", "0x1.7e7e5f4771b2fp+0",
        "0x1.eab3a3b117bcap+0", "0x1.9c791dd926513p+1"])
    expected = float(Fraction(detuning) - 2*Fraction(strength)*Fraction(h)/Fraction(period))
    locks = model.phase_locks(interaction([h]*4, period), strength=strength, detuning=detuning)
    assert abs(locks["drift"][0] - expected) <= math.ulp(expected)
    check_locks(locks, [], [])


def test_huge_interaction_small_strength_full_comparison(model):
    maximum, strength = sys.float_info.max, 1e-308
    grid = interaction([0, maximum, 0, -maximum])
    bounded = interaction([0, 1, 0, -1])
    amplitude = maximum * strength
    for detuning in (0, amplitude / 2):
        actual = model.phase_locks(grid, strength=strength, detuning=detuning)
        expected = model.phase_locks(bounded, strength=amplitude, detuning=detuning)
        np.testing.assert_allclose(actual["drift"], expected["drift"], rtol=2e-15)
        np.testing.assert_allclose(actual["locked"], expected["locked"], atol=1e-14)
        np.testing.assert_array_equal(actual["stability"], expected["stability"])
        for initial in (0, .125, -.125):
            full = {"T": [0, .01, .1, .2], "LAG": [initial]*4}
            actual = model.phase_comparison(grid, full, strength=strength, detuning=detuning)
            expected = model.phase_comparison(bounded, full, strength=amplitude, detuning=detuning)
            assert np.isfinite(actual["reduced"]).all()
            np.testing.assert_allclose(actual["reduced"], expected["reduced"], atol=1e-12, rtol=0)
            if initial == detuning == 0:
                np.testing.assert_array_equal(actual["reduced"], 0)


def test_comparison_invariant_to_time_unit(model):
    grid = interaction([0, 1, .8125, -.5, -1, -.25])
    times = np.array([0, 1/64, 1/32, 1/16, 1/8, 1/4, 1/2, 1, 2])
    observed = np.full(times.size, .1953125)
    reference = model.phase_comparison(grid, {"T": times, "LAG": observed}, strength=1, detuning=.125)
    assert .025 < reference["reduced"][-1] < .026
    for exponent in [-600, 600]:
        unit = 2.0**exponent
        full = {"T": times / unit, "LAG": observed}
        result = model.phase_comparison(grid, full, strength=unit, detuning=.125*unit)
        np.testing.assert_array_equal(result["time"], full["T"])
        np.testing.assert_array_equal(result["reduced"], reference["reduced"])


def test_comparison_time_span_larger_than_binary64(model):
    maximum = sys.float_info.max
    grid = interaction([0]*4)
    full = {"T": [-maximum, 0, maximum], "LAG": [.125]*3}
    result = model.phase_comparison(grid, full, strength=0)
    np.testing.assert_array_equal(result["time"], full["T"])
    np.testing.assert_array_equal(result["reduced"], .125)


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

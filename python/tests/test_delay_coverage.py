"""Independent spectral counts, local sign checks and explicit inconclusive cases."""
from math import fsum

import numpy as np
import pytest

import xpplab as xs
from xpplab import delay
from xpplab.delay import DelayCoverage


def coupled(tau, rate=1., shear=1., mesh=16):
    # Triangular pencil, so the off-diagonal coupling preserves both
    # scalar factors. Multiplying the rate rescales all roots together.
    return xs.delay_spectrum(
        [[0., 0.], [shear*rate, 0.]], [1./rate, tau/rate],
        [rate*np.diag([-2., 0.]), rate*np.diag([0., -.1/tau])],
        count=2, mesh=mesh)


@pytest.mark.parametrize("tau,rate", [(100., 1.), (1000., 2.**-12),
                                       (1000., 2.**12), (1e6, 1.)])
def test_two_resolved_negative_roots_can_miss_the_unstable_pair(tau, rate):
    # The short-delay roots are W_j(-2), including a positive-real-part
    # pair. The slow roots are W_j(-.1)/tau and have negative real parts.
    lambertw = pytest.importorskip("scipy.special").lambertw
    fast = lambertw(-2., [0, -1])
    assert np.all(fast.real > 0)
    result = coupled(tau, rate)
    np.testing.assert_allclose(result.roots/rate*tau, lambertw(-.1, [0, -1]),
                               rtol=1e-10, atol=1e-12)
    assert result.polished.all() and result.resolved.all()
    assert result.real_part_sign.tolist() == ["negative", "negative"]
    assert result.positive_candidates == 0
    check = result.coverage
    assert check.status == "counted" and check.positive_roots == 2
    assert check.issues == ("more_modes_than_candidates", "more_modes_than_positive_signs")
    assert 0 < check.samples <= 4097 and check.boundary_ratio > np.sqrt(np.finfo(float).eps)


@pytest.mark.parametrize("turn", [0, 1, 4])
@pytest.mark.parametrize("rate", [2.**-30, 1., 2.**30])
def test_crossings_and_orientation_in_different_time_units(turn, rate):
    # x'=-k*x(t-1) has one pair moving to the right at each
    # k=(4j+1)*pi/2. With the opposite winding orientation all counts flip.
    k = (4*turn+1)*np.pi/2
    for shift, expected in ((-.001, 2*turn), (0., None), (.001, 2*turn+2)):
        result = xs.delay_spectrum([[0]], [1/rate], [[[-rate*(k+shift)]]], count=2, mesh=20)
        check = result.coverage
        assert check.positive_roots == expected
        if expected is None:
            assert check.status == "axis_unresolved"
            assert check.boundary_ratio <= np.sqrt(np.finfo(float).eps)
            if turn == 0:
                # The native absolute deduplication threshold can merge
                # even a conjugate pair in very slow time units.
                assert result.real_part_sign[0] == "uncertain"
        else:
            assert check.status == "counted"


@pytest.mark.parametrize("rate", [1., 2.**30])
def test_roundoff_cannot_give_a_conservation_mode_a_sign(rate):
    # Zero row sums give the exact simple zero. The other roots are
    # -6*rate and -23*rate. A one-unit roundoff estimate can be too small.
    a = np.array([[-3, 2, 1], [11, -20, 9], [2, 4, -6]])
    result = xs.delay_spectrum(rate*a, [], [])
    np.testing.assert_allclose(result.roots/rate, [0., -6., -23.], atol=1e-12)
    assert abs(result.roots[0].real) <= result.sign_margin[0]
    assert result.real_part_sign.tolist() == ["uncertain", "negative", "negative"]
    assert result.coverage.status == "axis_unresolved"
    assert result.coverage.positive_roots is None


@pytest.mark.parametrize("m,delta,last", [(20, 5*2.**-54, 8.), (24, 13*2.**-56, 32.)])
def test_a_zero_mode_survives_accumulation_in_the_delay_terms(m, delta, last):
    # beta_j sum to one exactly. For Re z >= 0, |1+z| <= sum beta_j
    # implies z=0. Rounding the small terms in sequence can suggest either sign.
    beta = np.r_[np.full(m, delta), 1.-m*delta]
    assert fsum(beta) == 1.
    scale = 2.**30
    tau = np.r_[np.linspace(.5, 1., m), last] / scale
    result = xs.delay_spectrum([[-scale]], tau, (scale*beta)[:, None, None], count=1, mesh=20)
    assert abs(result.roots[0]/scale) < 1e-12
    assert result.real_part_sign.tolist() == ["uncertain"]
    assert result.coverage.status == "axis_unresolved"
    assert result.coverage.positive_roots is None


@pytest.mark.parametrize("units", [1., 10.])
def test_coupled_rotation_has_a_crossing_between_initial_frequency_samples(units):
    # The characteristic factors are z +/- i*pi/3 + k*exp(-z).
    # At k=5*pi/6 the second pair crosses at +/- i*pi/2. For units=1
    # the normalized crossing frequency is 3/7, outside any dyadic mesh.
    omega = np.pi/3
    a = [[0., -omega/units], [omega*units, 0.]]
    for offset, expected in ((-.001, 2), (0., None), (.001, 4)):
        k = 5*np.pi/6 + offset
        result = xs.delay_spectrum(a, [1.], [-k*np.eye(2)], count=6, mesh=30)
        assert result.coverage.positive_roots == expected
        if expected is None:
            assert result.coverage.status == "axis_unresolved"
            assert np.count_nonzero(result.real_part_sign == "uncertain") == 2
        else:
            assert np.count_nonzero(result.real_part_sign == "positive") == expected


def test_scalar_double_root_contributes_its_multiplicity():
    # z - 2 + exp(1-z) vanishes to order two at z=1. The other
    # Lambert W branches have negative real parts after shifting by 2.
    result = xs.delay_spectrum([[2.]], [1.], [[[-np.e]]], count=3, mesh=20)
    assert abs(result.roots[0] - 1) < 1e-6
    assert result.real_part_sign[0] == "uncertain"
    assert result.coverage.positive_roots == 2
    assert "more_modes_than_positive_signs" in result.coverage.issues


def test_repetition_merging_and_output_limits_have_distinct_evidence():
    # A semisimple repeated pair counts twice, although the raw solver
    # returns just one conjugate pair and cannot resolve individual modes.
    repeated = xs.delay_spectrum(np.zeros((2, 2)), [1.], [-2*np.eye(2)], count=2, mesh=20)
    assert repeated.coverage.positive_roots == 4 and repeated.positive_candidates == 2
    assert not repeated.resolved.any()
    assert "more_modes_than_candidates" in repeated.coverage.issues

    merged = xs.delay_spectrum(np.diag([1., 1.+5e-8]), [], [])
    assert len(merged.roots) == merged.positive_candidates == 1
    assert merged.coverage.positive_roots == 2
    assert "fewer_roots_than_states" in merged.coverage.issues
    assert "more_modes_than_candidates" in merged.coverage.issues

    truncated = xs.delay_spectrum(np.diag([3., 2., 1.]), [], [], count=1)
    assert truncated.coverage.positive_roots == truncated.positive_candidates == 3
    assert truncated.coverage.issues == ("fewer_roots_than_states", "more_modes_than_positive_signs")


def test_nonnormality_can_limit_a_boundary_check_without_losing_raw_roots():
    for shear, expected in ((0., 0), (1e6, None)):
        result = xs.delay_spectrum([[-1., shear], [0., -2.]], [], [])
        np.testing.assert_array_equal(result.roots, [-1., -2.])
        assert result.coverage.positive_roots == expected
        if shear:
            assert result.coverage.status == "axis_unresolved"
            assert result.coverage.boundary_ratio < 1e-10


def test_the_work_limit_cannot_be_misread_as_a_zero_count():
    result = xs.delay_spectrum([[0]], [1.], [[[-1e6]]], count=2, mesh=20)
    assert len(result.roots) == 2 and result.positive_candidates > 0
    assert result.coverage.status == "work_limit"
    assert result.coverage.positive_roots is None and 0 < result.coverage.samples <= 4097


def test_two_resolved_fine_roots_cannot_share_one_coarse_confirmation(monkeypatch):
    # Simulate rounding of a close split of the double zero of z-1+exp(-z).
    # All three measurements pass the local residual and slope screens.
    split = 5.6e-8

    def solve(engine, matrices, lags, mesh, count):
        roots = [split, -split] if mesh == 20 else [3.5e-8]
        return np.array(roots, complex), np.ones(len(roots), bool), 1

    monkeypatch.setattr(delay, "_solve", solve)
    result = xs.delay_spectrum([[1.]], [1.], [[[-1.+split**2/2]]], count=2, mesh=20)
    assert result.resolution.tolist() == ["ambiguous_mesh_match"]*2
    assert result.real_part_sign.tolist() == ["uncertain"]*2


def test_failed_winding_keeps_the_native_results(monkeypatch):
    expected = coupled(1000.)

    def fail(_):
        raise np.linalg.LinAlgError("unavailable")

    monkeypatch.setattr(np.linalg, "slogdet", fail)
    result = coupled(1000.)
    assert result.coverage.status == "numeric_failure" and result.coverage.positive_roots is None
    assert result.positive_candidates == expected.positive_candidates
    for key in ("roots", "vectors", "polished", "residuals", "mesh_change", "resolution"):
        np.testing.assert_array_equal(getattr(result, key), getattr(expected, key))


def test_coarse_failure_withholds_signs_but_preserves_the_primary_solve(monkeypatch):
    original = delay._solve

    def solve(engine, matrices, lags, mesh, count):
        if mesh == 15:
            raise xs.EngineError("coarse solve failed")
        return original(engine, matrices, lags, mesh, count)

    monkeypatch.setattr(delay, "_solve", solve)
    result = xs.delay_spectrum([[0.]], [1.], [[[-2.]]], mesh=30, count=2)
    assert np.all(result.roots.real > 0) and result.positive_candidates == 2
    assert result.resolution.tolist() == ["coarse_unresolved"]*2
    assert np.isnan(result.mesh_change).all() and (result.real_part_sign == "uncertain").all()
    assert result.coverage.positive_roots == 2


def test_contradictory_positive_signs_are_withheld(monkeypatch):
    monkeypatch.setattr(delay, "_count_positive", lambda *_: DelayCoverage("counted", 0))
    result = xs.delay_spectrum([[1.]], [], [])
    assert result.roots[0] == 1. and result.positive_candidates == 1
    assert result.resolution.tolist() == ["contour_conflict"]
    assert result.real_part_sign.tolist() == ["uncertain"]
    assert result.coverage.issues == ("excess_positive_candidates", "positive_sign_conflict")

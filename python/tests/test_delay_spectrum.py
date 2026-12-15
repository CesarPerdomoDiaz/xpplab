import numpy as np
import pytest

import xpplab as xs


@pytest.mark.parametrize("factor,positive", [(.9, 0), (1., 0), (1.1, 2)])
def test_scalar_hopf_and_lambert_control(factor, positive):
    # x'=-k*x(t-1), lambda_k=W_k(-k), first Hopf at k=pi/2.
    k = factor*np.pi/2
    result = xs.delay_spectrum([[0]], [1], [[[-k]]], count=4, mesh=40)
    roots = result.roots
    assert len(roots) == 4 and result.positive_candidates == positive
    assert np.all(np.diff(roots.real) <= 1e-12)
    np.testing.assert_allclose(roots+k*np.exp(-roots), 0, atol=1e-9)
    assert np.all(result.polished) and np.max(result.residuals) < 1e-10
    assert np.max(result.mesh_change) < 1e-9
    assert np.all(result.resolved[:2]) and np.all(result.error_estimate[:2] < 1e-9)
    expected = "positive" if factor > 1 else "uncertain" if factor == 1 else "negative"
    assert np.all(result.real_part_sign[:2] == expected)
    if factor == 1:
        np.testing.assert_allclose(np.sort(roots[:2].imag), [-np.pi/2, np.pi/2], atol=1e-9)
        assert np.max(abs(roots[:2].real)) < 1e-9
    scipy_special = pytest.importorskip("scipy.special")
    bounds = [scipy_special.lambertw(-k, j) for j in (-2, -1, 0, 1)]
    for root in bounds:
        assert min(abs(roots-root)) < 1e-9


def test_nonsymmetric_multilag_right_vector_and_interpolated_delay():
    root = .25
    lags = [.37, 1.2]
    weights = np.array([.2, .1])
    a = root-np.sum(weights*np.exp(-root*np.array(lags)))
    a0 = np.array([[a, 0], [4, -3]])
    delayed = [np.diag([w, 0]) for w in weights]
    result = xs.delay_spectrum(a0, lags, delayed, count=3, mesh=28)
    j = np.argmin(abs(result.roots-root))
    assert abs(result.roots[j]-root) < 1e-10
    v = result.vectors[j]
    assert abs(v[1]/v[0]-4/(root+3)) < 1e-9
    assert np.linalg.norm(v) == pytest.approx(1)
    assert result.polished[j] and result.positive_candidates == 1
    assert result.coarse_mesh == 14 and result.mesh_change[j] < 1e-9
    assert result.residuals[j] < 1e-10 and result.real_part_sign[j] == "positive"
    assert 0 < result.derivative_ratio[j] <= 1 + 1e-14


def test_ordinary_matrix_and_distinct_roots():
    result = xs.delay_spectrum([[1, 3], [0, -2]], [], [], count=8)
    np.testing.assert_allclose(result.roots, [1, -2], atol=1e-10)
    assert not np.any(result.polished) and np.all(np.isnan(result.mesh_change))
    assert result.coarse_mesh is None and result.positive_candidates == 1
    repeated = xs.delay_spectrum(np.eye(3), [], [])
    np.testing.assert_allclose(repeated.roots, [1])
    assert result.real_part_sign.tolist() == ["positive", "negative"]
    assert repeated.resolution.tolist() == ["ill_conditioned"]
    assert repeated.real_part_sign.tolist() == ["uncertain"]


@pytest.mark.parametrize("a,lag,matrix", [([[1]], [0], [[[1]]]), ([[1]], [-1], [[[1]]]),
                                         ([[np.nan]], [], []), ([[1]], [np.inf], [[[1]]]),
                                         ([[1, 1]], [], []), ([[1]], [1], []), ([[1j]], [], [])])
def test_rejects_an_invalid_linearization(a, lag, matrix):
    with pytest.raises((ValueError, xs.EngineError)):
        xs.delay_spectrum(a, lag, matrix)


def test_mesh_capacity_and_positive_count_beyond_returned_root():
    with pytest.raises(ValueError, match="collocation"):
        xs.delay_spectrum(np.eye(12), [1], [np.eye(12)], mesh=40)
    result = xs.delay_spectrum(np.diag([3., 2., 1.]), [], [], count=1)
    assert len(result.roots) == 1 and result.positive_candidates == 3


def test_polished_double_root_requires_a_conditioning_warning_even_with_zero_residual():
    # Delta(lambda) = lambda + exp(-1-lambda) has a double zero at -1.
    result = xs.delay_spectrum([[0]], [1], [[[-1/np.e]]], count=2, mesh=20)
    j = np.argmin(abs(result.roots + 1))
    assert abs(result.roots[j] + 1) < 1e-6 and result.residuals[j] < 1e-12
    assert result.derivative_ratio[j] < 1e-7
    assert not result.resolved[j] and result.real_part_sign[j] == "uncertain"


def test_unpolished_raw_positive_candidates_are_not_assigned_a_sign():
    # Re(lambda) <= log(k) for every root of lambda + k exp(-lambda)
    # with Re(lambda)>1. Collocation can return much larger raw values.
    k = 1e6
    result = xs.delay_spectrum([[0]], [1], [[[-k]]], count=2, mesh=20)
    impossible = result.roots.real > np.log(k)
    assert np.any(impossible) and result.positive_candidates > 0
    assert not result.resolved[impossible].any()
    assert np.all(result.real_part_sign[impossible] == "uncertain")
    assert np.all(result.residuals[impossible] > .9)


def test_coarsest_mesh_cannot_support_a_delay_mesh_comparison():
    coarse = xs.delay_spectrum([[0]], [1], [[[-1]]], count=1, mesh=10)
    assert coarse.coarse_mesh is None and np.isnan(coarse.mesh_change[0])
    assert coarse.resolution[0] == "no_coarse_mesh"
    assert coarse.real_part_sign[0] == "uncertain"
    refined = xs.delay_spectrum([[0]], [1], [[[-1]]], count=1, mesh=30)
    assert refined.resolved[0] and refined.real_part_sign[0] == "negative"
    assert refined.mesh_change[0] < 1e-9

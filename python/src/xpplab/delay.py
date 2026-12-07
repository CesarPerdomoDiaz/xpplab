"""Characteristic roots of an explicitly supplied retarded linearization."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import operator

import numpy as np

from . import _engine as E


@dataclass(frozen=True)
class DelaySpectrum:
    """Distinct rightmost delay roots and diagnostics for the supplied finite mesh.

    `vectors[j]` is a unit right null vector of the characteristic matrix
    evaluated at `roots[j]`. `residuals` scale its smallest singular value
    by the sum of the operator norms of its terms. `mesh_change` compares
    each root to its nearest coarser-grid root. Missing comparisons give
    NaN. `polished` records successful bordered Newton iterations.
    `positive_candidates` includes distinct retained candidates with real
    part above 1e-9, including candidates outside the requested output.

    Examples:
        >>> result = xs.delay_spectrum([[0]], [1], [[[-1]]], count=2)
        >>> bool(np.all(result.roots.real < 0))
        True

    See also:
        [delay_spectrum][xpplab.delay_spectrum] for the matrix convention.
    """

    roots: np.ndarray
    vectors: np.ndarray
    residuals: np.ndarray
    polished: np.ndarray
    mesh_change: np.ndarray
    mesh: int
    coarse_mesh: int | None
    positive_candidates: int


def _solve(engine, matrices, lags, mesh, count):
    pairs = np.empty((count, 2), dtype=np.float64)
    flags = np.empty(count, dtype=np.intc)
    found, positive = ctypes.c_int(), ctypes.c_int()
    dp, ip = ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int)
    engine.call("xppe_delay_roots", matrices.shape[1], len(lags),
                matrices.ctypes.data_as(dp), lags.ctypes.data_as(dp), mesh, count,
                pairs.ctypes.data_as(dp), flags.ctypes.data_as(ip),
                ctypes.byref(found), ctypes.byref(positive))
    pairs = pairs[:found.value]
    return pairs[:, 0]+1j*pairs[:, 1], flags[:found.value].astype(bool), positive.value


def _diagnostics(matrices, lags, roots):
    n = matrices.shape[1]
    norms = np.linalg.norm(matrices, ord=2, axis=(1, 2))
    vectors = np.full((len(roots), n), np.nan+0j)
    residuals = np.full(len(roots), np.inf)
    identity = np.eye(n)
    for j, root in enumerate(roots):
        # A common positive factor leaves the normalized residual and
        # singular vectors unchanged, even for large delay exponentials.
        with np.errstate(over="ignore", invalid="ignore"):
            arguments = -root*np.r_[0., lags]
        if not np.all(np.isfinite(arguments)):
            continue
        weights = np.exp(arguments-np.max(arguments.real))
        delta = (root*weights[0])*identity - np.sum(weights[:, None, None]*matrices, axis=0)
        scale = abs(root*weights[0])+np.sum(abs(weights)*norms)
        if not np.all(np.isfinite(delta)) or not np.isfinite(scale):
            continue
        try:
            _, singular, vh = np.linalg.svd(delta)
        except np.linalg.LinAlgError:
            continue
        vectors[j] = vh[-1].conj()
        residuals[j] = singular[-1]/scale if scale else 0
    return vectors, residuals


def delay_spectrum(instantaneous, lags, delayed, *, count=6, mesh=None) -> DelaySpectrum:
    """Estimate a finite set of characteristic roots for a constant discrete-delay equation.

    The supplied linearization is x'(t) = A0 x(t) + sum Ak x(t-tauk).
    Matrices use equation rows and state columns. Each positive lag in
    `lags` corresponds to one matrix in `delayed`. An empty lag list
    computes ordinary eigenvalues. The solver uses at most 256 collocation
    unknowns and reports distinct roots without algebraic multiplicities.

    Args:
        instantaneous: real square matrix A0 with at most 16 states.
        lags: up to 32 finite positive delays, in model time units.
        delayed: sequence of real square matrices Ak in the same order.
        count: requested maximum number of distinct rightmost roots, 1 to 256.
        mesh: Chebyshev intervals, 10 to 40. The default uses up to 30,
            respecting the bound on total collocation dimension.

    Returns:
        A [DelaySpectrum][xpplab.DelaySpectrum] with roots, right vectors,
        residuals, mesh changes and Newton-polish flags. A finite sample
        cannot certify the location of every root of a delay equation.

    Examples:
        >>> r = xs.delay_spectrum([[0]], [1], [[[-np.pi/2]]], count=2)
        >>> np.allclose(np.sort(r.roots.imag), [-np.pi/2, np.pi/2])
        True

    See also:
        [Delay equilibrium spectra](../python/analysis.md#delay-equilibrium-spectra).
    """
    if any(np.iscomplexobj(x) for x in (instantaneous, lags, delayed)):
        raise ValueError("the supplied coefficient matrices and delays must be real")
    a0 = np.asarray(instantaneous, dtype=np.float64)
    lags = np.ascontiguousarray(lags, dtype=np.float64)
    ak = np.asarray(delayed, dtype=np.float64)
    if a0.ndim != 2 or a0.shape[0] != a0.shape[1] or not 1 <= a0.shape[0] <= 16:
        raise ValueError("instantaneous must be a square matrix with 1 to 16 states")
    if lags.ndim != 1 or len(lags) > 32:
        raise ValueError("lags must be a one-dimensional sequence with at most 32 entries")
    n = len(a0)
    if len(lags) == 0 and ak.shape == (0,):
        ak = ak.reshape(0, n, n)
    if ak.shape != (len(lags), n, n):
        raise ValueError("supply one square delayed matrix per positive lag")
    matrices = np.ascontiguousarray(np.concatenate((a0[None, :, :], ak)))
    count = operator.index(count)
    mesh = min(30, 256//n-1) if mesh is None else operator.index(mesh)
    if not 1 <= count <= 256 or not 10 <= mesh <= 40 or (len(lags) and n*(mesh+1) > 256):
        raise ValueError("delay spectrum count or collocation mesh is outside the supported range")
    engine = E.Engine()
    coarse_mesh = max(10, mesh//2) if len(lags) and mesh > 10 else None
    try:
        roots, polished, positive = _solve(engine, matrices, lags, mesh, count)
        change = np.full(len(roots), np.nan)
        if coarse_mesh is not None:
            coarse, _, _ = _solve(engine, matrices, lags, coarse_mesh, count)
            if len(coarse):
                change = np.min(abs(roots[:, None]-coarse), axis=1)
    finally:
        engine.close()
    vectors, residuals = _diagnostics(matrices, lags, roots)
    return DelaySpectrum(roots, vectors, residuals, polished, change, mesh, coarse_mesh, positive)

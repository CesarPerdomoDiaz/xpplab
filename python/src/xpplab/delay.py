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
    This count includes unverified roots. Inspect `resolution` and
    `real_part_sign` before using any candidate. `derivative_ratio`
    measures the relative slope in the left and right singular directions.
    `error_estimate` is a first-order residual correction with a floating
    point floor. It is not a rigorous bound.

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
    derivative_ratio: np.ndarray
    error_estimate: np.ndarray
    resolution: np.ndarray

    @property
    def resolved(self) -> np.ndarray:
        """Which returned roots pass the residual, conditioning and applicable mesh checks.

        Examples:
            >>> r = xs.delay_spectrum([[0]], [1], [[[-1]]], count=2)
            >>> r.resolved.tolist()
            [True, True]

        See also:
            [real_part_sign][xpplab.DelaySpectrum.real_part_sign].
        """
        return self.resolution == "resolved"

    @property
    def real_part_sign(self) -> np.ndarray:
        """Report a sign only outside the error, mesh and 1e-9 real-part margins.

        These checks concern individual returned candidates. A finite list
        of negative roots cannot establish stability of a delay equation.

        Examples:
            >>> r = xs.delay_spectrum([[0]], [1], [[[-np.pi/2]]], count=2)
            >>> r.real_part_sign.tolist()
            ['uncertain', 'uncertain']

        See also:
            [resolved][xpplab.DelaySpectrum.resolved].
        """
        margin = np.maximum(1e-9, self.error_estimate)
        margin = np.fmax(margin, self.mesh_change)
        result = np.full(len(self.roots), "uncertain", dtype="U9")
        result[self.resolved & (self.roots.real > margin)] = "positive"
        result[self.resolved & (self.roots.real < -margin)] = "negative"
        return result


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


def _diagnostics(matrices, lags, roots, polished):
    n = matrices.shape[1]
    eps = np.finfo(float).eps
    norms = np.linalg.norm(matrices, ord=2, axis=(1, 2))
    vectors = np.full((len(roots), n), np.nan+0j)
    residuals = np.full(len(roots), np.inf)
    ratio = np.full(len(roots), np.nan)
    error = np.full(len(roots), np.inf)
    quality = np.full(len(roots), "unmeasured", dtype="U24")
    identity = np.eye(n)
    for j, root in enumerate(roots):
        # A common positive factor leaves the normalized residual and
        # singular vectors unchanged, even for large delay exponentials.
        with np.errstate(over="ignore", invalid="ignore"):
            arguments = -root*np.r_[0., lags]
        if not np.all(np.isfinite(arguments)):
            continue
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            weights = np.exp(arguments-np.max(arguments.real))
            delta = root * weights[0] * identity - np.sum(weights[:, None, None] * matrices, axis=0)
            scale = abs(root * weights[0]) + np.sum(abs(weights) * norms)
            # Scale the analytic derivative by the same frozen factor.
            # Differentiating the scaling would change the correction.
            delayed = weights[1:] * lags
            derivative = weights[0] * identity + np.sum(delayed[:, None, None] * matrices[1:], axis=0)
            derivative_bound = abs(weights[0]) + np.sum(abs(delayed) * norms[1:])
        if not np.all(np.isfinite(delta)) or not np.isfinite(scale):
            continue
        try:
            u, singular, vh = np.linalg.svd(delta)
        except np.linalg.LinAlgError:
            continue
        vectors[j] = vh[-1].conj()
        residuals[j] = singular[-1]/scale if scale else 0
        if not np.all(np.isfinite(derivative)) or not np.isfinite(derivative_bound):
            continue
        slope = abs(np.vdot(u[:, -1], derivative @ vectors[j]))
        if not np.isfinite(slope):
            continue
        ratio[j] = slope / derivative_bound if derivative_bound else 0
        if slope > 0:
            with np.errstate(over="ignore"):
                error[j] = max(singular[-1], eps * scale) / slope
        if len(lags) and not polished[j]:
            quality[j] = "unpolished"
        elif not np.isfinite(residuals[j]) or residuals[j] > 1e-8:
            quality[j] = "large_residual"
        elif (ratio[j] <= np.sqrt(eps) or (n > 1 and singular[-2] <= np.sqrt(eps) * scale)
              or not np.isfinite(error[j])):
            quality[j] = "ill_conditioned"
        else:
            quality[j] = "resolved"
    return vectors, residuals, ratio, error, quality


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
        vectors, residuals, ratio, error, quality = _diagnostics(matrices, lags, roots, polished)
        if coarse_mesh is not None:
            # Include a spare conjugate pair. Truncating a near-tie at the
            # output count should not turn its conjugate into a mesh error.
            coarse, flags, _ = _solve(engine, matrices, lags, coarse_mesh, min(256, count + 2))
            if len(coarse):
                coarse_quality = _diagnostics(matrices, lags, coarse, flags)[-1]
                distances = abs(roots[:, None] - coarse)
                nearest = np.argmin(distances, axis=1)
                change = distances[np.arange(len(roots)), nearest]
                quality[(quality == "resolved") & (coarse_quality[nearest] != "resolved")] = "coarse_unresolved"
                mismatch = change > 1e-7 * (1 + abs(roots))
                quality[(quality == "resolved") & mismatch] = "mesh_difference"
            else:
                quality[quality == "resolved"] = "coarse_unresolved"
        elif len(lags):
            quality[quality == "resolved"] = "no_coarse_mesh"
    finally:
        engine.close()
    return DelaySpectrum(roots, vectors, residuals, polished, change, mesh, coarse_mesh, positive,
                         ratio, error, quality)

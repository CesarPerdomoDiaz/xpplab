"""Characteristic roots of an explicitly supplied retarded linearization."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass, replace
import operator

import numpy as np

from . import _engine as E
from ._delay_coverage import DelayCoverage, count_positive as _count_positive


@dataclass(frozen=True)
class DelaySpectrum:
    """Distinct candidate roots and diagnostics for the supplied finite mesh.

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
    point floor. This estimate and `sign_margin` are empirical checks.
    `sign_margin` also accounts for accumulation, phase sensitivity and
    the matched coarse root's uncertainty, in inverse time units.
    `coverage` compares the returned signs and native count with an
    independent winding count, including multiplicity. Even well-resolved
    negative candidates can miss an unstable mode.

    Examples:
        >>> result = xs.delay_spectrum([[0]], [1], [[[-1]]], count=2)
        >>> result.real_part_sign.tolist()
        ['negative', 'negative']
        >>> result.coverage.positive_roots
        0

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
    sign_margin: np.ndarray | None = None
    coverage: DelayCoverage = DelayCoverage()

    def _candidate_rows(self):
        def number(x):
            return float(x) if np.isfinite(x) else None

        signs = self.real_part_sign
        for i, z in enumerate(self.roots):
            yield dict(candidate=i + 1, real=number(z.real), imaginary=number(z.imag),
                       real_part_sign=str(signs[i]), resolution=str(self.resolution[i]),
                       polished=bool(self.polished[i]), residual=number(self.residuals[i]),
                       derivative_ratio=number(self.derivative_ratio[i]),
                       mesh_change=number(self.mesh_change[i]), error_estimate=number(self.error_estimate[i]),
                       sign_margin=None if self.sign_margin is None else number(self.sign_margin[i]))

    def to_csv(self, path=None) -> str | None:
        """Export all returned candidate roots with their sign and the independent count.

        Missing or nonfinite measurements use empty cells. The count includes
        multiplicity and may exceed the number of returned positive candidates.
        An unresolved count has a blank value and an explicit coverage status.
        Complex right vectors remain available in `vectors`.

        Args:
            path: optional file to write, in UTF-8.

        Returns:
            CSV text if the path is omitted, otherwise None.

        Examples:
            >>> r = xs.delay_spectrum([[0]], [1], [[[-2]]], count=2)
            >>> header, first, second = r.to_csv().splitlines()
            >>> "real_part_sign" in header and "positive_roots" in header
            True

        See also:
            [DelayCoverage][xpplab.DelayCoverage] for the independent count.
            [Export](../reference/export.md) describes the desktop tables.
            Delay diagnostics are available through Python and MCP.
        """
        from pathlib import Path
        import csv
        import io

        status = dict(mesh=self.mesh, coarse_mesh=self.coarse_mesh,
                      positive_candidates=self.positive_candidates,
                      coverage_status=self.coverage.status, positive_roots=self.coverage.positive_roots,
                      coverage_issues=" ".join(self.coverage.issues))
        columns = ["candidate", "real", "imaginary", "real_part_sign", "resolution", "polished",
                   "residual", "derivative_ratio", "mesh_change", "error_estimate", "sign_margin",
                   *status]
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in self._candidate_rows():
            writer.writerow({**row, **status})
        if path is None:
            return out.getvalue()
        Path(path).write_bytes(out.getvalue().encode("utf-8"))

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
        """Report a sign only outside the applicable uncertainty margins.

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
        if self.sign_margin is not None:
            margin = np.maximum(margin, self.sign_margin)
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
    vectors = np.full((len(roots), n), np.nan+0j)
    residuals = np.full(len(roots), np.inf)
    ratio = np.full(len(roots), np.nan)
    error = np.full(len(roots), np.inf)
    margin = np.full(len(roots), np.inf)
    quality = np.full(len(roots), "unmeasured", dtype="U24")
    try:
        norms = np.linalg.norm(matrices, ord=2, axis=(1, 2))
    except (np.linalg.LinAlgError, FloatingPointError, MemoryError):
        return vectors, residuals, ratio, error, margin, quality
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
        except (np.linalg.LinAlgError, FloatingPointError, MemoryError):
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
            with np.errstate(over="ignore", invalid="ignore"):
                error[j] = max(singular[-1], eps * scale) / slope
                # A single relative rounding unit can miss even a simple
                # zero. Include an allowance for accumulation, matrix size
                # and the phase errors in lambda*tau. Keep the original
                # local correction separate from the sign decision.
                rounding = (n + len(lags) + 4) * eps
                guard = (singular[-1] + rounding*(scale + abs(root)*derivative_bound)) / slope
                if np.isfinite(guard):
                    margin[j] = max(1e-9, error[j], guard)
        if len(lags) and not polished[j]:
            quality[j] = "unpolished"
        elif not np.isfinite(residuals[j]) or residuals[j] > 1e-8:
            quality[j] = "large_residual"
        elif (ratio[j] <= np.sqrt(eps) or (n > 1 and singular[-2] <= np.sqrt(eps) * scale)
              or not np.isfinite(error[j])):
            quality[j] = "ill_conditioned"
        else:
            quality[j] = "resolved"
    return vectors, residuals, ratio, error, margin, quality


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
        count: requested maximum number of distinct candidates, 1 to 256.
        mesh: Chebyshev intervals, 10 to 40. The default uses up to 30,
            respecting the bound on total collocation dimension.

    Returns:
        A [DelaySpectrum][xpplab.DelaySpectrum] with roots, right vectors,
        residuals, mesh changes and Newton-polish flags. Inspect `coverage`
        for a separate count of right-half-plane roots or an explicit
        unresolved outcome. A finite sample cannot certify stability.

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
        vectors, residuals, ratio, error, margin, quality = _diagnostics(
            matrices, lags, roots, polished)
        if coarse_mesh is not None:
            # Include a spare conjugate pair. Truncating a near-tie at the
            # output count should not turn its conjugate into a mesh error.
            try:
                coarse, flags, _ = _solve(engine, matrices, lags, coarse_mesh, min(256, count + 2))
            except E.EngineError:
                # A failed comparison must not discard the primary solve.
                coarse = ()
            if len(coarse):
                coarse_margin, coarse_quality = _diagnostics(matrices, lags, coarse, flags)[-2:]
                with np.errstate(over="ignore"):
                    distances = abs(roots[:, None] - coarse)
                nearest = np.argmin(distances, axis=1)
                change = distances[np.arange(len(roots)), nearest]
                quality[(quality == "resolved") & (coarse_quality[nearest] != "resolved")] = "coarse_unresolved"
                mismatch = change > 1e-7 * (1 + abs(roots))
                quality[(quality == "resolved") & mismatch] = "mesh_difference"
                # A single coarse candidate cannot independently confirm
                # two distinct members of a cluster.
                matches = np.bincount(nearest[quality == "resolved"], minlength=len(coarse))
                quality[(quality == "resolved") & (matches[nearest] > 1)] = "ambiguous_mesh_match"
                with np.errstate(over="ignore"):
                    margin = np.maximum(margin, coarse_margin[nearest] + change)
            else:
                quality[quality == "resolved"] = "coarse_unresolved"
        elif len(lags):
            quality[quality == "resolved"] = "no_coarse_mesh"
    finally:
        engine.close()
    coverage = _count_positive(matrices, lags)
    modes = coverage.positive_roots
    issues = []
    if not len(lags) and len(roots) < n:
        issues.append("fewer_roots_than_states")
    if modes is not None:
        if modes > positive:
            issues.append("more_modes_than_candidates")
        if modes < positive:
            issues.append("excess_positive_candidates")
        signed = (quality == "resolved") & (roots.real > margin)
        reported = np.count_nonzero(signed)
        if modes > reported:
            issues.append("more_modes_than_positive_signs")
        elif modes < reported:
            # There is no basis to choose which positive sign is wrong.
            quality[signed] = "contour_conflict"
            issues.append("positive_sign_conflict")
    return DelaySpectrum(roots, vectors, residuals, polished, change, mesh, coarse_mesh, positive,
                         ratio, error, quality, margin, replace(coverage, issues=tuple(issues)))

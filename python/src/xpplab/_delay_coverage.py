"""Independent, bounded count of positive-real-part characteristic roots."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


_MAX_SAMPLES = 4097
_MAX_DEPTH = 48
_EPS = np.finfo(float).eps


@dataclass(frozen=True)
class DelayCoverage:
    """Compare a characteristic winding count with a finite candidate list.

    The check is numerical. A count of zero does not certify stability.
    It is independent of the collocation grids and never adds new candidates.

    Attributes:
        status: `counted` if both phase sums agree on a nonnegative integer.
            `axis_unresolved` indicates a singular or poorly conditioned
            boundary sample. `work_limit` means the phase could not be
            resolved within 4097 frequencies or 48 bisections. The other
            outcomes are `inconsistent_winding`, `numeric_failure` and
            `unavailable`.
        positive_roots: estimated number with strictly positive real part,
            including algebraic multiplicity, or None without a count.
        samples: number of nonnegative imaginary frequencies tested.
        boundary_ratio: smallest sampled ratio of the least singular
            value of Delta(iw) to |w| plus the sum of the coefficient
            norms, or None if unavailable. The interval check requires
            this ratio to exceed the square root of binary64 epsilon,
            after allowing for roundoff and variation between samples.
        issues: differences between the count, the native positive
            candidates and the positive signs on returned roots. Missing
            signs can reflect multiplicity, merging, truncation, uncertainty
            near zero or genuinely missed modes. `more_modes_than_candidates`
            and `more_modes_than_positive_signs` indicate a count above
            the corresponding quantity. `excess_positive_candidates`
            indicates a raw count above the winding count. A
            `positive_sign_conflict` withholds the conflicting signs.
            For ordinary matrices `fewer_roots_than_states` also reports
            truncation or merging on either side of the axis.

    Examples:
        >>> result = xs.delay_spectrum([[0]], [1], [[[-2]]], count=2)
        >>> result.coverage.status, result.coverage.positive_roots
        ('counted', 2)

    See also:
        [DelaySpectrum][xpplab.DelaySpectrum] for individual diagnostics.
    """

    status: str = "unavailable"
    positive_roots: int | None = None
    samples: int = 0
    boundary_ratio: float | None = None
    issues: tuple[str, ...] = ()


def count_positive(matrices, lags):
    """Apply the argument principle to a retarded constant-delay pencil.

    Put B = sum ||Ak||_2. For Re z >= 0 a root requires |z| <= B.
    F(z) = det Delta(z)/(z+B)^n has the same zeros in this half-plane.
    For |z| >= 4 n B, each eigenvalue of Delta(z)/(z+B) lies in a disk
    of radius 1/(2n) about 1. Its determinant therefore stays in the
    principal phase strip along the entire outer arc and tends to 1.

    A positively oriented right-half-plane contour goes *down* the axis.
    Real coefficients give conjugate symmetry, so the count is minus
    the upward phase change of F from zero to +i infinity divided by pi.
    We sample only z = i B y for 0 <= y <= 4 n, then close using the
    principal phase at the last point. The reference factor has known
    phase n atan(y). No determinant magnitudes need to be formed.
    """
    samples, minimum = 0, None

    def finish(status, count=None):
        return DelayCoverage(status, count, samples, minimum)

    n = matrices.shape[1]
    identity = np.eye(n)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            norms = np.linalg.norm(matrices, ord=2, axis=(1, 2))
            bound = np.sum(norms)
            if bound == 0:
                return finish("axis_unresolved")
            if not np.isfinite(bound):
                return finish("numeric_failure")
            active = norms[1:] > 0
            rates = lags[active] * bound
            scaled = matrices[1:][active] / bound
            weights = norms[1:][active] / bound
            instantaneous = matrices[0] / bound
            rounding = (n + len(rates) + 4) * _EPS

            def sample(y):
                nonlocal samples, minimum
                samples += len(y)
                phase = y[:, None] * rates
                delta = 1j*y[:, None, None]*identity - instantaneous
                delta -= np.einsum("jl,lab->jab", np.exp(-1j*phase), scaled)
                smallest = np.linalg.svd(delta, compute_uv=False)[:, -1]
                if not np.all(np.isfinite(smallest)):
                    raise FloatingPointError
                local = float(np.min(smallest / (1 + y)))
                minimum = local if minimum is None else min(minimum, local)
                # Account for accumulation and the sensitivity of the
                # exponential phases to rounded frequency-delay products.
                noise = rounding*(1 + y) + np.minimum(2., rounding*phase) @ weights
                safe = smallest - noise
                if np.any(safe <= np.sqrt(_EPS)*(1 + y)):
                    return None, None
                sign = np.linalg.slogdet(delta)[0]
                if not np.all(np.isfinite(sign)) or np.any(sign == 0):
                    raise FloatingPointError
                return sign, safe

            top = 4.*n
            ends, _ = sample(np.array([0., top]))
            if ends is None:
                return finish("axis_unresolved")
            starts = np.array([0.])
            left, right = ends[:1], ends[1:]
            width = top
            total = np.zeros(2)
            for _ in range(_MAX_DEPTH):
                if samples + len(starts) > _MAX_SAMPLES:
                    return finish("work_limit")
                h = .5*width
                mids = starts + h
                center, safe = sample(mids)
                if center is None:
                    return finish("axis_unresolved")
                # On this entire segment the normalized pencil differs
                # from its midpoint by at most h + sum ||Ak/B|| min(2,h B tau).
                # After left multiplication by the midpoint inverse, a
                # radius < 1/(2n) keeps each eigenvalue close enough to
                # 1 that the full phase change is < pi. Check both the
                # endpoint increment and its midpoint refinement.
                radius = h + np.minimum(2., h*rates) @ weights
                # Also screen the whole interval for a close approach
                # to the axis, including points between the samples.
                ok = (2*n*radius < safe) & (safe - radius > np.sqrt(_EPS)*(1 + mids + h))
                a, b, c = left[ok], center[ok], right[ok]
                total[0] += np.sum(np.angle(c*a.conj()))
                total[1] += np.sum(np.angle(b*a.conj()) + np.angle(c*b.conj()))
                if np.all(ok):
                    break
                bad = ~ok
                starts = np.r_[starts[bad], mids[bad]]
                left = np.r_[left[bad], center[bad]]
                right = np.r_[center[bad], right[bad]]
                width = h
            else:
                return finish("work_limit")
            reference = n*np.arctan(top)
            tail = np.angle(ends[-1]*np.exp(-1j*reference))
            counts = (tail + reference - total) / np.pi
            nearest = int(np.rint(counts[1]))
            if nearest < 0 or np.any(np.abs(counts - nearest) > np.sqrt(_EPS)):
                return finish("inconsistent_winding")
            return finish("counted", nearest)
    except (np.linalg.LinAlgError, FloatingPointError, MemoryError):
        return finish("numeric_failure")

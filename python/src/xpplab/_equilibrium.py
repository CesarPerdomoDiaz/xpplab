"""Read the native fixed-point checks without repeating numerical work in Python."""
from __future__ import annotations

import ctypes
from dataclasses import asdict, dataclass
import math


_FLAGS = (
    "unsupported_model", "large_residual", "large_correction", "ill_conditioned",
    "near_neutral", "spectrum_disagreement", "clustered_spectrum", "numeric_failure",
)


@dataclass(frozen=True)
class EquilibriumEvidence:
    """Numerical evidence for a fixed point and its local stability.

    On engine API 33 or later, the evidence accompanies each equilibrium.
    The original eigenvalues stay on the equilibrium. The checked values
    come from the engine's extrapolated central differences at that point.
    A missing field is None. A small residual alone cannot establish
    stability or locate a multiple root accurately.

    Attributes:
        flags (int): native bit mask. Zero indicates agreement.
        issues (tuple[str, ...]): names of all issues, in bit order.
        residual_inf (float | None): maximum absolute derivative, or the
            maximum absolute component of the map minus its input.
        scaled_residual (float | None): maximum after dividing each component
            by the larger of one and the absolute state coordinate.
        scaled_correction (float | None): norm of the estimated next Newton
            correction with the same scaling. The solver does not apply it.
        rcond (float | None): reciprocal infinity-norm condition number of
            the scaled root Jacobian. A map uses its derivative minus I.
        raw_difference (float | None): largest difference between matched
            native and checked eigenvalues.
        repeat_difference (float | None): largest discrepancy from the two
            additional central differences.
        neutral_band (float | None): empirical uncertainty band around the
            imaginary axis or unit circle.
        margin (float | None): smallest distance of a checked eigenvalue
            to the stability boundary.
        stable_count (int | None): resolved number of stable eigenvalues.
        unstable_count (int | None): resolved number of unstable eigenvalues.
        separation (float | None): least distance between two checked
            eigenvalues. Undefined for a scalar.
        raw_flags (int): flags on the supplied XPPAUT root before verification.
        raw_residual_inf (float | None): original unscaled residual.
        raw_scaled_residual (float | None): original scaled residual.
        raw_scaled_correction (float | None): original estimated correction.
        raw_rcond (float | None): original reciprocal condition number.
        drift (float): maximum scaled displacement to the checked point.
            Zero means the evidence applies to the original point.
        point (tuple[float, ...]): checked state, in model variable order.
            Only a separate local XPPAUT solve with improved residual and
            correction and a fully resolved spectrum can move this point.
        eigenvalues (tuple[complex, ...] | None): checked spectrum in the
            order matched to the original one.

    Examples:
        >>> m = xs.load(xs.example("lecar.ode"))
        >>> check = m.equilibrium().evidence
        >>> check.stable_count, check.unstable_count
        (1, 1)
        >>> check.margin > check.neutral_band
        True

    See also:
        [eq](../reference/eq.md) and [equilibrium][xpplab.Model.equilibrium].
    """

    flags: int
    issues: tuple[str, ...]
    residual_inf: float | None
    scaled_residual: float | None
    scaled_correction: float | None
    rcond: float | None
    raw_difference: float | None
    repeat_difference: float | None
    neutral_band: float | None
    margin: float | None
    stable_count: int | None
    unstable_count: int | None
    separation: float | None
    raw_flags: int
    raw_residual_inf: float | None
    raw_scaled_residual: float | None
    raw_scaled_correction: float | None
    raw_rcond: float | None
    drift: float
    point: tuple[float, ...]
    eigenvalues: tuple[complex, ...] | None


def evidence(engine, x, re, im):
    if engine.api_version < 33:
        return None
    n = len(x)
    data = (ctypes.c_double * (18 + n))()
    real, imag = (ctypes.c_double * n)(), (ctypes.c_double * n)()
    engine.call("xppe_equilibrium_check", x, re, im, real, imag, data, len(data))
    flags = int(data[0])
    issues = tuple(name for i, name in enumerate(_FLAGS) if flags & (1 << i))
    values = tuple(complex(r, i) for r, i in zip(real, imag))
    if not all(math.isfinite(z.real) and math.isfinite(z.imag) for z in values):
        values = None
    return EquilibriumEvidence(
        flags, issues,
        *(d if math.isfinite(d) else None for d in data[1:9]),
        *(int(d) if math.isfinite(d) else None for d in data[9:11]),
        data[11] if math.isfinite(data[11]) else None, int(data[12]),
        *(d if math.isfinite(d) else None for d in data[13:17]),
        data[17], tuple(data[18:]), values)


def evidence_record(eq, order=None):
    """JSON view of the engine check. A basin uses axis order for the checked point."""
    check = eq.evidence
    if check is None:
        return None
    data = asdict(check)
    data["issues"] = list(check.issues)
    point = dict(zip(eq.values, check.point))
    data["point"] = [point[key] for key in (eq.values if order is None else order)]
    data["raw_eigenvalues"] = [[float(z.real), float(z.imag)] for z in eq.eigenvalues]
    if check.eigenvalues is not None:
        data["eigenvalues"] = [[z.real, z.imag] for z in check.eigenvalues]
    return data

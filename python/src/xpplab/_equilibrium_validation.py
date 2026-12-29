"""Verify the stored C equilibrium evidence without opening a model.

The check is structural. Replaying a trusted study recomputes all the
measurements from its archived source with a fresh engine.
"""

from dataclasses import fields
from itertools import combinations
import math

from ._equilibrium import EquilibriumEvidence, _FLAGS
from .studies import _number


_FIELDS = {f.name for f in fields(EquilibriumEvidence)} | {"raw_eigenvalues"}
_METRICS = ("residual_inf", "scaled_residual", "scaled_correction", "rcond")
_DISTANCES = ("raw_difference", "repeat_difference", "neutral_band", "margin", "separation")
_TOL = math.sqrt(math.ulp(1.0))
_ACCURACY = (1 << _FLAGS.index("large_residual")) | (1 << _FLAGS.index("large_correction"))
_CLUSTER = 1 << _FLAGS.index("clustered_spectrum")


def _vector(values, n):
    return isinstance(values, list) and len(values) == n and all(map(_number, values))


def spectrum(values, n):
    return isinstance(values, list) and len(values) == n and all(_vector(z, 2) for z in values)


def _metrics(check, state, residual):
    if not _vector(check["point"], len(state)) or not _number(check["drift"]):
        raise ValueError("Missing or invalid equilibrium point")
    drift = max(abs(a-b)/max(1., abs(a)) for a, b in zip(state, check["point"]))
    if not math.isclose(drift, check["drift"], rel_tol=1e-12):
        raise ValueError("Equilibrium displacement differs from the checked point")
    for key in (*_METRICS, *("raw_"+k for k in _METRICS), *_DISTANCES):
        value = check[key]
        if value is not None and (not _number(value) or value < 0):
            raise ValueError("Invalid equilibrium metric")
    if residual is not None and check["raw_residual_inf"] is not None and residual != check["raw_residual_inf"]:
        raise ValueError("Residual differs from the original Newton check")
    if drift:
        # A separate solve is allowed only for a regular but insufficiently
        # accurate root. The C check must have improved both measures.
        radius = math.ulp(1.)**(1/3)
        if (drift > radius or check["raw_flags"] & ~(_ACCURACY | _CLUSTER)
                or check["raw_flags"] & _CLUSTER and not check["flags"] & _CLUSTER
                or check["raw_scaled_correction"] > radius
                or not check["raw_flags"] & _ACCURACY or check["flags"] & ~_CLUSTER
                or check["scaled_residual"] >= check["raw_scaled_residual"]
                or check["scaled_correction"] >= check["raw_scaled_correction"]):
            raise ValueError("Invalid separate Newton check")
    elif (check["flags"] != check["raw_flags"]
          or any(check[key] != check["raw_"+key] for key in _METRICS)):
        raise ValueError("Evidence changed without a separate Newton check")


def _accuracy(check, prefix):
    issues = {name for i, name in enumerate(_FLAGS) if check[prefix+"flags"] & (1 << i)}
    residual, scaled, correction, rcond = [check[prefix+k] for k in _METRICS]
    if (None in (residual, scaled, rcond) or scaled > residual
            or correction is None and rcond != 0
            or ("large_residual" in issues) != (scaled > _TOL)
            or ("large_correction" in issues) != (correction is not None and correction > _TOL)
            or ("ill_conditioned" in issues) != (rcond < _TOL)):
        raise ValueError("Equilibrium flags conflict with the accuracy checks")


def _spectrum_checks(check, n, discrete):
    if any(check[key] is None for key in _DISTANCES[:-1]):
        raise ValueError("Missing spectral evidence")
    old, new = check["raw_eigenvalues"], check["eigenvalues"]
    if not spectrum(new, n):
        raise ValueError("Missing checked spectrum")
    # Match the C definition, with the unit circle as the stability
    # boundary for maps. The stored spectra are already paired.
    def margins(values):
        return [math.hypot(*z)-1 if discrete else z[0] for z in values]

    first, second = margins(old), margins(new)
    margin = min(map(abs, second))
    band = check["neutral_band"]
    issues = check["issues"]
    disagree = any((a > 0) != (b > 0) or (a < 0) != (b < 0) for a, b in zip(first, second))
    # Two platforms can round hypot differently on the unit circle.
    boundary = discrete and min(map(abs, first + second)) <= 8*math.ulp(1.)
    if (not math.isclose(check["raw_difference"], max(math.dist(a, b) for a, b in zip(old, new)),
                         rel_tol=1e-12)
            or band < max(8*_TOL, 2*check["raw_difference"], 4*check["repeat_difference"])
            or not math.isclose(check["margin"], margin, rel_tol=1e-12, abs_tol=1e-15)
            or (check["margin"] <= band) != ("near_neutral" in issues)
            or not boundary and disagree != ("spectrum_disagreement" in issues)):
        raise ValueError("Stability conflicts with the checked spectrum")
    if check["unstable_count"] is not None:
        stable = sum(x < 0 for x in second)
        if (any(type(check[k]) is not int for k in ("stable_count", "unstable_count"))
                or check["stable_count"] != stable or check["unstable_count"] != n - stable
                or disagree or any(x == 0 for x in first)):
            raise ValueError("Incorrect equilibrium stability counts")
    separation = check["separation"]
    if (separation is None) != (n == 1):
        raise ValueError("Missing or unexpected eigenvalue separation")
    if n > 1:
        if separation <= 2*band and "clustered_spectrum" not in check["issues"]:
            raise ValueError("Missing clustered spectrum warning")
        # C's XPPE_EQ_CHECK_MAX is 32. Keep inspection linear for larger
        # input from other versions, including untrusted files.
        if n <= 32:
            expected = min(math.dist(a, b) for a, b in combinations(new, 2))
            if not math.isclose(separation, expected, rel_tol=1e-12):
                raise ValueError("Incorrect checked eigenvalue separation")


def validate(check, state, *, discrete=False, residual=None):
    """Check a native result against the raw state, spectrum and residual."""
    if not isinstance(state, list) or not state or not all(map(_number, state)):
        raise ValueError("Missing or invalid Newton state")
    n = len(state)
    if (not isinstance(check, dict) or set(check) != _FIELDS
            or any(type(check[k]) is not int or not 0 <= check[k] < 1 << len(_FLAGS)
                   for k in ("flags", "raw_flags"))
            or check["issues"] != [name for i, name in enumerate(_FLAGS) if check["flags"] & (1 << i)]
            or not spectrum(check["raw_eigenvalues"], n)
            or check["eigenvalues"] is not None and not spectrum(check["eigenvalues"], n)):
        raise ValueError("Invalid equilibrium evidence")
    _metrics(check, state, residual)
    if check["flags"] & ~_CLUSTER:
        if check["stable_count"] is not None or check["unstable_count"] is not None:
            raise ValueError("Unresolved equilibrium cannot report stability counts")
    elif check["unstable_count"] is None:
        raise ValueError("Missing equilibrium stability counts")
    if "unsupported_model" in check["issues"]:
        if (len(check["issues"]) != 1 or check["eigenvalues"] is not None
                or any(check[key] is not None for key in (*_METRICS, *_DISTANCES))):
            raise ValueError("Unsupported equilibrium cannot have measured stability evidence")
    elif "numeric_failure" not in check["issues"]:
        # A numerical failure may leave only partial results. A complete
        # measurement can still be inconclusive, e.g. near a zero eigenvalue.
        _accuracy(check, "")
        _accuracy(check, "raw_")
        _spectrum_checks(check, n, discrete)

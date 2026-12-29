"""Read the C fixed-point checks retained in planar basin archives.

The evidence belongs to a concrete Newton attempt. The original state,
classification radii and checked point all use basin axis order.
"""

from dataclasses import fields
import math

from ._equilibrium import EquilibriumEvidence, _FLAGS
from .studies import _number


_FIELDS = {f.name for f in fields(EquilibriumEvidence)} | {"raw_eigenvalues"}
_METRICS = ("residual_inf", "scaled_residual", "scaled_correction", "rcond")
_DISTANCES = ("raw_difference", "repeat_difference", "neutral_band", "margin", "separation")
_TOL = math.sqrt(math.ulp(1.0))
_ACCURACY = (1 << _FLAGS.index("large_residual")) | (1 << _FLAGS.index("large_correction"))
_CLUSTER = 1 << _FLAGS.index("clustered_spectrum")


def issue(check, state, radii, stability_tol, *, sink):
    """Require the native stability decision in addition to the planar screens."""
    if check is None:  # Older engines have no second spectrum.
        return None
    if check["unstable_count"] is None:
        return "Native stability unresolved: " + ", ".join(check["issues"])
    largest = max(z[0] for z in check["eigenvalues"])
    if sink:
        if largest >= -stability_tol:
            return "The checked spectrum does not verify a sink at this tolerance"
        if any(abs(a-b) > .01*r for a, b, r in zip(state, check["point"], radii)):
            return "The separate Newton check moved too far for these radii"
    elif largest <= stability_tol:
        return "The checked spectrum does not verify instability at this tolerance"
    return None


def enabled(section, api):
    if "equilibrium_evidence" not in section:
        return False
    version = section["equilibrium_evidence"]
    if type(version) is not int or version != 1 or api < 33:
        raise ValueError("Unsupported basin equilibrium evidence")
    return True


def _pair(values):
    return isinstance(values, list) and len(values) == 2 and all(map(_number, values))


def _spectrum(values):
    return isinstance(values, list) and len(values) == 2 and all(map(_pair, values))


def _metrics(row, check):
    state = row["state"]
    if not _pair(state) or not _pair(check["point"]) or not _number(check["drift"]):
        raise ValueError("Missing or invalid basin equilibrium point")
    drift = max(abs(a-b)/max(1., abs(a)) for a, b in zip(state, check["point"]))
    if not math.isclose(drift, check["drift"], rel_tol=1e-12):
        raise ValueError("Basin equilibrium displacement differs from the checked point")
    for key in (*_METRICS, *("raw_"+k for k in _METRICS), *_DISTANCES):
        value = check[key]
        if value is not None and (not _number(value) or value < 0):
            raise ValueError("Invalid basin equilibrium metric")
    residual = row["rhs_max_abs"]
    if residual is not None and check["raw_residual_inf"] is not None and residual != check["raw_residual_inf"]:
        raise ValueError("Basin residual differs from the original Newton check")
    if drift:
        # A separate solve is allowed only for a regular but insufficiently
        # accurate root. The C check must have improved both measures.
        if (drift > math.ulp(1.)**(1/3) or check["raw_flags"] & ~(_ACCURACY | _CLUSTER)
                or not check["raw_flags"] & _ACCURACY or check["flags"] & ~_CLUSTER
                or check["scaled_residual"] >= check["raw_scaled_residual"]
                or check["scaled_correction"] >= check["raw_scaled_correction"]):
            raise ValueError("Invalid separate basin Newton check")
    elif (check["flags"] != check["raw_flags"]
          or any(check[key] != check["raw_"+key] for key in _METRICS)):
        raise ValueError("Evidence changed without a separate basin Newton check")


def _resolved(check):
    if (any(check[key] is None for key in (*_METRICS, *_DISTANCES))
            or check["rcond"] < _TOL or check["scaled_residual"] > _TOL
            or check["scaled_correction"] > _TOL):
        raise ValueError("Insufficient evidence for resolved basin stability")
    old, new = check["raw_eigenvalues"], check["eigenvalues"]
    if not _spectrum(new):
        raise ValueError("Missing checked basin spectrum")
    margin = min(abs(z[0]) for z in new)
    stable = sum(z[0] < 0 for z in new)
    band = check["neutral_band"]
    if (any(type(check[k]) is not int for k in ("stable_count", "unstable_count"))
            or check["stable_count"] != stable or check["unstable_count"] != 2 - stable
            or any((a[0] > 0) != (b[0] > 0) or a[0] == 0 for a, b in zip(old, new))
            or not math.isclose(check["separation"], math.dist(*new), rel_tol=1e-12)
            or not math.isclose(check["raw_difference"], max(math.dist(a, b) for a, b in zip(old, new)),
                                rel_tol=1e-12)
            or band < max(8*_TOL, 2*check["raw_difference"], 4*check["repeat_difference"])
            or check["margin"] != margin or margin <= band
            or check["separation"] <= 2*band and "clustered_spectrum" not in check["issues"]):
        raise ValueError("Basin stability conflicts with the checked spectrum")


def validate(row, recipe, required, *, target=False):
    """Check stored evidence without a model, solver, or inferred legacy values."""
    if required != ("evidence" in row):
        raise ValueError("Inconsistent basin equilibrium evidence coverage")
    if not required:
        return
    if target and "status" in row:
        raise ValueError("A stage target must be an accepted sink")
    check = row["evidence"]
    status = "sink" if target else row["status"]
    if check is None and status in ("failed", "unresolved") and row["state"] is None:
        return
    if (not isinstance(check, dict) or set(check) != _FIELDS
            or any(type(check[k]) is not int or not 0 <= check[k] < 1 << len(_FLAGS)
                   for k in ("flags", "raw_flags"))
            or check["issues"] != [name for i, name in enumerate(_FLAGS) if check["flags"] & (1 << i)]
            or not _spectrum(check["raw_eigenvalues"])
            or check["eigenvalues"] is not None and not _spectrum(check["eigenvalues"])):
        raise ValueError("Invalid basin equilibrium evidence")
    _metrics(row, check)
    if check["flags"] & ~_CLUSTER:
        if check["stable_count"] is not None or check["unstable_count"] is not None:
            raise ValueError("Unresolved equilibrium cannot report stability counts")
    else:
        _resolved(check)
    if status in ("sink", "duplicate", "unstable"):
        problem = issue(check, row["state"], recipe["radii"], recipe["stability_tol"],
                        sink=status != "unstable")
        if problem:
            raise ValueError(f"Unverified basin target. {problem}")

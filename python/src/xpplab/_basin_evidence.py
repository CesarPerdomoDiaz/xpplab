"""Read the C fixed-point checks retained in planar basin archives.

The evidence belongs to a concrete Newton attempt. The original state,
classification radii and checked point all use basin axis order.
"""

from . import _equilibrium_validation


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
    if not isinstance(row["state"], list) or len(row["state"]) != 2:
        raise ValueError("Missing or invalid basin equilibrium point")
    _equilibrium_validation.validate(check, row["state"], residual=row["rhs_max_abs"])
    if status in ("sink", "duplicate", "unstable"):
        problem = issue(check, row["state"], recipe["radii"], recipe["stability_tol"],
                        sink=status != "unstable")
        if problem:
            raise ValueError(f"Unverified basin target. {problem}")

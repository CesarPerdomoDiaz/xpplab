"""Data-only representation of a bounded multistart calibration.

Parameter and state order have scientific meaning. Keep explicit ordered
lists even when a JSON transport sorts every dictionary by key.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import csv
import hashlib
import math
import re

import numpy as np

from .identification import Estimate, Observation
from .studies import (MAX_GRID_RUNS, _check_study_values, _digest, _name, _number,
                      _scalar, _settings_valid)


FORMAT = "xpplab.calibration/1"
PAUSED = ("checkpoint", "budget", "cancelled")


def _plain(value):
    if isinstance(value, Mapping):
        if not all(_name(key) for key in value):
            raise ValueError("Expected nonempty names")
        return {key: _plain(v) for key, v in value.items()}
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return _scalar(value)


def _mapping(data):
    if not isinstance(data, Mapping) or not all(_name(key) for key in data):
        raise ValueError("Supply a mapping of names to values")
    normalized = {key.lower(): value for key, value in data.items()}
    if len(normalized) != len(data):
        raise ValueError("Duplicate names ignoring case")
    return normalized


def recipe(observations, held_out, bounds, starts, settings, loss, f_scale, perturbation, known_noise):
    def row(data):
        if not isinstance(data, Observation):
            raise ValueError("Supply Observation objects")
        return dict(times=data.times, columns=list(data.values), values=data.values,
                    initial=data.initial, sigma=data.sigma)

    bounds = _mapping(bounds)
    return _plain(dict(parameter_order=list(bounds), bounds=bounds,
                       starts=[_mapping(start) for start in starts],
                       settings=_mapping({} if settings is None else settings),
                       observations=[row(r) for r in observations], held_out=[row(r) for r in held_out],
                       loss=loss, f_scale=f_scale, perturbation=perturbation, known_noise=known_noise))


def _vector(values, n):
    return isinstance(values, list) and len(values) == n and all(map(_number, values))


def _matrix(values, m, n):
    return isinstance(values, list) and len(values) == m and all(_vector(row, n) for row in values)


def _ordered(mapping, names):
    return (isinstance(mapping, dict) and isinstance(names, list) and names and all(map(_name, names))
            and len(names) == len(mapping) == len({n.lower() for n in names}) and set(names) == set(mapping))


def _observation(data, known_noise):
    t, names, values = (data[key] for key in ("times", "columns", "values"))
    initial, noise = data["initial"], data["sigma"]
    if (set(data) != {"times", "columns", "values", "initial", "sigma"}
            or not t or not _vector(t, len(t)) or any(x >= y for x, y in zip(t, t[1:]))
            or not _ordered(values, names) or not all(_vector(v, len(t)) for v in values.values())
            or not isinstance(initial, dict) or not all(map(_number, _mapping(initial).values()))
            or not isinstance(noise, dict) or not noise.keys() <= values.keys()
            or known_noise and noise.keys() != values.keys()):
        raise ValueError("Invalid times, state measurements, initial values or missing known_noise sigma")
    for sigma in noise.values():
        if not (_number(sigma) and sigma > 0 or _vector(sigma, len(t)) and min(sigma) > 0):
            raise ValueError("Supply one positive standard deviation or one per measurement")
    return Observation(t, {name: values[name] for name in names}, initial, noise)


def arguments(r):
    """Check ordered, portable inputs before reconstructing the public estimation request."""
    names, bounds, starts = r["parameter_order"], r["bounds"], r["starts"]
    if (set(r) != {"parameter_order", "bounds", "starts", "settings", "observations", "held_out",
                   "loss", "f_scale", "perturbation", "known_noise"}
            or not _ordered(bounds, names) or any(n != n.lower() for n in names)
            or not all(_vector(pair, 2) and 0 < pair[1] - pair[0] < math.inf for pair in bounds.values())
            or not isinstance(starts, list) or not 1 <= len(starts) <= MAX_GRID_RUNS):
        raise ValueError("Supply finite ordered bounds and between 1 and 400 optimizer starts")
    for start in starts:
        if (not isinstance(start, dict) or start.keys() != bounds.keys() or not all(
                _number(start[k]) and lo <= start[k] <= hi for k, (lo, hi) in bounds.items())):
            raise ValueError("Every initial guess must name all fitted parameters within bounds")
    if (type(r["known_noise"]) is not bool or not _number(r["f_scale"]) or r["f_scale"] <= 0
            or not _number(r["perturbation"]) or r["perturbation"] < 0
            or r["loss"] not in ("linear", "huber", "soft_l1")
            or not isinstance(r["observations"], list) or not r["observations"]
            or not isinstance(r["held_out"], list) or not isinstance(r["settings"], dict)):
        raise ValueError("Invalid calibration data, loss, scale or noise controls")
    options = r["settings"]
    if {"method", "meth"} <= options.keys():
        raise ValueError("Select the integration method once")
    for name, value in options.items():
        if name in ("method", "meth") and _name(value):
            continue
        if (name not in ("dt", "t0", "total", "nout", "bound", "maxstor", "method", "meth")
                or not _number(value) or name != "t0" and value <= 0
                or name in ("nout", "maxstor", "method", "meth")
                and not (float(value).is_integer() and value < 2**31)):
            raise ValueError("Invalid RK4 override")
    return dict(observations=[_observation(d, r["known_noise"]) for d in r["observations"]],
                held_out=[_observation(d, False) for d in r["held_out"]],
                bounds={name: bounds[name] for name in names}, starts=starts, settings=options,
                loss=r["loss"], f_scale=r["f_scale"], perturbation=r["perturbation"],
                known_noise=r["known_noise"])


def residual_digest(residual):
    """Fingerprint the ordered weighted residuals at a converged optimizer start."""
    return _digest({"residual": np.asarray(residual, dtype=float).tolist()})


def _attempts(record, request):
    attempts, masks = record["attempts"], record["active_masks"]
    starts, bounds = request["starts"], request["bounds"]
    n, total, p = len(attempts), len(starts), len(bounds)
    restored, stop = record["restored"], record["stop"]
    digests = record["residual_sha256"]
    if (not isinstance(attempts, list) or not isinstance(masks, list) or len(masks) != n
            or not isinstance(digests, list) or len(digests) != n
            or type(restored) is not int or not 0 <= restored <= n <= total
            or stop not in (*PAUSED, "completed", "failed")
            or stop in ("budget", "cancelled") and n == total
            or stop in ("completed", "failed") and n != total):
        raise ValueError("Inconsistent start counts or stop reason")
    converged = []
    for i, (row, active) in enumerate(zip(attempts, masks)):
        fields = {"start", "success", "message"}
        if (not _vector(row["start"], p) or row["start"] != [starts[i][name] for name in bounds]
                or type(row["success"]) is not bool or not _name(row["message"])):
            raise ValueError("An outcome does not follow the requested start sequence")
        if row["success"] or "status" in row:
            fields.update(("status", "cost", "optimality", "evaluations", "coefficients"))
            if (type(row["status"]) is not int or (row["status"] > 0) != row["success"]
                    or type(row["evaluations"]) is not int or row["evaluations"] <= 0
                    or any(not _number(row[k]) or row[k] < 0 for k in ("cost", "optimality"))
                    or not _vector(row["coefficients"], p) or not all(
                        lo <= x <= hi for x, (lo, hi) in zip(row["coefficients"], bounds.values()))):
                raise ValueError("Invalid optimizer outcome")
        if row["success"]:
            if (not isinstance(active, list) or len(active) != p
                    or any(type(side) is not int or side not in (-1, 0, 1) for side in active)):
                raise ValueError("Missing or invalid active bounds")
            if not isinstance(digests[i], str) or not re.fullmatch(r"[a-f0-9]{64}", digests[i]):
                raise ValueError("Missing or invalid residual digest")
            converged.append(i)
            if stop == "completed":
                fields.update(("cost_delta", "scaled_distance"))
                if any(not _number(row[k]) or row[k] < 0 for k in ("cost_delta", "scaled_distance")):
                    raise ValueError("Invalid separation between fitted starts")
        elif active is not None or digests[i] is not None:
            raise ValueError("No active bounds or residual digest for a failed start")
        if set(row) != fields:
            raise ValueError("Unexpected or missing optimizer fields")
    if stop == "failed":
        error = record["failure"]
        if (error["stage"] != ("assessment" if converged else "selection")
                or not _name(error["type"]) or not _name(error["message"])):
            raise ValueError("Missing reason for calibration failure")
    elif record["failure"] is not None:
        raise ValueError("Unexpected failure record")
    if stop == "completed":
        if not converged:
            raise ValueError("Cannot select a fit without a converged start")
        best = min(converged, key=lambda i: attempts[i]["cost"])
        for i in converged:
            if attempts[i]["cost_delta"] != attempts[i]["cost"] - attempts[best]["cost"]:
                raise ValueError("Invalid difference from the minimum cost")
        _result(record, request, best)
    elif record["result"] is not None:
        raise ValueError("Unfinished or failed calibrations cannot publish a selected fit")
    return dict(converged=len(converged), failed=n-len(converged), unrun=total-n)


def _predictions(curves, observations):
    if not isinstance(curves, list) or len(curves) != len(observations):
        raise ValueError("Missing predictions")
    for predicted, row in zip(curves, observations):
        if (not isinstance(predicted, dict) or predicted.keys() != row.values.keys()
                or not all(_vector(values, len(row.times)) for values in predicted.values())):
            raise ValueError("Prediction missing or inconsistent with recorded observations")


def _errors(predicted, measured, sigma):
    with np.errstate(over="ignore", invalid="ignore"):
        errors = (np.asarray(predicted, dtype=float) - np.asarray(measured, dtype=float)) / sigma
    if not np.isfinite(errors).all():
        raise ValueError("Nonfinite standardized prediction error")
    return errors


def _residuals(curves, observations):
    values = [_errors(curve[name], samples, obs.sigma.get(name, 1.))
              for curve, obs in zip(curves, observations) for name, samples in obs.values.items()]
    return np.concatenate(values) if values else np.empty(0)


def _rms(vector):
    if not vector.size:
        return None
    scale = float(np.max(np.abs(vector)))
    return scale * float(np.sqrt(np.mean((vector / scale)**2))) if scale else 0.


def validation(record):
    """Distinguish equal predictions with different held-out measurements or weights."""
    if record["result"] is None or not record["recipe"]["held_out"]:
        return None, None
    held = arguments(record["recipe"])["held_out"]
    errors = _residuals(record["result"]["held_out"], held)
    return residual_digest(errors), _rms(errors)


def _result(record, request, best):
    result = record["result"]
    chosen = record["attempts"][best]
    names = list(request["bounds"])
    p = len(names)
    m = sum(len(row.times)*len(row.values) for row in request["observations"])
    _predictions(result["predictions"], request["observations"])
    _predictions(result["held_out"], request["held_out"])
    # The final solve evaluates the selected coefficients again. Compare
    # every weighted training residual with the optimizer's saved digest.
    residual = _residuals(result["predictions"], request["observations"])
    if residual_digest(residual) != record["residual_sha256"][best]:
        raise ValueError("Selected predictions differ from the optimizer's training residuals")
    _residuals(result["held_out"], request["held_out"])
    if (not _matrix(result["weighted_jacobian"], m, p)
            or not isinstance(result["parameters"], dict)
            or not all(map(_number, result["parameters"].values()))
            or result["parameters"] != dict(zip(names, chosen["coefficients"]))):
        raise ValueError("Selected coefficients or training Jacobian differ from the requested problem")

    d = result["identifiability"]
    active = {k: "lower" if side < 0 else "upper"
              for k, side in zip(names, record["active_masks"][best]) if side}
    widths = [hi-lo for lo, hi in request["bounds"].values()]
    spectrum = d["scaled_spectrum"]
    if (type(d["best_start_index"]) is not int or d["best_start_index"] != best
            or type(d["measurement_count"]) is not int or d["measurement_count"] != m
            or d["parameter_order"] != names or d["parameter_widths"] != widths
            or d["relative_perturbation"] != request["perturbation"] or d["active_bounds"] != active
            or not _vector(spectrum, p) or min(spectrum) < 0 or sorted(spectrum, reverse=True) != spectrum
            or any(spectrum[m:]) or not _number(d["storage_error_bound"]) or d["storage_error_bound"] < 0):
        raise ValueError("Invalid local sensitivity evidence")
    machine = float(np.finfo(float).eps) * max(m, p) * spectrum[0]
    stored = machine + d["storage_error_bound"]
    threshold = stored + request["perturbation"] * spectrum[0]
    ranks = [sum(v > tol for v in spectrum) for tol in (machine, stored, threshold)]
    if (d["machine_threshold"] != machine or d["resolved_threshold"] != threshold
            or any(type(d[key]) is not int or d[key] != rank for key, rank in zip(
                ("numerical_rank", "storage_rank", "resolved_rank"), ranks))
            or len(d["weak_directions"]) != p - ranks[2]):
        raise ValueError("Inconsistent calibration rank")
    for i, direction in enumerate(d["weak_directions"], ranks[2]):
        if (not _vector(direction["scaled_direction"], p) or not _vector(direction["parameter_direction"], p)
                or direction["singular_value"] != spectrum[i]):
            raise ValueError("Invalid weak parameter direction")
    withheld = d["correlation_withheld"]
    correlation = result["correlation"]
    if (not isinstance(withheld, list) or not all(map(_name, withheld))
            or bool(withheld) != (ranks[2] < p or bool(active) or request["loss"] != "linear")
            or (correlation is None) != bool(withheld)
            or correlation is not None and not _matrix(correlation, p, p)):
        raise ValueError("Inconsistent parameter correlation")
    uncertainty = result["uncertainty"]
    if (uncertainty is not None) != request["known_noise"]:
        raise ValueError("Unexpected or missing known-noise uncertainty report")
    if uncertainty is not None:
        reasons = uncertainty["withheld"]
        cov, errors = uncertainty["covariance"], uncertainty["standard_errors"]
        if (uncertainty["parameter_order"] != names or not isinstance(reasons, list)
                or not all(map(_name, reasons)) or not set(withheld) <= set(reasons)
                or bool(reasons) != (cov is None) or bool(reasons) != (errors is None)
                or not reasons and (not _matrix(cov, p, p) or not _ordered(errors, names)
                    or any(not _number(errors[k]) or cov[i][i] <= 0 or math.sqrt(cov[i][i]) != errors[k]
                           for i, k in enumerate(names)))):
            raise ValueError("Inconsistent calibration uncertainty")


def validate(record):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported calibration study format")
    if record["record_sha256"] != _digest(record):
        raise ValueError("Calibration study record hash mismatch")
    source = record["source_latin1"]
    if (not source or "\0" in source or re.search(r"^\s*#?\s*include\b", source, re.I | re.M)
            or hashlib.sha256(source.encode("latin-1")).hexdigest() != record["source_sha256"]):
        raise ValueError("Invalid or changed calibration source")
    request = arguments(record["recipe"])
    settings = record["settings"]
    options = settings["options"]
    if (not all(_name(record[k]) for k in ("xpplab", "numpy", "scipy"))
            or not _settings_valid(settings) or "engine_sha256" not in settings
            or settings["backend"] != "c" or settings["parameter_set"] is not None
            or settings["overrides"] != request["settings"] or options["METH"] != "rungekutta"
            or options["POIMAP"] or options["DT"] <= 0
            or not request["bounds"].keys() <= {name.lower() for name in settings["parameters"]}):
        raise ValueError("Invalid calibration settings")
    # Calibration settings are always numerical controls. Fitted model
    # coefficients, including same-name coefficients, have their own fields.
    _check_study_values((), request["settings"], options)
    states = {name.lower() for name in settings["initial_conditions"]}
    for row in request["observations"] + request["held_out"]:
        if any(name.lower() not in states for name in (*row.values, *row.initial)):
            raise ValueError("Observations must use physical model states")
    return _attempts(record, request)


def encode(fit):
    def series(curves):
        return [{k: values.tolist() for k, values in row.items()} for row in curves]

    return dict(parameters=fit.parameters, predictions=series(fit.predictions), held_out=series(fit.held_out),
                weighted_jacobian=fit.weighted_jacobian.tolist(), identifiability=fit.identifiability,
                correlation=None if fit.correlation is None else fit.correlation.tolist(),
                uncertainty=fit.uncertainty)


def estimate(record):
    """Return a detached view. Dictionary order comes from the explicit order lists."""
    if record["result"] is None:
        return None
    r = record["recipe"]
    saved = record["result"]
    names = r["parameter_order"]
    jac = np.array(saved["weighted_jacobian"])
    d = deepcopy(saved["identifiability"])
    provenance = {k: record[k] for k in ("xpplab", "numpy", "scipy", "source_sha256")}
    provenance.update({k: record["settings"][k] for k in ("backend", "engine", "api", "engine_sha256")})

    def curves(group, inputs):
        return [{k: np.array(row[k]) for k in spec["columns"]} for row, spec in zip(saved[group], r[inputs])]

    return Estimate({k: saved["parameters"][k] for k in names}, deepcopy(record["attempts"]),
                    curves("predictions", "observations"), curves("held_out", "held_out"),
                    np.array(d["scaled_spectrum"][:min(jac.shape)]),
                    None if saved["correlation"] is None else np.array(saved["correlation"]),
                    jac, d, provenance, deepcopy(saved["uncertainty"]))


def _write_rows(path, fit, observations, held_out):
    """Write all measurements and the exact training Jacobian column order."""
    with path.open("x", encoding="utf-8", newline="") as output:
        return _measurements(fit, observations, held_out, csv.writer(output))


def _measurements(fit, observations, held_out, writer=None):
    """Report training and validation errors from the JSON data alone."""
    names = fit.identifiability["parameter_order"]
    summary = {}
    if writer is not None:
        writer.writerow(["set", "record", "state", "time", "measured", "sigma",
                         "prediction", "standardized_residual"] + ["weighted_d_" + p for p in names])
    for group, records, predictions in (("training", observations, fit.predictions),
                                        ("held_out", held_out, fit.held_out)):
        errors = []
        offset = 0
        for index, (record, predicted) in enumerate(zip(records, predictions)):
            for name, measured in record.values.items():
                curve = predicted[name]
                sigma = np.broadcast_to(np.asarray(record.sigma.get(name, 1.), dtype=float), curve.shape)
                err = _errors(curve, measured, sigma)
                errors.append(err)
                if writer is not None:
                    for i, t in enumerate(record.times):
                        jac = (fit.weighted_jacobian[offset + i].tolist()
                               if group == "training" else [""] * len(names))
                        writer.writerow([group, index, name, t, measured[i], sigma[i],
                                         curve[i], err[i], *jac])
                offset += len(curve)
        rms = _rms(np.concatenate(errors)) if errors else None
        summary[group] = dict(records=len(records), measurements=offset, standardized_rms=rms)
    return summary

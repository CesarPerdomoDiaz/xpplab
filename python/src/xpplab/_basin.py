"""Versioned finite-time basin studies over the existing planar C classifier."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
from uuid import uuid4

import numpy as np

from . import __version__, _basin_evidence
from ._engine import EngineError
from ._equilibrium import evidence_record
from ._grid import _check_study_overrides, _set_study_options, settings_for
from .basins import BasinStudy, _OPTIONS, _planar_source, _split_inputs, equilibrium_basins
from .model import Model
from .studies import (MAX_GRID_RUNS, _check_study_values, _digest, _name, _number,
                      _save_grid, _scalar, _settings_valid, _unique_fields)


FORMAT = "xpplab.equilibrium-basins/1"
STAGES = ("baseline", "half_step", "longer")
NEWTON_TOL = 1e-10
STATES = ("consistent", "unresolved", "failed", "incomplete_output", "unsampled", "pending", "no_targets")


def _positive(value, key):
    value = _scalar(value)
    if not _number(value) or value <= 0:
        raise ValueError(f"{key} must be finite and positive")
    return float(value)


def _mapping(data):
    if not isinstance(data, dict) or not all(_name(name) for name in data):
        raise ValueError("Provide a mapping from names to values")
    normalized = {name.strip().upper(): value for name, value in data.items()}
    if len(normalized) != len(data):
        raise ValueError("Duplicate input name")
    return normalized


def _axes(mapping, refine):
    mapping = _mapping(mapping)
    if type(refine) is not bool or len(mapping) != 2:
        raise ValueError("Supply both state axes and a boolean refine option")
    axes = []
    for name, coordinates in mapping.items():
        if not isinstance(coordinates, (tuple, list, np.ndarray)):
            raise ValueError(f"Provide a list of coordinates for {name}")
        values = [_scalar(value) for value in coordinates]
        if (not name.isascii() or not name.isidentifier() or len(values) < 2
                or not all(map(_number, values))
                or any(not 0 < b - a < math.inf for a, b in zip(values, values[1:]))):
            raise ValueError("Use two finite, strictly increasing state axes")
        if refine and len(values) % 2 == 0:
            raise ValueError("Adaptive sampling requires two odd-sized axes")
        axes.append(dict(name=name, values=list(map(float, values))))
    if math.prod(len(axis["values"]) for axis in axes) > MAX_GRID_RUNS:
        raise ValueError(f"Basin studies allow at most {MAX_GRID_RUNS} cells per stage")
    return axes


def _point(mapping, names):
    point = _mapping(mapping)
    if set(point) != set(names) or not all(_number(_scalar(v)) for v in point.values()):
        raise ValueError("Provide one finite coordinate for each state")
    return {name: float(point[name]) for name in names}


def _recipe(axes, total, radii, dwell, guesses, starts, seed, refine, extended_total, stability_tol):
    names = [axis["name"] for axis in axes]
    if isinstance(radii, dict):
        radii = list(_point(radii, names).values())
    if not isinstance(radii, (list, tuple, np.ndarray)) or len(radii) != 2:
        raise ValueError("Provide two classification radii")
    radii = [_positive(value, "radius") for value in radii]
    dwell = _positive(dwell, "dwell")
    stability_tol = _positive(stability_tol, "stability_tol")
    extended_total = _positive(2 * total if extended_total is None else extended_total, "extended_total")
    if not dwell <= total < extended_total:
        raise ValueError("Require dwell <= total < extended_total")
    guesses = [] if guesses is None else guesses
    if not isinstance(guesses, (list, tuple)):
        raise ValueError("Provide a list of Newton guesses")
    guesses = [_point(guess, names) for guess in guesses]
    seed, starts = _scalar(seed), _scalar(starts)
    if starts is None:
        starts = 0 if guesses else 32
    if type(starts) is not int or starts < 0 or not 1 <= starts + len(guesses) <= MAX_GRID_RUNS:
        raise ValueError(f"Use 1 to {MAX_GRID_RUNS} supplied and sampled Newton starts in total")
    if type(seed) is not int or not 0 <= seed <= 2**31 - 1:
        raise ValueError("seed must be an integer from 0 to 2147483647")
    return dict(radii=radii, dwell=dwell, guesses=guesses, starts=starts, seed=seed, refine=refine,
                extended_total=extended_total, stability_tol=stability_tol)


def _inputs(parameters, values):
    allowed = _OPTIONS | {"newt_tol"}
    allowed |= {name.lower() for name in parameters}
    overrides = {}
    for key, value in _mapping({} if values is None else values).items():
        name, value = key.lower(), _scalar(value)
        if name not in allowed or (not _number(value) and not (name == "meth" and _name(value))):
            raise ValueError(f"Unsupported basin input {key}")
        if name in ("nout", "maxstor") and (not 1 <= value < 2**31 or not float(value).is_integer()):
            raise ValueError(f"{name} must be a positive integer")
        if name == "newt_tol" and value != NEWTON_TOL:
            raise ValueError(f"These Newton searches use newt_tol={NEWTON_TOL}")
        overrides[name] = value
    overrides["newt_tol"] = NEWTON_TOL
    return overrides


def _candidate(model, guess, names, origin, recipe):
    row = dict(origin=origin, guess=guess, status="unresolved", label=None, state=None,
               rhs_max_abs=None, eigenvalues=None, correction=None, message=None)
    if model._engine.api_version >= 33:
        row["evidence"] = None
    try:
        eq = model.equilibrium(guess)
        point = np.array([eq[name] for name in names])
        if not np.isfinite(point).all():
            row["message"] = "Nonfinite Newton point"
            return row
        row["state"] = point.tolist()
        if eq.evidence is not None:
            row["evidence"] = evidence_record(eq, names)
        rhs = model.rhs(eq.values)
        linear = model.linearize(eq.values)
        eigenvalues = linear.eigenvalues
        if not np.isfinite(rhs).all() or not np.isfinite(eigenvalues).all():
            row["message"] = "Nonfinite residual or spectrum"
            return row
        row.update(rhs_max_abs=float(np.max(np.abs(rhs))),
                   eigenvalues=[[float(z.real), float(z.imag)] for z in eigenvalues])
        abscissa = float(eigenvalues.real.max())
        if row["rhs_max_abs"] > NEWTON_TOL:
            row["message"] = "Residual exceeds Newton tolerance"
        elif abscissa > recipe["stability_tol"]:
            row["status"] = "unstable"
        elif abscissa >= -recipe["stability_tol"]:
            row["message"] = "A mode is too close to neutral"
        else:
            correction = np.linalg.solve(linear.A, rhs)
            if np.isfinite(correction).all():
                row["correction"] = float(np.max(np.abs(correction)))
            if row["correction"] is None or row["correction"] > .01 * min(recipe["radii"]):
                row["message"] = "Local Newton correction too large for these radii"
            else:
                row["status"] = "sink"
        if row["status"] in ("sink", "unstable"):
            problem = _basin_evidence.issue(row.get("evidence"), point, recipe["radii"],
                                            recipe["stability_tol"], sink=row["status"] == "sink")
            if problem:
                row.update(status="unresolved", message=problem)
    except (EngineError, np.linalg.LinAlgError) as error:
        row.update(status="failed", message=str(error))
    return row


def _check_interval(options, recipe):
    """The refinement and extension must be distinguishable in stored time."""
    if not all(_number(options.get(key)) for key in ("DT", "NOUT", "T0", "TOTAL")):
        raise ValueError("Missing or non-finite basin integration options")
    t0 = options["T0"]
    end = t0 + options["TOTAL"]
    longer = t0 + recipe["extended_total"]
    with np.errstate(over="ignore"):
        times = np.asarray([t0, end, longer], dtype=np.float32)
    if (not options["DT"] / 2 > 0 or int(options["NOUT"]) != options["NOUT"]
            or not 1 <= options["NOUT"] <= (2**31 - 1) // 2
            or not np.isfinite(times).all() or not times[0] < times[1] < times[2]):
        raise ValueError("The refined sampling interval or distinct durations are not representable")


def _same_candidate(a, b, radii):
    tolerance = np.minimum(.001 * radii, 1e-8 * np.maximum(1., np.abs(a)))
    return np.all(np.abs(a - b) <= tolerance)


def _discover(model, axes, recipe):
    names = [axis["name"] for axis in axes]
    box = {axis["name"]: (axis["values"][0], axis["values"][-1]) for axis in axes}
    starts = [("provided", point) for point in recipe["guesses"]]
    if recipe["starts"]:
        draws = model.sample_initial(recipe["starts"], box, seed=recipe["seed"])
        starts.extend(("sampled", dict(point)) for point in draws)
    rows, targets = [], []
    radii = np.array(recipe["radii"])
    for origin, guess in starts:
        row = _candidate(model, guess, names, origin, recipe)
        rows.append(row)
        if row["status"] != "sink":
            continue
        state = np.array(row["state"])
        for index, previous in enumerate(targets, 1):
            difference = np.abs(state - previous)
            if _same_candidate(state, previous, radii):
                row.update(status="duplicate", label=index)
                break
            if np.all(difference <= 2 * radii):
                raise ValueError("Sink classification boxes overlap. Reduce the radii.")
        else:
            targets.append(state)
            row["label"] = len(targets)
    return rows


def _targets(record):
    return [row["state"] for row in record["search"] if row["status"] == "sink"]


def _stage_options(record, index):
    options = record["settings"]["options"]
    factor = 1 if index == 0 else 2
    total = record["recipe"]["extended_total"] if index == 2 else options["TOTAL"]
    return dict(dt=options["DT"] / factor, nout=int(options["NOUT"]) * factor, total=total)


def _stage(path, record, index):
    recipe = record["recipe"]
    axes = {axis["name"]: axis["values"] for axis in record["axes"]}
    guesses = [dict(zip(axes, point)) for point in _targets(record)]
    inputs = {**record["settings"]["overrides"], **_stage_options(record, index)}
    parameters, options = _split_inputs(inputs)
    grid = equilibrium_basins(path, axes, guesses, settings=parameters, options=options, radii=recipe["radii"],
                              dwell=recipe["dwell"], refine=recipe["refine"],
                              stability_tol=recipe["stability_tol"], with_diagnostics=True)
    cells = []
    for pos in np.ndindex(grid.labels.shape):
        time, endpoint = grid.last_time[pos], grid.final_state[pos]
        cells.append(dict(label=int(grid.labels[pos]), status=grid.status[pos],
                          time=float(time) if math.isfinite(time) else None,
                          final=endpoint.tolist() if np.isfinite(endpoint).all() else None,
                          diagnostics=grid.diagnostics[pos], dwell=grid.dwell[pos]))
    targets = [{**target, "eigenvalues": [[float(x) for x in z] for z in target["eigenvalues"]]}
               for target in grid.equilibria]
    stage = dict(name=STAGES[index], options=grid.options, targets=targets, cells=cells,
                 dwell_evidence=1)
    if record["settings"]["api"] >= 33:
        stage["equilibrium_evidence"] = 1
    return stage


def _publish(path, record):
    # Check the result before replacing the most recent usable checkpoint.
    _save_grid(path, record, validate=_validate)


def _termination(record):
    if not _targets(record):
        return "no_targets"
    if len(record["stages"]) != len(STAGES):
        return "checkpoint"
    if any(cell["status"] not in ("completed", "unsampled")
           for stage in record["stages"] for cell in stage["cells"]):
        return "failed"
    return "completed"


def _limit(max_stages):
    value = _scalar(max_stages)
    if value is not None and (type(value) is not int or not 1 <= value <= len(STAGES)):
        raise ValueError("max_stages must be an integer from 1 to 3")
    return len(STAGES) if value is None else value


def begin(path, workdir, axes, radii, dwell, guesses, starts, seed, values, refine,
          extended_total, stability_tol, max_stages):
    request = dict(radii=radii, dwell=dwell, guesses=guesses, starts=starts, seed=seed,
                   refine=refine, extended_total=extended_total, stability_tol=stability_tol)
    return _execute(path.read_bytes(), path.name, workdir, _axes(axes, refine), request, values,
                    _limit(max_stages))


def restart(study, workdir, *, max_stages=None, replay=False):
    saved = read(study.path)
    if saved.record != study.record:
        raise ValueError("The basin study has changed since it was opened")
    if not replay and saved.stop not in ("checkpoint", "budget"):
        raise ValueError("Only an unfinished basin study can resume")
    record = saved.record
    settings = record["settings"]
    output = study.path.parent if workdir is None else Path(workdir)
    return _execute(saved.source, settings["model"], output, record["axes"], record["recipe"],
                    settings["overrides"], _limit(max_stages), previous=saved, replay=replay)


def _execute(source, name, workdir, axes, request, values, limit, previous=None, replay=False):
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    output = workdir / f"basins-{uuid4().hex}.json"
    record = dict(format=FORMAT, xpplab=__version__, numpy=np.__version__, axes=axes,
                  source_latin1=source.decode("latin-1"), source_sha256=hashlib.sha256(source).hexdigest(),
                  stages=[], stop="checkpoint")
    with tempfile.TemporaryDirectory(prefix="xpplab-basins-") as directory:
        # The same immutable source drives discovery and every stage. Reject
        # external dependencies before the C parser opens a simulation.
        path = Path(directory) / "study.ode"
        path.write_bytes(source)
        _planar_source(path)
        with Model(path) as model:
            if {axis["name"] for axis in axes} != set(model.variables):
                raise ValueError("Axes must specify every state of a planar system")
            overrides = _inputs(model.parameters, values)
            if previous is None:
                # The study supplies NEWT_TOL itself. Only a value supplied
                # by the caller could be ambiguous.
                _check_study_overrides(model, values)
            coefficients, controls = _split_inputs(overrides)
            model.set(**coefficients)
            _set_study_options(model, **controls)
            if model.get_option("METH") != "rungekutta" or model.get_option("DT") <= 0:
                raise ValueError("Basin verification requires forward RK4")
            settings = settings_for(model, overrides, None)
            settings["model"] = name
            options = settings["options"]
            recipe = _recipe(axes, options["TOTAL"], **request)
            _check_interval(options, recipe)
            record.update(settings=settings, recipe=recipe)
            if previous is not None:
                original = previous.record
                if any(settings[key] != original["settings"][key]
                       for key in ("parameters", "initial_conditions", "options")):
                    raise ValueError("Effective basin inputs differ from the archive")
                if not replay and (settings != original["settings"] or record["xpplab"] != original["xpplab"]
                                   or record["numpy"] != original["numpy"]):
                    raise ValueError("Resume requires the same engine binary, API, XPP Lab and NumPy versions")
            if previous is not None and not replay:
                record.update(search=original["search"], stages=list(original["stages"]))
                if "equilibrium_evidence" in original:
                    record["equilibrium_evidence"] = original["equilibrium_evidence"]
            else:
                record["search"] = _discover(model, axes, recipe)
                if settings["api"] >= 33:
                    record["equilibrium_evidence"] = 1
        start = len(record["stages"])
        end = len(original["stages"]) if replay else min(len(STAGES), start + limit)
        record["stop"] = _termination(record)
        _publish(output, record)
        if _targets(record):
            for index in range(start, end):
                record["stages"].append(_stage(path, record, index))
                record["stop"] = _termination(record)
                if record["stop"] == "checkpoint" and index + 1 == end:
                    record["stop"] = previous.stop if replay and previous.stop == "checkpoint" else "budget"
                _publish(output, record)
    result = read(output)
    result.to_csv(output.with_suffix(".csv"))
    if replay and not previous.compare(result)["same_results"]:
        raise ValueError(f"Basin replay differs from the original study. Inspect {output}")
    return result


def _pair(values):
    return isinstance(values, list) and len(values) == 2 and all(map(_number, values))


def _verified_sink(candidate, recipe):
    spectrum = candidate["eigenvalues"]
    residual = candidate["rhs_max_abs"]
    return (_pair(candidate["state"]) and isinstance(spectrum, list) and len(spectrum) == 2
            and all(_pair(z) and z[0] < -recipe["stability_tol"] for z in spectrum)
            and _number(residual) and 0 <= residual <= NEWTON_TOL)


def _check_search(record):
    axes, recipe, rows = record["axes"], record["recipe"], record["search"]
    names = [axis["name"] for axis in axes]
    provided = recipe["guesses"]
    if not isinstance(rows, list) or len(rows) != len(provided) + recipe["starts"]:
        raise ValueError("Incomplete basin Newton search")
    targets = []
    radii = np.array(recipe["radii"])
    checked = _basin_evidence.enabled(record, record["settings"]["api"])
    for index, row in enumerate(rows):
        _basin_evidence.validate(row, recipe, checked)
        guess = _point(row["guess"], names)
        if index < len(provided):
            if row["origin"] != "provided" or guess != provided[index]:
                raise ValueError("Changed Newton guess")
        elif row["origin"] != "sampled" or not all(
                axis["values"][0] <= guess[axis["name"]] <= axis["values"][-1] for axis in axes):
            raise ValueError("Invalid sampled Newton guess")
        label = row["label"]
        if row["status"] in ("failed", "unresolved") and label is None and _name(row["message"]):
            continue
        if row["message"] is not None:
            raise ValueError("A rejected Newton candidate cannot have a verified status")
        if row["status"] == "unstable" and label is None:
            eigenvalues = row["eigenvalues"]
            if (not _pair(row["state"]) or not _number(row["rhs_max_abs"])
                    or not 0 <= row["rhs_max_abs"] <= NEWTON_TOL
                    or not isinstance(eigenvalues, list) or len(eigenvalues) != 2
                    or not all(map(_pair, eigenvalues))
                    or max(z[0] for z in eigenvalues) <= recipe["stability_tol"]):
                raise ValueError("Unverified unstable Newton candidate")
            continue
        if (type(label) is not int or not _verified_sink(row, recipe)
                or not _number(row["correction"]) or not 0 <= row["correction"] <= .01 * min(radii)):
            raise ValueError("Unverified basin target")
        point = np.array(row["state"])
        if row["status"] == "sink" and label == len(targets) + 1:
            if any(np.all(abs(point - previous) <= 2 * radii) for previous in targets):
                raise ValueError("Overlapping basin targets")
            targets.append(point)
        elif row["status"] == "duplicate" and 1 <= label <= len(targets):
            if not _same_candidate(point, targets[label - 1], radii):
                raise ValueError("Different states labelled as duplicate")
        else:
            raise ValueError("Inconsistent Newton search labels")


def _check_dwell(cell, centers, radii, dwell, spacing):
    """Reconstruct the sampled box test from componentwise extrema."""
    window, diag = cell["dwell"], cell["diagnostics"]
    if not isinstance(window, dict):
        raise ValueError("Missing basin dwell evidence")
    n, total = window["samples"], diag["samples"]
    first, following = window["first_time"], window["next_time"]
    threshold = float(np.float32(diag["requested_end_time"] - dwell))
    if (type(n) is not int or not 2 <= n <= total
            or not _number(first) or not _number(following)
            or not first <= threshold < following <= cell["time"]
            or (n == 2) != (following == cell["time"])
            or not _pair(window["minimum"]) or not _pair(window["maximum"])):
        raise ValueError("Invalid basin dwell bracket or sample count")
    for t, index in ((first, total - n), (following, total - n + 1)):
        if abs((t - diag["start_time"]) / spacing - index) > .5:
            raise ValueError("Dwell bracket disagrees with the stored sampling interval")
    low, high = np.asarray(window["minimum"]), np.asarray(window["maximum"])
    if np.any(low > cell["final"]) or np.any(high < cell["final"]):
        raise ValueError("Basin endpoint is outside its recorded dwell bounds")
    # Use the same subtraction and absolute-value test as the classifier.
    # This avoids moving the threshold by rounding center +/- radius first.
    label = 0
    for index, center in enumerate(centers, 1):
        if np.all(abs(low - center) <= radii) and np.all(abs(high - center) <= radii):
            label = index
            break
    if label != cell["label"]:
        raise ValueError("Basin label disagrees with the sampled dwell bounds")


def _check_stage(record, index, stage, size, targets):
    recipe = record["recipe"]
    options = _stage_options(record, index)
    config = record["settings"]["options"]
    expected = {key: config[key.upper()] for key in _OPTIONS | {"newt_tol"}}
    expected.update(options)
    cells = stage["cells"]
    if (stage["name"] != STAGES[index] or not isinstance(cells, list) or len(cells) != size
            or stage["options"] != expected
            or any(not _number(v) for key, v in stage["options"].items() if key != "meth")
            or not isinstance(stage["targets"], list) or len(stage["targets"]) != len(targets)):
        raise ValueError("Incomplete or reordered basin stages")
    radii = np.asarray(recipe["radii"])
    centers = []
    checked = _basin_evidence.enabled(stage, record["settings"]["api"])
    for candidate, requested in zip(stage["targets"], targets):
        _basin_evidence.validate(candidate, recipe, checked, target=True)
        if (not _verified_sink(candidate, recipe)
                or np.any(abs(np.array(candidate["state"]) - requested) > .01 * radii)):
            raise ValueError("Stage changed the selected basin targets")
        state = np.asarray(candidate["state"])
        if any(np.all(abs(state - previous) <= 2 * radii) for previous in centers):
            raise ValueError("Overlapping stage targets")
        centers.append(state)
    windows = "dwell_evidence" in stage
    if windows and (type(stage["dwell_evidence"]) is not int or stage["dwell_evidence"] != 1):
        raise ValueError("Unsupported basin dwell evidence")
    for cell in cells:
        status, label, diag = cell["status"], cell["label"], cell["diagnostics"]
        if windows != ("dwell" in cell) or status != "completed" and cell.get("dwell") is not None:
            raise ValueError("Inconsistent basin dwell evidence")
        time, endpoint = cell["time"], cell["final"]
        if (type(label) is not int or not -1 <= label <= len(targets)
                or time is not None and not _number(time)
                or endpoint is not None and not _pair(endpoint)):
            raise ValueError("Invalid basin cell")
        if status == "unsampled":
            if (not recipe["refine"] or label != -1 or diag is not None
                    or time is not None or endpoint is not None):
                raise ValueError("An unsampled cell has apparent data")
            continue
        expected_end = config["T0"] + options["total"]
        if (not isinstance(diag, dict) or diag["method"] != "rungekutta"
                or type(diag.get("samples")) is not int or diag["samples"] < 0
                or type(diag.get("nout")) is not int or diag["nout"] != options["nout"]
                or not _number(diag["dt"]) or diag["dt"] != options["dt"]
                or not _number(diag["start_time"]) or diag["start_time"] != config["T0"]
                or not _number(diag["requested_end_time"]) or diag["requested_end_time"] != expected_end
                or diag["output_coordinate"] != "time" or diag["poincare_mode"] != 0
                or time != diag["last_sample_time"]
                or time is not None and not _number(diag["last_sample_time"])
                or not diag["samples"] and (endpoint is not None or time is not None)):
            raise ValueError("Missing or incorrect basin diagnostics")
        if status != "completed":
            expected_status = "completed" if status == "incomplete_output" else status
            if (status not in ("failed", "bound", "event", "section", "incomplete_output")
                    or label != 0 or diag["status"] != expected_status):
                raise ValueError("Unsuccessful basin integration has a target")
            continue
        if (label < 0 or diag["status"] != "completed" or diag["message"] is not None
                or diag["event"] != 0 or diag["samples"] < 2 or not _pair(endpoint)
                or not _number(diag["solver_time"]) or time != float(np.float32(expected_end))
                or time != float(np.float32(diag["solver_time"]))
                or time <= float(np.float32(expected_end - recipe["dwell"]))):
            raise ValueError("Missing terminal evidence for a completed sample")
        # Ordinary forward RK4 stores the initial point and each nout-th
        # step. The final time must map back to the last declared output slot.
        spacing = options["dt"] * options["nout"]
        if abs((diag["solver_time"] - config["T0"]) / spacing - (diag["samples"] - 1)) >= .5:
            raise ValueError("Basin sample count disagrees with the solver clock")
        if label and np.any(abs(np.asarray(endpoint) - centers[label - 1]) > radii):
            raise ValueError("Final state is outside the assigned sink box")
        if windows:
            _check_dwell(cell, centers, radii, recipe["dwell"], spacing)
    if recipe["refine"]:
        width = len(record["axes"][0]["values"])
        labels = np.array([cell["label"] for cell in cells]).reshape(-1, width)
        required = np.zeros_like(labels, dtype=bool)
        required[::2, ::2] = True
        for row in range(0, labels.shape[0] - 1, 2):
            for col in range(0, width - 1, 2):
                corners = labels[row:row+3:2, col:col+3:2]
                if corners.min() != corners.max() or corners.min() <= 0:
                    required[row:row+3, col:col+3] = True
        if not np.array_equal(required, labels >= 0):
            raise ValueError("Inconsistent adaptive basin sampling")


def _validate(record):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported basin study format")
    if _digest(record) != record["record_sha256"]:
        raise ValueError("Basin study record hash mismatch")
    if hashlib.sha256(record["source_latin1"].encode("latin-1")).hexdigest() != record["source_sha256"]:
        raise ValueError("Basin study source hash mismatch")
    settings, recipe = record["settings"], record["recipe"]
    axes = _axes({axis["name"]: axis["values"] for axis in record["axes"]}, recipe["refine"])
    if (not _settings_valid(settings) or settings["backend"] != "c" or settings["parameter_set"] is not None
            or not _name(record["xpplab"]) or not _name(record["numpy"])
            or not _name(settings["engine_sha256"]) or len(settings["engine_sha256"]) != 64
            or settings["options"]["METH"] != "rungekutta" or settings["options"]["DT"] <= 0
            or settings["options"]["NEWT_TOL"] != NEWTON_TOL
            or set(settings["initial_conditions"]) != {axis["name"] for axis in axes}
            or axes != record["axes"] or _recipe(axes, settings["options"]["TOTAL"], **recipe) != recipe
            or _inputs(settings["parameters"], settings["overrides"]) != settings["overrides"]):
        raise ValueError("Inconsistent basin setup")
    _, controls = _split_inputs(settings["overrides"])
    _check_study_values((), controls, settings["options"])
    _check_interval(settings["options"], recipe)
    _check_search(record)
    targets = _targets(record)
    stages = record["stages"]
    if (not isinstance(stages, list) or len(stages) > len(STAGES) or stages and not targets
            or record["stop"] != _termination(record)
            and not (record["stop"] == "budget" and targets and 0 < len(stages) < len(STAGES))):
        raise ValueError("Inconsistent basin termination")
    width, height = (len(axis["values"]) for axis in axes)
    for index, stage in enumerate(stages):
        _check_stage(record, index, stage, width * height, targets)
    return height, width


def _assessment(record, shape):
    stages = record["stages"]
    labels = np.full(shape, -1, dtype=int)
    status = np.full(shape, "no_targets" if not _targets(record) else "pending", dtype=object)
    changed = np.zeros((2, *shape), dtype=bool)
    checked = np.zeros_like(changed)
    for index, cells in enumerate(zip(*(s["cells"] for s in stages))):
        outcomes = [cell["status"] for cell in cells]
        assigned = [cell["label"] for cell in cells]
        for j in (0, 1):
            if outcomes[j:j+2] == ["completed", "completed"]:
                checked[j].flat[index] = True
                changed[j].flat[index] = assigned[j] != assigned[j+1]
        if any(s not in ("completed", "unsampled", "incomplete_output") for s in outcomes):
            status.flat[index], labels.flat[index] = "failed", 0
        elif "incomplete_output" in outcomes:
            status.flat[index], labels.flat[index] = "incomplete_output", 0
        elif len(stages) == len(STAGES):
            if "unsampled" in outcomes:
                status.flat[index] = "unsampled"
            elif assigned[0] > 0 and len(set(assigned)) == 1:
                status.flat[index], labels.flat[index] = "consistent", assigned[0]
            else:
                status.flat[index], labels.flat[index] = "unresolved", 0
    counts = {state: int(np.count_nonzero(status == state)) for state in STATES}
    return labels, status, *changed, *checked, counts


def read(path):
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        return checked_basin(record, path)
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Malformed basin study") from error


def checked_basin(record, path):
    """Validate a parsed archive using the same rules in both readers."""
    shape = _validate(record)
    return BasinStudy(path, record, *_assessment(record, shape))


def check_views(study):
    """Keep edits to arrays or counts from becoming scientific evidence."""
    values = _assessment(study.record, _validate(study.record))
    arrays = (study.labels, study.status, study.step_changed, study.horizon_changed,
              study.step_checked, study.horizon_checked)
    if (study.counts != values[-1] or any(type(n) is not int for n in study.counts.values())
            or any(not isinstance(a, np.ndarray) or a.dtype != expected.dtype
                   or not np.array_equal(a, expected) for a, expected in zip(arrays, values))):
        raise ValueError("The basin labels, statuses or counts were edited after opening the study")


def _same_candidates(a, b, key):
    """Compare native evidence only where both records retain it."""
    if ("equilibrium_evidence" in a) == ("equilibrium_evidence" in b):
        return a[key] == b[key]
    older, newer = (b, a) if "equilibrium_evidence" in a else (a, b)
    return older[key] == [{k: v for k, v in row.items() if k != "evidence"} for row in newer[key]]


def _stage_agreement(a, b):
    """Compare every shared measurement, including bounds when both have them."""
    if not _same_candidates(a, b, "targets"):
        return False

    def shared(stage):
        common = {k: v for k, v in stage.items() if k not in ("targets", "equilibrium_evidence")}
        if "dwell_evidence" not in a or "dwell_evidence" not in b:
            common.pop("dwell_evidence", None)
            common["cells"] = [{k: v for k, v in cell.items() if k != "dwell"} for cell in stage["cells"]]
        return common

    return shared(a) == shared(b)


def compare(left, right):
    check_views(left)
    check_views(right)
    a, b = left.record, right.record
    if a["axes"] != b["axes"]:
        raise ValueError("Compare basin studies on the same initial coordinates")
    keys = ("parameters", "initial_conditions", "options", "overrides")
    same_targets = _targets(a) == _targets(b)
    same_search = _same_candidates(a, b, "search")
    paired = (left.status == "consistent") & (right.status == "consistent")
    same_software = (all(a[key] == b[key] for key in ("xpplab", "numpy"))
                     and all(a["settings"][key] == b["settings"][key]
                             for key in ("backend", "engine", "api", "engine_sha256")))
    return dict(same_source=a["source_sha256"] == b["source_sha256"], same_targets=same_targets,
                same_inputs=a["recipe"] == b["recipe"] and all(
                    a["settings"][key] == b["settings"][key] for key in keys),
                same_software=same_software, same_search=same_search,
                same_results=(same_search and a["stop"] == b["stop"]
                              and len(a["stages"]) == len(b["stages"])
                              and all(_stage_agreement(x, y) for x, y in zip(a["stages"], b["stages"]))),
                equilibrium_evidence=[left.equilibrium_evidence, right.equilibrium_evidence],
                dwell_evidence=[left.dwell_evidence, right.dwell_evidence],
                coverage=[left.counts, right.counts], stop=[left.stop, right.stop],
                classified_pairs=int(np.count_nonzero(paired)) if same_targets else None,
                changed_labels=(int(np.count_nonzero(left.labels[paired] != right.labels[paired]))
                                if same_targets else None),
                changed_status=int(np.count_nonzero(left.status != right.status)))


def export(study, path):
    check_views(study)
    a, b = study.record["axes"]
    x, y = a["values"], b["values"]
    with io.StringIO(newline="") as stream:
        writer = csv.writer(stream)
        header = [f"start_{a['name']}", f"start_{b['name']}", "label", "status", "step_changed", "horizon_changed"]
        for stage in STAGES:
            header.extend(f"{stage}_{key}" for key in ("label", "status", "time"))
            header.extend(f"{stage}_final_{axis['name']}" for axis in (a, b))
        base_columns = len(header)
        for stage in STAGES:
            header.extend(f"{stage}_dwell_{key}" for key in ("samples", "first_time", "next_time"))
            for bound in ("minimum", "maximum"):
                header.extend(f"{stage}_dwell_{bound}_{axis['name']}" for axis in (a, b))
        writer.writerow(header)
        for i in range(study.labels.size):
            row, col = divmod(i, len(x))
            values = [x[col], y[row], study.labels.flat[i], study.status.flat[i],
                      int(study.step_changed.flat[i]) if study.step_checked.flat[i] else None,
                      int(study.horizon_changed.flat[i]) if study.horizon_checked.flat[i] else None]
            for stage in study.record["stages"]:
                cell = stage["cells"][i]
                values.extend((cell["label"], cell["status"], cell["time"], *(cell["final"] or (None, None))))
            values.extend([None] * (base_columns - len(values)))
            for stage in study.record["stages"]:
                window = stage["cells"][i].get("dwell")
                if window is None:
                    values.extend([None] * 7)
                else:
                    values.extend((window["samples"], window["first_time"], window["next_time"],
                                   *window["minimum"], *window["maximum"]))
            values.extend([None] * (len(header) - len(values)))
            writer.writerow(values)
        text = stream.getvalue()
    if path is None:
        return text
    with path.open("x", encoding="utf-8", newline="") as output:
        output.write(text)
    return path

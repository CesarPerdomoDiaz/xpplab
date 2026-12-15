"""Versioned finite-time basin studies over the existing planar C classifier."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import tempfile
from uuid import uuid4

import numpy as np

from . import __version__
from ._engine import EngineError
from ._grid import settings_for
from .basins import BasinStudy, _OPTIONS, _planar_source, equilibrium_basins
from .model import Model
from .studies import (MAX_GRID_RUNS, _digest, _name, _number, _save_grid, _scalar,
                      _settings_valid, _unique_fields)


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
    if {name.lower() for name in parameters} & allowed:
        raise ValueError("Basin parameters cannot shadow integration options")
    allowed |= {name.lower() for name in parameters}
    overrides = {}
    for key, value in _mapping({} if values is None else values).items():
        name, value = key.lower(), _scalar(value)
        if name not in allowed or (not _number(value) and not (name == "meth" and _name(value))):
            raise ValueError(f"Unsupported basin input {key}")
        if name in ("nout", "maxstor") and (value < 1 or not float(value).is_integer()):
            raise ValueError(f"{name} must be a positive integer")
        if name == "newt_tol" and value != NEWTON_TOL:
            raise ValueError(f"These Newton searches use newt_tol={NEWTON_TOL}")
        overrides[name] = value
    overrides["newt_tol"] = NEWTON_TOL
    return overrides


def _candidate(model, guess, names, origin, recipe):
    row = dict(origin=origin, guess=guess, status="unresolved", label=None, state=None,
               rhs_max_abs=None, eigenvalues=None, correction=None, message=None)
    try:
        eq = model.equilibrium(guess)
        point = np.array([eq[name] for name in names])
        if not np.isfinite(point).all():
            row["message"] = "Nonfinite Newton point"
            return row
        row["state"] = point.tolist()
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
    except (EngineError, np.linalg.LinAlgError) as error:
        row.update(status="failed", message=str(error))
    return row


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
        tolerance = np.minimum(.001 * radii, 1e-8 * np.maximum(1., np.abs(state)))
        for index, previous in enumerate(targets, 1):
            difference = np.abs(state - previous)
            if np.all(difference <= tolerance):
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
    grid = equilibrium_basins(path, axes, guesses, settings=inputs, radii=recipe["radii"],
                              dwell=recipe["dwell"], refine=recipe["refine"],
                              stability_tol=recipe["stability_tol"], with_diagnostics=True)
    cells = []
    for pos in np.ndindex(grid.labels.shape):
        time, endpoint = grid.last_time[pos], grid.final_state[pos]
        cells.append(dict(label=int(grid.labels[pos]), status=grid.status[pos],
                          time=float(time) if math.isfinite(time) else None,
                          final=endpoint.tolist() if np.isfinite(endpoint).all() else None,
                          diagnostics=grid.diagnostics[pos]))
    targets = [{**target, "eigenvalues": [[float(x) for x in z] for z in target["eigenvalues"]]}
               for target in grid.equilibria]
    return dict(name=STAGES[index], options=grid.options, targets=targets, cells=cells)


def _publish(path, record):
    # Check the result before replacing the most recent usable checkpoint.
    record["record_sha256"] = _digest(record)
    _validate(record)
    _save_grid(path, record)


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
            model.set(**overrides)
            if model.get("METH") != "rungekutta" or model.get("DT") <= 0:
                raise ValueError("Basin verification requires forward RK4")
            settings = settings_for(model, overrides, None)
            settings["model"] = name
            options = settings["options"]
            recipe = _recipe(axes, options["TOTAL"], **request)
            if (options["DT"] / 2 <= 0 or not 1 <= options["NOUT"] <= (2**31 - 1) // 2
                    or not options["T0"] < options["T0"] + options["TOTAL"]
                    < options["T0"] + recipe["extended_total"] < math.inf):
                raise ValueError("The refined sampling interval or duration is not representable")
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
            else:
                record["search"] = _discover(model, axes, recipe)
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
    for index, row in enumerate(rows):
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
            if not np.all(abs(point - targets[label - 1]) <= .001 * radii):
                raise ValueError("Different states labelled as duplicate")
        else:
            raise ValueError("Inconsistent Newton search labels")


def _check_stage(record, index, stage, size, targets):
    recipe = record["recipe"]
    options = _stage_options(record, index)
    cells = stage["cells"]
    if (stage["name"] != STAGES[index] or not isinstance(cells, list) or len(cells) != size
            or any(stage["options"][key] != value for key, value in options.items())
            or len(stage["targets"]) != len(targets)):
        raise ValueError("Incomplete or reordered basin stages")
    radii = np.asarray(recipe["radii"])
    for candidate, requested in zip(stage["targets"], targets):
        if (not _verified_sink(candidate, recipe)
                or np.any(abs(np.array(candidate["state"]) - requested) > .01 * radii)):
            raise ValueError("Stage changed the selected basin targets")
    for cell in cells:
        status, label, diag = cell["status"], cell["label"], cell["diagnostics"]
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
        expected_end = record["settings"]["options"]["T0"] + options["total"]
        if (not isinstance(diag, dict) or diag["method"] != "rungekutta"
                or diag["dt"] != options["dt"] or diag["nout"] != options["nout"]
                or not _number(diag["requested_end_time"]) or diag["requested_end_time"] != expected_end):
            raise ValueError("Missing or incorrect basin diagnostics")
        if status != "completed":
            expected = "completed" if status == "incomplete_output" else status
            if (status not in ("failed", "bound", "event", "section", "incomplete_output")
                    or label != 0 or diag["status"] != expected):
                raise ValueError("Unsuccessful basin integration has a target")
            continue
        if (label < 0 or diag["status"] != "completed" or diag["message"] is not None
                or type(diag["samples"]) is not int or diag["samples"] < 2
                or not _number(diag["solver_time"]) or time != float(np.float32(expected_end))
                or not _pair(endpoint)):
            raise ValueError("Missing terminal evidence for a completed sample")
        if label and np.any(abs(np.asarray(endpoint) - stage["targets"][label - 1]["state"]) > radii):
            raise ValueError("Final state is outside the assigned sink box")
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
        shape = _validate(record)
        return BasinStudy(path, record, *_assessment(record, shape))
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Malformed basin study") from error


def compare(left, right):
    a, b = left.record, right.record
    if a["axes"] != b["axes"]:
        raise ValueError("Compare basin studies on the same initial coordinates")
    keys = ("parameters", "initial_conditions", "options", "overrides")
    same_targets = _targets(a) == _targets(b)
    same_software = (all(a[key] == b[key] for key in ("xpplab", "numpy"))
                     and all(a["settings"][key] == b["settings"][key]
                             for key in ("backend", "engine", "api", "engine_sha256")))
    return dict(same_source=a["source_sha256"] == b["source_sha256"], same_targets=same_targets,
                same_inputs=a["recipe"] == b["recipe"] and all(
                    a["settings"][key] == b["settings"][key] for key in keys),
                same_software=same_software, same_search=a["search"] == b["search"],
                same_results=all(a[key] == b[key] for key in ("search", "stages", "stop")),
                coverage=[left.counts, right.counts], stop=[left.stop, right.stop],
                changed_labels=int(np.count_nonzero(left.labels != right.labels)) if same_targets else None,
                changed_status=int(np.count_nonzero(left.status != right.status)))


def export(study, path):
    a, b = study.record["axes"]
    x, y = a["values"], b["values"]
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        header = [f"start_{a['name']}", f"start_{b['name']}", "label", "status", "step_changed", "horizon_changed"]
        for stage in STAGES:
            header.extend(f"{stage}_{key}" for key in ("label", "status", "time"))
            header.extend(f"{stage}_final_{axis['name']}" for axis in (a, b))
        writer.writerow(header)
        for i in range(study.labels.size):
            row, col = divmod(i, len(x))
            values = [x[col], y[row], study.labels.flat[i], study.status.flat[i],
                      int(study.step_changed.flat[i]) if study.step_checked.flat[i] else None,
                      int(study.horizon_changed.flat[i]) if study.horizon_checked.flat[i] else None]
            for stage in study.record["stages"]:
                cell = stage["cells"][i]
                values.extend((cell["label"], cell["status"], cell["time"], *(cell["final"] or (None, None))))
            values.extend([None] * (len(header) - len(values)))
            writer.writerow(values)
    return path

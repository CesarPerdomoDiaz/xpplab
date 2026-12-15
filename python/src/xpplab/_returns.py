"""C section runs and independently checkable, finite-time return evidence."""
from __future__ import annotations

from pathlib import Path
import tempfile
from uuid import uuid4

import numpy as np

from . import __version__, _basin
from ._engine import EngineError
from ._grid import settings_for
from .basins import _planar_source
from .model import Model
from .studies import MAX_GRID_RUNS, _digest, _name, _number, _save_grid, _scalar, _settings_valid


FORMAT = "xpplab.basin-returns/1"
FAILURES = {"integration_failed", "incomplete_trace", "changed_endpoint", "section_failed"}
STATES = ("repeatable", "unresolved", "failed", "unrun", "excluded")


def _names(basins):
    return [axis["name"] for axis in basins["axes"]]


def protocol(basins, axis, level, direction, intervals, min_speed, min_excursion,
             state_tolerance, time_tolerance):
    names = _names(basins)
    if not _name(axis) or axis.strip().upper() not in names:
        raise ValueError("The section axis must be one of the basin states")
    level, intervals = _scalar(level), _scalar(intervals)
    if not _number(level) or direction not in ("rising", "falling"):
        raise ValueError("Supply a finite section level and a rising or falling direction")
    if type(intervals) is not int or intervals < 3:
        raise ValueError("Check at least three complete, consecutive return intervals")
    tolerance = _basin._mapping(state_tolerance)
    if set(tolerance) != set(names):
        raise ValueError("Specify a positive absolute state_tolerance for both basin axes")
    return dict(axis=axis.strip().upper(), level=float(level), direction=direction, intervals=intervals,
                min_speed=_basin._positive(min_speed, "min_speed"),
                min_excursion=_basin._positive(min_excursion, "min_excursion"),
                state_tolerance={n: _basin._positive(tolerance[n], "state_tolerance") for n in names},
                time_tolerance=_basin._positive(time_tolerance, "time_tolerance"))


def assignment(basins):
    """Only original unresolved cells have three complete, unclassified traces."""
    shape = _basin._validate(basins)
    _, statuses, *_ = _basin._assessment(basins, shape)
    chosen = np.flatnonzero(statuses == "unresolved").tolist()
    if not chosen:
        raise ValueError("No unresolved cells with three complete integrations in this basin study")
    return statuses, chosen


def position(basins, index):
    first, second = basins["axes"]
    row, col = divmod(index, len(first["values"]))
    return {first["name"]: first["values"][col], second["name"]: second["values"][row]}


def _sign(request):
    return 1 if request["direction"] == "rising" else -1


def _run(model, mode, opts):
    try:
        return model.run(poimap=mode, **opts)
    except EngineError as exc:
        if not exc.diagnostics:
            raise
        return model.last_run()


def _observe(model, basins, index, stage, request):
    """Run the actual XPPAUT section and check its brackets on a separate dense output."""
    names = _names(basins)
    axis, level, sign = request["axis"], request["level"], _sign(request)
    opts = _basin._stage_options(basins, stage)
    opts.update(position(basins, index))
    opts.update(nout=1, poivar=axis, poipln=level, poisgn=sign, poistop=0)
    full = _run(model, "off", opts)
    result = dict(ordinary=full.diagnostics, section=None, final=None, sampled_count=None,
                  hits=[], excursions=[])
    if full.diagnostics["status"] != "completed" or len(full) < 2:
        return result
    path = np.column_stack([full.t, *(full[n] for n in names)])
    if not np.isfinite(path).all() or not np.all(np.diff(full.t) > 0):
        return result
    result["final"] = path[-1].tolist()
    reference = basins["stages"][stage]["cells"][index]
    anchor = reference["diagnostics"]
    if (result["final"] != [reference["time"], *reference["final"]]
            or len(full) != 1 + (anchor["samples"]-1) * anchor["nout"]):
        return result

    # Ignore an initial point on the plane. An isolated exact hit at the
    # right endpoint belongs to the interval ending there, exactly once.
    signal = full[axis]
    oriented = sign * (signal - level)
    indices = np.flatnonzero((oriented[:-1] < 0) & (oriented[1:] >= 0))
    section = _run(model, "section", opts)
    result.update(section=section.diagnostics, sampled_count=len(indices))
    if (section.diagnostics["status"] != "completed" or len(section) != len(indices)
            or not len(indices)):
        return result

    last = request["intervals"] + 1
    selected = indices[-last:]
    component = model.variables.index(axis)
    for j, i in enumerate(selected, start=len(indices) - len(selected)):
        point = {n: float(section[n][j]) for n in names}
        speed = float(model.rhs(point)[component])
        result["hits"].append(dict(
            index=int(i), left=path[i].tolist(), right=path[i+1].tolist(),
            following=float(signal[i+2]) if i+2 < len(signal) else None,
            crossing=[float(section.t[j]), *point.values()], speed=speed))
    for i, j in zip(selected[:-1], selected[1:]):
        interval = signal[i+1:j+1]
        result["excursions"].append([float(interval.min()), float(interval.max())])
    return result


def _diagnostics(d, mode, variable, request, anchor):
    if (not isinstance(d, dict) or d["status"] not in ("completed", "failed", "bound")
            or type(d["samples"]) is not int or d["samples"] < 0
            or type(d["event"]) is not int or d["event"] != 0
            or type(d["nout"]) is not int or d["nout"] != 1
            or d["method"] != "rungekutta" or d["output_coordinate"] != "time"
            or any(not _number(d[k]) or d[k] != anchor[k]
                   for k in ("start_time", "requested_end_time", "dt"))
            or any(type(d[k]) is not int for k in ("poincare_mode", "poincare_variable", "poincare_sign"))
            or d["poincare_mode"] != mode or d["poincare_variable"] != variable
            or d["poincare_sign"] != _sign(request) or not _number(d["poincare_plane"])
            or d["poincare_plane"] != request["level"]
            or (not d["samples"] and d["last_sample_time"] is not None)
            or (d["samples"] and not _number(d["last_sample_time"]))):
        raise ValueError("Incorrect section or trajectory diagnostics")
    if d["status"] != "completed":
        return False
    if (d["message"] is not None or not _number(d["solver_time"])
            or np.float32(d["solver_time"]) != np.float32(anchor["requested_end_time"])):
        raise ValueError("Incomplete integration in a completed return study run")
    return True


def _triple(values):
    return isinstance(values, list) and len(values) == 3 and all(map(_number, values))


def _event_check(hit, ordinary, axis, request, limits):
    """Validate a time and both state coordinates using the saved adjacent observations."""
    i, left, right, point = hit["index"], hit["left"], hit["right"], hit["crossing"]
    n, dt, start = ordinary["samples"], ordinary["dt"], ordinary["start_time"]
    if (type(i) is not int or not 0 <= i < n-1 or not all(map(_triple, (left, right, point)))
            or not _number(hit["speed"]) or not left[0] < right[0]
            or (i+2 < n and not _number(hit["following"]))
            or (i+2 == n and hit["following"] is not None)):
        raise ValueError("Invalid sampled crossing or adjacent observations")
    sign, level = _sign(request), request["level"]
    a, b = left[axis], right[axis]
    if not (sign * (a-level) < 0 <= sign * (b-level)):
        raise ValueError("The adjacent samples do not bracket a crossing in the requested direction")
    scale = max(abs(start), abs(ordinary["requested_end_time"]))
    clock = 4 * float(np.finfo(np.float32).eps) * scale + 2.**-147
    if (abs(left[0] - (start + i*dt)) > clock
            or abs(right[0] - (start + (i+1)*dt)) > clock):
        raise ValueError("The saved bracket is not on the integration grid")
    if b == level and (hit["following"] is None or sign * (hit["following"] - level) <= 0):
        return "grazing_or_unconfirmed"
    secant = (b-a) / (right[0]-left[0])
    if min(sign * hit["speed"], sign * secant) < request["min_speed"]:
        return "low_transverse_speed"

    # Both trajectories were rounded to binary32 before reaching Python.
    # Require margin against that observation resolution, including time.
    samples = np.array([left, right, point])
    margin = 8 * float(np.finfo(np.float32).eps) * np.max(abs(samples), axis=0) + 2.**-146
    if np.any(margin > limits) or clock > .25 * dt or abs(b-a) < margin[axis]:
        return "storage_precision"
    linear = samples[0] + (level-a) / (b-a) * (samples[1] - samples[0])
    if (not left[0] <= point[0] <= right[0] or np.any(abs(linear - samples[2]) > .25 * limits)
            or abs(point[axis] - level) > .25 * limits[axis]):
        return "crossing_disagreement"
    return None


def _spread(stages, limits):
    events = [np.array([hit["crossing"] for hit in stage["hits"]]) for stage in stages]
    times = np.concatenate([np.diff(event[:, 0]) for event in events])
    points = np.vstack(events)[:, 1:]
    if np.ptp(times) > limits[0]:
        return "interval_drift"
    if np.any(np.ptp(points, axis=0) > limits[1:]):
        return "state_drift"
    return None


def _tail_check(stage, axis, request, limits):
    ordinary = stage["ordinary"]
    hits, excursions = stage["hits"], stage["excursions"]
    n = min(request["intervals"] + 1, stage["sampled_count"])
    if (len(hits) != n or len(excursions) != max(0, n-1)
            or any(not _basin._pair(e) or e[0] > e[1] for e in excursions)):
        raise ValueError("Missing or invalid section evidence")
    issues = [_event_check(hit, ordinary, axis, request, limits) for hit in hits]
    if hits and hits[-1]["crossing"][0] != stage["section"]["last_sample_time"]:
        raise ValueError("The saved crossings omit the last section event")
    for first, last, (lo, hi) in zip(hits, hits[1:], excursions):
        if (first["index"] >= last["index"]
                or not lo <= first["right"][axis] <= hi or not lo <= last["left"][axis] <= hi):
            raise ValueError("Inconsistent excursion between consecutive crossings")

    if n < request["intervals"] + 1:
        return "insufficient_returns"
    end, start = ordinary["requested_end_time"], ordinary["start_time"]
    if hits[0]["crossing"][0] < start + .5 * (end-start):
        return "insufficient_late_returns"
    if any(issues):
        return next(issue for issue in issues if issue)
    intervals = np.diff([hit["crossing"][0] for hit in hits])
    if np.min(intervals) < 8 * ordinary["dt"]:
        return "under_sampled"
    if end - hits[-1]["crossing"][0] > np.max(intervals) + limits[0]:
        return "late_gap"
    level = request["level"]
    if any(min(level-lo, hi-level) < request["min_excursion"] for lo, hi in excursions):
        return "small_excursion"
    return _spread([stage], limits)


def _assess_stage(stage, cell, variable, axis, request, limits):
    d, section, final = stage["ordinary"], stage["section"], stage["final"]
    count = stage["sampled_count"]
    if not isinstance(stage["hits"], list) or not isinstance(stage["excursions"], list):
        raise ValueError("Missing crossing lists")
    if final is not None and not _triple(final):
        raise ValueError("Invalid terminal state")
    anchor = cell["diagnostics"]
    reason = None
    if not _diagnostics(d, 0, variable, request, anchor):
        reason = "integration_failed"
    elif final is None or final[0] != d["last_sample_time"] or d["samples"] != (
            1 + (anchor["samples"]-1) * anchor["nout"]):
        reason = "incomplete_trace"
    elif final != [cell["time"], *cell["final"]]:
        reason = "changed_endpoint"
    if reason:
        if section is not None or count is not None or stage["hits"] or stage["excursions"]:
            raise ValueError("Section evidence requires a complete matching ordinary run")
        return reason
    if type(count) is not int or not 0 <= count < d["samples"]:
        raise ValueError("Invalid count of independently observed crossings")
    if not _diagnostics(section, 1, variable, request, anchor):
        reason = "section_failed"
    elif count != section["samples"]:
        reason = "count_disagreement"
    if reason:
        if stage["hits"] or stage["excursions"]:
            raise ValueError("Unmatched crossings cannot support a measured return")
        return reason
    return _tail_check(stage, axis, request, limits)


def _assessment(record, index, stages):
    basins, request = record["basins"], record["request"]
    names = _names(basins)
    axis = 1 + names.index(request["axis"])  # Within [time, first state, second state]
    variable = 1 + record["variables"].index(request["axis"])  # XPPAUT declaration order
    limits = np.array([request["time_tolerance"], *(request["state_tolerance"][n] for n in names)])
    if not isinstance(stages, list) or len(stages) != len(_basin.STAGES):
        raise ValueError("Each checked basin cell needs all three return runs")
    reasons = [_assess_stage(stage, original["cells"][index], variable, axis, request, limits)
               for stage, original in zip(stages, basins["stages"])]
    result = dict(status="unresolved", reasons=reasons, disagreement=None, mean_return_time=None)
    if any(reason in FAILURES for reason in reasons):
        result["status"] = "failed"
    elif not any(reasons):
        if _spread(stages[:2], limits):
            result["disagreement"] = "step"
        elif _spread(stages[1:], limits):
            result["disagreement"] = "duration"
        elif _spread(stages, limits):
            result["disagreement"] = "combined"
        else:
            periods = [np.diff([hit["crossing"][0] for hit in stage["hits"]]) for stage in stages]
            result.update(status="repeatable", mean_return_time=float(np.mean(periods)))
    return result


def validate(record):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported basin return study format")
    if _digest(record) != record["record_sha256"]:
        raise ValueError("Return study hash mismatch")
    basins, request, settings = record["basins"], record["request"], record["settings"]
    statuses, chosen = assignment(basins)
    variables = record["variables"]
    if (not _name(record["xpplab"]) or not _name(record["numpy"])
            or not isinstance(variables, list) or len(variables) != 2
            or set(variables) != set(_names(basins))
            or protocol(basins, **request) != request
            or not _settings_valid(settings) or "engine_sha256" not in settings
            or any(settings[key] != value for key, value in basins["settings"].items()
                   if key not in ("api", "engine", "engine_sha256"))):
        raise ValueError("Inconsistent source or return controls")
    cells = record["cells"]
    if not isinstance(cells, list) or len(cells) > len(chosen):
        raise ValueError("Invalid number of checked returns")
    counts = dict.fromkeys(STATES, 0)
    counts.update(unrun=len(chosen)-len(cells), excluded=statuses.size-len(chosen))
    for index, cell in zip(chosen, cells):
        if type(cell["index"]) is not int or cell["index"] != index:
            raise ValueError("Return study cells must follow the unresolved basin cells in order")
        observed = _assessment(record, index, cell["stages"])
        if (cell["summary"] != observed or observed["mean_return_time"] is not None
                and not _number(cell["summary"]["mean_return_time"])):
            raise ValueError("Return summary disagrees with the section evidence")
        counts[observed["status"]] += 1
    if counts["unrun"]:
        if record["stop"] not in ("checkpoint", "budget"):
            raise ValueError("A return study has unrun cells")
    elif record["stop"] != ("failed" if counts["failed"] else "completed"):
        raise ValueError("Inconsistent return study termination")
    return counts


def _check_inputs(model, saved):
    conflicts = {"poimap", "poivar", "poistop", "poipln", "poisgn", "dt", "nout", "total"}
    if conflicts.intersection(n.lower() for n in list(model.variables) + list(model.parameters)):
        raise ValueError("Section controls cannot share a model state or parameter name")
    if set(model.variables) != set(_names(saved)):
        raise ValueError("The basin axes differ from the model variables")
    original = saved["settings"]
    overrides = _basin._inputs(model.parameters, original["overrides"])
    model.set(**overrides)
    current = settings_for(model, overrides, None)
    current["model"] = original["model"]
    if any(current[key] != original.get(key) for key in current
           if key not in ("api", "engine", "engine_sha256")):
        raise ValueError("The effective model inputs differ from the basin study")
    if current["options"]["METH"] != "rungekutta" or current["options"]["DT"] <= 0:
        raise ValueError("Section checks require forward RK4")
    return current


def execute(basins, request, directory, *, max_cells=None, previous=None, replay=False):
    _, chosen = assignment(basins)
    if max_cells is not None and (type(max_cells) is not int or not 1 <= max_cells <= MAX_GRID_RUNS):
        raise ValueError(f"max_cells must be an integer from 1 to {MAX_GRID_RUNS}")
    if previous is not None:
        validate(previous)
    folder = Path(directory).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"basin-returns-{uuid4().hex}.json"
    with tempfile.TemporaryDirectory(prefix="xpplab-returns-") as work:
        source = Path(work) / "model.ode"
        source.write_bytes(basins["source_latin1"].encode("latin-1"))
        _planar_source(source)
        with Model(source) as model:
            settings = _check_inputs(model, basins)
            record = dict(format=FORMAT, basins=basins, request=request, variables=list(model.variables),
                          xpplab=__version__, numpy=np.__version__, settings=settings, cells=[],
                          stop="checkpoint")
            cells = record["cells"]
            if previous is not None and not replay:
                if any(record[key] != previous[key] for key in ("variables", "settings", "xpplab", "numpy")):
                    raise ValueError("Resume requires the same engine, XPP Lab and NumPy versions")
                cells.extend(previous["cells"])
            end = (len(previous["cells"]) if replay else
                   min(len(chosen), len(cells) + (max_cells or len(chosen))))
            _save_grid(path, record, validate=validate)
            for index in chosen[len(cells):end]:
                stages = [_observe(model, basins, index, stage, request) for stage in range(3)]
                cells.append(dict(index=index, stages=stages, summary=_assessment(record, index, stages)))
                # Bound copying on large grids but retain early evidence.
                if (len(cells) <= 3 or len(cells) % 8 == 0) and len(cells) < end:
                    _save_grid(path, record, validate=validate)
            if len(cells) < len(chosen):
                record["stop"] = previous["stop"] if replay else "budget"
            else:
                failed = any(cell["summary"]["status"] == "failed" for cell in cells)
                record["stop"] = "failed" if failed else "completed"
            _save_grid(path, record, validate=validate)
    if replay and previous["cells"] != cells:
        raise ValueError(f"Replayed return evidence differs from the original study. Inspect {path}")
    return path

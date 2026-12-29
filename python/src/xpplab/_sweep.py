"""Execute deterministic ordered sweeps through the existing C Range implementation."""
from __future__ import annotations

import math
from pathlib import Path
from uuid import uuid4

import numpy as np

from . import _engine as E
from ._grid import _check_source, _check_study_overrides, _controls, _failure, _restore
from .model import Model, SweepError
from .studies import _digest, _grid_record, _save_grid, _scalar, grid_measure
from .sweeps import _FORMAT, _check, _check_times, SweepProgress, read_sweep


def _observe(model, run, record, coordinate):
    try:
        _check_times(run.diagnostics, record["settings"]["options"])
    except ValueError as error:
        raise E.EngineError(str(error), E.ERR_RANGE) from error
    steps = np.diff(run.t)
    if len(run) != run.diagnostics["samples"] or not np.all(
            steps > 0 if run.diagnostics["dt"] > 0 else steps < 0):
        raise E.EngineError("Unresolved stored time grid in sweep trial", E.ERR_RANGE)
    actual = float(model.parameters[record["axes"][0]["name"]])
    if actual != coordinate:
        raise E.EngineError("Effective parameter differs from the requested value", E.ERR_RANGE)
    observable = record["variable"]
    measure = record["measure"]
    value = float(grid_measure(run, observable, measure, record["transient"]))
    if measure == "period" and math.isnan(value):
        value = None
    elif not math.isfinite(value):
        raise E.EngineError("Nonfinite sweep measurement", E.ERR_NUMERIC)
    initial = dict(model.initial_conditions)
    # XPPAUT carries its binary64 internal endpoint across trials. Its
    # stored rows are binary32 and would not reproduce that same chain.
    end = dict(model.ic_last().initial_conditions)
    if not record["continue_runs"]:
        model.set(**initial)
    if (not all(math.isfinite(x) for x in end.values())
            or measure == "final" and observable in end and value != float(np.float32(end[observable]))):
        raise E.EngineError("Missing or inconsistent final state", E.ERR_NUMERIC)
    return dict(coordinate=actual, initial=initial, end=end, value=value, diagnostics=run.diagnostics)


def execute(model, source, settings, axis, variable, measure, transient, round_trip, continue_runs,
            workdir, *, previous=None, replay_stop=None, progress=None, cancelled=None,
            max_trials=None, checkpoint_every=20, checked_source=False):
    max_trials, checkpoint_every = map(_scalar, (max_trials, checkpoint_every))
    _controls(max_trials, checkpoint_every, progress, cancelled, 1)
    record = _grid_record(source, settings, [axis], variable, measure, transient)
    del record["values"], record["diagnostics"]
    rows = list(previous or ())
    restored = len(rows)
    record.update(format=_FORMAT, trials=rows, continue_runs=continue_runs, round_trip=round_trip,
                  restored=restored, verified=0)
    if not checked_source:
        _check_study_overrides(model, settings["overrides"])
        _check_source(record, ordered=True)
    folder = Path(workdir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"sweep-path-{uuid4().hex}.json"
    coordinates = axis["values"]
    total = len(coordinates)
    end = total if max_trials is None else min(total, restored + max_trials)
    published = None

    def save():
        nonlocal published
        if record["verified"] < restored and record["stop"] != "cancelled":
            return  # Failed verification never publishes an unverified child.
        if len(rows) == total:
            record["stop"] = "completed"
        state = (len(rows), record["stop"])
        if published != state:
            _save_grid(path, record, validate=_check)
            published = state

    def notify(i, status, value):
        if progress is not None:
            leg = "return" if round_trip and i > total // 2 else "outbound"
            progress(SweepProgress(i + 1, total, coordinates[i], leg, i < restored,
                                   status, value, path))

    def observe(run):
        index = record["verified"] if record["verified"] < restored else len(rows)
        row = _observe(model, run, record, coordinates[index])
        if index < restored:
            if _digest(row) != _digest(rows[index]):
                raise ValueError(f"Sweep prefix differs at trial {index + 1}. No visits added.")
            record["verified"] += 1
        else:
            rows.append(row)
        return row["value"]

    active = False

    def visits():
        nonlocal active
        for i in range(end):
            if cancelled is not None and cancelled():
                return
            active = True
            yield coordinates[i]
            active = False
            if (i + 1 - restored) % checkpoint_every == 0:
                save()
            value = rows[i]["value"]
            notify(i, "unresolved" if value is None else "measured", value)

    save()
    try:
        model.sweep(axis["name"], visits(), measure=observe, continue_runs=continue_runs)
        record["stop"] = replay_stop or ("cancelled" if len(rows) < end else "budget")
    except SweepError as error:
        if not active:
            raise  # A user callback raised the error.
        index = len(error.measurements)
        if index < restored:
            raise ValueError(f"Sweep prefix failed at trial {index + 1}. No visits added.") from error
        record.update(stop="failed", failed_trial=_failure(error, index))
        save()
        notify(index, "failed", None)
    finally:
        save()
    result = read_sweep(path)
    result.to_csv(path.with_suffix(".csv"))
    return result


def restart(study, workdir, *, replay=False, **controls):
    saved = read_sweep(study.path)
    r = saved.record
    if study.record != r:
        raise ValueError("The study has changed since it was opened")
    if not replay and saved.stop not in ("budget", "cancelled", "checkpoint"):
        raise ValueError("Resume requires an interrupted path. A failed trial cannot be skipped.")
    _check_source(r, ordered=True)
    if replay:
        count = saved.completed + int(saved.stop == "failed")
        controls = dict(max_trials=count or 1, cancelled=(lambda: True) if not count else None,
                        replay_stop=saved.stop if saved.stop != "failed" else None)
    source = r["source_latin1"]
    with Model._from_source_bytes(source.encode("latin-1"), "path.ode") as model:
        settings = _restore(model, r, strict=not replay)
        result = execute(model, source, settings, r["axes"][0], r["variable"], r["measure"],
                         r["transient"], r["round_trip"], r["continue_runs"],
                         workdir if workdir is not None else saved.path.parent,
                         previous=None if replay else r["trials"], checked_source=True, **controls)
    if replay and not saved.compare(result)["same_results"]:
        raise ValueError(f"Sweep replay differs from the original study. Inspect {result.path}")
    return result

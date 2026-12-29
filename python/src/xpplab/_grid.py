"""Execute archived grid studies. Reading and comparing files never imports this module."""
from __future__ import annotations

from contextlib import closing
import hashlib
import math
from pathlib import Path
import re
from uuid import uuid4

from .builder import ModelBuilder
from .model import Model, OPTIONS, SweepError
from .sensitivity import _parse
from .studies import (GridProgress, MAX_GRID_RUNS, MAX_GRID_WORKERS, _check_study_values,
                      _checked_grid, _digest, _grid_record, _save_grid, _scalar, grid_measure, read_grid)


def settings_for(model, overrides, parameter_set):
    """Snapshot effective inputs and the exact binary used, even in a source checkout."""
    engine = model._engine
    return dict(model=model.name, backend=model.backend, engine=engine.version,
                api=engine.api_version, engine_sha256=hashlib.sha256(engine._path.read_bytes()).hexdigest(),
                parameters=dict(model.parameters), initial_conditions=dict(model.initial_conditions),
                options=model.options, parameter_set=parameter_set, overrides=dict(overrides or {}))


def _check_study_overrides(model, overrides):
    """Check new flat requests only. Replay verifies the effective inputs instead."""
    names = {name.upper() for name in (*model.parameters, *model.variables)}
    hidden = names.intersection(OPTIONS)
    if hidden and model._engine.api_version < 36:
        raise ValueError(f"Archiving the hidden solver option {min(hidden)} requires engine API 36")
    # An auxiliary column can intercept a legacy set even though it cannot
    # itself be an axis.
    names.update(name.upper() for name in model.columns[1:])
    _check_study_values(names, overrides)


def _capture_overrides(model, settings):
    """Keep assignment order even if a JSON transport sorts every dictionary."""
    overrides = settings["overrides"]
    _check_study_overrides(model, overrides)
    if overrides:
        settings["override_order"] = list(overrides)


def _set_study_options(model, **controls):
    """Set the method first for normalized basin and calibration controls.

    While switching away from a map or adaptive solver, XPPAUT's do_meth
    can still reset DT or NOUT on each assignment before the method change.
    """
    if "meth" in controls:
        model.set_options(meth=controls.pop("meth"))
    model.set_options(**controls)


def _path(workdir, name):
    folder = Path(workdir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).stem)[:80] or "model"
    return folder / f"{stem}-sweep_grid-{uuid4().hex}.json"


def _controls(max_trials, checkpoint_every, progress, cancelled, workers):
    if type(workers) is not int or not 1 <= workers <= MAX_GRID_WORKERS:
        raise ValueError(f"workers must be an integer from 1 to {MAX_GRID_WORKERS}")
    for key, value in (("max_trials", max_trials), ("checkpoint_every", checkpoint_every)):
        if key == "max_trials" and value is None:
            continue
        if type(value) is not int or not 1 <= value <= MAX_GRID_RUNS:
            raise ValueError(f"{key} must be an integer from 1 to {MAX_GRID_RUNS}")
    if progress is not None and not callable(progress):
        raise ValueError("progress must be a callback receiving trial updates")
    if cancelled is not None and not callable(cancelled):
        raise ValueError("cancelled must be a zero-argument predicate")


def _failure(error, index):
    return dict(index=index + 1, values=error.coordinates, message=error._message(index),
                diagnostics=error.diagnostics)


def execute(model, record, workdir, *, progress=None, cancelled=None, max_trials=None,
            checkpoint_every=20, workers=1, replay_stop=None, checked_source=False):
    """Drive the same measured Model.sweep used by Model.sweep_grid, in row order."""
    max_trials, checkpoint_every, workers = map(_scalar, (max_trials, checkpoint_every, workers))
    _controls(max_trials, checkpoint_every, progress, cancelled, workers)
    if not checked_source:
        _capture_overrides(model, record["settings"])
        if workers > 1:
            _check_source(record)
    x, y = record["axes"]
    names = (x["name"], y["name"])
    width, height = len(x["values"]), len(y["values"])
    # Accept a value and its diagnostics together. Even a KeyboardInterrupt
    # between two Python bytecodes cannot leave the two columns out of sync.
    rows = list(zip(record["values"], record["diagnostics"]))
    start, total = len(rows), width * height
    end = total if max_trials is None else min(total, start + max_trials)
    workers = min(workers, end - start)
    execution = dict(workers=workers, restored=start, submitted=0, accepted=0)
    record["execution"] = execution
    path = _path(workdir, model.name)
    variable, measure, transient = record["variable"], record["measure"], record["transient"]
    published = None

    def save():
        nonlocal published
        if len(rows) == total:
            record["stop"] = "completed"
        execution["accepted"] = len(rows) - start + int(record["failed_trial"] is not None)
        state = (len(rows), record["stop"], execution["submitted"])
        if state != published:
            record.update(values=[v for v, _ in rows], diagnostics=[d for _, d in rows])
            _save_grid(path, record, validate=lambda r: _checked_grid(r, path))
            published = state

    def point(index):
        return x["values"][index % width], y["values"][index // width]

    def notify(index, status, value):
        if progress is not None:
            row, col = divmod(index, width)
            progress(GridProgress(index + 1, total, row, col, *point(index), status, value, path))

    def accept(value, snapshot):
        rows.append((float(value) if math.isfinite(value) else None, snapshot))

    def observe(run):
        value = grid_measure(run, variable, measure, transient)
        accept(value, run.diagnostics)
        return value

    def report(index):
        if (len(rows) - start) % checkpoint_every == 0:
            save()
        value, _ = rows[-1]
        notify(index, "unresolved" if value is None else "measured", value)

    def fail(index, failure):
        record.update(failed_trial=failure, stop="failed")
        save()
        notify(index, "failed", None)

    def trials():
        for index in range(start, end):
            if cancelled is not None and cancelled():
                return
            execution["submitted"] += 1
            yield point(index)
            # Model.sweep requests the next point only after successful reduction.
            report(index)

    save()
    try:
        if workers == 1:
            try:
                model.sweep(names, trials(), measure=observe)
            except SweepError as error:
                if execution["submitted"] == len(rows) - start:
                    raise  # An exception from a user callback.
                fail(len(rows), _failure(error, len(rows)))
        else:
            from ._grid_workers import ordered_trials
            with closing(ordered_trials(record, start, end, point, cancelled, path)) as results:
                for index, (value, snapshot, failure) in results:
                    if failure is not None:
                        fail(index, failure)
                        break
                    accept(value, snapshot)
                    report(index)
        if record["stop"] == "checkpoint":
            record["stop"] = replay_stop or ("cancelled" if len(rows) < end else "budget")
    finally:
        save()
    return read_grid(path)


# Only ordinary independent runs can skip a stored prefix or cross a process
# boundary. Unknown syntax is left to the original, sequential sweep.
_FUNCTIONS = set("sin cos tan asin acos atan atan2 sinh cosh tanh exp ln log log10 sqrt "
                 "abs heav sign mod max min flr besselj bessely erf erfc".split())
_OPTIONS = {key.lower() for key in OPTIONS} | set(
    "xp yp zp xplot yplot zplot xlo xhi ylo yhi zlo zhi colormap draw direction "
    "ds dsmin dsmax parmin parmax nmax npr ntst autoymax autoymin autoxmin autoxmax "
    "dfgrid ncdraw dfdraw njmp toler atoler".split())


def _deterministic(node, functions):
    kind = node[0]
    if kind == "num":
        return math.isfinite(float(node[1]))
    if kind == "id":
        return True
    if kind == "neg":
        return _deterministic(node[1], functions)
    if kind == "call":
        return node[1] in functions and all(_deterministic(p, functions) for p in node[2])
    if kind in ("bin", "if"):
        return all(_deterministic(p, functions) for p in node[2 if kind == "bin" else 1:])
    return False


def _check_source(record, *, ordered=False):
    """Conservative source eligibility check. This does not sandbox untrusted models."""
    context = "Ordered sweeps require" if ordered else "Grid recovery requires"
    # The source parser requires a valid UTF-8 view. Its field spans index
    # only this view. The C model still receives the original bytes.
    if "\x00" in record["source_latin1"]:
        raise ValueError(f"{context} model text without null bytes")
    source = record["source_latin1"].encode("utf-8")
    with ModelBuilder(source) as draft:
        items = draft.items

    def field(span):
        return source[slice(*span)].decode("utf-8").strip().lower()

    settings = record["settings"]
    options = settings["options"]
    if (options.get("DELAY", 0) != 0 or options.get("METH") == "volterra"
            or settings["backend"] != "c"):
        independent = "" if ordered else "independent "
        raise ValueError(f"{context} {independent}C trials without a delay history")
    functions = _FUNCTIONS | {field(item.fields[0][0]) for item in items if item.kind == "function"}
    names = {name.lower() for key in ("parameters", "initial_conditions") for name in settings[key]}
    allowed = names | _OPTIONS
    # The model parser accepts METHOD on @ lines. The flat setter uses METH.
    source_options = _OPTIONS | {"method"}
    selection = (settings["parameter_set"] or "").lower()
    for item in items:
        if item.kind in ("blank", "comment", "done", "trailer", "par", "number"):
            continue
        if item.kind == "other":
            line = field(item.span)
            if all(part.lstrip().startswith('"') for part in line.splitlines()):
                continue
            match = re.fullmatch(r"set\s+(\w+)\s*\{([^{}\\\r\n]+)\}", line)
            if match:
                if match[1] != selection:
                    continue
                assignments = [re.fullmatch(r"\s*(\w+)\s*=\s*([a-z0-9_.+-]+)\s*", pair)
                               for pair in match[2].split(",")]
                if all(pair and pair[1] in allowed for pair in assignments):
                    continue
        if item.kind == "option" and all(field(name) in source_options for name, _ in item.fields):
            continue
        # x(0)=expr may encode lag history or depend on a changing parameter.
        if item.kind == "init":
            try:
                if all(math.isfinite(float(field(expr))) for _, expr in item.fields):
                    continue
            except ValueError:
                pass
        if item.kind in ("ode", "map", "fixed", "aux", "function") and all(
                _deterministic(_parse(field(expr)), functions) for _, expr in item.fields):
            continue
        suffix = "" if ordered else " with independent trials"
        raise ValueError(f"line {item.first_line}: {context.lower()} a self-contained, "
                         f"deterministic ODE or map{suffix}")
    for name, value in settings["overrides"].items():
        if name.lower() not in allowed or (
                isinstance(value, str) and not re.fullmatch(r"[a-zA-Z0-9_.+-]+", value)):
            raise ValueError(f"Unsupported override {name!r} in a portable study")


def _restore(model, record, *, strict=True):
    import numpy as np
    from . import __version__

    requested = record["settings"]
    if requested["parameter_set"]:
        model.apply_set(requested["parameter_set"])
    order = requested.get("override_order", requested["overrides"])
    overrides = {name: requested["overrides"][name] for name in order}
    model.set(**overrides)
    settings = settings_for(model, overrides, requested["parameter_set"])
    if "override_order" in requested:
        settings["override_order"] = list(order)
    for key in ("parameters", "initial_conditions", "options", "backend"):
        if settings[key] != requested[key]:
            raise ValueError(f"Restored grid {key} differ from the archive")
    for spec in record["axes"]:
        if spec["name"] not in list(model.parameters) + model.variables:
            raise ValueError("Archived grid axis is absent from the model")
    if record["variable"] not in model.columns[1:]:
        raise ValueError("Archived grid observable is absent from the model")
    settings["model"] = requested["model"]
    if strict and (settings != requested or record["xpplab"] != __version__ or record["numpy"] != np.__version__):
        raise ValueError("Resume and parallel execution require the same engine binary, API, XPP Lab and NumPy versions")
    return settings


def restart(study, workdir, *, replay=False, **controls):
    """Open exact model bytes in a fresh engine. Never mutate the input study."""
    if study.path is None:
        raise ValueError("A saved grid study is required")
    saved = read_grid(study.path)
    if saved.record != study.record:
        raise ValueError("The study has changed since it was opened")
    study = saved
    original = study.record
    if not replay and study.stop not in ("budget", "cancelled", "checkpoint"):
        raise ValueError("Only a paused or cancelled study can resume. A failed trial cannot be skipped.")
    if not replay and original.get("record_sha256") != _digest(original):
        raise ValueError("Resuming requires a checksummed grid checkpoint")
    _check_source(original)
    with Model._from_source_bytes(study.source, "study.ode") as model:
        settings = _restore(model, original, strict=not replay)
        record = _grid_record(original["source_latin1"], settings, original["axes"],
                              original["variable"], original["measure"], original["transient"])
        folder = workdir if workdir is not None else study.path.parent
        if not replay:
            record["values"] = list(original["values"])
            record["diagnostics"] = list(original["diagnostics"])
            return execute(model, record, folder, checked_source=True, **controls)
        attempts = study.completed + int(study.stop == "failed")
        repeated = execute(model, record, folder, checked_source=True, max_trials=attempts or 1,
                           cancelled=(lambda: True) if attempts == 0 else None,
                           replay_stop=study.stop if study.stop != "failed" else None)
        if not study.compare(repeated)["same_results"]:
            raise ValueError(f"Grid replay differs from the original study. Inspect {repeated.path}")
        return repeated

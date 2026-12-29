"""Reopen and plot two-axis Range studies without loading an engine or executing a replay."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path

import numpy as np

from .analysis import sweep_observables

FORMAT = "xpplab.sweep-grid/1"
MEASURES = ("min", "max", "peak_to_peak", "period", "final")
MAX_GRID_RUNS = 400
MAX_GRID_WORKERS = 8


def _scalar(value):
    """Use native Python scalars for checked JSON and executable Python literals."""
    return value.item() if isinstance(value, np.generic) else value


def grid_measure(run, variable, measure, transient=0.):
    r"""Measure stored data in integration order, using physical time for a period.

    Args:
        run: trajectory of one completed trial.
        variable: name of a state or auxiliary column.
        measure: one of min, max, peak_to_peak, period or final.
        transient: elapsed time to exclude from the start of the stored data.

    Returns:
        A scalar, or NaN for an unresolved period. The final value is the
        last stored sample. Its time may differ from the requested end time.

    Raises:
        ValueError: invalid measure or transient.
        EngineError: no samples survive the transient.

    Examples:
        >>> from xpplab.studies import grid_measure
        >>> with xs.Model.from_text("x'=2\n@ total=2,dt=.125\ndone\n") as model:
        ...     run = model.run()
        >>> grid_measure(run, "X", "peak_to_peak", transient=.5)
        3.0
        >>> bool(np.isnan(grid_measure(run, "X", "period")))
        True

    See also:
        [range](../reference/range.md) and [sweep_observables][xpplab.sweep_observables].
    """
    transient = _scalar(transient)
    if (measure not in MEASURES or isinstance(transient, bool)
            or not math.isfinite(transient) or transient < 0):
        raise ValueError("Invalid grid measure or transient")
    row = sweep_observables(run, [variable], transient=transient)
    if measure == "period":
        intervals = np.diff(run.t)
        if not (np.all(intervals > 0) or np.all(intervals < 0)) or not row["period"] > 0:
            return math.nan
        return row["period"]
    if measure == "peak_to_peak":
        return row[f"{variable}_max"] - row[f"{variable}_min"]
    if measure == "final":
        return float(run[variable][-1])
    return row[f"{variable}_{measure}"]


def _digest(record):
    """Cover both the experiment and the ordered results, excluding the digest itself."""
    data = {k: v for k, v in record.items() if k != "record_sha256"}
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _save_grid(path, record, *, validate=None):
    """Publish a complete checkpoint in one rename, retaining the previous one on error."""
    record["record_sha256"] = _digest(record)
    if validate is not None:
        validate(record)
    text = json.dumps(record, allow_nan=False, indent=2) + "\n"
    path = Path(path)
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8")
    try:
        with f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def _grid_record(source, settings, axes, variable, measure, transient):
    """The source is the lossless Latin-1 view of the C loader's original bytes."""
    from . import __version__

    return {
        "format": FORMAT, "xpplab": __version__, "numpy": np.__version__,
        "source_latin1": source,
        "source_sha256": hashlib.sha256(source.encode("latin-1")).hexdigest(),
        "settings": settings, "axes": axes, "variable": variable,
        "measure": measure, "transient": transient, "values": [],
        "diagnostics": [], "failed_trial": None, "stop": "checkpoint",
    }


def _write_grid(path, source, settings, axes, variable, measure, transient, values, diagnostics, failure):
    record = _grid_record(source, settings, axes, variable, measure, transient)
    record.update(values=values, diagnostics=diagnostics, failed_trial=failure,
                  stop="failed" if failure else "completed")
    _save_grid(path, record)


@dataclass(frozen=True)
class GridProgress:
    r"""One attempted cell, reported in row order.

    The one-based index counts from the beginning of the grid, including
    trials before a resume. Row and column are zero-based. The first
    coordinate x varies along a row, the second y between rows. The
    status is measured, unresolved or failed. Only a measured cell has a
    numeric value. The path names the most recent checkpoint, which may
    contain fewer cells than the progress count.

    Examples:
        >>> from xpplab.studies import run_grid
        >>> events = []
        >>> study = run_grid("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n",
        ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", progress=events.append)
        >>> last = events[-1]
        >>> (last.index, last.total, last.row, last.column, last.status, last.value)
        (4, 4, 1, 1, 'measured', 2.0)

    See also:
        [range](../reference/range.md) and [run_grid][xpplab.studies.run_grid].
    """

    index: int
    total: int
    row: int
    column: int
    x: float
    y: float
    status: str
    value: float | None
    path: Path


@dataclass
class GridStudy:
    r"""A row-major measurement grid, a status per cell and the original experiment.

    The NumPy arrays values and status have one row per second-axis
    coordinate. Values are NaN for unresolved measurements, a failed trial
    or unrun cells. Keep the status when exporting or selecting a subset.
    The record contains the settings, source, axes, measured prefix and
    solver diagnostics. The path points to the JSON file.

    Examples:
        >>> from xpplab.studies import run_grid
        >>> study = run_grid("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n",
        ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=2)
        >>> study.status.tolist()
        [['measured', 'measured'], ['unrun', 'unrun']]
        >>> study.values[study.status == "measured"].tolist()
        [0.0, 1.0]

    See also:
        [study](../reference/study.md),
        [range](../reference/range.md) and [read_grid][xpplab.studies.read_grid].
    """

    values: np.ndarray
    status: np.ndarray
    record: dict
    path: Path | None = None

    @property
    def fingerprint(self):
        r"""SHA-256 of the entire canonical record, including the measured prefix.

        Check this before replaying an export from a file that someone may have
        resumed. It identifies the data and settings. It cannot verify authorship.

        Examples:
            >>> from xpplab.studies import read_grid, run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=1)
            >>> read_grid(study.path).fingerprint == study.fingerprint
            True

        See also:
            [range](../reference/range.md) and [read_grid][xpplab.studies.read_grid].
        """
        return _digest(self.record)

    def to_csv(self, path=None):
        r"""Export every grid cell with its coordinates, status and measurement.

        The first trial is row 1, column 1. The first parameter varies across
        columns. A blank number always has an explicit status. This exports the
        archived results, including the unrun part of a partial study.

        Args:
            path: optional path for a new UTF-8 file. Existing files are protected.

        Returns:
            CSV text if path is omitted, otherwise None.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=1)
            >>> print(study.to_csv().splitlines()[-1])
            2,2,1,1,unrun,,0

        See also:
            [Study viewer](../reference/study.md) and [export](../reference/export.md).
        """
        from ._study_view import render_csv

        validated = _checked_grid(self.record, self.path)
        if (not np.array_equal(validated.values, self.values, equal_nan=True)
                or not np.array_equal(validated.status, self.status)):
            raise ValueError("The study arrays have been edited since the archive was read")
        text = render_csv(validated)
        if path is None:
            return text
        with Path(path).open("xb") as output:
            output.write(text.encode("utf-8"))

    @property
    def source(self):
        r"""Return the original .ode file as bytes. External resources remain separate.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X")
            >>> study.source.splitlines()[1]
            b"x'=k"

        See also:
            [range](../reference/range.md) and [read_grid][xpplab.studies.read_grid].
        """
        return self.record["source_latin1"].encode("latin-1")

    @property
    def stop(self):
        r"""Why the sweep ended.

        Completed, failed, cancelled and budget describe normal terminations.
        A checkpoint can be read while a job runs or after an interruption.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=2)
            >>> study.stop
            'budget'

        See also:
            [range](../reference/range.md) and [resume][xpplab.studies.GridStudy.resume].
        """
        return self.record.get("stop", "failed" if self.record["failed_trial"] else "completed")

    @property
    def completed(self):
        r"""Number of checked trials, including unresolved measurements.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X",
            ...                  measure="period", max_trials=2)
            >>> study.completed, study.status[0].tolist()
            (2, ['unresolved', 'unresolved'])

        See also:
            [range](../reference/range.md) and [complete][xpplab.studies.GridStudy.complete].
        """
        return len(self.record["values"])

    @property
    def complete(self):
        r"""True if all trials ran without a failure. Some measurements can still be unresolved.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", measure="period")
            >>> study.complete, bool(np.isnan(study.values).all())
            (True, True)

        See also:
            [range](../reference/range.md) and [stop][xpplab.studies.GridStudy.stop].
        """
        return self.stop == "completed"

    def compare(self, other):
        r"""Compare like coordinates and measures, separating missing cells from differences.

        Args:
            other: another study or the path to its JSON archive.

        Returns:
            A JSON-ready report. Only pairs of measured cells enter the maximum
            absolute difference. Matching outcomes can include the same unresolved
            or failed cells. Examine coverage before drawing conclusions. Source,
            settings and software changes are reported separately.

        Raises:
            ValueError: different axes, observable, measure or transient.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> part = run_grid("par k=0\nx'=k\ndone\n",
            ...                 ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=2)
            >>> diff = part.compare(part.resume())
            >>> diff["measured_pairs"], diff["changed_status"], diff["max_abs_difference"]
            (2, 2, 0.0)

        See also:
            [range](../reference/range.md) and [replay][xpplab.studies.GridStudy.replay].
        """
        _check_grid_views(self)
        if isinstance(other, GridStudy):
            _check_grid_views(other)
        else:
            other = read_grid(other)
        a, b = self.record, other.record
        for key in ("axes", "variable", "measure", "transient"):
            if a[key] != b[key]:
                raise ValueError(f"Cannot compare grids with different {key}")
        common = (self.status == "measured") & (other.status == "measured")
        left, right = self.values[common], other.values[common]
        # Some emulators do not propagate IEEE exception flags to NumPy.
        # Inspect the values themselves before returning a report or CSV.
        with np.errstate(over="ignore", invalid="ignore"):
            differences = np.abs(left - right)
        if not np.isfinite(differences).all():
            raise ValueError("Grid differences exceed binary64 range")
        maximum = float(np.max(differences)) if differences.size else None
        status_changes = int(np.count_nonzero(self.status != other.status))
        value_changes = int(np.count_nonzero(left.view(np.uint64) != right.view(np.uint64)))
        same_results = (not status_changes and not value_changes and self.stop == other.stop
                        and a["diagnostics"] == b["diagnostics"] and a["failed_trial"] == b["failed_trial"])
        settings = ("parameters", "initial_conditions", "options", "parameter_set", "overrides")
        changed = [key for key in settings if a["settings"][key] != b["settings"][key]]
        software = ("backend", "engine", "api", "engine_sha256")
        versions = [key for key in ("xpplab", "numpy") if a[key] != b[key]]
        versions += [key for key in software if a["settings"].get(key) != b["settings"].get(key)]
        return {
            "same_source": a["source_sha256"] == b["source_sha256"],
            "changed_settings": changed, "changed_software": versions,
            "same_results": same_results, "same_diagnostics": a["diagnostics"] == b["diagnostics"],
            "same_failure": a["failed_trial"] == b["failed_trial"],
            "stop": [self.stop, other.stop], "requested": self.values.size,
            "measured_pairs": int(left.size), "changed_values": value_changes,
            "changed_status": status_changes, "max_abs_difference": maximum,
            "coverage": [{state: int(np.count_nonzero(grid.status == state))
                          for state in ("measured", "unresolved", "failed", "unrun")}
                         for grid in (self, other)],
        }

    def replay(self, *, workdir=None):
        r"""Repeat a trusted self-contained study and require an exact match.

        Repeat the original prefix, including a failed trial if present.
        The model comes from the archive and can be run after moving it.
        No stored Python script is executed.

        Args:
            workdir: destination directory, by default the input file's directory.

        Returns:
            A new study with the same cell statuses, measurements and diagnostics.

        Raises:
            ValueError: unsupported model, different inputs or different results.
                A mismatch message identifies the new archive for comparison.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X")
            >>> repeated = study.replay()
            >>> repeated.path != study.path, study.compare(repeated)["same_results"]
            (True, True)

        See also:
            [range](../reference/range.md) and [compare][xpplab.studies.GridStudy.compare].
        """
        from ._grid import restart

        return restart(self, workdir, replay=True)

    def resume(self, *, workdir=None, progress=None, cancelled=None, max_trials=None,
               checkpoint_every=20, workers=1):
        r"""Run unattempted cells from a trusted checkpoint in a new study.

        The engine binary, settings and versions must match. Only independent
        deterministic trials are eligible. Failed trials cannot be skipped.

        Args:
            workdir: destination directory, by default the input file's directory.
            progress: callback receiving a GridProgress after each new trial.
            cancelled: zero-argument predicate checked before each new trial.
            max_trials: pause after this many additional trials.
            checkpoint_every: number of new trials between atomic snapshots.
            workers: maximum independent C processes, from 1 to 8. The default is serial.

        Returns:
            A new study preserving every previously completed measurement.

        Raises:
            ValueError: ineligible source, changed inputs or incompatible checkpoint.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> part = run_grid("par k=0\nx'=k\ndone\n",
            ...                 ("k", 0, 1, 2), ("X", 0, 1, 2), "X", max_trials=2)
            >>> final = part.resume()
            >>> part.completed, final.completed, final.stop
            (2, 4, 'completed')

        See also:
            [range](../reference/range.md) and [run_grid][xpplab.studies.run_grid].
        """
        from ._grid import restart

        return restart(self, workdir, progress=progress, cancelled=cancelled,
                       max_trials=max_trials, checkpoint_every=checkpoint_every, workers=workers)

    def plot(self, ax=None):
        r"""Draw samples at their grid indices with a hatch for each missing status.

        Args:
            ax: Matplotlib axes to use, or create a new figure if omitted.

        Returns:
            The axes containing the map. Missing measurements are never interpolated.

        Examples:
            >>> from xpplab.studies import run_grid
            >>> study = run_grid("par k=0\nx'=k\ndone\n",
            ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X")
            >>> study.plot().get_ylabel()
            'X'

        See also:
            [range](../reference/range.md) and [read_grid][xpplab.studies.read_grid].
        """
        _check_grid_views(self)
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch

        if ax is None:
            _, ax = plt.subplots()
        data = np.ma.masked_invalid(self.values)
        if data.count():
            image = ax.imshow(data, origin="lower", aspect="auto", interpolation="none")
            ax.figure.colorbar(image, ax=ax, label=self.record["measure"])
        patches = []
        for state, hatch in [("unresolved", "//"), ("failed", "xx"), ("unrun", "..")]:
            rows, cols = np.where(self.status == state)
            if not len(rows):
                continue
            style = dict(facecolor="white", edgecolor="black", hatch=hatch)
            patches.append(Patch(label=state, **style))
            for row, col in zip(rows, cols):
                ax.add_patch(plt.Rectangle((col - .5, row - .5), 1, 1, **style))
        if patches:
            ax.legend(handles=patches, loc="lower left", bbox_to_anchor=(0, 1.02), ncol=len(patches))
        for axis, spec in zip((ax.xaxis, ax.yaxis), self.record["axes"]):
            coordinates = spec["values"]
            ticks = np.linspace(0, len(coordinates)-1, min(6, len(coordinates)), dtype=int)
            axis.set_ticks(ticks, [f"{coordinates[i]:.6g}" for i in ticks])
            axis.set_label_text(spec["name"])
        height, width = self.values.shape
        ax.set(xlim=(-.5, width-.5), ylim=(-.5, height-.5))
        ax.set_title(f'{self.record["variable"]} · {self.record["measure"]}', pad=40 if patches else 6)
        return ax


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field in study archive")
    return obj


def _number(value):
    try:
        return type(value) in (float, int) and math.isfinite(value)
    except OverflowError:
        return False


def _name(value):
    return isinstance(value, str) and value.strip() and "\x00" not in value


def _check_study_values(names, overrides, options=None):
    """Check flat inputs and, when available, the effective numerical controls."""
    from .model import METHODS, OPTIONS

    aliases = {"METHOD": "METH", "NJMP": "NOUT", "TOLER": "TOL", "ATOLER": "ATOL"}
    seen = set()
    for name, value in (overrides or {}).items():
        raw = name.strip().upper()
        key = aliases.get(raw, raw)
        if key not in OPTIONS:
            continue
        if raw in names:
            raise ValueError(
                f"Ambiguous study override {name!r}. The model and solver share this name. "
                "Declare the coefficient with par or the state with init and set the solver "
                "option on an @ line. Study axes always select model values."
            )
        if key in seen:
            raise ValueError(f"Specify solver option {key} only once, including aliases")
        seen.add(key)
        if key in ("NOUT", "MAXSTOR") and not (1 <= float(value) < 2**31 and float(value).is_integer()):
            raise ValueError(f"{name} must be a positive integer in the supported range")
        if options is None:
            continue
        if key == "METH":
            method = METHODS.get(value.lower()) if isinstance(value, str) else None
            applied = method is not None and method == METHODS.get(options.get(key))
        else:
            applied = float(value) == options.get(key)
        if not applied:
            raise ValueError(
                f"Requested solver option {name}={value!r} did not take effect. "
                "Check the method and set numerical controls on an @ line in the model."
            )


def _settings_valid(settings):
    for key in ("model", "backend", "engine"):
        if not _name(settings[key]):
            return False
    if type(settings["api"]) is not int or settings["api"] <= 0:
        return False
    if "engine_sha256" in settings and not re.fullmatch(r"[a-f0-9]{64}", settings["engine_sha256"]):
        return False
    if settings["parameter_set"] is not None and not _name(settings["parameter_set"]):
        return False
    for key in ("parameters", "initial_conditions", "options", "overrides"):
        if not isinstance(settings[key], dict):
            return False
        for name, value in settings[key].items():
            if not _name(name) or not (_number(value) or key in ("options", "overrides") and _name(value)):
                return False
        if len({name.strip().casefold() for name in settings[key]}) != len(settings[key]):
            return False
    names = {name.strip().upper() for key in ("parameters", "initial_conditions")
             for name in settings[key]}
    if "override_order" in settings:
        order, overrides = settings["override_order"], settings["overrides"]
        if (not isinstance(order, list) or not all(map(_name, order))
                or len(order) != len(overrides) or set(order) != set(overrides)):
            return False
        _check_study_values(names, overrides, settings["options"])
    if settings["backend"] == "c" and settings["api"] >= 36:
        # Even an empty checkpoint must retain both meanings of a shared
        # name. An older engine could not read the hidden solver option.
        from .model import OPTIONS
        for key in names.intersection(OPTIONS):
            value = settings["options"].get(key)
            if not (_name(value) if key == "METH" else _number(value)):
                return False
    return True


_TRIAL_CONTROLS = (("TOL", "toler"), ("ATOL", "atoler"), ("DTMIN", "dtmin"),
                   ("DTMAX", "dtmax"), ("TRANS", "trans"), ("POIVAR", "poincare_variable"),
                   ("POISGN", "poincare_sign"), ("POIPLN", "poincare_plane"))


def _trial_controls(snapshot, settings):
    """Match the numerical controls captured by C before each integration."""
    options = settings["options"]
    for key, field in _TRIAL_CONTROLS:
        if key not in options and settings["api"] < 36:
            # Older libraries could not expose a solver option behind a model name.
            continue
        value = snapshot.get(field)
        if (not _number(value) or value != options.get(key)
                or key in ("POIVAR", "POISGN") and type(value) is not int):
            raise ValueError(f"{key} differs from trial diagnostics")
    if snapshot["method"] == "cvode" and (settings["api"] >= 36 or "CVODEOLD" in options):
        old = options.get("CVODEOLD")
        rtol, atol = ("atoler", "toler") if old else ("toler", "atoler")
        if (old not in (0, 1)
                or snapshot.get("cvode_tolerance_mode") != ("historical" if old else "corrected")
                or not _number(snapshot.get("effective_rtol")) or not _number(snapshot.get("effective_atol"))
                or snapshot["effective_rtol"] != snapshot.get(rtol)
                or snapshot["effective_atol"] != snapshot.get(atol)):
            raise ValueError("CVODE tolerance routing differs from trial diagnostics")


def _successful_trial(snapshot, settings):
    """Check a modern one-trajectory run before accepting its measurement.

    The output clock may end on either side of the requested horizon.
    Early events and retained sections are legitimate outcomes. Require
    the engine's exact control settings, output type and sample evidence.
    """
    options = settings["options"]
    if (not isinstance(snapshot, dict) or snapshot.get("status") not in ("completed", "event", "section")
            or "message" not in snapshot or snapshot["message"] is not None
            or type(snapshot.get("samples")) is not int or snapshot["samples"] < 1
            or type(snapshot.get("event")) is not int
            or bool(snapshot["event"]) != (snapshot["status"] == "event")
            or type(snapshot.get("nout")) is not int or snapshot["nout"] < 1
            or type(snapshot.get("poincare_mode")) is not int
            or snapshot["status"] == "section" and not snapshot["poincare_mode"]
            or not _name(snapshot.get("method"))
            or not all(_number(snapshot.get(field)) for field in
                       ("start_time", "requested_end_time", "solver_time", "last_sample_time", "dt"))
            or snapshot["dt"] == 0):
        raise ValueError("Missing or unsuccessful grid trial diagnostics")
    coordinate = "iteration" if snapshot["method"] == "discrete" else "time"
    if snapshot.get("output_coordinate") != coordinate or snapshot["poincare_mode"] == 3:
        raise ValueError("Incompatible grid output coordinate")
    if (not all(_number(options.get(key)) for key in ("DT", "T0", "TOTAL", "NOUT", "POIMAP"))
            or snapshot["method"] != options.get("METH")
            or snapshot["dt"] != options["DT"] or snapshot["nout"] != options["NOUT"]
            or snapshot["start_time"] != options["T0"]
            or snapshot["poincare_mode"] != options["POIMAP"]
            or snapshot["requested_end_time"] != options["T0"] + (
                -options["TOTAL"] if options["DT"] < 0 else options["TOTAL"])):
        raise ValueError("Grid options differ from trial diagnostics")
    _trial_controls(snapshot, settings)
    if snapshot["status"] == "completed" and not snapshot["poincare_mode"]:
        # XPPAUT stores timestamps in binary32. A decimal endpoint can
        # round slightly beyond the solver's binary64 time.
        with np.errstate(over="ignore"):
            first, last, solver = [float(np.float32(snapshot[k])) for k in
                                   ("start_time", "last_sample_time", "solver_time")]
        if (not all(math.isfinite(x) for x in (first, last, solver))
                or not (first <= last <= solver if snapshot["dt"] > 0 else first >= last >= solver)):
            raise ValueError("Grid sample time is outside the integration interval")


def _check_grid_views(study):
    """Detect edited NumPy views before reporting a comparison or rendering."""
    checked = _checked_grid(study.record, study.path)
    if (not np.array_equal(study.status, checked.status)
            or not isinstance(study.values, np.ndarray) or study.values.dtype != checked.values.dtype
            or not np.array_equal(study.values.view(np.uint64), checked.values.view(np.uint64))):
        raise ValueError("The grid measurements or statuses were edited after opening the study")


def _checked_grid(record, path):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError("Unsupported grid study format")
    source = record["source_latin1"].encode("latin-1")
    if hashlib.sha256(source).hexdigest() != record["source_sha256"]:
        raise ValueError("Grid study model hash mismatch")
    # Canonical serialization also rejects non-finite numbers in legacy snapshots.
    digest = _digest(record)
    if (("stop" in record or "execution" in record or "engine_sha256" in record.get("settings", {}))
            and "record_sha256" not in record
            or record.get("record_sha256", digest) != digest):
        raise ValueError("Grid study record hash mismatch")
    x, y = record["axes"]
    for axis in (x, y):
        if (not _name(axis["name"]) or not isinstance(axis["values"], list)
                or not all(map(_number, axis["values"]))):
            raise ValueError("Invalid grid coordinates")
    width, height = len(x["values"]), len(y["values"])
    if min(width, height) < 2 or width * height > MAX_GRID_RUNS:
        raise ValueError("Invalid grid dimensions")
    if x["name"].strip().casefold() == y["name"].strip().casefold():
        raise ValueError("Repeated grid axis")
    values, diagnostics = record["values"], record["diagnostics"]
    n, total = len(values), width * height
    failure = record["failed_trial"]
    if (record["measure"] not in MEASURES or not _name(record["variable"])
            or not _name(record["xpplab"]) or not _name(record["numpy"])
            or not _number(record["transient"]) or record["transient"] < 0
            or not _settings_valid(record["settings"]) or not isinstance(diagnostics, list)
            or n > total or len(diagnostics) != n):
        raise ValueError("Inconsistent grid study")
    if not isinstance(values, list) or any(v is not None and not _number(v) for v in values):
        raise ValueError("Invalid grid values")
    # The earlier /1 writer stored no engine digest or execution ledger
    # and allowed missing snapshots. Do not silently downgrade newer files.
    modern = "engine_sha256" in record["settings"] or "execution" in record
    if modern:
        settings = record["settings"]
        known = set(settings["parameters"]) | set(settings["initial_conditions"])
        if (settings["backend"] != "c" or "engine_sha256" not in settings
                or any(axis["name"] not in known for axis in (x, y))):
            raise ValueError("Incomplete grid engine or axis settings")
    for value, snapshot in zip(values, diagnostics):
        if modern:
            _successful_trial(snapshot, record["settings"])
            # Three upward crossings require at least three disjoint
            # below-to-above sample pairs, even before a transient cut.
            if value is not None and (
                    record["measure"] == "period" and (value <= 0 or snapshot["samples"] < 6)
                    or record["measure"] == "peak_to_peak" and value < 0):
                raise ValueError("Grid measurement is inconsistent with its sample evidence")
        elif snapshot is not None and (
                not isinstance(snapshot, dict)
                or snapshot.get("status", "completed") not in ("completed", "event", "section")
                or snapshot.get("message") is not None
                or "samples" in snapshot and (type(snapshot["samples"]) is not int or snapshot["samples"] < 1)
                or any(not _number(snapshot[key])
                       for key in ("solver_time", "last_sample_time", "requested_end_time") if key in snapshot)):
            raise ValueError("Grid contains unsuccessful trials among completed measurements")
    stop = record.get("stop", "failed" if failure is not None else "completed")
    if (stop not in ("completed", "failed", "cancelled", "budget", "checkpoint")
            or (stop == "failed") != (failure is not None)
            or (stop == "completed") != (n == total)):
        raise ValueError("Inconsistent grid termination")
    if failure is not None:
        coords = {x["name"]: x["values"][n % width], y["name"]: y["values"][n // width]}
        if (type(failure["index"]) is not int or failure["index"] != n + 1
                or failure["values"] != coords or not all(map(_number, failure["values"].values()))
                or not _name(failure["message"])
                or failure.get("diagnostics") is not None and not isinstance(failure["diagnostics"], dict)):
            raise ValueError("Failed trial does not follow the completed grid prefix")
    if "execution" in record:
        execution = record["execution"]
        workers, restored, submitted, accepted = (
            execution[key] for key in ("workers", "restored", "submitted", "accepted"))
        if (any(type(item) is not int for item in (workers, restored, submitted, accepted))
                or not 1 <= workers <= MAX_GRID_WORKERS or not 0 <= restored <= n
                or accepted != n - restored + int(failure is not None)
                or not accepted <= submitted <= total - restored or submitted - accepted > workers
                or stop in ("completed", "budget") and submitted != accepted):
            raise ValueError("Inconsistent grid execution counts")
    grid = np.full((height, width), np.nan)
    grid.flat[:n] = values
    status = np.full(grid.shape, "unrun", dtype="U10")
    status.flat[:n] = "unresolved"
    status[np.isfinite(grid)] = "measured"
    if failure is not None:
        status.flat[n] = "failed"
    return GridStudy(grid, status, record, path)


@dataclass(frozen=True)
class CellComparison:
    r"""A row-major snapshot of two compatible experiment archives.

    Columns give one-based indices, physical coordinates, both statuses,
    both values or labels, the relation, and the signed grid difference.
    The summary also compares the inputs, software and execution evidence.

    Examples:
        >>> from xpplab.studies import run_grid, compare_cells
        >>> part = run_grid("par k=0\nx'=k\ndone\n", ("k", 0, 1, 2),
        ...                 ("X", 0, 1, 2), "X", max_trials=1)
        >>> delta = compare_cells(part, part)
        >>> delta.rows[0][-2], delta.rows[1][-2]
        ('same', 'no_pair')

    See also:
        [study](../reference/study.md) and [compare_cells][xpplab.studies.compare_cells].
    """

    columns: tuple[str, ...]
    rows: tuple[tuple, ...]
    summary: dict
    fingerprints: tuple[str, str]

    def to_csv(self, path=None):
        r"""Write every comparison, leaving unavailable quantities empty.

        Args:
            path: new file path, or None to return the same CSV as text.
                Existing files are protected.

        Returns:
            The output path or the CSV text.

        Examples:
            >>> from xpplab.studies import run_grid, compare_cells
            >>> part = run_grid("par k=0\nx'=k\ndone\n", ("k", 0, 1, 2),
            ...                 ("X", 0, 1, 2), "X", max_trials=1)
            >>> len(compare_cells(part, part).to_csv().splitlines())
            5

        See also:
            [study](../reference/study.md) and [compare_cells][xpplab.studies.compare_cells].
        """
        import csv
        import io

        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(self.columns)
        for row in self.rows:
            writer.writerow(format(value, ".17g") if isinstance(value, float) else value
                            for value in row)
        text = stream.getvalue()
        if path is None:
            return text
        path = Path(path)
        with path.open("x", encoding="utf-8", newline="") as output:
            output.write(text)
        return path


def compare_cells(first, second):
    r"""Compare two verified grids or two equilibrium basin studies cell by cell.

    A pair with the same missing outcome is marked no_pair. Different
    statuses are reported even when there is no measurement to subtract.
    Basin label numbers are comparable only for identical ordered targets.
    This operation never loads the model or executes either study.

    Args:
        first: GridStudy or BasinStudy to use as the reference A.
        second: another study B of the same kind at the very same coordinates.

    Returns:
        A [CellComparison][xpplab.studies.CellComparison] with the summary
        and every trial. Only measured grid pairs have a numeric B minus A.
        Floating values are compared bit by bit, including signed zeros.

    Raises:
        ValueError: incompatible studies, altered evidence or a difference
            outside the finite binary64 range.

    Examples:
        >>> from xpplab.studies import run_grid, compare_cells
        >>> a = run_grid("par k=0\nx'=k\ndone\n", ("k", 0, 1, 2),
        ...              ("X", 0, 1, 2), "X", max_trials=1)
        >>> result = compare_cells(a, a.resume())
        >>> result.summary["changed_status"]
        3
        >>> result.rows[-1][-2]
        'status_changed'

    See also:
        [study](../reference/study.md) and [GridStudy.compare][xpplab.studies.GridStudy.compare].
    """
    from .basins import BasinStudy

    basin = isinstance(first, BasinStudy) and isinstance(second, BasinStudy)
    if not (basin or isinstance(first, GridStudy) and isinstance(second, GridStudy)):
        raise ValueError("Compare two GridStudy objects or two BasinStudy objects")
    summary = first.compare(second)
    x, y = first.record["axes"]
    value = "label" if basin else f"{first.record['measure']}({first.record['variable']})"
    columns = ("row", "column", f"x({x['name']})", f"y({y['name']})",
               "status_a", "status_b", f"{value}_a", f"{value}_b", "relation", "b_minus_a")

    def get(study, cell):
        if basin:
            return int(study.labels[cell]) if study.status[cell] == "consistent" else None
        return float(study.values[cell]) if study.status[cell] == "measured" else None

    rows = []
    for r, c in np.ndindex(first.status.shape):
        cell = (r, c)
        status_a, status_b = first.status[cell], second.status[cell]
        a, b = get(first, cell), get(second, cell)
        difference = None
        if status_a != status_b:
            relation = "status_changed"
        elif a is None:
            relation = "no_pair"
        elif basin and not summary["same_targets"]:
            relation = "different_targets"
        elif basin:
            relation = "same" if a == b else "label_changed"
        else:
            relation = "same" if a.hex() == b.hex() else "value_changed"
            difference = b-a
        rows.append((r+1, c+1, x["values"][c], y["values"][r], status_a, status_b,
                     a, b, relation, difference))
    return CellComparison(columns, tuple(rows), summary, (first.fingerprint, second.fingerprint))


def read_grid(path):
    r"""Reconstruct the full grid without loading a model or executing saved code.

    Args:
        path: JSON study saved by run_grid or the sweep_grid MCP tool.

    Returns:
        A GridStudy with the stored measurements and individual cell statuses.

    Raises:
        ValueError: malformed, unsupported or inconsistent archive.
        OSError: the file cannot be read.

    Examples:
        >>> from xpplab.studies import read_grid, run_grid
        >>> part = run_grid("par k=0\nx'=k\ndone\n", ("k", 0, 1, 2), ("X", 0, 1, 2),
        ...                 "X", cancelled=lambda: True)
        >>> reopened = read_grid(part.path)
        >>> reopened.stop, reopened.values.shape
        ('cancelled', (2, 2))

    See also:
        [range](../reference/range.md) and [run_grid][xpplab.studies.run_grid].
    """
    path = Path(path).resolve()
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        return _checked_grid(record, path)
    except (AttributeError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Malformed grid study") from error


def run_grid(model, x, y, variable, *, measure="max", transient=0., values=None,
             parameter_set=None, workdir=None, progress=None, cancelled=None,
             max_trials=None, checkpoint_every=20, workers=1):
    r"""Run a bounded study and write a CSV and JSON archive without an MCP server.

    Args:
        model: path, example name or literal model source.
        x: (name, start, stop, count) for a parameter or initial value, across rows.
        y: distinct parameter or initial value in the same form, down columns.
        variable: state or auxiliary output to measure.
        measure: min, max, peak_to_peak, period or final.
        transient: elapsed time to exclude from the start of each stored trajectory.
        values: overrides applied before setting the two coordinates.
            For a shared name, use separate par or init and @ lines in the
            source. Both axes always select model parameters or states.
        parameter_set: optional named set applied before the overrides.
        workdir: output directory, by default the session's xpplab-out folder.
        progress: callback receiving one GridProgress per attempt in row order.
        cancelled: zero-argument predicate checked before each trial.
        max_trials: pause after this many trials. Omit to attempt all cells.
        checkpoint_every: completed trials between atomic snapshots, from 1 to 400.
        workers: maximum C processes, from 1 to 8. Parallel trials require
            independent deterministic models. In a script, call from an
            if __name__ == "__main__" guard to support process spawning.

    Returns:
        A GridStudy. Its path points to the JSON file. A failed trial stops the
        study. A callback exception leaves the latest completed prefix on disk.

    Raises:
        ToolError: invalid input, fewer than two coordinates on either axis
            or more than 400 trials in total.

    Examples:
        >>> from xpplab.studies import run_grid
        >>> events = []
        >>> study = run_grid("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n",
        ...                  ("k", 0, 1, 2), ("X", 0, 1, 2), "X", measure="final",
        ...                  progress=events.append, cancelled=lambda: len(events) == 3)
        >>> study.stop, study.completed
        ('cancelled', 3)
        >>> study.resume().values.tolist()
        [[0.0, 1.0], [1.0, 2.0]]

    See also:
        [range](../reference/range.md) and [read_grid][xpplab.studies.read_grid].
    """
    from .mcp.session import Session

    a, start, stop, columns = x
    b, start2, stop2, rows = y
    session = Session(workdir=workdir)
    try:
        result = session.sweep_grid(str(model), a, start, stop, b, start2, stop2, variable,
                                    steps=columns, steps2=rows, measure=measure, transient=transient,
                                    values=values, parameter_set=parameter_set, progress=progress,
                                    cancelled=cancelled, max_trials=max_trials,
                                    checkpoint_every=checkpoint_every, workers=workers)
        return read_grid(result["study"])
    finally:
        session.close()

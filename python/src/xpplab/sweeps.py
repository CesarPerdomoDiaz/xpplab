"""Ordered one-parameter Range archives, including state-dependent return paths."""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
from io import StringIO
import json
import math
from pathlib import Path

import numpy as np

from .studies import (MAX_GRID_RUNS, MEASURES, _digest, _name, _number, _scalar,
                      _settings_valid, _successful_trial, _unique_fields)

_FORMAT = "xpplab.sweep-path/1"


def _coordinates(at, round_trip, continue_runs):
    if type(round_trip) is not bool or type(continue_runs) is not bool:
        raise ValueError("round_trip and continue_runs must be booleans")
    if (not isinstance(at, (list, tuple, np.ndarray)) or isinstance(at, np.ndarray) and at.ndim != 1
            or not 1 <= len(at) <= MAX_GRID_RUNS or not all(_number(_scalar(x)) for x in at)):
        raise ValueError("Provide 1 to 400 finite parameter values in order")
    path = [float(x) for x in at]
    if round_trip:
        if len(path) < 2 or not (all(x < y for x, y in zip(path, path[1:]))
                                 or all(x > y for x, y in zip(path, path[1:]))):
            raise ValueError("A round trip needs at least two strictly increasing or decreasing values")
        path.extend(path[-2::-1])
    if len(path) > MAX_GRID_RUNS:
        raise ValueError("A sweep path including the return leg may have at most 400 trials")
    return path


def _check_times(d, settings):
    """Stop before passing a short or overshot endpoint to a later trial."""
    _successful_trial(d, settings)
    options = settings["options"]
    start, target, solver = (d[k] for k in ("start_time", "requested_end_time", "solver_time"))
    h = abs(d["dt"])
    span = abs(target - start)
    # Allow accumulation of roundoff in XPPAUT's binary64 time increments.
    # A missing or extra step must never fit inside that allowance.
    steps = span / h
    # MAXSTOR is the initial allocation. XPPAUT's stor_full can double
    # it during integration. The step count still bounds stored samples.
    capacity = options["MAXSTOR"]
    if (not math.isfinite(steps) or not _number(capacity)
            or not 1 <= capacity < 2**31 or int(capacity) != capacity):
        raise ValueError("Invalid clock or output capacity in sweep diagnostics")
    allowance = 4 * np.finfo(float).eps * (1 + steps) * (abs(start) + span)
    with np.errstate(over="ignore"):
        initial, end, stored = [float(np.float32(x)) for x in (start, target, solver)]
    if (d["status"] != "completed" or d["poincare_mode"] or d.get("history_required") is not False
            or d["samples"] > min(2**31 - 1, 1 + round(steps) // d["nout"])
            or abs(solver - target) > allowance or abs(solver - target) >= .5 * h
            or initial == end or stored != end or d["last_sample_time"] != stored):
        raise ValueError(f"Sweep needs the requested endpoint {target:g} in the solver and stored "
                         f"output, got {solver:g} and {d['last_sample_time']:g}. Check DT, TOTAL and NOUT.")


def _check(record):
    if not isinstance(record, dict) or record.get("format") != _FORMAT:
        raise ValueError("Unsupported sweep path format")
    source = record["source_latin1"].encode("latin-1")
    if (not source or b"\0" in source or hashlib.sha256(source).hexdigest() != record["source_sha256"]
            or _digest(record) != record["record_sha256"]):
        raise ValueError("Sweep model or record hash mismatch")
    axis, = record["axes"]
    path = axis["values"]
    trip, carried = record["round_trip"], record["continue_runs"]
    outbound = path[:len(path)//2 + 1] if trip else path
    if (_coordinates(outbound, trip, carried) != path or not all(map(_number, path))
            or not _name(axis["name"]) or not _name(record["variable"]) or record["measure"] not in MEASURES
            or not _number(record["transient"]) or record["transient"] < 0):
        raise ValueError("Invalid ordered sweep coordinates or measurement")
    settings = record["settings"]
    if (not _settings_valid(settings) or "engine_sha256" not in settings
            or settings["backend"] != "c" or axis["name"] not in settings["parameters"]
            or not _name(record["xpplab"]) or not _name(record["numpy"])):
        raise ValueError("Invalid sweep settings")
    options = settings["options"]
    if (options["POIMAP"] or options["DELAY"] or options["METH"] == "volterra"
            or not _number(options["TOTAL"]) or options["TOTAL"] <= 0
            or not _number(options["DT"]) or not options["DT"] or not _number(options["T0"])
            or not _number(options["NOUT"]) or options["NOUT"] < 1 or int(options["NOUT"]) != options["NOUT"]):
        raise ValueError("Use ordinary positive-duration deterministic ODE or map trials without memory")
    rows, stop, failure = record["trials"], record["stop"], record["failed_trial"]
    n, total = len(rows), len(path)
    restored, verified = record["restored"], record["verified"]
    if (not isinstance(rows, list) or type(restored) is not int or type(verified) is not int
            or not 0 <= verified <= restored <= n <= total
            or verified < restored and (n != restored or stop != "cancelled")
            or stop not in ("checkpoint", "budget", "cancelled", "completed", "failed")
            or (stop == "completed") != (n == total) or (stop == "failed") != (failure is not None)):
        raise ValueError("Inconsistent sweep completion counts")
    initial = settings["initial_conditions"]
    for i, row in enumerate(rows):
        if (set(row) != {"coordinate", "value", "initial", "end", "diagnostics"}
                or not _number(row["coordinate"]) or row["coordinate"] != path[i]):
            raise ValueError("Invalid sweep trial fields")
        _check_times(row["diagnostics"], settings)
        end, value = row["end"], row["value"]
        if (row["initial"] != initial or not all(map(_number, row["initial"].values()))
                or end.keys() != initial.keys() or not all(map(_number, end.values()))):
            raise ValueError("The archived sweep states do not follow the requested path")
        measure = record["measure"]
        if not (measure == "period" and value is None) and (
                not _number(value) or measure == "period" and value <= 0
                or measure == "peak_to_peak" and value < 0):
            raise ValueError("Invalid accepted sweep measurement")
        if (record["measure"] == "final" and record["variable"] in end
                and value != float(np.float32(end[record["variable"]]))):
            raise ValueError("Final sample differs from the solver endpoint")
        if carried:
            initial = end
    if failure is not None and (
            type(failure["index"]) is not int or failure["index"] != n + 1
            or set(failure) != {"index", "values", "message", "diagnostics"}
            or failure["values"] != {axis["name"]: path[n]}
            or not all(map(_number, failure["values"].values())) or not _name(failure["message"])
            or failure["diagnostics"] is not None and not isinstance(failure["diagnostics"], dict)):
        raise ValueError("The failed trial must immediately follow the accepted prefix")


@dataclass(frozen=True)
class SweepProgress:
    r"""One attempted or reverified visit. The trial index starts at one.

    A verifying event refers to a trial already present in the archive.
    The destination file is first published after verification succeeds.

    Examples:
        >>> from xpplab.sweeps import run_sweep
        >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
        ...               continue_runs=True, round_trip=True, max_trials=1)
        >>> events = []
        >>> _ = s.resume(progress=events.append)
        >>> [(e.index, e.leg, e.verifying) for e in events]
        [(1, 'outbound', True), (2, 'outbound', False), (3, 'return', False)]

    See also:
        [Range](../reference/range.md).
    """
    index: int
    total: int
    coordinate: float
    leg: str
    verifying: bool
    status: str
    value: float | None
    path: Path


@dataclass(frozen=True)
class SweepStudy:
    r"""An ordered experiment with failed, unresolved and unrun visits.

    Use run_sweep or read_sweep to create one. Each numerical property
    returns a new array. The record retains the complete input, all
    accepted full-precision states, solver diagnostics and termination.

    Examples:
        >>> from xpplab.sweeps import run_sweep
        >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
        ...               continue_runs=True, round_trip=True)
        >>> list(zip(s.legs, s.values.tolist()))
        [('outbound', 0.0), ('outbound', 1.0), ('return', 1.0)]

    See also:
        [Range](../reference/range.md) and [read_sweep][xpplab.sweeps.read_sweep].
    """
    record: dict
    path: Path

    @property
    def fingerprint(self):
        r"""SHA-256 of the canonical study record.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> len(s.fingerprint)
            64

        See also:
            [Range](../reference/range.md).
        """
        return self.record["record_sha256"]

    @property
    def stop(self):
        r"""Reason the study stopped, including a budget, checkpoint, cancellation or failure.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.stop
            'budget'

        See also:
            [Range](../reference/range.md).
        """
        return self.record["stop"]

    @property
    def complete(self):
        r"""Whether every visit ran, including visits with an unresolved period.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.complete
            False

        See also:
            [Range](../reference/range.md).
        """
        return self.stop == "completed"

    @property
    def completed(self):
        r"""Number of accepted visits, including any unresolved measurements.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.completed
            1

        See also:
            [Range](../reference/range.md).
        """
        return len(self.record["trials"])

    @property
    def coordinates(self):
        r"""All requested parameter values in visit order, including repeated coordinates.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> s.coordinates.tolist()
            [0.0, 1.0, 0.0]

        See also:
            [Range](../reference/range.md).
        """
        return np.array(self.record["axes"][0]["values"], dtype=float)

    @property
    def values(self):
        r"""One observation per visit. Use status to interpret each NaN.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.values.tolist()
            [0.0, nan, nan]

        See also:
            [Range](../reference/range.md).
        """
        values = np.full(len(self.coordinates), np.nan)
        values[:self.completed] = [row["value"] for row in self.record["trials"]]
        return values

    @property
    def status(self):
        r"""Measurement, unresolved period, failed trial or unrun status per visit.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.status.tolist()
            ['measured', 'unrun', 'unrun']

        See also:
            [Range](../reference/range.md).
        """
        status = np.full(len(self.coordinates), "unrun", dtype="U10")
        status[:self.completed] = "unresolved"
        status[np.isfinite(self.values)] = "measured"
        if self.stop == "failed":
            status[self.completed] = "failed"
        return status

    @property
    def counts(self):
        r"""Number of visits in each status across the whole requested path.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.counts['unrun']
            2

        See also:
            [Range](../reference/range.md).
        """
        status = self.status
        return {key: int((status == key).sum()) for key in ("measured", "unresolved", "failed", "unrun")}

    @property
    def legs(self):
        r"""Outbound or return label per visit. The turnaround belongs to the outbound leg.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> s.legs
            ('outbound', 'outbound', 'return')

        See also:
            [Range](../reference/range.md).
        """
        n = len(self.coordinates)
        back = n // 2 if self.record["round_trip"] else 0
        return ("outbound",) * (n - back) + ("return",) * back

    @property
    def return_gaps(self):
        r"""Return minus outbound at each repeated coordinate, in outbound order.

        The shared turnaround has no pair. NaN records an unavailable
        comparison. These differences describe finite runs and may reflect
        slow relaxation even in a system with a unique attracting equilibrium.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> s.return_gaps.tolist()
            [1.0]

        See also:
            [Range](../reference/range.md).
        """
        _check(self.record)
        if not self.record["round_trip"]:
            raise ValueError("Return gaps require a round trip")
        values = self.values
        half = len(values) // 2
        return values[:half:-1] - values[:half]

    def compare(self, other):
        r"""Compare corresponding visits in two ordered paths.

        Args:
            other: Another sweep or its JSON file. The ordered coordinates,
                variable and measure must agree.

        Returns:
            Agreement of all accepted trials and any failure, plus changes
            in inputs, software, visit statuses and comparable measurements.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.compare(s.resume())['measured_pairs']
            1

        See also:
            [Range](../reference/range.md).
        """
        if not isinstance(other, SweepStudy):
            other = read_sweep(other)
        a, b = self.record, other.record
        _check(a)
        _check(b)
        if any(a[key] != b[key] for key in ("axes", "round_trip", "variable", "measure")):
            raise ValueError("Compare the same ordered sweep path, variable and measure")
        software = ("api", "engine", "engine_sha256")
        changed = [key for key in software if a["settings"][key] != b["settings"][key]]
        changed.extend(key for key in ("xpplab", "numpy") if a[key] != b[key])
        settings = [key for key in ("parameters", "initial_conditions", "options", "parameter_set", "overrides")
                    if a["settings"][key] != b["settings"][key]]
        settings.extend(key for key in ("continue_runs", "transient") if a[key] != b[key])
        x, y = self.values, other.values
        pairs = np.isfinite(x) & np.isfinite(y)

        def outcomes(record):
            return _digest({key: record[key] for key in ("trials", "failed_trial", "stop")})

        return dict(same_source=a["source_sha256"] == b["source_sha256"],
                    same_results=outcomes(a) == outcomes(b),
                    changed_settings=settings, changed_software=changed,
                    changed_statuses=int((self.status != other.status).sum()),
                    measured_pairs=int(pairs.sum()),
                    max_abs_difference=float(abs(x[pairs] - y[pairs]).max()) if pairs.any() else None)

    def to_csv(self, path=None):
        r"""Export the ordered visits with full-precision states and timing evidence.

        Args:
            path: optional path for a new UTF-8 file. Existing files are protected.

        Returns:
            CSV text if the path is omitted, otherwise the new file path.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> len(s.to_csv().splitlines())
            4

        See also:
            [Range](../reference/range.md) and [export](../reference/export.md).
        """
        _check(self.record)
        text = StringIO()
        out = csv.writer(text, lineterminator="\n")
        record = self.record
        states = list(record["settings"]["initial_conditions"])
        clocks = ("requested_end_time", "solver_time", "last_sample_time", "samples")
        out.writerow(["trial", "leg", "parameter_" + record["axes"][0]["name"], "status",
                      record["measure"] + "_" + record["variable"], "return_minus_outbound",
                      *clocks, *("initial_" + k for k in states), *("end_" + k for k in states)])
        gap = self.return_gaps if record["round_trip"] else None
        path_values = self.coordinates
        for i, (x, leg, status) in enumerate(zip(path_values, self.legs, self.status)):
            row = (record["trials"][i] if i < self.completed else
                   record["failed_trial"] if status == "failed" else {})
            snap = row.get("diagnostics") or {}
            delta = gap[len(path_values) - i - 1] if leg == "return" else None
            out.writerow([i + 1, leg, x, status, row.get("value"),
                          delta if delta is not None and math.isfinite(delta) else None,
                          *(snap.get(k) if _number(snap.get(k)) else None for k in clocks),
                          *(row.get(group, {}).get(k) for group in ("initial", "end") for k in states)])
        if path is None:
            return text.getvalue()
        with Path(path).open("x", encoding="utf-8", newline="") as stream:
            stream.write(text.getvalue())
        return Path(path)

    def resume(self, *, workdir=None, max_trials=None, checkpoint_every=20, progress=None, cancelled=None):
        r"""Verify every earlier visit, then extend a trusted paused study in a new file.

        Args:
            workdir: destination, by default beside the archived study.
            max_trials: pause after this many additional visits.
            checkpoint_every: new completed visits between atomic snapshots.
            progress: SweepProgress callback including the verification phase.
            cancelled: predicate checked before each integration.

        Returns:
            A separate study. Verification requires identical model, software,
            solver settings, measured outcomes and full-precision state history.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True, max_trials=1)
            >>> s.resume(max_trials=1).completed
            2

        See also:
            [Range](../reference/range.md).
        """
        from ._sweep import restart
        return restart(self, workdir, max_trials=max_trials, checkpoint_every=checkpoint_every,
                       progress=progress, cancelled=cancelled)

    def replay(self, *, workdir=None):
        r"""Run the trusted experiment again and require exact result agreement.

        Args:
            workdir: output directory, by default beside the archived study.

        Returns:
            The repeated study, including the same stop reason. Use compare
            to check for differences in software and engine digests.

        Examples:
            >>> from xpplab.sweeps import run_sweep
            >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
            ...               continue_runs=True, round_trip=True)
            >>> s.compare(s.replay())['same_results']
            True

        See also:
            [Range](../reference/range.md).
        """
        from ._sweep import restart
        return restart(self, workdir, replay=True)


def read_sweep(path):
    r"""Verify an archive and its state chain without loading the model.

    Args:
        path: local JSON study file.

    Returns:
        The checked SweepStudy. Only replay and resume execute a saved model.

    Examples:
        >>> from xpplab.sweeps import run_sweep
        >>> s = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n", "k", [0, 1], "X",
        ...               continue_runs=True, round_trip=True)
        >>> from xpplab.sweeps import read_sweep
        >>> read_sweep(s.path).fingerprint == s.fingerprint
        True

    See also:
        [Range](../reference/range.md).
    """
    path = Path(path).resolve()
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        _check(record)
        return SweepStudy(record, path)
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Malformed sweep path") from error


def run_sweep(model, parameter, at, variable, *, measure="final", continue_runs=False,
              round_trip=False, transient=0., values=None, parameter_set=None, workdir=None,
              max_trials=None, checkpoint_every=20, progress=None, cancelled=None):
    r"""Run a trusted deterministic one-parameter path and archive every visit.

    Args:
        model: path, example name or literal model source.
        parameter: parameter to set before every integration.
        at: ordered parameter coordinates. Repeated visits remain distinct.
        variable: state or auxiliary column.
        measure: final, min, max, peak_to_peak or period.
        continue_runs: carry each full precision end state to the next trial.
            Otherwise use the same initial conditions for every trial.
            Each trial resets the clock to T0.
        round_trip: append the reversed coordinates, omitting the shared
            turnaround. The supplied leg must then be strictly monotone.
        transient: elapsed time to exclude from the stored data.
        values: model overrides, including numerical options. For a shared
            name, use separate par or init and @ lines in the source.
            The path coordinate always sets the model parameter.
        parameter_set: apply a named model set before overrides.
        workdir: directory for the study archive and CSV.
        max_trials: pause after this many new attempts.
        checkpoint_every: completed trials between atomic snapshots.
        progress: callback receiving a SweepProgress after each trial.
        cancelled: zero-argument predicate checked before each trial.

    Returns:
        A SweepStudy for at most 400 visits. A missing period is unresolved.
        An integration failure or a mismatched endpoint stops the study.

    Examples:
        >>> from xpplab.sweeps import run_sweep
        >>> result = run_sweep("par k=0\nx'=k\n@ total=1,dt=.125\ndone\n",
        ...                    "k", [0, 1, 2], "X", round_trip=True, continue_runs=True)
        >>> result.values.tolist()
        [0.0, 1.0, 3.0, 4.0, 4.0]
        >>> result.return_gaps.tolist()
        [4.0, 3.0]

    See also:
        [Range](../reference/range.md) and [read_sweep][xpplab.sweeps.read_sweep].
    """
    from .mcp.session import Session

    session = Session(workdir=workdir)
    try:
        result = session.sweep_path(str(model), parameter, at, variable, measure=measure,
                                    continue_runs=continue_runs, round_trip=round_trip,
                                    transient=transient, values=values, parameter_set=parameter_set,
                                    max_trials=max_trials, checkpoint_every=checkpoint_every,
                                    progress=progress, cancelled=cancelled)
        return read_sweep(result["study"])
    finally:
        session.close()

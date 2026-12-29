"""Restartable bounded parameter estimation with independent training and validation records."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
from uuid import uuid4

import numpy as np

from . import _calibration as data
from .identification import _fit
from .studies import MAX_GRID_RUNS, _digest, _save_grid, _scalar, _unique_fields


@dataclass(frozen=True)
class CalibrationProgress:
    r"""One optimizer start saved to disk. Indices start at one and include prior batches.

    Success means SciPy reported convergence. The selected fit and its
    validation and uncertainty assessment are published after all starts.

    Examples:
        >>> from xpplab.calibration import CalibrationProgress
        >>> from pathlib import Path
        >>> event = CalibrationProgress(1, 3, False, None, Path("trial.json"))
        >>> event.index, event.success, event.cost
        (1, False, None)

    See also:
        [Calibration checkpoints](analysis.md#calibration-checkpoints).
    """
    index: int
    total: int
    success: bool
    cost: float | None
    path: Path


@dataclass(frozen=True)
class CalibrationStudy:
    r"""A saved multistart calibration with an explicit outcome per attempted start.

    Read the original bytes from `record["source_latin1"].encode("latin-1")`.
    The recipe fixes measurement, column and start order. Counts distinguish
    converged, failed and unrun starts. Completion never implies uniqueness.

    Examples:
        >>> from pathlib import Path
        >>> from xpplab.calibration import run_calibration
        >>> from xpplab.identification import Observation
        >>> path = Path("trial.ode")
        >>> _ = path.write_text("x'=a*a\npar a=1\n@ total=1,dt=.125\ndone\n")
        >>> s = run_calibration(path, [Observation([1], {"x": [1]})], bounds={"a": (-2, 2)},
        ...                     starts=[{"a": -1}, {"a": 1}], max_starts=1)
        >>> s.counts, s.stop
        ({'converged': 1, 'failed': 0, 'unrun': 1}, 'budget')

    See also:
        [Calibration checkpoints](analysis.md#calibration-checkpoints).
    """
    path: Path
    record: dict
    counts: dict
    stop: str
    fingerprint: str

    def _check(self):
        if (self.fingerprint != self.record["record_sha256"] or self.stop != self.record["stop"]
                or self.counts != data.validate(self.record)
                or any(type(value) is not int for value in self.counts.values())):
            raise ValueError("The calibration study has changed since it was read")

    @property
    def estimate(self):
        r"""A detached Estimate after final assessment, or None for a paused or failed fit.

        Examples:
            >>> from pathlib import Path
            >>> from xpplab.calibration import run_calibration
            >>> from xpplab.identification import Observation
            >>> p = Path("linear.ode")
            >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
            >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
            ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}])
            >>> s.estimate.parameters
            {'a': 1.0}

        See also:
            [Estimate][xpplab.identification.Estimate].
        """
        self._check()
        return data.estimate(self.record)

    def compare(self, other):
        r"""Compare sources, ordered inputs, software and outcomes without loading the engine.

        Args:
            other: Another calibration study or its JSON file.

        Returns:
            A JSON-ready report. Numerical agreement includes predictions,
            signed standardized validation errors, the weighted training
            Jacobian and uncertainty diagnostics. The validation comparison
            is None unless both studies have assessed held-out records.

        Examples:
            >>> from pathlib import Path
            >>> from xpplab.calibration import run_calibration
            >>> from xpplab.identification import Observation
            >>> p = Path("linear.ode")
            >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
            >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
            ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}])
            >>> s.compare(s.path)["same_results"]
            True

        See also:
            [Calibration checkpoints](analysis.md#calibration-checkpoints).
        """
        self._check()
        if not isinstance(other, CalibrationStudy):
            other = read_calibration(other)
        other._check()
        a, b = self.record, other.record
        changed = [key for key in ("xpplab", "numpy", "scipy") if a[key] != b[key]]
        changed.extend(key for key in ("backend", "engine", "api", "engine_sha256")
                       if a["settings"][key] != b["settings"][key])

        def outcomes(record):
            keys = ("attempts", "active_masks", "residual_sha256", "result", "failure", "stop")
            return _digest({key: record[key] for key in keys})

        first, rms_a = data.validation(a)
        second, rms_b = data.validation(b)
        return dict(same_source=a["source_sha256"] == b["source_sha256"],
                    same_inputs=_inputs(a) == _inputs(b), changed_software=changed,
                    same_results=outcomes(a) == outcomes(b) and first == second,
                    same_validation_residuals=None if None in (first, second) else first == second,
                    validation_standardized_rms=[rms_a, rms_b],
                    stop=[self.stop, other.stop], coverage=[dict(self.counts), dict(other.counts)])

    def _restart(self, workdir, *, replay=False, **controls):
        self._check()
        saved = read_calibration(self.path)
        if saved.fingerprint != self.fingerprint:
            raise ValueError("The calibration file changed since it was opened")
        if not replay and saved.stop not in data.PAUSED:
            raise ValueError("Only a paused or interrupted calibration can resume")
        record = saved.record
        return _run(record["source_latin1"].encode("latin-1"), record["settings"]["model"],
                    record["recipe"], self.path.parent if workdir is None else workdir,
                    previous=saved, replay=replay, **controls)

    def resume(self, *, workdir=None, max_starts=None, progress=None, cancelled=None):
        r"""Continue a trusted fit in a new file without repeating completed starts.

        Args:
            workdir: Destination directory, by default beside the archived study.
            max_starts: Pause after this many additional optimizer starts.
            progress: Receive a CalibrationProgress after each new saved attempt.
            cancelled: Predicate checked before each new optimizer start.

        Returns:
            A new study. An interrupted start begins again from its original guess.
            The same model, settings, engine and software versions are required.

        Examples:
            >>> from pathlib import Path
            >>> from xpplab.calibration import run_calibration
            >>> from xpplab.identification import Observation
            >>> p = Path("linear.ode")
            >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
            >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
            ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}, {"a": .5}], max_starts=1)
            >>> s.estimate is None, s.resume().record["restored"]
            (True, 1)

        See also:
            [Calibration checkpoints](analysis.md#calibration-checkpoints).
        """
        return self._restart(workdir, max_starts=max_starts, progress=progress, cancelled=cancelled)

    def replay(self, *, workdir=None):
        r"""Repeat the trusted saved starts and require the same outcomes and stop reason.

        Args:
            workdir: Destination directory, by default beside the archived study.

        Returns:
            A new study. Compare changed_software separately. A mismatch
            raises ValueError and leaves the new archive for comparison.

        Examples:
            >>> from pathlib import Path
            >>> from xpplab.calibration import run_calibration
            >>> from xpplab.identification import Observation
            >>> p = Path("linear.ode")
            >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
            >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
            ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}])
            >>> s.compare(s.replay())["same_results"]
            True

        See also:
            [Calibration checkpoints](analysis.md#calibration-checkpoints).
        """
        return self._restart(workdir, replay=True)

    def to_csv(self, path):
        r"""Write every measured and predicted value of a completed study.

        Args:
            path: New CSV file. Existing files are protected.

        Returns:
            The output path. Only training rows have sensitivity columns.

        Examples:
            >>> from pathlib import Path
            >>> from xpplab.calibration import run_calibration
            >>> from xpplab.identification import Observation
            >>> p = Path("linear.ode")
            >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
            >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
            ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}])
            >>> s.to_csv("predictions.csv").is_file()
            True

        See also:
            [Calibration checkpoints](analysis.md#calibration-checkpoints).
            [Export](../reference/export.md).
        """
        fit = self.estimate
        if fit is None:
            raise ValueError("Only a completed calibration has predictions to export")
        inputs = data.arguments(self.record["recipe"])
        data._write_rows(Path(path), fit, inputs["observations"], inputs["held_out"])
        return Path(path)


def read_calibration(path):
    r"""Read and validate a calibration without importing SciPy or executing the model.

    Args:
        path: The study JSON. No CSV, script or source file is required.

    Returns:
        A CalibrationStudy with the archived outcomes and measurements.

    Examples:
        >>> from pathlib import Path
        >>> from xpplab.calibration import read_calibration, run_calibration
        >>> from xpplab.identification import Observation
        >>> p = Path("linear.ode")
        >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
        >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
        ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}])
        >>> read_calibration(s.path).stop
        'completed'

    See also:
        [Calibration checkpoints](analysis.md#calibration-checkpoints).
    """
    path = Path(path).resolve()
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        return CalibrationStudy(path, record, data.validate(record), record["stop"], record["record_sha256"])
    except (AttributeError, LookupError, TypeError, ArithmeticError, RecursionError) as error:
        raise ValueError("Malformed calibration study") from error


def _inputs(record):
    keys = ("overrides", "parameters", "initial_conditions", "options")
    return _digest(dict(recipe=record["recipe"], settings={k: record["settings"][k] for k in keys}))


class _Journal:
    """Save complete optimizer outcomes. Never checkpoint an internal SciPy iterate."""

    def __init__(self, source, name, recipe, workdir, previous, replay, limit, progress, cancelled):
        self.source, self.name, self.recipe = source, name, recipe
        self.path = Path(workdir).resolve() / f"calibration-{uuid4().hex}.json"
        self.previous, self.replay = previous, replay
        self.limit, self.progress, self.cancelled = limit, progress, cancelled
        self.total = len(recipe["starts"])
        self.finalizing = False

    def publish(self):
        _save_grid(self.path, self.record, validate=data.validate)

    def begin(self, provenance, base, options):
        settings = {k: provenance[k] for k in ("engine", "backend", "api", "engine_sha256")}
        settings.update(base, model=self.name, options=options, overrides=self.recipe["settings"], parameter_set=None)
        r = {k: provenance[k] for k in ("xpplab", "numpy", "scipy", "source_sha256")}
        r.update(format=data.FORMAT, source_latin1=self.source.decode("latin-1"), recipe=self.recipe,
                 settings=settings, stop="checkpoint", restored=0, attempts=[], active_masks=[],
                 residual_sha256=[], result=None, failure=None)
        if self.previous is not None:
            old = self.previous.record
            if _inputs(old) != _inputs(r) or old["source_sha256"] != r["source_sha256"]:
                raise ValueError("Effective calibration inputs differ from the archive")
            if not self.replay:
                if any(old[k] != r[k] for k in ("settings", "xpplab", "scipy", "numpy")):
                    raise ValueError("Resume requires identical engine, API, XPP Lab, SciPy and NumPy versions")
                r.update(restored=len(old["attempts"]), attempts=deepcopy(old["attempts"]),
                         active_masks=deepcopy(old["active_masks"]), residual_sha256=list(old["residual_sha256"]))
        self.record = r
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.publish()
        return deepcopy(r["attempts"]), deepcopy(r["active_masks"])

    def pause(self):
        r = self.record
        n = len(r["attempts"])
        if self.replay:
            # Even a checkpoint after the last start but before assessment
            # must replay only what the original file actually contained.
            if self.previous.stop not in data.PAUSED or n != len(self.previous.record["attempts"]):
                return False
            r["stop"] = self.previous.stop
        elif n == self.total:
            return False
        elif self.limit is not None and n - r["restored"] >= self.limit:
            r["stop"] = "budget"
        elif self.cancelled is not None and self.cancelled():
            r["stop"] = "cancelled"
        else:
            return False
        self.publish()
        return True

    def append(self, attempt, mask, residual):
        self.record["attempts"].append(dict(attempt))
        self.record["active_masks"].append(mask)
        self.record["residual_sha256"].append(None if residual is None else data.residual_digest(residual))
        self.publish()
        if self.progress is not None:
            self.progress(CalibrationProgress(len(self.record["attempts"]), self.total,
                                              attempt["success"], attempt.get("cost"), self.path))


def _run(source, name, recipe, workdir, *, previous=None, replay=False,
         max_starts=None, progress=None, cancelled=None):
    limit = _scalar(max_starts)
    if limit is not None and (type(limit) is not int or not 1 <= limit <= MAX_GRID_RUNS):
        raise ValueError("max_starts must be an integer between 1 and 400")
    if any(fn is not None and not callable(fn) for fn in (progress, cancelled)):
        raise ValueError("progress and cancelled must be callable")
    request = data.arguments(recipe)
    journal = _Journal(source, name, recipe, workdir, previous, replay, limit, progress, cancelled)
    try:
        fit = _fit(None, **request, journal=journal)
    except (RuntimeError, ValueError, ArithmeticError, np.linalg.LinAlgError) as error:
        if not journal.finalizing:
            raise
        selected = any(row["success"] for row in journal.record["attempts"])
        failure = dict(stage="assessment" if selected else "selection", type=type(error).__name__,
                       message=str(error) if selected else "No starting guess converged")
        journal.record.update(stop="failed", failure=failure)
        journal.publish()
    else:
        if fit is not None:
            journal.record.update(stop="completed", attempts=fit.attempts, result=data.encode(fit))
            journal.publish()
    study = read_calibration(journal.path)
    if study.stop == "completed":
        study.to_csv(study.path.with_suffix(".csv"))
    if replay and not previous.compare(study)["same_results"]:
        raise ValueError(f"Calibration replay differs from the original study. Inspect {journal.path}")
    return study


def run_calibration(path, observations, *, bounds, starts, settings=None, held_out=(),
                    loss="linear", f_scale=1., perturbation=0., known_noise=False,
                    workdir=None, max_starts=None, progress=None, cancelled=None):
    r"""Checkpoint a multistart fit through the same C and SciPy estimator.

    Args:
        path: Trusted self-contained smooth RK4 model file.
        observations: Independently initialized Observation records for training.
        bounds: Fitted names mapped to increasing finite bounds in parameter order.
        starts: One to 400 complete initial parameter guesses.
        settings: Optional forward RK4 time, stride, bound and storage overrides.
            These always select solver options. Use bounds and starts for
            fitted coefficients, even when both share a name on API 36.
        held_out: Independent records predicted after selecting the fit.
        loss: SciPy linear, huber or soft_l1 objective.
        f_scale: Positive scale in standardized residual units.
        perturbation: Additional relative uncertainty in the scaled local Jacobian.
        known_noise: Request local uncertainty only with known independent noise
            and explicit standard deviations for each measured training state.
        workdir: Destination directory, defaulting to xpplab-out.
        max_starts: Pause after this many optimizer starts, including failed starts.
        progress: Receive one CalibrationProgress per saved attempt.
        cancelled: Predicate checked before each optimizer start.

    Returns:
        A CalibrationStudy. Only a completed assessment publishes an Estimate
        and a CSV. A failed optimizer start stays visible even when another
        start converges. A failed final assessment never publishes a fit.

    Examples:
        >>> from pathlib import Path
        >>> from xpplab.calibration import run_calibration
        >>> from xpplab.identification import Observation
        >>> p = Path("linear.ode")
        >>> _ = p.write_text("x'=a\npar a=1\n@ total=1,dt=.125\ndone\n")
        >>> s = run_calibration(p, [Observation([1], {"x": [1]})],
        ...                     bounds={"a": (0, 2)}, starts=[{"a": 1}, {"a": .5}], max_starts=1)
        >>> s.stop, s.counts["unrun"]
        ('budget', 1)
        >>> s.resume().estimate.parameters
        {'a': 1.0}

    See also:
        [Calibration checkpoints](analysis.md#calibration-checkpoints)
        and [estimate_parameters][xpplab.identification.estimate_parameters].
    """
    path = Path(path)
    recipe = data.recipe(observations, held_out, bounds, starts, settings,
                         loss, f_scale, perturbation, known_noise)
    return _run(path.read_bytes(), path.name, recipe, "xpplab-out" if workdir is None else workdir,
                max_starts=max_starts, progress=progress, cancelled=cancelled)

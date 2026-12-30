"""Checked, fixed-horizon statistics of individual native XPPAUT trials."""
from __future__ import annotations

from dataclasses import dataclass
import operator
import warnings

import numpy as np

from . import _engine as E
from .analysis import Table
from .model import Model, Trajectory


@dataclass(frozen=True)
class EnsembleEstimate:
    r"""Streaming sample statistics over complete trials on the same output grid.

    ``trials`` counts accepted runs and ``requested_trials`` is the target.
    The mean uses all accepted runs. The sample variance uses ``trials - 1``
    and the standard error is its square root divided by ``sqrt(trials)``.
    Both are unavailable (``None``) for a one-trial prefix. ``parameters``,
    ``initial_conditions``, ``options`` and ``seed`` describe the starting
    settings. ``last_diagnostics`` belongs to the last accepted trial.

    Examples:
        >>> with xs.Model.from_text("x'=0\ninit x=3\n@ total=1,dt=.1\ndone") as model:
        ...     result = model.estimate_ensemble(5, seed=17)
        ...     print(result.complete, result.trials, float(result.standard_error["X"][-1]))
        True 5 0.0

    See also:
        [Model.estimate_ensemble][xpplab.Model.estimate_ensemble] and
        [EnsembleError][xpplab.EnsembleError].
    """

    mean: Trajectory
    sample_variance: Trajectory | None
    standard_error: Trajectory | None
    trials: int
    requested_trials: int
    seed: int
    parameters: dict[str, float]
    initial_conditions: dict[str, float]
    options: dict[str, float | str]
    last_diagnostics: dict

    @property
    def complete(self) -> bool:
        r"""Whether every requested trial contributed to the estimates.

        Examples:
            >>> with xs.Model.from_text("x'=0\n@ total=1,dt=.1\ndone") as model:
            ...     model.estimate_ensemble(3, seed=2).complete
            True

        See also:
            [EnsembleError][xpplab.EnsembleError] for incomplete results.
        """
        return self.trials == self.requested_trials

    def to_table(self) -> Table:
        r"""Return a table with accepted and requested counts on every row.

        Returns:
            A [Table][xpplab.Table] with the counts, means, sample variances
            and standard errors. A one-trial prefix includes means only.

        Examples:
            >>> with xs.Model.from_text("x'=0\n@ total=1,dt=.1\ndone") as model:
            ...     model.estimate_ensemble(2, seed=5).to_table().columns
            ['T', 'trials', 'requested', 'X_mean', 'X_sample_var', 'X_se']

        See also:
            [Ensemble][xpplab.Ensemble] and [ensemble](../reference/ensemble.md).
        """
        time = self.mean.t
        data = {"T": time, "trials": np.full(len(time), self.trials),
                "requested": np.full(len(time), self.requested_trials)}
        for name in self.mean.columns:
            if name == "T":
                continue
            data[name + "_mean"] = self.mean[name]
            if self.sample_variance is not None:
                data[name + "_sample_var"] = self.sample_variance[name]
                data[name + "_se"] = self.standard_error[name]
        return Table(data, title=f"ensemble estimate, {self.trials} of {self.requested_trials} trials")


class EnsembleError(E.EngineError):
    r"""A fixed-horizon trial failed before the requested ensemble was complete.

    ``trial`` is the one-based index of the rejected trial. ``partial``
    holds only the earlier complete trials, or ``None`` if there were none.
    ``trajectory`` and ``diagnostics`` describe the rejected trial when
    available. A prefix can be selected by the stopping condition and must
    not be interpreted as a complete statistical experiment.

    Examples:
        >>> with xs.Model.from_text("x'=1\n@ total=1,dt=.1,bound=.5\ndone") as model:
        ...     try:
        ...         model.estimate_ensemble(5, seed=2)
        ...     except xs.EnsembleError as exc:
        ...         print(exc.trial, exc.kind, exc.partial)
        1 bound None

    See also:
        [Model.estimate_ensemble][xpplab.Model.estimate_ensemble] and
        [EnsembleEstimate][xpplab.EnsembleEstimate].
    """

    def __init__(self, trial, requested, seed, partial, trajectory, reason, code, diagnostics, log):
        self.trial = trial
        self.requested_trials = requested
        self.seed = seed
        self.partial = partial
        self.trajectory = trajectory
        super().__init__(f"Ensemble trial {trial} of {requested} failed after "
                         f"{trial - 1} complete trials: {reason}", code, log)
        self.diagnostics = diagnostics


def _integer(value, name, minimum, maximum):
    if not isinstance(value, (bool, np.bool_)):
        try:
            integer = operator.index(value)
        except TypeError:
            pass
        else:
            if minimum <= integer <= maximum:
                return integer
    raise ValueError(f"{name} must be an integer from {minimum} through {maximum}")


def _problem(run, time):
    info = run.diagnostics
    if run.failure:
        return run.failure
    if not info or info.get("status") != "completed" or run.event:
        status = info["status"] if info else "missing diagnostics"
        return f"fixed-horizon estimates require a completed ordinary run ({status})"
    if info["poincare_mode"]:
        return "Poincaré samples are not a fixed time grid"
    if not len(run) or info["samples"] != len(run):
        return "empty or incomplete output table"
    if any(not np.isfinite(run[name]).all() for name in run.columns):
        return "nonfinite trajectory sample"
    solver, target = info["solver_time"], info["requested_end_time"]
    dt, start = info["dt"], info["start_time"]
    if solver is None or target is None or start is None or not dt:
        return "missing finite integration times"
    if np.any(np.sign(dt) * np.diff(run.t) <= 0):
        return "output times are repeated or out of order"
    if time is not None and not np.array_equal(run.t, time):
        return "trial has a different output grid"
    # Check the solver clock, not the last stored sample. NOUT can omit
    # a valid endpoint. A fractional final step can also be rounded away.
    if target == start:
        return "requested horizon cannot be distinguished from the start time"
    scale = max(abs(target), abs(solver), abs(start))
    steps = max(1.0, abs((target - start) / dt))
    # A clock error comparable to the nominal step cannot distinguish a
    # missed step. Reject it even if the roundoff estimate is that large.
    tolerance = min(16 * np.finfo(float).eps * scale * steps, abs(dt) / 8)
    if solver == start or abs(solver - target) > tolerance:
        return f"solver stopped at {solver:.17g}, requested {target:.17g}"
    return None


def estimate(model: Model, trials, seed, values) -> EnsembleEstimate:
    trials = _integer(trials, "trials", 2, 2147483647)
    seed = _integer(seed, "seed", 0, 2147483646)
    if model._engine.api_version < 32:
        raise E.EngineError("reproducible ensemble estimates require engine API 32 or later")
    names = (*model.parameters, *model.initial_conditions, *model.columns, *values)
    if any(name.strip().upper() == "SEED" for name in names):
        raise ValueError("SEED is reserved for the random stream. Rename the conflicting model input.")
    with model._engine.batch():
        model.set(**values)
        parameters = dict(model.parameters)
        initial = dict(model.initial_conditions)
        options = model.options
        model.set(seed=seed)
        time, last, count = None, None, 0
        means, squares = {}, {}

        def snapshot():
            if count == 0:
                return None

            def trajectory(data):
                return Trajectory({"T": time.copy(), **data})

            variance = error = None
            if count > 1:
                variance = trajectory({k: v / (count - 1) for k, v in squares.items()})
                error = trajectory({k: np.sqrt(variance[k] / count) for k in squares})
            return EnsembleEstimate(trajectory(means), variance, error, count, trials, seed,
                                    parameters, initial, options, last)

        # The generator advances continuously. Reset event-modified model
        # inputs after each trial, also when a trial fails partway through.
        for trial in range(1, trials + 1):
            run = None
            try:
                with warnings.catch_warnings():
                    # A bound stop becomes EnsembleError with its retained samples.
                    warnings.filterwarnings("ignore", "^Integration incomplete", RuntimeWarning)
                    run = model.run()
            except E.EngineError as exc:
                if exc.diagnostics is not None and exc.code != E.ERR_FATAL:
                    run = model.last_run()
                raise EnsembleError(trial, trials, seed, snapshot(), run, exc.args[0],
                                    exc.code, exc.diagnostics, exc.log) from exc
            finally:
                if run is not None:
                    changed = {k: v for k, v in parameters.items() if run.params[k] != v}
                    changed.update({k: v for k, v in initial.items() if model.get(k) != v})
                    if changed:
                        model.set(**changed)
            reason = _problem(run, time)
            if reason:
                code = E.ERR_BOUND if run.diagnostics and run.diagnostics["status"] == "bound" else E.ERR_NUMERIC
                raise EnsembleError(trial, trials, seed, snapshot(), run, reason, code, run.diagnostics, run.log)
            if count == 0:
                time = run.t.copy()
                means = {k: np.zeros_like(time, dtype=np.float64) for k in run.columns if k != "T"}
                squares = {k: np.zeros_like(time, dtype=np.float64) for k in means}
            count += 1
            last = run.diagnostics
            # Welford updates operate on the exact samples exported by XPPAUT.
            for k, mean in means.items():
                delta = run[k] - mean
                mean += delta / count
                squares[k] += delta * (run[k] - mean)
        return snapshot()


def legacy_diagnostics(mean, variance, trials, log):
    """Keep the original single-precision table and describe unreliable cells."""
    notes = []
    for line in log.splitlines():
        if line.startswith("Ensemble warning:") and "nonfinite moments" not in line:
            notes.append(line.removeprefix("Ensemble warning: "))
    if not np.all(np.isfinite(mean.t)) or np.any(np.diff(mean.t) == 0):
        notes.append("Output times are nonfinite or repeated.")
    for name in mean.columns:
        if name == "T":
            continue
        mu, var = mean[name], variance[name]
        bad = ~np.isfinite(mu) | ~np.isfinite(var) | (var < 0)
        if bad.any():
            notes.append(f"{name} has {int(bad.sum())} nonfinite moments or negative variances.")
        # The two subtracted terms can each incur O(N eps) relative error.
        # This screens for cancellation. It is not a statistical error bar.
        risk = (~bad) & (var > 0) & (var <= trials * np.finfo(np.float32).eps * mu**2)
        if risk.any():
            notes.append(f"{name} has {int(risk.sum())} small positive variances vulnerable to cancellation.")
    return tuple(notes)

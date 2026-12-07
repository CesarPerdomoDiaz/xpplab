"""Bounded least-squares identification from independently initialized state records."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from ._engine import EngineError
from .model import Model, load
from .sensitivity import augmented_text


@dataclass
class Observation:
    """States measured at physical times, with known fixed initial conditions.

    Each values entry is one state in its own units. Each optional sigma is a
    positive scalar or one standard deviation per observation in those units.
    """

    times: Sequence[float]
    values: Mapping[str, Sequence[float]]
    initial: Mapping[str, float] = field(default_factory=dict)
    sigma: Mapping[str, object] = field(default_factory=dict)


@dataclass
class Estimate:
    """Best parameters, optimizer outcomes, predictions and local conditioning."""

    parameters: dict
    attempts: list
    predictions: list
    held_out: list
    scaled_singular_values: np.ndarray
    correlation: np.ndarray | None
    weighted_jacobian: np.ndarray


def estimate_parameters(path, observations, *, bounds, starts, settings=None,
                        held_out=(), loss="linear", f_scale=1.0):
    """Fit parameters in a self-contained smooth RK4 model using SciPy.

    bounds maps each parameter to a finite (lower, upper) pair. Each start
    supplies a value for every fitted name. The objective uses residuals
    (prediction - measurement) / sigma, with SciPy's linear, huber or soft_l1
    loss and positive standardized f_scale. Variational equations provide
    the Jacobian for state observations, including measurements between output
    times by linear interpolation. Held-out observations are evaluated only
    after the fit. Settings are ordinary numerical options from Model.set.
    """
    from scipy.optimize import least_squares

    names = [name.lower() for name in bounds]
    limits = np.array(list(bounds.values()), dtype=float)
    if (not names or len(set(names)) != len(names) or limits.shape != (len(names), 2)
            or not np.isfinite(limits).all() or np.any(limits[:, 0] >= limits[:, 1])):
        raise ValueError("provide a distinct fitted parameter and finite increasing bounds for each")
    if loss not in ("linear", "huber", "soft_l1") or not np.isfinite(f_scale) or f_scale <= 0:
        raise ValueError("choose linear, huber or soft_l1 loss and a positive finite f_scale")
    guesses = []
    for start in starts:
        initial = {k.lower(): v for k, v in start.items()}
        if initial.keys() != set(names) or len(initial) != len(start):
            raise ValueError("each start must name every fitted parameter exactly once")
        x = np.array([initial[name] for name in names], dtype=float)
        if not np.all((limits[:, 0] <= x) & (x <= limits[:, 1])):
            raise ValueError("initial guess outside parameter bounds")
        guesses.append(x)
    training = list(observations)
    if not guesses or not training:
        raise ValueError("provide at least one observation record and one starting guess")

    with load(path) as original:
        states = list(original.variables)
        params = list(original.parameters)
        if not set(names) <= {name.lower() for name in params}:
            raise ValueError("fit only parameters declared in the model")
        source, derivatives = augmented_text(original.path.read_text(), states, params, names,
                                             smooth_only=True)
    indices = {state.upper(): index for index, state in enumerate(states)}
    settings = settings or {}
    allowed = {"meth", "method", "total", "t0", "dt", "nout", "bound", "maxstor"}
    if not {key.lower() for key in settings} <= allowed:
        raise ValueError("use RK4 time, storage and bound options in settings")

    def prepare(record, stack):
        t = np.asarray(record.times, dtype=float)
        if t.ndim != 1 or not t.size or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
            raise ValueError("observation times must be finite and strictly increasing")
        if not record.values or not set(record.sigma) <= set(record.values):
            raise ValueError("give state observations and weights only for measured states")
        model = stack.enter_context(Model.from_text(source))
        if any(name.upper() not in indices for name in record.initial):
            raise ValueError("initial conditions must name declared states")
        model.set(**settings)
        model.set(**record.initial)
        if model.get("METH") != "rungekutta" or model.get("POIMAP") or model.get("DT") <= 0:
            raise ValueError("identification requires forward RK4 ordinary physical-time output")
        series = []
        for column, measured in record.values.items():
            y = np.asarray(measured, dtype=float)
            if column.upper() not in indices or y.shape != t.shape or not np.isfinite(y).all():
                raise ValueError(f"{column}: expected a finite state measurement at each time")
            sigma = np.broadcast_to(np.asarray(record.sigma.get(column, 1), dtype=float), y.shape)
            if not np.all(np.isfinite(sigma) & (sigma > 0)):
                raise ValueError(f"{column}: all observation standard deviations must be positive and finite")
            series.append((column, indices[column.upper()], y, sigma))
        return model, t, series

    def evaluate(prepared, x):
        residuals, jacobians, predictions = [], [], []
        for model, t, series in prepared:
            run = model.run(**dict(zip(names, x)))
            # XPPAUT stores timestamps in binary32. An endpoint such as 0.7
            # may round just inside the physical observation interval.
            with np.errstate(over="ignore"):
                first, last = t[[0, -1]].astype(np.float32)
            if (not run.diagnostics or run.diagnostics["status"] != "completed" or not len(run)
                    or not np.all(np.diff(run.t) > 0) or first < run.t[0] or last > run.t[-1]):
                raise RuntimeError(f"run did not cover observation times: {run.diagnostics}")
            curves = {}
            for col, index, measured, sigma in series:
                predicted = np.interp(t, run.t, run[col])
                tangent = np.column_stack([np.interp(t, run.t, run[derivatives[p][index]])
                                           for p in names])
                if not np.isfinite(predicted).all() or not np.isfinite(tangent).all():
                    raise RuntimeError(f"nonfinite trajectory or sensitivity for {col}")
                curves[col] = predicted
                residuals.append((predicted - measured) / sigma)
                jacobians.append(tangent / sigma[:, None])
            predictions.append(curves)
        return np.concatenate(residuals), np.vstack(jacobians), predictions

    with ExitStack() as stack:
        prepared = [prepare(r, stack) for r in training]

        @lru_cache(maxsize=1)
        def at(x):
            return evaluate(prepared, x)

        best, attempts = None, []
        for x in guesses:
            attempt = {"start": x.tolist()}
            try:
                fit = least_squares(lambda v: at(tuple(v))[0].copy(), x,
                                    jac=lambda v: at(tuple(v))[1].copy(), bounds=limits.T,
                                    loss=loss, f_scale=f_scale)
            except (EngineError, RuntimeError) as error:
                attempt.update(success=False, message=str(error))
            else:
                attempt.update(success=bool(fit.success), status=int(fit.status), message=fit.message,
                               cost=float(fit.cost), evaluations=fit.nfev, coefficients=fit.x.tolist())
                if fit.success and (best is None or fit.cost < best.cost):
                    best = fit
            attempts.append(attempt)
        if best is None:
            raise RuntimeError(f"no starting guess completed the fit: {attempts}")
        _, jac, predictions = at(tuple(best.x))
        validation = [prepare(r, stack) for r in held_out]
        held = evaluate(validation, best.x)[2] if validation else []

    # Columns are scaled by parameter interval width, so their singular
    # values compare changes over the supplied search ranges.
    scaled = jac * (limits[:, 1] - limits[:, 0])
    _, s, vt = np.linalg.svd(scaled, full_matrices=False)
    correlation = None
    if (loss == "linear" and not np.any(best.active_mask) and len(s) == len(names)
            and s[-1] > np.finfo(float).eps * max(scaled.shape) * s[0]):
        covariance = (vt.T / s**2) @ vt
        scale = np.sqrt(np.diag(covariance))
        correlation = covariance / np.outer(scale, scale)
    return Estimate(dict(zip(names, best.x)), attempts, predictions, held, s, correlation, jac)

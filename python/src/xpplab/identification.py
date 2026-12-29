"""Bounded least-squares identification from independently initialized state records."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
from numbers import Real
from pathlib import Path
import re

import numpy as np

from ._engine import EngineError
from ._grid import _check_study_overrides, _set_study_options
from .model import Model
from .sensitivity import augmented_text


@dataclass
class Observation:
    """States measured at physical times, with known fixed initial conditions.

    Each values entry is one state in its own units. Each optional sigma is a
    positive scalar or one standard deviation per observation in those units.
    The initial mapping overrides the file's state at the model start time.
    Times must be strictly increasing and covered by the stored trajectory.

    Examples:
        >>> from xpplab.identification import Observation
        >>> data = Observation([0, .5], {"x": [1., .6]}, initial={"x": 1.},
        ...                    sigma={"x": [.02, .03]})
        >>> data.values["x"]
        [1.0, 0.6]

    See also:
        [Fitting a model to data](analysis.md#fitting-a-model-to-data).
    """

    times: Sequence[float]
    values: Mapping[str, Sequence[float]]
    initial: Mapping[str, float] = field(default_factory=dict)
    sigma: Mapping[str, object] = field(default_factory=dict)


@dataclass
class Estimate:
    """Best parameters, predictions and local conditioning of a fit.

    `attempts` retains every start. `predictions` and `held_out` align with
    the supplied records. Rows of `weighted_jacobian` follow training record,
    state and time order. `scaled_singular_values` holds the reduced spectrum
    after column scaling by parameter interval widths. `identifiability` also
    retains missing zero modes, weak directions, rank thresholds and reasons
    for withholding a local linear-loss parameter `correlation`. `provenance`
    records software versions and hashes of the input file and engine.
    Requesting known independent noise gives an `uncertainty` report with
    a local covariance in physical units or reasons for withholding it.
    Without that request `uncertainty` remains `None`.

    Examples:
        >>> from pathlib import Path
        >>> from xpplab.identification import Observation, estimate_parameters
        >>> path = Path("sign.ode")
        >>> _ = path.write_text("x'=a*a\\npar a=1\\n@ total=1,dt=.125\\ndone\\n")
        >>> fit = estimate_parameters(path, [Observation([1], {"x": [1]})],
        ...                           bounds={"a": (-2, 2)},
        ...                           starts=[{"a": -1}, {"a": 1}])
        >>> [s["coefficients"] for s in fit.attempts]
        [[-1.0], [1.0]]
        >>> fit.identifiability["resolved_rank"]
        1

    See also:
        [Fitting a model to data](analysis.md#fitting-a-model-to-data).
    """

    parameters: dict
    attempts: list
    predictions: list
    held_out: list
    scaled_singular_values: np.ndarray
    correlation: np.ndarray | None
    weighted_jacobian: np.ndarray
    identifiability: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    uncertainty: dict | None = None


def _known_uncertainty(u, singular, vt, diagnostics, limits, theta, residual, output_error):
    """Assess a local linear approximation with known independent noise."""
    reasons = list(diagnostics["correlation_withheld"])
    report = dict(
        method="local_linear_known_independent_sigma",
        parameter_order=diagnostics["parameter_order"],
        withheld=reasons, covariance=None, standard_errors=None,
        threshold_fraction=None, max_threshold_fraction=.05,
        correction_norm=None, max_correction_norm=.05,
        output_error_bound=output_error if np.isfinite(output_error) else None,
        max_output_error_bound=.05, residual_rms_dof=None, max_residual_rms_dof=10.,
        near_bounds={}, min_bound_distance=3.,
    )
    if reasons:
        return report

    # A full resolved rank alone allows the smallest singular value to
    # differ from the estimated perturbation by an arbitrarily small amount.
    fraction = float(diagnostics["resolved_threshold"] / singular[-1])
    report["threshold_fraction"] = fraction
    if fraction > report["max_threshold_fraction"]:
        reasons.append("ill_conditioned")

    # The Gauss-Newton correction measured in its joint standard-error
    # metric has length ||U.T r||. Check stationarity independently of
    # which stopping criterion the optimizer used.
    with np.errstate(over="ignore", invalid="ignore"):
        correction = float(np.hypot.reduce(u.T @ residual))
    if np.isfinite(correction):
        report["correction_norm"] = correction
    if not np.isfinite(correction) or correction > report["max_correction_norm"]:
        reasons.append("nonstationary")
    # Too much unexplained variation is evidence against the assumed
    # errors or observation model. For m=p no residual degrees remain.
    dof = len(residual) - len(theta)
    if dof > 0:
        with np.errstate(over="ignore"):
            rms = float(np.hypot.reduce(residual) / np.sqrt(dof))
        if np.isfinite(rms):
            report["residual_rms_dof"] = rms
        if not np.isfinite(rms) or rms > report["max_residual_rms_dof"]:
            reasons.append("large_residual")
    if reasons:
        return report

    # A = J diag(widths) = U S V.T, with J already divided by the known
    # observation errors. The local parameter covariance is B B.T where
    # B = diag(widths) V S^-1. No normal equations or fitted variance.
    widths = np.array(diagnostics["parameter_widths"])
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        factor = (widths[:, None] * vt.T) / singular
        covariance = factor @ factor.T
    if not np.all(np.isfinite(covariance)) or np.any(np.diag(covariance) <= 0):
        reasons.append("covariance_range")
        return report
    try:
        np.linalg.cholesky(covariance)
    except np.linalg.LinAlgError:
        reasons.append("covariance_range")
        return report
    # Even zero residuals can hide uncertainty below one stored state
    # increment. Bound the total standardized error of interpolated outputs.
    if not np.isfinite(output_error) or output_error > report["max_output_error_bound"]:
        reasons.append("output_precision")
        return report
    errors = np.sqrt(np.diag(covariance))
    names = diagnostics["parameter_order"]
    for name, value, (lower, upper), error in zip(names, theta, limits, errors):
        margin = report["min_bound_distance"] * error
        nearby = []
        if value - lower < margin:
            nearby.append("lower")
        if upper - value < margin:
            nearby.append("upper")
        if nearby:
            report["near_bounds"][name] = nearby
    if report["near_bounds"]:
        reasons.append("near_bounds")
        return report
    report.update(covariance=covariance.tolist(), standard_errors=dict(zip(names, errors.tolist())))
    return report


def _local_diagnostics(jac, widths, names, active, loss, storage_error,
                       perturbation, best_index, known_noise_inputs=None):
    """Count singular values separated from three explicit local thresholds."""
    with np.errstate(over="ignore"):
        scaled = jac * widths
    if not np.isfinite(scaled).all():
        raise ValueError("the scaled Jacobian exceeds floating-point range")
    m, p = scaled.shape
    # Keep a complete right basis, including p-m null directions for m < p.
    # A full left basis for m >> p would needlessly allocate an m by m array.
    u, singular, vt = np.linalg.svd(scaled, full_matrices=m < p)
    spectrum = np.pad(singular, (0, p - len(singular)))
    largest = float(spectrum[0])
    machine = float(np.finfo(float).eps) * max(m, p) * largest
    stored = machine + storage_error
    threshold = stored + perturbation * largest
    if not np.isfinite(spectrum).all() or not np.isfinite(threshold):
        raise ValueError("the singular values or rank thresholds exceed floating-point range")
    nominal_rank = int(np.sum(spectrum > machine))
    storage_rank = int(np.sum(spectrum > stored))
    resolved_rank = int(np.sum(spectrum > threshold))
    weak = []
    for i in range(resolved_rank, p):
        # The sign of a right singular vector is arbitrary. In a degenerate
        # subspace, even the choice of basis can differ between SVD libraries.
        v = vt[i]
        if v[np.argmax(np.abs(v))] < 0:
            v = -v
        weak.append({
            "reason": ("numerical_null" if i >= nominal_rank else
                       "storage_limited" if i >= storage_rank else "perturbation_limited"),
            "singular_value": float(spectrum[i]),
            "scaled_direction": v.tolist(),
            "parameter_direction": (v * widths).tolist(),
        })
    reasons = []
    if loss != "linear":
        reasons.append("robust_loss")
    if np.any(active):
        reasons.append("active_bounds")
    if nominal_rank < p:
        reasons.append("numerical_rank_deficient")
    if storage_rank < nominal_rank:
        reasons.append("storage_limited")
    if resolved_rank < storage_rank:
        reasons.append("perturbation_limited")
    correlation = None
    if not reasons:
        # A common factor cancels from the correlation. Normalize before
        # squaring to avoid overflow for uniformly tiny singular values.
        covariance = (vt.T * (singular[-1] / singular)**2) @ vt
        scale = np.sqrt(np.diag(covariance))
        correlation = covariance / np.outer(scale, scale)
    diagnostics = {
        "parameter_order": names,
        "parameter_widths": widths.tolist(),
        "measurement_count": m,
        "best_start_index": best_index,
        "active_bounds": {n: "lower" if side < 0 else "upper"
                          for n, side in zip(names, active) if side},
        "scaled_spectrum": spectrum.tolist(),
        "numerical_rank": nominal_rank,
        "storage_rank": storage_rank,
        "resolved_rank": resolved_rank,
        "machine_threshold": machine,
        "storage_error_bound": storage_error,
        "relative_perturbation": perturbation,
        "resolved_threshold": threshold,
        "condition_number": float(largest / spectrum[-1]) if nominal_rank == p else None,
        "weak_directions": weak,
        "correlation_withheld": reasons,
    }
    uncertainty = (_known_uncertainty(u, singular, vt, diagnostics, *known_noise_inputs)
                   if known_noise_inputs is not None else None)
    return singular, correlation, diagnostics, uncertainty


def estimate_parameters(path, observations, *, bounds, starts, settings=None,
                        held_out=(), loss="linear", f_scale=1.0, perturbation=0.0,
                        known_noise=False):
    r"""Fit a self-contained smooth RK4 model using SciPy and XPP Lab sensitivities.

    Linear interpolation supplies predictions and derivatives at interior
    measurement times. The loss is applied to (prediction - measurement) /
    sigma. Each record starts at its own fixed initial state. Only training
    records enter the objective and local tangent matrix. The original
    equations alone generate the held-out predictions.

    Args:
        path: Path to the model file.
        observations: Training [records][xpplab.identification.Observation].
        bounds: Fitted names mapped to finite increasing (lower, upper) pairs.
            Their order fixes the parameter columns. Widths set their scales.
        starts: Initial guesses, each with a value for every fitted name.
        settings: Forward RK4 time, stride, bound and storage overrides.
            On API 36 these select solver options even for names that are
            also fitted coefficients or observed states.
        held_out: Additional records evaluated only after selecting the fit.
        loss: SciPy's `linear`, `huber` or `soft_l1` loss.
        f_scale: Positive scale in standardized residual units.
        perturbation: Extra nonnegative uncertainty in the weighted and
            scaled Jacobian, relative to its largest singular value. This
            affects rank, correlation and uncertainty reporting only.
        known_noise: Set True only for independent zero-mean additive errors
            with known absolute standard deviations. Explicit sigma is then
            required for every measured training state. Request a local
            covariance and standard errors for the selected optimum. The
            report withholds them for reduced rank, inadequate precision,
            active or nearby bounds, robust losses, large standardized
            residuals and a remaining large first-order correction.
            Assumes fixed model inputs and adequate
            local linearization. This setting never changes the objective.

    Returns:
        An [Estimate][xpplab.identification.Estimate] with every start,
        predictions, tangents and local conditioning. A full local rank
        cannot rule out other solutions. Requires SciPy.

    Examples:
        >>> from pathlib import Path
        >>> from xpplab.identification import Observation, estimate_parameters
        >>> path = Path("rates.ode")
        >>> _ = path.write_text("x'=a+b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n")
        >>> fit = estimate_parameters(path, [Observation([1], {"x": [2]})],
        ...                           bounds={"a": (0, 3), "b": (0, 3)},
        ...                           starts=[{"a": 1, "b": 1}])
        >>> fit.identifiability["resolved_rank"]
        1
        >>> fit.correlation is None
        True

    See also:
        [Fitting a model to data](analysis.md#fitting-a-model-to-data).
    """
    return _fit(path, observations, bounds=bounds, starts=starts, settings=settings,
                held_out=held_out, loss=loss, f_scale=f_scale, perturbation=perturbation,
                known_noise=known_noise)


def _fit(path, observations, *, bounds, starts, settings, held_out, loss, f_scale,
         perturbation, known_noise, journal=None):
    """Use one optimizer and one final assessment for live and checkpointed fits."""
    try:
        import scipy
        from scipy.optimize import least_squares
    except ImportError as exc:
        raise ImportError("estimate_parameters requires SciPy. Install scipy to fit a model.") from exc

    if type(known_noise) is not bool:
        raise ValueError("known_noise must be True or False")
    names = [name.lower() for name in bounds]
    limits = np.array(list(bounds.values()), dtype=float)
    if (not names or len(set(names)) != len(names) or limits.shape != (len(names), 2)
            or not np.isfinite(limits).all() or np.any(limits[:, 0] >= limits[:, 1])):
        raise ValueError("provide a distinct fitted parameter and finite increasing bounds for each")
    with np.errstate(over="ignore"):
        widths = limits[:, 1] - limits[:, 0]
    if not np.isfinite(widths).all():
        raise ValueError("the parameter interval widths must be finite")
    if (isinstance(perturbation, (bool, np.bool_)) or np.ndim(perturbation)
            or not np.isfinite(perturbation) or perturbation < 0):
        raise ValueError("perturbation must be a nonnegative finite relative error")
    perturbation = float(perturbation)
    if (loss not in ("linear", "huber", "soft_l1") or isinstance(f_scale, (bool, np.bool_))
            or np.ndim(f_scale) or not np.isfinite(f_scale) or f_scale <= 0):
        raise ValueError("choose linear, huber or soft_l1 loss and a positive finite f_scale")
    guesses = []
    for start in starts:
        initial = {k.lower(): v for k, v in start.items()}
        if initial.keys() != set(names) or len(initial) != len(start):
            raise ValueError("each start must name every fitted parameter exactly once")
        x = np.array([initial[name] for name in names], dtype=float)
        if x.shape != (len(names),) or not np.all((limits[:, 0] <= x) & (x <= limits[:, 1])):
            raise ValueError("initial guess outside parameter bounds")
        guesses.append(x)
    training = list(observations)
    if not guesses or not training:
        raise ValueError("provide at least one observation record and one starting guess")

    from . import __version__

    payload = Path(path).read_bytes() if journal is None else journal.source
    text = payload.decode("latin-1")
    if "\x00" in text or re.search(r"^\s*#?\s*include\b", text, re.I | re.M):
        raise ValueError("estimation requires a self-contained model without includes or null bytes")
    # Parse the same source snapshot used for augmentation, including any
    # non-ASCII comments. Running a fit never changes the original path.
    with Model._from_source_bytes(payload, "model.ode") as original:
        engine = original._engine
        provenance = dict(
            xpplab=__version__, numpy=np.__version__, scipy=scipy.__version__,
            backend=original.backend, engine=engine.version, api=engine.api_version,
            engine_sha256=hashlib.sha256(engine._path.read_bytes()).hexdigest(),
            source_sha256=hashlib.sha256(payload).hexdigest(),
        )
        states = list(original.variables)
        params = list(original.parameters)
        if journal is not None:
            # A checkpoint needs all effective options, including the ones
            # that the request leaves at the model defaults.
            _check_study_overrides(original, None)
            base = dict(parameters=dict(original.parameters),
                        initial_conditions=dict(original.initial_conditions))
        if not set(names) <= {name.lower() for name in params}:
            raise ValueError("fit only parameters declared in the model")
        source, derivatives = augmented_text(text, states, params, names, smooth_only=True)
        source = source.encode("latin-1")
    indices = {state.upper(): index for index, state in enumerate(states)}
    settings = {} if settings is None else settings
    allowed = {"meth", "method", "total", "t0", "dt", "nout", "bound", "maxstor"}
    normalized = {}
    for key, value in settings.items():
        name = "meth" if key.lower() == "method" else key.lower()
        if name not in allowed or name in normalized:
            raise ValueError("use distinct RK4 time, storage and bound options in settings")
        normalized[name] = value
        if name == "meth" and isinstance(value, str):
            continue
        if (isinstance(value, (bool, np.bool_)) or np.ndim(value) or not np.isfinite(value)
                or (name not in ("meth", "t0") and value <= 0)):
            raise ValueError(f"{name} must be finite and positive except for t0 and method")
        if name in ("nout", "maxstor", "meth") and (
                not float(value).is_integer() or not 0 <= value <= 2**31 - 1):
            raise ValueError(f"{name} must be an integer within the supported range")
    if (provenance["api"] < 36
            and {s.lower() for s in states + params} & (normalized.keys() | {"meth", "dt", "poimap"})):
        raise ValueError("Separating hidden solver controls during estimation requires engine API 36")

    def prepare(record, stack, *, train):
        t = np.asarray(record.times, dtype=float)
        if t.ndim != 1 or not t.size or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
            raise ValueError("observation times must be finite and strictly increasing")
        if not record.values or not set(record.sigma) <= set(record.values):
            raise ValueError("give state observations and weights only for measured states")
        if train and known_noise:
            if set(record.sigma) != set(record.values):
                raise ValueError("known_noise requires explicit sigma for every training state")
            for raw in record.sigma.values():
                if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, Real)
                       for v in np.asarray(raw, dtype=object).ravel()):
                    raise ValueError("known_noise requires numeric standard deviations")
        if (len({name.upper() for name in record.values}) != len(record.values)
                or len({name.upper() for name in record.initial}) != len(record.initial)):
            raise ValueError("each measured or initialized state must be named once, ignoring case")
        model = stack.enter_context(Model._from_source_bytes(
            source if train else payload, "variations.ode" if train else "model.ode"))
        if any(name.upper() not in indices for name in record.initial):
            raise ValueError("initial conditions must name declared states")
        if any(np.ndim(value) or not np.isfinite(value) for value in record.initial.values()):
            raise ValueError("each initial condition must be a finite number")
        _set_study_options(model, **normalized)
        model.set(**record.initial)
        if model.get_option("METH") != "rungekutta" or model.get_option("POIMAP") or model.get_option("DT") <= 0:
            raise ValueError("identification requires forward RK4 ordinary physical-time output")
        series = []
        for column, measured in record.values.items():
            y = np.asarray(measured, dtype=float)
            if column.upper() not in indices or y.shape != t.shape or not np.isfinite(y).all():
                raise ValueError(f"{column}: expected a finite state measurement at each time")
            sigma = np.asarray(record.sigma.get(column, 1), dtype=float)
            if sigma.shape not in ((), y.shape) or not np.all(np.isfinite(sigma) & (sigma > 0)):
                raise ValueError(f"{column}: give positive finite standard deviations, one "
                                 "scalar or one value per observation")
            series.append((column, indices[column.upper()], y, np.broadcast_to(sigma, y.shape)))
        return model, t, series, train

    def evaluate(prepared, x, precision=False):
        storage_error = output_error = 0.0
        residuals, jacobians, predictions = [], [], []
        for model, t, series, train in prepared:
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
                curves[col] = predicted
                with np.errstate(over="ignore", invalid="ignore"):
                    residuals.append((predicted - measured) / sigma)
                if not np.isfinite(residuals[-1]).all():
                    raise RuntimeError(f"nonfinite weighted residual for {col}")
                if not train:
                    continue
                samples = [run[derivatives[p][index]] for p in names]
                tangent = np.column_stack([np.interp(t, run.t, v) for v in samples])
                with np.errstate(over="ignore", invalid="ignore"):
                    jacobians.append(tangent / sigma[:, None])
                if not np.isfinite(jacobians[-1]).all():
                    raise RuntimeError(f"nonfinite weighted sensitivity for {col}")
                if precision:
                    # Binary32 round-to-nearest storage of the two samples.
                    # Interpolate absolute values first. Opposite signs can
                    # cancel in a tangent without cancelling its error.
                    u = float(np.finfo(np.float32).eps) / 2
                    magnitude = np.column_stack([np.interp(t, run.t, np.abs(v)) for v in samples])
                    rounding = magnitude * (u / (1 - u)) + 2.0**-150
                    with np.errstate(over="ignore"):
                        errors = rounding / sigma[:, None] * widths
                    # The Frobenius norm bounds the operator norm. Use hypot
                    # so a large but finite column does not overflow a square.
                    storage_error = float(np.hypot(storage_error, np.hypot.reduce(errors.ravel())))
                    if known_noise:
                        size = np.interp(t, run.t, np.abs(run[col]))
                        with np.errstate(over="ignore"):
                            error = (size * (u / (1 - u)) + 2.0**-150) / sigma
                            output_error = float(np.hypot(output_error, np.hypot.reduce(error)))
            predictions.append(curves)
        jac = np.vstack(jacobians) if jacobians else None
        return np.concatenate(residuals), jac, predictions, storage_error, output_error

    with ExitStack() as stack:
        prepared = [prepare(r, stack, train=True) for r in training]

        @lru_cache(maxsize=1)
        def at(x):
            return evaluate(prepared, x)

        attempts, masks = [], []
        if journal is not None:
            attempts, masks = journal.begin(provenance, base, prepared[0][0].options)
        for x in guesses[len(attempts):]:
            if journal is not None and journal.pause():
                return None
            attempt = {"start": x.tolist()}
            mask = None
            try:
                fit = least_squares(lambda v: at(tuple(v))[0].copy(), x,
                                    jac=lambda v: at(tuple(v))[1].copy(), bounds=limits.T,
                                    loss=loss, f_scale=f_scale)
                if (not np.isfinite(fit.cost) or not np.isfinite(fit.x).all()
                        or not np.isfinite(fit.optimality)):
                    raise RuntimeError("nonfinite cost, optimality or fitted parameters")
            except (EngineError, RuntimeError, np.linalg.LinAlgError, FloatingPointError) as error:
                attempt.update(success=False, message=str(error))
            else:
                attempt.update(success=bool(fit.success), status=int(fit.status), message=fit.message,
                               cost=float(fit.cost), optimality=float(fit.optimality),
                               evaluations=int(fit.nfev), coefficients=fit.x.tolist())
                if fit.success:
                    mask = [int(value) for value in fit.active_mask]
            attempts.append(attempt)
            masks.append(mask)
            if journal is not None:
                journal.append(attempt, mask, fit.fun if attempt["success"] else None)
        if journal is not None:
            if journal.pause():
                return None
            journal.finalizing = True
        # Resolve ties in the original order, including starts completed
        # by an earlier process. Active bounds belong to that same start.
        successful = (i for i, attempt in enumerate(attempts) if attempt["success"])
        best_index = min(successful, key=lambda i: attempts[i]["cost"], default=None)
        if best_index is None:
            raise RuntimeError(f"no starting guess completed the fit: {attempts}")
        best = attempts[best_index]
        coefficients = np.asarray(best["coefficients"])
        residual, jac, predictions, storage_error, output_error = evaluate(prepared, coefficients, precision=True)
    # Only the physical states are needed on validation runs. A large
    # unmeasured sensitivity can hit BOUND even on a constant trajectory.
    held = []
    for record in held_out:
        with ExitStack() as stack:
            validation = prepare(record, stack, train=False)
            held.extend(evaluate([validation], coefficients)[2])

    for attempt in attempts:
        if attempt["success"]:
            attempt["cost_delta"] = float(attempt["cost"] - best["cost"])
            distance = (np.array(attempt["coefficients"]) - coefficients) / widths
            attempt["scaled_distance"] = float(np.linalg.norm(distance))
    s, correlation, diagnostics, uncertainty = _local_diagnostics(
        jac, widths, names, masks[best_index], loss, storage_error, perturbation, best_index,
        (limits, coefficients, residual, output_error) if known_noise else None)
    return Estimate(dict(zip(names, coefficients.tolist())), attempts, predictions, held, s, correlation,
                    jac, diagnostics, provenance, uncertainty)

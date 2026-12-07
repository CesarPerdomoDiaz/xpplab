"""Finite-time basin sampling for hyperbolic sinks in planar polynomial ODEs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ._engine import EngineError
from .builder import ModelBuilder
from .model import Model
from .sensitivity import _parse


_OPTIONS = {"meth", "dt", "nout", "total", "t0", "bound", "maxstor"}


def _polynomial(node, names):
    kind = node[0]
    if kind == "id":
        return node[1] in names
    if kind == "num":
        return np.isfinite(float(node[1]))
    if kind == "neg":
        return _polynomial(node[1], names)
    if kind != "bin":
        return False
    _, operator, left, right = node
    if operator == "/":
        return (right[0] == "num" and np.isfinite(float(right[1]))
                and float(right[1]) != 0 and _polynomial(left, names))
    if operator == "^":
        return (right[0] == "num" and float(right[1]).is_integer()
                and float(right[1]) >= 0 and _polynomial(left, names))
    return operator in {"+", "-", "*"} and _polynomial(left, names) and _polynomial(right, names)


def _planar_source(path):
    source = Path(path).read_bytes()
    with ModelBuilder(source) as draft:
        declarations = draft.items
    names, equations = set(), []
    for item in declarations:
        if item.kind in {"blank", "comment", "done", "trailer"}:
            continue
        if item.kind not in {"ode", "fixed", "par", "number", "init", "option"} or not item.fields:
            raise ValueError(f"line {item.first_line}: expected a planar autonomous polynomial ODE")
        for key, expression in item.fields:
            name = source[slice(*key)].decode().lower()
            value = source[slice(*expression)].decode().strip()
            if item.kind == "option":
                if name not in _OPTIONS:
                    raise ValueError(f"line {item.first_line}: unsupported basin model option {name}")
            elif item.kind != "init":
                names.add(name)
            if item.kind in {"fixed", "ode"}:
                equations.append(_parse(value))
            elif item.kind in {"init", "par", "number"} and not np.isfinite(float(value)):
                raise ValueError("use finite numerical parameters and initial conditions")
    if "t" in names or not all(_polynomial(eq, names) for eq in equations):
        raise ValueError("expected autonomous polynomial equations with declared names")
    return source


@dataclass
class BasinGrid:
    """Arrays are indexed [vertical, horizontal]. Zero denotes unresolved, -1 unsampled."""

    states: list
    axes: list
    equilibria: list
    labels: np.ndarray
    status: np.ndarray
    last_time: np.ndarray
    final_state: np.ndarray
    failures: list
    options: dict
    parameters: dict
    engine_version: str


def equilibrium_basins(path, axes, guesses, *, radii, dwell, settings=None, refine=False,
                       stability_tol=1e-6):
    """Classify sampled initial states by sustained proximity to a verified sink.

    Supply both state axes in plot order, a full initial Newton guess for
    each sink, and positive radii in the same coordinate order. Each run
    starts independently and must store its physical end time. All samples
    bracketing the final dwell interval must lie in one sink's box. Positive
    labels correspond to guesses in input order. Zero is unresolved. The
    real part of every sink eigenvalue must be below -stability_tol in inverse
    model time units. Modes too near zero cannot certify an attracting target.

    With refine=True, first simulate every other point on odd-sized axes.
    Simulate the remaining points only in cells with disagreeing or unresolved
    corners. Homogeneous-corner interiors remain explicitly unsampled (-1).
    """
    source = _planar_source(path)
    names = [name.upper() for name in axes]
    grid = [np.asarray(axis, dtype=float) for axis in axes.values()]
    if (len(set(names)) != 2 or len(names) != 2 or any(
            axis.ndim != 1 or len(axis) < 2 or not np.isfinite(axis).all()
            or np.any(np.diff(axis) <= 0) for axis in grid)):
        raise ValueError("provide two finite, strictly increasing state axes")
    if refine and any(len(axis) % 2 == 0 for axis in grid):
        raise ValueError("coarse-to-fine sampling needs odd-sized axes")
    radii = np.asarray(radii, dtype=float)
    if radii.shape != (2,) or not np.all(np.isfinite(radii) & (radii > 0)):
        raise ValueError("give a positive finite classification radius for each axis")
    if not np.isfinite(dwell) or dwell <= 0:
        raise ValueError("dwell must be positive and finite")
    if not np.isfinite(stability_tol) or stability_tol <= 0:
        raise ValueError("stability tolerance must be positive and finite")
    settings = settings or {}
    with Model.from_text(source.decode("utf-8")) as m:
        if set(names) != set(m.variables):
            raise ValueError("axes must name all states of a planar model")
        allowed = _OPTIONS | {p.lower() for p in m.parameters}
        if any(key.lower() not in allowed for key in settings):
            raise ValueError("use model parameters and ordinary integration options in settings")
        m.set(**settings)
        if m.get("METH") != "rungekutta" or m.get("DT") <= 0 or m.get("TOTAL") < dwell:
            raise ValueError("use forward RK4 with a duration covering the dwell interval")
        parameters = dict(m.parameters)
        options = {k: m.get(k) for k in sorted(_OPTIONS)}
        roots, centers = [], []
        for guess in guesses:
            if {k.upper() for k in guess} != set(names) or not np.isfinite(list(guess.values())).all():
                raise ValueError("each equilibrium guess must specify both finite state values")
            eq = m.equilibrium(guess)
            center = np.array([eq[n] for n in names])
            residual = np.max(np.abs(m.rhs(eq.values)))
            linear = m.linearize(eq.values)
            if (not np.isfinite(center).all() or not np.isfinite(linear.eigenvalues).all()
                    or not np.all(linear.eigenvalues.real < -stability_tol)
                    or not residual <= m.get("NEWT_TOL")):
                raise ValueError(f"guess {guess} did not locate a hyperbolic sink")
            if any(np.all(np.abs(c - center) <= 2 * radii) for c in centers):
                raise ValueError("sink classification boxes overlap")
            centers.append(center)
            roots.append({"state": center.tolist(), "eigenvalues": [[z.real, z.imag] for z in linear.eigenvalues],
                          "rhs_max_abs": float(residual)})
        if not roots:
            raise ValueError("give at least one equilibrium guess")
        width, height = map(len, grid)
        labels = np.full((height, width), -1, dtype=int)
        status = np.full((height, width), "unsampled", dtype=object)
        last = np.full((height, width), np.nan)
        final = np.full((height, width, 2), np.nan)
        failures = []
        engine_version = m._engine.version

        def sample(row, col):
            initial = {names[0]: grid[0][col], names[1]: grid[1][row]}
            try:
                run = m.run(**initial)
            except EngineError as exc:
                if not exc.diagnostics:
                    raise
                run = m.last_run()
            diag = run.diagnostics
            labels[row, col] = 0
            status[row, col] = diag["status"]
            values = np.column_stack([run[n] for n in names])
            if len(run):
                last[row, col], final[row, col] = run.t[-1], values[-1]
            if diag["status"] != "completed":
                failures.append({"row": row, "column": col, "diagnostics": diag})
                return
            if (len(run) < 2 or not np.all(np.isfinite(run.t)) or np.any(np.diff(run.t) <= 0)
                    or not np.isfinite(values).all()
                    or run.t[-1] != np.float32(diag["requested_end_time"])):
                status[row, col] = "incomplete_output"
                return
            start = np.searchsorted(run.t, np.float32(diag["requested_end_time"] - dwell), side="right") - 1
            if start < 0 or start >= len(run) - 1:
                status[row, col] = "incomplete_output"
                return
            for label, center in enumerate(centers, 1):
                if np.all(np.abs(values[start:] - center) <= radii):
                    labels[row, col] = label
                    return

        stride = 2 if refine else 1
        for row in range(0, height, stride):
            for col in range(0, width, stride):
                sample(row, col)
        if refine:
            for row in range(0, height - 1, 2):
                for col in range(0, width - 1, 2):
                    corners = labels[row:row+3:2, col:col+3:2]
                    if corners.min() == corners.max() and corners.min() > 0:
                        continue
                    for y, x in np.argwhere(labels[row:row+3, col:col+3] == -1):
                        sample(row + y, col + x)
    return BasinGrid(names, grid, roots, labels, status, last, final, failures, options, parameters, engine_version)

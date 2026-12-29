"""Step, tolerance and method comparisons on ordinary physical-time output."""

from __future__ import annotations

from collections.abc import Mapping
from os import PathLike

import numpy as np

from ._engine import EngineError
from .model import Trajectory, load


def refinement_runs(model: str | PathLike, cases: Mapping[str, Mapping]) -> dict[str, Trajectory]:
    """Run each named settings dictionary from a fresh copy of the same model.

    The returned trajectories retain the ordinary engine diagnostics, including
    valid samples when a numerical failure stopped a run. Invalid settings and
    loading errors raise immediately. Cases may vary parameters, initial states
    and ordinary solver options. Poincaré output has a different time contract.
    """
    results = {}
    for label, settings in cases.items():
        with load(model) as m:
            m.set(**settings)
            if m.get_option("POIMAP"):
                raise ValueError(f"{label}: use an ordinary trajectory with POIMAP off")
            try:
                trajectory = m.run()
            except EngineError as exc:
                if not exc.diagnostics:
                    raise
                trajectory = m.last_run()
            if not trajectory.diagnostics:
                raise ValueError(f"{label}: expected ordinary-run diagnostics")
            results[label] = trajectory
    return results


def sampled_difference(run: Trajectory, reference: Trajectory, column: str, times) -> np.ndarray:
    """Return run minus reference in column units at specified stored times.

    Both inputs must be completed ordinary physical-time trajectories from
    refinement_runs. Times must increase and occur in both records at the
    precision of XPPAUT's float32 output. A repeated event time is ambiguous.
    Request the same output grid with DT and NOUT when refining a smooth
    solution. Compare event sequences or integral observables separately.
    """
    grid = np.asarray(times, dtype=float)
    if grid.ndim != 1 or grid.size == 0 or not np.isfinite(grid).all():
        raise ValueError("give a nonempty one-dimensional grid of finite physical times")
    # The engine stores its samples as floats before copying them to Python.
    grid = grid.astype(np.float32).astype(float)
    if not np.isfinite(grid).all() or np.any(np.diff(grid) <= 0):
        raise ValueError("times must be distinct and increasing at output precision")

    def samples(trajectory):
        diagnostics = trajectory.diagnostics or {}
        if diagnostics.get("status") != "completed":
            raise ValueError(f"cannot compare an incomplete run ({diagnostics.get('status')})")
        t = trajectory.t
        if not np.isfinite(t).all() or np.any(np.diff(t) < 0):
            raise ValueError("expected finite physical times in increasing order")
        left = np.searchsorted(t, grid)
        right = np.searchsorted(t, grid, side="right")
        if np.any(right - left != 1):
            raise ValueError("each requested time must occur exactly once in both stored runs")
        values = trajectory[column][left]
        if not np.isfinite(values).all():
            raise ValueError(f"{column} contains a nonfinite comparison sample")
        return values

    return samples(run) - samples(reference)

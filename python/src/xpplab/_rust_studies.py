"""Fixed-step study and sample-statistic reports on the shared Rust model."""
from __future__ import annotations


def _controls(steps, dt):
    from .rust import _finite
    options = ["--steps", str(steps)]
    if dt is not None:
        options += ["--dt", repr(_finite(dt))]
    return options


class RustStudiesMixin:
    def bvp_report(self, *, end=None, grid=None, tolerance=1e-8, max_iterations=16, at=None):
        """Shoot between physical endpoints using every boundary condition in the source."""
        from .rust import _finite
        with self._lock:
            start = self.get("t0")
            dt = self.get("dt")
            if end is None:
                end = start + (self.get("total") if dt > 0 else -self.get("total"))
            if dt == 0:
                raise ValueError("the boundary observation step must be nonzero")
            if grid is None:
                grid = max(1, int(abs((_finite(end)-start)/dt) + 0.5))
            return self._science("bvp", ["--t0", repr(start), "--end", repr(_finite(end)),
                                "--grid", str(grid), "--tol", repr(_finite(tolerance)),
                                "--iterations", str(max_iterations)], at)

    def bvp(self, *, max_iterations=0, tolerance=0.0, epsilon=0.0):
        """Solve the boundary problem, update converged initial states and return its trajectory."""
        from . import _engine as E
        from .model import Trajectory
        import numpy as np
        if epsilon:
            raise ValueError("Rust shooting selects its finite-difference increment internally")
        with self._lock:
            report = self.bvp_report(max_iterations=max_iterations or 16, tolerance=tolerance or 1e-8)
            if report["termination"] != "completed":
                error = E.EngineError(report.get("message") or report["termination"], E.ERR_NUMERIC)
                error.diagnostics = report
                raise error
            data = {"T": np.asarray(report["times"], dtype=float)}
            data.update(zip(self.variables, np.asarray(report["states"], dtype=float).T))
            self.set(**dict(zip(self.variables, report["states"][0])))
            diagnostics = dict(report, event=0, status=report["termination"], shooting_status=report["status"])
            self._last = Trajectory(data, diagnostics=diagnostics)
            return self._last

    def trajectory_study(self, name, values, *, kind="parameter", steps=256, dt=None, at=None):
        """Integrate independent parameter or initial-condition trials from the same snapshot.

        Each trial includes its actual status and last observed state. Failed trials
        do not supply a successful endpoint. Remaining trials can still complete.
        """
        from .rust import _numbers
        return self._science("study", [*_controls(steps, dt), "--kind", kind, "--name", name,
                                       "--values", _numbers(values)], at)

    def convergence_study(self, *, steps=32, dt=None, levels=3, at=None):
        """Compare a fixed-step continuous trajectory at common points on dyadic grids."""
        return self._science("convergence", [*_controls(steps, dt), "--levels", str(levels)], at)

    def trajectory_statistics(self, x, y=None, *, steps=256, dt=None, bins=16,
                              max_lag=None, frequencies=(), at=None):
        """Measure centered population moments, discrete extrema and Fourier components.

        A positive correlation lag compares x[i] with y[i+lag]. All lags use
        full-series means and normalization. Fourier frequencies are in cycles
        per time unit and use the negative exponential divided by sample count.
        Maps use iterations for time. Constant-series correlations are undefined.
        """
        from .rust import _numbers
        options = [*_controls(steps, dt), "--x", x, "--bins", str(bins)]
        if y is not None:
            options.extend(["--y", y])
        if max_lag is not None:
            options.extend(["--max-lag", str(max_lag)])
        frequencies = _numbers(frequencies)
        if frequencies:
            options.extend(["--frequencies", frequencies])
        return self._science("statistics", options, at)

"""Fixed-step study and sample-statistic reports on the shared Rust model."""
from __future__ import annotations


def _controls(steps, dt):
    from .rust import _finite
    options = ["--steps", str(steps)]
    if dt is not None:
        options += ["--dt", repr(_finite(dt))]
    return options


class RustStudiesMixin:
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

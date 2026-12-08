"""Adapt the native phase report to the shared Python table conventions."""
import numpy as np

from . import _engine as E
from .analysis import Table, _phase_interaction_grid


def _inputs(reduction, strength, detuning):
    interaction, period = _phase_interaction_grid(reduction)
    if not (np.isfinite(interaction).all() and np.isfinite(strength) and np.isfinite(detuning)):
        raise E.EngineError("phase drift requires finite interaction values and settings", E.ERR_RANGE)
    return interaction.tolist(), period


def _wrap(phase):
    w = np.fmod(phase, 1.)
    return np.where(w >= .5, w - 1., np.where(w < -.5, w + 1., w))


class RustPhaseMixin:
    def phase_locks(self, reduction: Table, *, strength: float, detuning: float = 0.) -> Table:
        """Classify isolated periodic cubic zeros using the native phase drift."""
        interaction, period = _inputs(reduction, strength, detuning)
        report = self.phase_drift(interaction, period, strength=strength, detuning=detuning)
        locks = report["locks"]
        n = len(interaction)
        rows = max(n + 1, len(locks))
        data = {col: np.full(rows, np.nan) for col in ("phase", "drift", "locked", "stability")}
        data["phase"][:n+1] = np.arange(n + 1) / n
        data["drift"][:n+1] = [*report["drift_samples"], report["drift_samples"][0]]
        for i, lock in enumerate(locks):
            data["locked"][i] = lock["phase"]
            data["stability"][i] = lock["stability"]
        return Table(data, title="Detuned phase locks")

    def phase_comparison(self, reduction: Table, full, *, strength: float, lag: str = "LAG",
                         detuning: float = 0., amplitudes: tuple[str, str] | None = None) -> Table:
        """Compare a full trajectory to integration of its native reduced drift."""
        interaction, period = _inputs(reduction, strength, detuning)
        if amplitudes is not None and len(amplitudes) != 2:
            raise ValueError("provide two amplitude columns")
        time, observed, *radii = [np.asarray(full[k], dtype=float)
                                  for k in ("T", lag, *(amplitudes or ()))]
        if time.ndim != 1 or any(v.shape != time.shape for v in [observed, *radii]):
            raise ValueError("trajectory columns must be one-dimensional and the same length")
        if (len(time) < 2 or not all(np.isfinite(v).all() for v in [time, observed, *radii])
                or np.any(time[1:] <= time[:-1])):
            raise E.EngineError("phase comparison requires finite values and increasing times", E.ERR_RANGE)
        report = self.phase_drift(interaction, period, strength=strength, detuning=detuning,
                                  initial=float(observed[0]), times=time.tolist())
        reduced = np.asarray(report["phases"])
        obs = _wrap(observed)
        data = dict(time=time.copy(), reduced=reduced, observed=obs, phase_error=_wrap(obs-reduced))
        if radii:
            data.update(amplitude_1=radii[0].copy(), amplitude_2=radii[1].copy())
        return Table(data, title="Phase comparison")

"""Estimate modal damping from adjacent positive displacement maxima."""
import numpy as np
from xpplab import Table


def ringdown(model, displacement, equilibrium, minimum_amplitude):
    """Measure positive peak pairs around the supplied equilibrium."""
    data = model.last_run()
    t = np.asarray(data["T"], dtype=float)
    y = np.asarray(data[displacement], dtype=float) - equilibrium
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(y)) or np.any(np.diff(t) <= 0):
        raise ValueError("use finite displacement samples at strictly increasing times")
    if not np.isfinite(minimum_amplitude) or minimum_amplitude < 0:
        raise ValueError("minimum amplitude must be finite and nonnegative")
    if len(y) > 2:
        starts = np.r_[0, np.flatnonzero(np.diff(y) != 0) + 1]
        level = y[starts]
        flat_peak = ((level[1:-1] > level[:-2]) & (level[1:-1] > level[2:]) &
                     (level[1:-1] > minimum_amplitude) & (np.diff(starts)[1:] > 1))
        if np.any(flat_peak):
            raise ValueError("a flat peak has no resolved maximum; check sampling or clipping")
    peak = np.flatnonzero((y[1:-1] > y[:-2]) & (y[1:-1] > y[2:])) + 1
    left = t[peak] - t[peak - 1]
    right = t[peak + 1] - t[peak]
    # Local quadratic in time about each peak, including unequal sample spacing.
    rising = (y[peak] - y[peak - 1]) / left
    falling = (y[peak + 1] - y[peak]) / right
    curvature = (falling - rising) / (left + right)
    slope = rising + curvature * left
    shift = -slope / (2 * curvature)
    peak_time = t[peak] + shift
    amplitude = y[peak] + shift * slope / 2
    keep = (amplitude[:-1] > minimum_amplitude) & (amplitude[1:] > minimum_amplitude)
    if not np.any(keep):
        raise ValueError("need two successive resolved positive peaks above the amplitude floor")
    period = np.diff(peak_time)[keep]
    decrement = np.log(amplitude[:-1][keep]) - np.log(amplitude[1:][keep])
    scale = np.hypot(2*np.pi, decrement)
    return Table({"peak_time": peak_time[1:][keep], "amplitude": amplitude[1:][keep],
                  "period": period, "log_decrement": decrement, "damping_ratio": decrement / scale,
                  "natural_frequency_rad_s": scale / period}, title=f"Free vibration of {displacement}")

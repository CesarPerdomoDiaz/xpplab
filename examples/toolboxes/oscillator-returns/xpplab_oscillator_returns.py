"""Section return intervals from a sampled trajectory."""

import numpy as np
from xpplab import Table


def return_intervals(model, variable, level, ascending):
    """Interpolate signed crossings and return the time since the previous one."""
    trajectory = model.last_run()
    t = np.asarray(trajectory["T"], dtype=float)
    y = np.asarray(trajectory[variable], dtype=float) - level
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(y)) or np.any(np.diff(t) <= 0):
        raise ValueError("return intervals need finite samples at strictly increasing times")
    if not ascending:
        y = -y
    # A sampled run may hit the section exactly or stay there for several
    # samples. Require points on opposite sides, so a tangency never counts.
    off = np.flatnonzero(y != 0)
    left, right = off[:-1], off[1:]
    selected = (y[left] < 0) & (y[right] > 0)
    left, right = left[selected], right[selected]
    if len(left) < 2:
        raise ValueError("need at least two crossings in the selected direction")
    crossings = t[left] - y[left] / (y[right] - y[left]) * (t[right] - t[left])
    hit = right > left + 1
    crossings[hit] = t[left[hit] + 1]  # first recorded instant on the section
    return Table({"crossing_time": crossings[1:], "return_interval": np.diff(crossings)},
                 title=f"Return intervals of {variable} at {level:g}")

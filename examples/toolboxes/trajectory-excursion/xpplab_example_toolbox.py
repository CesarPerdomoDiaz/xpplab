"""A reference analysis using the stored XPP Lab trajectory."""

import numpy as np
from xpplab import Table


def excursion(model, variable):
    """Return the running difference between the maximum and minimum."""
    trajectory = model.last_run()
    values = trajectory[variable]
    running_range = np.maximum.accumulate(values) - np.minimum.accumulate(values)
    return Table({"time": trajectory["T"], "excursion": running_range},
                 title=f"Cumulative excursion of {variable}")

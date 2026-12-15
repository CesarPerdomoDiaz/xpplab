"""Compare scheduling modes on short ODE and discrete trajectories, one method at a time."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

import numpy as np

from xpplab.studies import run_grid

from study import agree


METHODS = ("euler", "modeuler", "rungekutta", "adams", "gear", "backeul", "qualrk",
           "stiff", "cvode", "5dp", "83dp", "2rb", "ymp", "discrete")

OSCILLATOR = """par r=1
x'=y
y'=-r*r*x
init x=.5,y=0
@ total=2,dt=.03125
done
"""
MAP = "par r=1\nx(t+1)=r*x\ninit x=.5\n@ total=5,meth=discrete\ndone\n"


def check(folder, method):
    discrete = method == "discrete"
    args = (MAP if discrete else OSCILLATOR, ("r", .5, 1.5, 4), ("X", .5, 1, 2), "X")
    kwargs = dict(values={"meth": method}, workdir=folder, measure="final")
    serial = run_grid(*args, **kwargs)
    parallel = run_grid(*args, workers=2, **kwargs)
    early = run_grid(*args, max_trials=3, **kwargs)
    if not serial.complete or not parallel.complete or early.stop != "budget":
        raise RuntimeError(f"Unexpected termination with {method}")
    agree(serial, parallel)
    agree(serial, early.resume())
    snapshots = serial.record["diagnostics"]
    if any(d["method"] != method for d in snapshots):
        raise RuntimeError(f"Requested and effective methods differ for {method}")
    time = np.array([d["last_sample_time"] for d in snapshots]).reshape(serial.values.shape)
    rates = np.linspace(*args[1][1:])
    x0 = np.linspace(*args[2][1:])[:, None]
    exact = x0 * (rates**time if discrete else np.cos(rates * time))
    return {"matched_cells": serial.completed, "last_time_range": [float(time.min()), float(time.max())],
            "max_abs_error": float(np.max(np.abs(serial.values - exact)))}


def main():
    with tempfile.TemporaryDirectory() as folder:
        result = {method: check(Path(folder), method) for method in METHODS}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

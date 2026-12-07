"""Compare physical-time samples, recorded hybrid events, and delayed optical power."""

import json
import tempfile
from pathlib import Path

import numpy as np

import xpplab as xs
from xpplab.verification import refinement_runs, sampled_difference


def neuron():
    cases = {
        "rk": {"meth": "rungekutta", "dt": 0.0025, "nout": 100},
        "refined": {"meth": "rungekutta", "dt": 0.00125, "nout": 200},
        "gear": {"meth": "gear", "toler": 1e-7},
    }
    runs = refinement_runs(xs.example("hhred.ode"), cases)
    grid = np.arange(161) / 4
    change = sampled_difference(runs["rk"], runs["refined"], "V", grid)
    return {"max_voltage_change": float(np.max(np.abs(change))),
            "common_samples": len(grid),
            "diagnostics": {k: v.diagnostics for k, v in runs.items()}}


def drinking_duck(directory):
    source = Path(xs.example("duck.ode")).read_text()
    guard = "xdot=0;mu=mutot}"
    if source.count(guard) != 1:
        raise ValueError("the drinking-duck reset declaration has changed")
    # Record the post-reset state at the event, independent of the output grid.
    model = directory / "duck_with_dips.ode"
    model.write_text(source.replace(guard, "xdot=0;mu=mutot;out_put=1}"))
    cases = {str(dt): {"dt": dt, "toler": 1e-8} for dt in (0.25, 0.125)}
    runs = refinement_runs(model, cases)
    result = {}
    for label, run in runs.items():
        if run.diagnostics["status"] != "completed":
            raise RuntimeError(run.diagnostics)
        reset = (abs(run["MU"] - 0.4) < 1e-7) & (run["XDOT"] == 0)
        # Independently integrated, event-resolved DOP853/Radau reference.
        np.testing.assert_allclose(run.t[reset], [93.424597, 446.099205, 798.773816],
                                   atol=0.002, rtol=0)
        np.testing.assert_allclose(run["X"][reset], 1.6, atol=2e-6, rtol=0)
        result[label] = {"event_times": run.t[reset].tolist(),
                         "reset_angles": run["X"][reset].tolist(),
                         "reset_mass": run["MU"][reset].tolist(),
                         "reset_speed": run["XDOT"][reset].tolist()}
    # Both trajectories are continuous in this first-swing interval.
    angle = sampled_difference(runs["0.25"], runs["0.125"], "X", np.arange(81))
    result["first_swing_max_angle_change"] = float(np.max(np.abs(angle)))
    return result


def optical_cavity():
    cases = {str(dt): {"dt": dt, "total": 200, "trans": 0, "maxstor": 70000}
             for dt in (0.0125, 0.00625, 0.003125)}
    runs = refinement_runs(xs.example("fr.ode"), cases)
    result = {}
    for label, run in runs.items():
        if run.diagnostics["status"] != "completed":
            raise RuntimeError(run.diagnostics)
        span = (run.t >= 150) & (run.t <= 200)
        t = run.t[span]
        if len(t) < 2 or (t[0], t[-1]) != (150, 200):
            raise ValueError("the stored output did not cover the averaging interval")
        power = run["FR"]**2 + run["FI"]**2
        p = power[span]
        mean = np.sum(np.diff(t) * (p[1:] + p[:-1]) / 2) / (t[-1] - t[0])
        result[label] = {"power_at_50": float(power[np.flatnonzero(run.t == 50).item()]),
                         "mean_power_150_200": float(mean)}
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps({"hhred": neuron(), "duck": drinking_duck(Path(work)),
                          "cavity": optical_cavity()}, indent=2, allow_nan=False))

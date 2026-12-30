"""Separate a finite-rate return gap from equilibrium multiplicity using two scalar controls."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
from uuid import uuid4

import numpy as np

from xpplab.sweeps import read_sweep, run_sweep


HERE = Path(__file__).resolve().parent
FOLD = 2 / (3 * math.sqrt(3))
EPS32 = float(np.finfo(np.float32).eps)


def root(a, upper):
    """Selected attracting equilibrium of x' = a + x - x^3 away from a fold."""
    scale = 2 / math.sqrt(3)
    if abs(a) > FOLD:
        return math.copysign(scale * math.cosh(math.acosh(abs(a) / FOLD) / 3), a)
    if abs(a) == FOLD:
        raise ValueError("The fold itself is nonhyperbolic")
    angle = math.acos(a / FOLD) / 3
    return scale * math.cos(angle if upper else angle + 2 * math.pi / 3)


def endpoint(study):
    return np.array([trial["end"]["X"] for trial in study.record["trials"]])


def check_cubic(study, *, descending, carry, settled):
    a = study.coordinates
    state = endpoint(study)
    # Reset trials all begin on the same side. With carryover each
    # monotone leg begins in its own unique-equilibrium region.
    upper = np.array([(leg == "return" and carry) != descending for leg in study.legs])
    targets = np.array([root(z, high) for z, high in zip(a, upper)])
    if not (np.all(1 - 3 * targets**2 < 0) and max(abs(a + targets - targets**3)) < 5e-15):
        raise AssertionError("Analytical branch check failed")
    changes = np.flatnonzero(np.signbit(state[1:]) != np.signbit(state[:-1]))
    if len(changes) != 2:
        raise AssertionError("Expected one sign switch per leg")
    intervals = [[float(a[k]), float(a[k+1])] for k in changes]
    residual = float(max(abs(a + state - state**3)))
    exact_error = float(max(abs(state - targets)))
    stored_error = float(max(abs(study.values - targets)))
    if settled:
        if exact_error > 1e-9 or residual > 1e-9 or stored_error > EPS32:
            raise AssertionError("Endpoint has not reached the selected analytical root")
        if carry:
            for interval in intervals:
                if not min(map(abs, interval)) < FOLD < max(map(abs, interval)):
                    raise AssertionError("Switch does not bracket the analytical fold")
        elif np.any(study.return_gaps != 0.):
            raise AssertionError("Reset visits disagree at the same parameter")
    elif not all(min(map(abs, interval)) > FOLD for interval in intervals):
        raise AssertionError("The short-hold control no longer demonstrates delayed switching")
    return dict(switches=intervals, max_residual=residual, max_distance_to_static_target=exact_error,
                max_stored_distance=stored_error, settled_control=settled)


def check_lag(study, hold):
    """A system with only one attracting equilibrium can have a finite return gap."""
    x = -1.25
    exact = []
    for a in study.coordinates:
        x = a + (x-a) * math.exp(-hold)
        exact.append(x)
    h = study.record["settings"]["options"]["DT"]
    decay = 1 - h + h*h/2 - h**3/6 + h**4/24
    # Invariant interval [-1.25, .5], one-step exponential remainder,
    # and propagation of all previous errors by the RK4 contraction.
    bound = 1.75 * h**5 / (120 * (1 - decay))
    bound += float(64 * np.finfo(float).eps * study.completed * round(hold / h))
    error = float(max(abs(endpoint(study) - exact)))
    stored = float(max(abs(study.values - exact)))
    if error > bound or stored > bound + EPS32:
        raise AssertionError("Linear hold differs from the exact relaxation map")
    return dict(max_endpoint_error=error, max_stored_error=stored, endpoint_allowance=bound)


def plot(path, runs):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10.6, 7.3), layout="constrained")
    panels = fig.subplots(2, 2)
    blue, red, green = "#145586", "#b74721", "#167359"
    for ax, name, hold in zip(panels[0], ("short", "held"), (2, 80)):
        s = runs[name]
        mid = s.completed // 2
        ax.axvspan(-FOLD, FOLD, color="#e0e8ec")
        ax.text(0, .04, "Two stable equilibria", ha="center", color="#435361", fontsize=9)
        for span, label, color, marker in [(slice(None, mid+1), "Outbound", blue, ">"),
                                           (slice(mid, None), "Return", red, "<")]:
            ax.plot(s.coordinates[span], s.values[span], color=color, label=label,
                    marker=marker, markersize=4, markevery=4)
        ax.set(title=f"Cubic equilibrium model, hold time {hold}", ylabel="End state x",
               ylim=(-1.36, 1.36))
        ax.legend(loc="upper left", frameon=False, fontsize=9)
    for name, label, color in [("held", "Carry endpoint", green), ("reset", "Reset state", blue)]:
        s = runs[name]
        panels[1, 0].plot(s.coordinates[:len(s.return_gaps)], s.return_gaps, color=color, label=label)
    panels[1, 0].set(title="Cubic model at hold time 80", ylabel="Return minus outbound", ylim=(-.12, 2.45))
    panels[1, 0].legend(loc="upper center", ncols=2, frameon=False, fontsize=9)
    for hold, color in [(.125, red), (1, blue), (8, green)]:
        s = runs[f"lag-{hold}"]
        panels[1, 1].plot(s.coordinates[:len(s.return_gaps)], s.return_gaps, color=color,
                          label=f"Hold {hold}")
    panels[1, 1].set(title="Linear relaxation with one stable equilibrium", ylabel="Return minus outbound")
    panels[1, 1].legend(loc="upper right", frameon=False, fontsize=9)
    for ax in panels.flat:
        ax.set(xlabel="Parameter a", xlim=(-.51, .51))
        ax.grid(axis="y", alpha=.2)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=160)


def study(output, *, figure=False):
    folder = Path(output).resolve() / ("ordered-" + uuid4().hex)
    folder.mkdir(parents=True)
    for name in ("study.py", "cubic.ode", "lag.ode"):
        shutil.copyfile(HERE / name, folder / name)

    runs, results = {}, {}

    def record(name, s, evidence):
        if not s.complete or s.counts["measured"] != len(s.coordinates):
            raise RuntimeError(f"Incomplete sweep {s.path}")
        if s.path.with_suffix(".csv").read_text(encoding="utf-8") != s.to_csv():
            raise AssertionError("The exported visits differ from the reopened study")
        center = len(s.return_gaps) // 2
        runs[name] = s
        settings = s.record["settings"]["options"]
        results[name] = dict(study=s.path.name, stepsize=settings["DT"], hold=settings["TOTAL"],
                             visits=s.completed, carry=s.record["continue_runs"],
                             center_return_gap=float(s.return_gaps[center]),
                             largest_abs_gap=float(max(abs(s.return_gaps))), **evidence)

    checkpoint = None
    for name, duration, dt, half in [("short", 2, 1/16, 20), ("intermediate", 10, 1/16, 20),
                                     ("coarse", 80, 1/16, 20), ("held", 80, 1/32, 20),
                                     ("longer", 160, 1/32, 20), ("denser", 80, 1/32, 40),
                                     ("descending", 80, 1/32, 20), ("reset", 80, 1/32, 20)]:
        grid = np.arange(-half, half+1) / (2*half)
        descending, carry = name == "descending", name != "reset"
        values = dict(total=duration, dt=dt, nout=round(.25 / dt))
        if descending:
            values["X"] = 1.25
            grid = grid[::-1]
        s = run_sweep(folder / "cubic.ode", "a", grid, "X", round_trip=True,
                      continue_runs=carry, values=values, workdir=folder,
                      max_trials=43 if name == "held" else None)
        if name == "held":
            checkpoint = s.path.name
            if s.stop != "budget" or s.counts["unrun"] != 38:
                raise AssertionError("Missing or incorrect checkpoint on the return leg")
            saved = s.path.read_bytes()
            s = read_sweep(s.path).resume()
            if s.record["verified"] != 43 or (folder / checkpoint).read_bytes() != saved:
                raise AssertionError("The prefix was not verified or the input changed")
            s.replay()
        record(name, s, check_cubic(s, descending=descending, carry=carry, settled=duration >= 80))
    np.testing.assert_array_equal(runs["held"].values, -runs["descending"].values)
    for name in ("coarse", "longer"):
        np.testing.assert_array_equal(runs["held"].values, runs[name].values)

    for duration in (.125, 1, 8, 32):
        s = run_sweep(folder / "lag.ode", "a", np.arange(-20, 21)/40, "X",
                      round_trip=True, continue_runs=True, values={"total": duration}, workdir=folder)
        record(f"lag-{duration}", s, check_lag(s, duration))
    if figure:
        plot(folder / "paths.png", runs)
    run = runs["held"].record
    software = {k: run["settings"][k] for k in ("engine", "api", "engine_sha256")}
    software.update({k: run[k] for k in ("xpplab", "numpy")})
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
    report = folder / "record.json"
    with report.open("x", encoding="utf-8") as file:
        json.dump(dict(software=software, fold=FOLD, results=results, checkpoint=checkpoint,
                       sha256=hashes), file, allow_nan=False, indent=2)
        file.write("\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", default="results/ordered-sweep")
    cli.add_argument("--plot", action="store_true", help="Also write paths.png using Matplotlib.")
    args = cli.parse_args()
    print(study(args.output, figure=args.plot))

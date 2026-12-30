"""Independent return and multiplier checks for the auto cycle manual example.

Run with PYTHONPATH=python/src and XPPLAB_ENGINE pointing to the tested
library. SciPy supplies both adaptive integrators, not the orbit to AUTO.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

import xpplab as xs


ODE = Path(__file__).resolve().parents[1] / "examples/classics/vanderpol.ode"
DT, PERIOD = .01301425, 6.663296


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def flow(t, state, mu):
    x, y, _ = state
    damping = mu * (1 - x * x)
    return y, damping * y - x, damping


def maximum(t, state, mu):
    return state[1]


maximum.direction = -1


def reference(mu, method="DOP853"):
    """Settle independently on the cycle, locating maxima by event roots."""
    # The second solver starts much closer to the cycle to save work.
    start, duration = ((.1, 84.) if method == "DOP853" else (2., 38.))
    sol = solve_ivp(flow, (0, duration), [start, 0., 0.], args=(mu,),
                    method=method, events=maximum, rtol=2e-12, atol=2e-14)
    require(sol.success and len(sol.t_events[0]) >= 5, "unresolved section returns")
    t, q = sol.t_events[0], sol.y_events[0]
    periods = np.diff(t)
    require(all(q[-3:, 0] > 0) and abs(periods[-2] - periods[-1]) < 2e-9
            and abs(q[-2, 0] - q[-1, 0]) < 2e-9, "unsettled maxima")
    # Liouville's formula and the exact neutral multiplier of a planar cycle.
    return dict(period=float(periods[-1]), maximum=float(q[-1, 0]),
                transverse=math.exp(q[-1, 2] - q[-2, 2]))


def inspect(point):
    """Match the actual parameter on this mesh, never just the row index."""
    num = reference(point.value)
    x, y = point.u0["X"], point.u0["Y"]
    shot = solve_ivp(flow, (0, point.period), [x, y, 0.], args=(point.value,),
                     method="DOP853", rtol=1e-13, atol=1e-14)
    require(shot.success and shot.t[-1] == point.period, "incomplete independent shot")
    require(point.stability_description == "stable" and 0 < num["transverse"] < 1,
            "unexpected or unresolved stability")
    require(point.floquet.radius == abs(point.multipliers[1]), "inconsistent multiplier")
    return dict(row=point.index + 1, mu=point.value, period=point.period,
                state=[x, y], transverse=point.floquet.radius,
                reference=num, period_error=abs(point.period - num["period"]),
                return_gap=float(np.max(abs(shot.y[:2, -1] - [x, y]))),
                transverse_error=abs(point.floquet.radius - num["transverse"]),
                integral_error=abs(math.exp(shot.y[2, -1]) - num["transverse"]))


def evaluate(ntst):
    with xs.load(ODE) as m:
        m.set(x=2.00862, y=0, mu=1)
        m.set_options(t0=0, trans=0, total=PERIOD, dt=DT, nout=1)
        sol = m.run()
        seed = m.auto.cycle_seed()
        require(seed.samples == len(sol) == 513 and seed.period == sol.t[-1]
                and seed.closure < 4e-6 and seed.moving == 2, "wrong seed")
        diagram = m.auto.start("periodic", "mu", ds=.02, dsmax=.02,
                               parmin=.5, parmax=3, nmax=10, npr=3, ntst=ntst,
                               ncol=4, epsl=1e-9, epsu=1e-9, epss=1e-9, itnw=12, itmx=20)
        require(len(diagram) == 10 and diagram.termination == "step_limit"
                and diagram[0].period == seed.period and diagram[0].stability_description == "unknown"
                and all(b.value > a.value and b.period > a.period for a, b in zip(diagram, diagram[1:])),
                "wrong branch or missing initial warning")
        rows = [inspect(p) for p in diagram[1:]]
        errors = {key: max(row[key] for row in rows) for key in
                  ("period_error", "return_gap", "transverse_error", "integral_error")}
        return dict(ntst=ntst, seed=asdict(seed), maxima=errors, corrected=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    controls = {method: reference(1., method) for method in ("DOP853", "Radau")}
    for k in ("period", "maximum", "transverse"):
        require(abs(controls["DOP853"][k] - controls["Radau"][k]) < 2e-9,
                f"independent controls disagree on {k}")
    studies = [evaluate(n) for n in (16, 32, 64)]
    report = dict(model_sha256=hashlib.sha256(ODE.read_bytes()).hexdigest(),
                  statement="Each corrected row is checked at its own mu. The seed can span multiple turns.",
                  controls=controls, runs=studies)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for run in studies:
        print(run["ntst"], run["maxima"])
    for key, bound in dict(period_error=1e-8, return_gap=1e-8,
                           transverse_error=1e-10, integral_error=1e-10).items():
        errors = [run["maxima"][key] for run in studies]
        require(errors[2] < bound and errors[2] < errors[1] < errors[0],
                f"mesh comparison unresolved for {key}: {errors}")


if __name__ == "__main__":
    main()

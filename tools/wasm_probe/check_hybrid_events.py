"""Verify drinking-duck event times and XPPAUT reset semantics. Prints JSON."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

from corpus_controls import ROOT, options, trace


def duck_rhs(t, y):
    mu, angle, speed = y
    mass_rate = -.015 * abs(speed) * min(50 * mu, 1)
    m1, m2 = 2 + mu, 2.4 - mu
    # 1 - cos(angle+.2) written without subtraction near the lower stop.
    torque = (-.5 * speed - (2.6*m1 - 2.5*m2) * math.sin(angle)
              + .001 / math.sin((angle + .2) / 2)**2
              - mass_rate * (2.6**2 - 2.5**2))
    return mass_rate, speed, torque / (m1*2.6**2 + m2*2.5**2)


def dip(t, y):
    return y[1] - 1.6


dip.direction = 1
dip.terminal = True


def oracle(method):
    times, segments = [], []
    start, state = 0., [.25, 1.5, 0.]
    while start < 1000:
        result = solve_ivp(duck_rhs, (start, 1000), state, method=method,
                           events=dip, rtol=2e-10, atol=2e-12, dense_output=True)
        if not result.success:
            raise RuntimeError(result.message)
        segments.append(result)
        if not len(result.t_events[0]):
            break
        t = result.t_events[0][0]
        if t <= start or len(times) >= 3:
            raise RuntimeError("Unexpected repeated crossing in the duck reference")
        times.append(t)
        start, state = t, [.4, 1.6, 0.]
    if len(times) != 3:
        raise ValueError(f"Expected three dips: {times}")
    return np.array(times), segments


def duck_runs(exe, name, reference, segments):
    original = (ROOT / f"engine/xppaut/ode/{name}.ode").read_text()
    events = original.replace("xdot=0;mu=mutot}", "xdot=0;mu=mutot;out_put=1}")
    baseline = trace(exe, original, {})
    outcomes = {}
    for label, settings in [("default", ""), ("tight", "@ toler=1e-8"),
                            ("half", "@ toler=1e-8,dt=.5"),
                            ("quarter", "@ toler=1e-8,dt=.25"),
                            ("eighth", "@ toler=1e-8,dt=.125")]:
        data = trace(exe, options(events, settings), {})
        if data[-1, 0] != 1000:
            raise ValueError("Incomplete duck trajectory")
        reset = (abs(data[:, 1] - .4) < 1e-7) & (data[:, 3] == 0)
        times = data[reset, 0]
        np.testing.assert_allclose(data[reset, 2], 1.6, rtol=0, atol=2e-6)
        if len(times) != 3:
            raise ValueError(f"Observed {len(times)} dips")
        if label == "default":
            np.testing.assert_array_equal(data[~reset], baseline)
        # Evaluate the unbroken first swing separately from accumulated
        # event/reset errors. Stop well before the first reference crossing.
        early = data[(~reset) & (data[:, 0] <= 80)]
        angle_error = np.max(np.abs(early[:, 2] - segments[0].sol(early[:, 0])[1]))
        outcomes[label] = {"dip_times": times.tolist(),
                           "time_errors": (times - reference).tolist(),
                           "early_angle_max_error": float(angle_error)}
    for label in ("quarter", "eighth"):
        if max(map(abs, outcomes[label]["time_errors"])) > .002:
            raise ValueError(f"{name}, {label}: dip time misses reference by more than .002")
        if outcomes[label]["early_angle_max_error"] > 2e-6:
            raise ValueError(f"{name}, {label}: first-swing angle missed the reference")
    return outcomes


def check_order(exe):
    # Two distinct guards can cross inside one output step. At a tie,
    # assignments are evaluated in declaration order.
    first = "global 1 t-.37 {y=1}"
    later = "global 1 t-.59 {y=2*y+1}"
    def final(flags):
        body = "x'=1\ny'=0\n" + "\n".join(flags) + "\n@ dt=.8,total=1.6\ndone\n"
        return trace(exe, body, {})[-1, 2]
    same = later.replace("t-.59", "t-.37")
    values = [final([first, later]), final([later, first]),
              final([first, same]), final([same, first])]
    np.testing.assert_equal(values, [3, 3, 3, 1])
    for step in (.13, .2):
        body = ("x'=1\nglobal 1 x-.37 {x=0;out_put=1}\n"
                f"@ dt={step},total=2.6\ndone\n")
        data = trace(exe, body, {})
        hits = data[(data[:, 1] == 0) & (data[:, 0] > 0), 0]
        np.testing.assert_allclose(hits, .37*np.arange(1, 8), rtol=0, atol=2e-5)
    return list(map(float, values))


def interpolation(exe):
    results = []
    for h in (.2, .1, .05):
        body = ("x'=2*t\ny'=0\nglobal 1 x-.4 {y=1;out_put=1}\n"
                f"@ dt={h},total=1\ndone\n")
        data = trace(exe, body, {})
        t = data[np.flatnonzero(data[:, 2] == 1)[0], 0]
        left = h * math.floor(math.sqrt(.4) / h)
        expected = left + h * (.4-left**2) / ((left+h)**2-left**2)
        # The differential equation is integrated exactly by RK4. Only
        # the crossing interpolation and final float storage remain.
        np.testing.assert_allclose(t, expected, rtol=0, atol=2e-7)
        results.append({"dt": h, "event_time": float(t), "root_error": t - math.sqrt(.4)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    exe = [str(parser.parse_args().executable.resolve())]
    reference, segments = oracle("DOP853")
    independent, _ = oracle("Radau")
    np.testing.assert_allclose(reference, independent, rtol=0, atol=.001)
    report = {"reference_times": reference.tolist(),
              "max_reference_time_difference": float(max(abs(independent-reference))),
              "ordering_controls": check_order(exe), "secant_controls": interpolation(exe)}
    for name in ("duck", "duckx"):
        report[name] = duck_runs(exe, name, reference, segments)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

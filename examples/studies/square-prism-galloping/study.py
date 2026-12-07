"""Reproduce the onset, folds and competing amplitudes of cross-flow galloping."""

import argparse
import csv
import hashlib
import json
import platform
import shutil
from pathlib import Path

import matplotlib
import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

import xpplab as xs


MODEL = Path(__file__).with_name("prism.ode")
ZETA, MU = 0.02, 0.0005
WIND = 45.0
BRACKETS = [(3, 6), (7, 10), (10, 14)]


def return_map(amplitude, wind, method="DOP853"):
    """First return to positive displacement with zero velocity and negative acceleration."""
    def rhs(t, state):
        x, v, _ = state
        s = v / wind
        lift = 2.69*s - 168*s**3 + 6270*s**5 - 59900*s**7
        slope = 2.69 - 504*s**2 + 31350*s**4 - 419300*s**6
        return v, -x - 2*ZETA*v + MU*wind**2*lift, -2*ZETA + MU*wind*slope

    def peak(t, state):
        return state[1]

    peak.direction = -1
    sol = solve_ivp(rhs, (0, 7), (amplitude, 0, 0), method=method, events=peak,
                    rtol=2e-10, atol=2e-12)
    if not sol.success or len(sol.t_events[0]) != 2 or sol.t_events[0][0] != 0:
        raise RuntimeError("expected one complete positive-peak return before time 7")
    x, _, divergence = sol.y_events[0][1]
    return x, sol.t_events[0][1], np.exp(divergence)


def shooting(wind, bracket):
    a = brentq(lambda x: return_map(x, wind)[0] - x, *bracket, xtol=2e-10)
    x, period, multiplier = return_map(a, wind)
    x2, period2, multiplier2 = return_map(a, wind, method="Radau")
    np.testing.assert_allclose([x2, period2, multiplier2], [a, period, multiplier],
                               atol=2e-8, rtol=0)
    h = 1e-4
    derivative = (return_map(a+h, wind)[0] - return_map(a-h, wind)[0]) / (2*h)
    np.testing.assert_allclose(derivative, multiplier, atol=2e-7, rtol=0)
    return {"amplitude": a, "period": period, "multiplier": multiplier,
            "return_map_derivative": derivative}


def averaged_folds():
    # First-harmonic energy balance uses <cos^(2n)>/<cos^2>.
    c = [2.69, -168*3/4, 6270*5/8, -59900*35/64]
    stationary = np.polynomial.Polynomial(c).deriv().roots()
    return sorted(2*ZETA / (MU*np.polynomial.polynomial.polyval(z, c))
                  for z in stationary if np.isreal(z) and z > 0)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def study(output):
    import matplotlib.pyplot as plt
    output.mkdir(parents=True, exist_ok=True)
    critical = 2*ZETA/(2.69*MU)
    with xs.load(MODEL) as m:
        eq = m.equilibrium()
        np.testing.assert_allclose(list(eq.values.values()), [0, 0], atol=1e-10)
        steady = m.auto.equilibria("wind")
        hb = steady.first("HB")
        np.testing.assert_allclose([hb.value, hb.period], [critical, 2*np.pi], atol=2e-6, rtol=0)
        # AUTO's starting endpoint has no computed eigenvalues.
        assert steady[0].type == "EP"
        for p in steady[1:]:
            assert np.isfinite(p.eigenvalues).all()
            if abs(p.value - critical) > 0.05:
                assert p.stable == (p.value < critical)
        cycles = m.auto.continue_from(hb, "periodic", normmax=45)
        folds = [p.value for p in cycles.special("LP")]
        np.testing.assert_allclose(sorted(folds), averaged_folds(), atol=0.005, rtol=0)
        checks = []
        at_45 = []
        for interval in BRACKETS:
            at_45.append(shooting(WIND, interval))
            nearby = [p for p in cycles if interval[0] < p.umax["Q"] < interval[1]]
            point = min(nearby, key=lambda p: abs(p.value - WIND))
            assert abs(point.value - WIND) < 0.1
            ref = shooting(point.value, interval)
            # Numerical maxima sampled on the collocation mesh.
            np.testing.assert_allclose([point.umax["Q"], point.period],
                                       [ref["amplitude"], ref["period"]], atol=0.002, rtol=0)
            mult = max(point.multipliers, key=lambda z: abs(z-1))
            np.testing.assert_allclose(mult, ref["multiplier"], atol=0.0002, rtol=0)
            assert point.stable == (ref["multiplier"] < 1)
            checks.append({"wind": point.value, "auto_amplitude": point.umax["Q"],
                           "auto_period": point.period, "auto_multiplier": float(mult.real),
                           "shooting": ref})

        with (output / "cycles.csv").open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["wind", "q_max", "q_min", "period", "stable", "label"])
            for p in cycles:
                writer.writerow([p.value, p.umax["Q"], p.umin["Q"], p.period,
                                 int(p.stable), p.type or ""])

        # Two releases at the same air speed settle on different cycles.
        fig, (diagram, phase) = plt.subplots(1, 2, figsize=(9, 4), layout="constrained")
        diagram.plot([25, critical], [0, 0], color="black", label="Stable rest")
        diagram.plot([critical, 60], [0, 0], "--", color="black", label="Unstable rest")
        for stable, style in [(True, "-"), (False, "--")]:
            amplitude = [p.umax["Q"] if p.stable == stable else np.nan for p in cycles]
            diagram.plot([p.value for p in cycles], amplitude, style, color="tab:blue",
                         label=("Stable" if stable else "Unstable") + " cycle")
        diagram.axvline(WIND, color="0.7", lw=1)
        diagram.set(xlabel="Reduced air speed", ylabel="Peak displacement / width")
        diagram.legend(fontsize=8)
        releases = []
        with (output / "settled.csv").open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["initial_q", "time", "q", "v"])
            for initial, orbit in [(6., at_45[0]), (11., at_45[2])]:
                sol = m.run(wind=WIND, q=initial, v=0, total=800, dt=.02, nout=2, maxstor=25000)
                if sol.diagnostics["status"] != "completed" or sol.t[-1] != 800:
                    raise RuntimeError(sol.diagnostics)
                tail = sol.t >= 780
                peak = float(np.max(sol["Q"][tail]))
                assert abs(peak - orbit["amplitude"]) < .006
                writer.writerows((initial, t, q, v) for t, q, v in
                                 zip(sol.t[tail], sol["Q"][tail], sol["V"][tail]))
                phase.plot(sol["Q"][tail], sol["V"][tail], label=f"Release {initial:g}")
                releases.append({"q0": initial, "peak_q": peak, "diagnostics": sol.diagnostics})
        phase.set(xlabel="Displacement / width", ylabel="Nondimensional velocity", aspect="equal")
        phase.legend(fontsize=8)
        fig.savefig(output / "galloping.png", dpi=160)
        plt.close(fig)

    for path in (MODEL, Path(__file__)):
        shutil.copyfile(path, output / path.name)
    record = {"schema": 1, "model": MODEL.name, "script": Path(__file__).name,
              "software": {"xpplab": xs.__version__, "python": platform.python_version(),
                           "numpy": np.__version__, "scipy": scipy.__version__,
                           "matplotlib": matplotlib.__version__},
              "engine_sha256": digest(xs.find_engine_library()),
              "zeta": ZETA, "mu": MU, "hopf": hb.value, "period_at_hopf": hb.period,
              "auto_folds": folds, "averaged_folds": averaged_folds(),
              "wind": WIND, "shooting_at_wind": at_45, "matched_auto_points": checks,
              "releases": releases, "replay": ["python", "study.py", "--output", "repeat"],
              "sha256": {name: digest(output / name) for name in
                         (MODEL.name, "study.py", "cycles.csv", "settled.csv", "galloping.png")}}
    (output / "record.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = study(args.output)
    print("Hopf, cycle folds and shooting amplitudes at wind=45:", result["hopf"],
          result["auto_folds"], [p["amplitude"] for p in result["shooting_at_wind"]])

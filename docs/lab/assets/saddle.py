"""Replay a browser saddle study with NumPy and XPP Lab (engine API >= 37).

Run python saddle.py saddle-tilted.json or substitute another study file.
Only these three fixed models can be run. No code or arbitrary model text
from the archive is evaluated.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import xpplab

TILTED = """# The right eigenspaces are y=0 and 3x+4y=0.
x'=x+4*y
y'=-2*y
@ total=.25,dt=.00390625,meth=rungekutta
done
"""
FLIP = """# The y axis grows while changing sign. Forward x iterates cannot invert the map.
x(t+1)=.5*x
y(t+1)=-2*y
@ total=3,dt=1,meth=discrete
done
"""
NEUTRAL = """# Harmonic oscillator
x'=y
y'=-omega^2*x
par omega=1
init X=0,Y=0
@ total=0.25,dt=0.00390625,meth=rungekutta,nout=1,maxstor=8002
done
"""
MODELS = {"tilted": TILTED, "flip": FLIP, "bounded": TILTED, "neutral": NEUTRAL}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_spectrum(values, expected):
    z = np.asarray(values, dtype=complex)
    require(z.shape == (2,) and any(np.allclose(order, expected, rtol=0, atol=1e-10)
                                   for order in (z, z[::-1])), "Unexpected spectrum")


def exact_path(scenario, stable, sign):
    if scenario == "flip":
        t = np.arange(4)
        return t, np.column_stack((np.zeros(4), sign * .1 * (-2.) ** t))
    count = (19 if stable else 37) if scenario == "bounded" else 65
    t = np.arange(count) * (-1 if stable else 1) / 256
    x = sign * np.exp((-2 if stable else 1) * t) / 2560
    return t, np.column_stack((x, -.75 * x if stable else np.zeros(count)))


def verify(study):
    """Check native and browser runs independently against the linear solutions."""
    require(study["schema"] == "xpplab.browser-saddle" and study["version"] == 1, "Unknown study")
    scenario = study["scenario"]
    require(scenario in MODELS and study["source"].replace("\r\n", "\n") == MODELS[scenario],
            "Unrecognized exercise or changed model")
    flip, bounded, neutral = scenario == "flip", scenario == "bounded", scenario == "neutral"
    options = {"bound": .00045} if bounded else {}
    require(study["discrete"] is flip and study["options"] == options, "Unexpected settings")
    outcome = "unresolved" if neutral else "partial" if bounded else "completed"
    require(study["outcome"] == outcome, "Incorrect outcome")
    with xpplab.Model.from_text(MODELS[scenario]) as model:
        if options:
            model.set_options(**options)
        eq, runs = model.manifolds()
    root = study["equilibrium"]
    require(root["apiVersion"] >= 37 and root["guess"] == root["state"] == [0, 0]
            and list(eq.values.values()) == [0, 0], "Expected the origin")
    spectrum = [1j, -1j] if neutral else [.5 if flip else 1, -2]
    for key in ("native", "checked"):
        raw = root[key]
        require(len(raw["real"]) == len(raw["imag"]) == 2, "Incomplete spectrum")
        check_spectrum([complex(x, y) for x, y in zip(raw["real"], raw["imag"])], spectrum)
    check_spectrum(eq.eigenvalues, spectrum)
    evidence = eq.evidence
    check_spectrum(evidence.eigenvalues, spectrum)
    checks = root["checks"]
    require(checks["flags"] == evidence.flags == (16 if neutral else 0)
            and checks["residualInf"] == evidence.residual_inf == 0
            and root["stability"] == ("unresolved" if neutral else "saddle")
            and root["type"] == ("unresolved" if neutral else "real"), "Unexpected stability evidence")
    if not neutral:
        require(checks["stableCount"] == checks["unstableCount"] ==
                evidence.stable_count == evidence.unstable_count == 1, "Expected a saddle")
    count = 0 if neutral else 2 if flip else 4
    require(len(study["branches"]) == len(runs) == count, "Missing or unexpected branch")
    worst, samples = 0., 0
    for i, (kind, run) in enumerate(runs):
        branch = study["branches"][i]
        stable = i >= 2
        require(branch["kind"] == kind == ("stable" if stable else "unstable")
                and branch["side"] == i % 2 + 1 and branch["code"] == (-7 if bounded else 0),
                "Incorrect branch or return code")
        t, exact = exact_path(scenario, stable, (-1) ** i)
        dt = t[1]
        for backend, d in (("webassembly", branch["diagnostics"]), ("native", run.diagnostics)):
            require(d["backend"] == backend and d["manifold"] == kind and d["pair_visible"] is True
                    and d["output_coordinate"] == ("iteration" if flip else "time")
                    and d["status"] == ("bound" if bounded else "completed") and bool(d["message"]) == bounded
                    and d["samples"] == len(t) and d["dt"] == dt and d["start_time"] == 0
                    and d["last_sample_time"] == t[-1] and d["solver_time"] == t[-1] + (dt if bounded else 0)
                    and d["requested_end_time"] == (3 if flip else 64 * dt), "Incorrect run diagnostics")
        rows = np.asarray(branch["rows"])
        native = np.column_stack([run[k] for k in ("T", "X", "Y")])
        peak = np.max(np.abs(exact))
        for table in (rows, native):
            require(table.shape == (len(t), 3) and np.array_equal(table[:, 0], t)
                    and np.isfinite(table).all(), "Incorrect sample grid or nonfinite value")
            worst = max(worst, np.max(np.abs(table[:, 1:] - exact)) / peak)
        worst = max(worst, np.max(np.abs(rows[:, 1:] - native[:, 1:])) / peak)
        samples += len(t)
    # XPPAUT stores samples in single precision. Scale errors by each
    # branch's peak to keep the near-zero component in the comparison.
    require(worst < 3e-7, f"Trajectory discrepancy {worst:.4g}")
    return samples, worst


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    args = parser.parse_args()
    study = json.loads(args.study.read_text(encoding="utf-8"))
    samples, worst = verify(study)
    print(f"{study['scenario']} verified ({study['outcome']}). {samples} samples. "
          f"Largest difference relative to branch peak {worst:.4g}.")


if __name__ == "__main__":
    main()

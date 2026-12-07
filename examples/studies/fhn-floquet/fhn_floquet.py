"""Measure the transverse Floquet multiplier of four FitzHugh–Nagumo cycles."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import xpplab as xs


# eps, a, b, I, length to settle and observe, coarse RK4 time step.
CASES = {
    "weak": (25, 0, 0, 0, 25, .005),
    "moderate": (.2, .7, .8, .5, 120, .04),
    "classic": (.08, .7, .8, .5, 240, .04),
    "strong": (.04, .7, .8, .5, 400, .04),
}


def transverse_frame(t, state, adjoint, eps, a, b, current):
    """Periodic right and dual Floquet functions, in the chosen (v,w) coordinates."""
    v, w = state.T
    flow = np.column_stack((v-v**3/3-w+current, eps*(v+a-b*w)))
    divergence = 1-v*v-eps*b
    primitive = np.r_[0, np.cumsum(.5*(divergence[1:]+divergence[:-1])*np.diff(t))]
    exponent = primitive[-1]/(t[-1]-t[0])
    log_scale = primitive - exponent*(t-t[0])
    # S rotates by +pi/2. A S + S A^T = trace(A) S in two dimensions.
    # R proportional to exp(integral(trace A - exponent)) S Z then has
    # R' = (A - exponent I)R. A common shift of log_scale fixes its scale.
    right = np.column_stack((-adjoint[:, 1], adjoint[:, 0]))
    right *= np.exp(log_scale-np.max(log_scale))[:, None]
    right /= np.max(np.linalg.norm(right, axis=1))
    dual = np.column_stack((-flow[:, 1], flow[:, 0]))
    pairing = np.sum(dual*right, axis=1)
    if not np.all(np.isfinite(pairing)) or np.any(pairing == 0):
        raise ValueError("the transverse dual is numerically unresolved")
    dual /= pairing[:, None]
    return right, dual


def measure(name, modes=False):
    """Integrate the analytic divergence on independently sampled XPPLAB cycles."""
    eps, a, b, current, duration, step = CASES[name]
    estimates = []
    frame = None
    for dt in (step, step/2, step/4):
        with xs.load(xs.example("classics/fitzhugh_nagumo")) as model:
            model.set(eps=eps, a=a, b=b, I=current, dt=dt, maxstor=int(duration/dt)+10)
            period, orbit = model.limit_cycle(total=duration, transient=duration, align=True)
            v, w = orbit["V"], orbit["W"]
            extent = max(np.ptp(v), np.ptp(w))
            gap = np.hypot(v[-1]-v[0], w[-1]-w[0])
            if extent < 1e-3 or gap > 1e-3*extent:
                raise ValueError(f"{name}: the measured trajectory does not close")
            # Liouville: the determinant is the product of multipliers. The
            # tangential multiplier on an autonomous cycle is exactly one.
            trace = 1-v*v-eps*b
            log_mu = float(np.sum(.5*(trace[1:]+trace[:-1])*np.diff(orbit.t)))
            estimates.append(dict(dt=dt, period=period, closure=float(gap/extent),
                                  log_multiplier=log_mu, multiplier=math.exp(log_mu),
                                  exponent=log_mu/period))
            if modes and dt == step/4:
                z = model.adjoint(tolerance=1e-8)
                state = np.column_stack((v, w))
                right, dual = transverse_frame(orbit.t, state, np.column_stack((z["V"], z["W"])),
                                               eps, a, b, current)
                frame = np.column_stack((orbit.t, state, right, dual))
    return estimates, frame


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="save the measured meshes as JSON")
    cli.add_argument("--modes", type=Path, help="directory for sampled right and dual mode CSVs")
    args = cli.parse_args()
    if args.modes:
        args.modes.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in CASES:
        results[name], frame = measure(name, modes=bool(args.modes))
        if args.modes:
            np.savetxt(args.modes / (name+".csv"), frame, delimiter=",",
                       header="t,v,w,R_v,R_w,I_v,I_w", comments="")
    data = json.dumps(results, indent=2)
    if args.out:
        args.out.write_text(data + "\n", encoding="utf-8")
    print(data)

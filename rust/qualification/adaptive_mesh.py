"""Independent periodic-orbit controls. Only requires SciPy, NumPy and a release CLI."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

ROOT = Path(__file__).resolve().parents[2]
PRISM = ROOT / "examples/studies/square-prism-galloping/prism.ode"
CLASSICS = ROOT / "examples/classics"
DOP = dict(method="DOP853", rtol=2e-12, atol=1e-13)


def vdp(t, state):
    x, y = state
    return y, 5*(1-x*x)*y-x


def fhn(t, state):
    v, w = state
    return v-v**3/3-w+.5, .08*(v+.7-.8*w)


def prism(t, state):
    q, v = state
    s = v/45
    return v, -q-.04*v+.0005*45**2*s*(2.69+s*s*(-168+s*s*(6270-59900*s*s)))


def reference(rhs):
    if rhs == prism:
        # Locate a nonzero cycle by a turning-point return, without Rust seeds.
        def close(pair):
            x, period = pair
            sol = solve_ivp(rhs, [0, period], [x, 0], **DOP)
            assert sol.success
            return sol.y[:, -1]-[x, 0]
        fit = root(close, [4.5, math.tau], tol=1e-11)
        x, period = fit.x
        assert fit.success and x > 1 and 6 < period < 7 and max(abs(close(fit.x))) < 1e-9
        seed = [x, 0.]
        def divergence(q, v):
            s = v/45
            return -.04+.0005*45*(2.69+s*s*(-3*168+s*s*(5*6270-7*59900*s*s)))
    else:
        def maximum(t, state):
            return rhs(t, state)[0]
        maximum.direction = -1
        ref = solve_ivp(rhs, [0, 420], [2, 0], events=maximum, **DOP)
        assert ref.success
        end = ref.t_events[0]
        assert len(end) > 4 and abs(np.diff(end)[-2]-np.diff(end)[-1]) < 1e-8
        period, seed = end[-1]-end[-2], ref.y_events[0][-2]
        def divergence(x, y):
            return 5*(1-x*x) if rhs == vdp else 1-x*x-.08*.8

    def extended(t, z):
        return [*rhs(t, z[:2]), divergence(*z[:2])]
    sol = solve_ivp(extended, [0, period], [*seed, 0.], dense_output=True, **DOP)
    assert sol.success and max(abs(sol.y[:2, -1]-seed)) < 1e-8
    return period, sol


def run(cli, rhs, model, overrides, n):
    period, ref = reference(rhs)
    nodes = ref.sol(np.arange(n)*period/n)[:2].T
    path = model.relative_to(ROOT).as_posix()
    seed = ";".join(",".join(format(x, ".17g") for x in row) for row in nodes)
    results = []
    for passes in (0, 2):
        command = [cli, "periodic-collocation", model, *overrides, "--grid", "2048",
                   "--segments", str(n), "--refinements", "0", "--nodes", seed,
                   "--period", str(period*1.001), "--redistributions", str(passes),
                   "--tol", "1e-10"]
        start = time.perf_counter()
        output = subprocess.run(command, capture_output=True, timeout=60, check=True)
        elapsed = time.perf_counter() - start
        r = json.loads(output.stdout)
        assert r["termination"] == "completed" and r["residual"] <= 1e-10
        assert r["source_sha256"] == hashlib.sha256(model.read_bytes()).hexdigest()
        edges = np.asarray(r["normalized_edges"])
        assert edges.size == n+1 and edges[0] == 0 and edges[-1] == 1 and np.all(np.diff(edges) > 0)
        t = np.asarray(r["orbit"]["times"])
        np.testing.assert_allclose(t[::2048//n], r["period"]*edges, rtol=0, atol=1e-12)
        # Compare over the same physical time from the reported first state.
        independent = solve_ivp(rhs, [0, r["period"]], r["nodes"][0], t_eval=t, **DOP)
        assert independent.success
        delta = np.max(abs(independent.y.T - r["orbit"]["samples"]))
        result = dict(redistributions=passes, evaluations=r["evaluations"], wall_seconds=elapsed,
                      period_error=abs(r["period"]-period), trajectory_error=float(delta),
                      log_multiplier_error=abs(r["transverse"]["log_moduli"][0]-ref.y[2, -1]),
                      off_node_defect=r["refinement"][-1]["off_node_defect"],
                      integrated_defect=r["integrated_defect"], stability=r["orbit"]["stability"])
        if passes:
            # Independent absolute limits. Redistribution need not beat the
            # uniform mesh on the relatively smooth prism orbit.
            limits = {vdp: (2e-6, 3e-4, 5e-5), fhn: (1e-6, 6e-6, 8e-5),
                      prism: (1e-6, 6e-6, 2e-7)}
            for key, limit in zip(("period_error", "trajectory_error", "log_multiplier_error"),
                                  limits[rhs]):
                assert result[key] < limit, (path, key, result[key], limit)
        results.append(result)
    return dict(model=path, sha256=r["source_sha256"], intervals=n, grid=2048,
                reference_period=float(period), reference_log_multiplier=float(ref.y[2, -1]),
                results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    args = parser.parse_args()
    for case in [(vdp, CLASSICS/"vanderpol.ode", ["--param", "mu=5"], 128),
                 (fhn, CLASSICS/"fitzhugh_nagumo.ode", [], 128),
                 (prism, PRISM, ["--param", "wind=45"], 64)]:
        print(json.dumps(run(args.cli, *case), allow_nan=False), flush=True)

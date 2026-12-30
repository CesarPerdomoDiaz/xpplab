"""Independent periodic stability study for the optional Rust planar diagnostic.

Run with a release CLI and NumPy / SciPy. Every square-prism cycle is
closed independently by a two-variable solve at its actual reported wind.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import root

from mesh_families import integrate_prism, ROOT, SOURCE

VDP = ROOT / "examples/classics/vanderpol.ode"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cli, source, options):
    args = [cli, "mesh-branch", source]
    for key, value in options:
        args += ["--" + key, str(value)]
    branch = json.loads(subprocess.check_output(args, timeout=100))
    diagnostics = branch["planar_stability"]
    assert branch["termination"] == diagnostics["termination"] == "completed"
    assert 0 < diagnostics["work_units"] < branch["work_units"]
    assert 2 * diagnostics["coarse_grid"] == diagnostics["fine_grid"]
    assert len(diagnostics["points"]) == len(branch["points"]) == branch["requested_points"]
    return branch, diagnostics


def close_prism(point, edges):
    """Solve (q(T), v(T)) = (q(0), 0) for q(0) and T, at fixed wind."""
    wind = point["parameter"]
    nodes = np.asarray(point["nodes"])

    def residual(z):
        q, period = z
        return integrate_prism(wind, period, [q, 0.])[-1, :2] - [q, 0.]

    answer = root(residual, [nodes[0, 0], point["period"]], tol=1e-10)
    q, period = answer.x
    assert answer.success and np.max(np.abs(answer.fun)) < 1e-9
    ref = integrate_prism(wind, period, [q, 0.], edges * period)
    node_error = np.max(np.abs(np.vstack([nodes, nodes[0]]) - ref[:, :2]))
    return dict(reference_log=float(ref[-1, 2]), node_error=float(node_error),
                period_error=float(abs(period - point["period"])),
                amplitude_error=float(abs(q - nodes[0, 0])),
                closure=float(np.max(np.abs(answer.fun))))


def prism(cli, intervals):
    settings = [("method", "collocation"), ("segments", intervals), ("grid", 256),
                ("param", "wind=45"), ("initial", "q=4.5"), ("period", math.tau),
                ("vary", "wind"), ("ds", .4), ("steps", 114), ("tol", 1e-12),
                ("turn-tol", 1e-6), ("stability-grid", 512)]
    branch, data = run(cli, SOURCE, settings)
    edges = np.asarray(branch["normalized_edges"])
    checks = []
    for i, (p, estimate) in enumerate(zip(branch["points"], data["points"])):
        ref = close_prism(p, edges)
        expected = "stable" if ref["reference_log"] < 0 else "unstable"
        assert estimate["stability"] == expected
        log = estimate["fine"]["log_multiplier"]
        assert estimate["transverse_multiplier"] > 0
        assert abs(math.log(estimate["transverse_multiplier"]) - log) < 1e-12
        error = abs(log - ref["reference_log"])
        margin = estimate["log_resolution_margin"]
        assert error < margin < abs(log)
        checks.append(dict(index=i, parameter=p["parameter"], **ref, log_multiplier=log,
                           stability=expected, log_error=error, margin=margin))
    counts = dict(Counter(c["stability"] for c in checks))
    assert counts == {"stable": 68, "unstable": 46}
    assert [[i, i+1] for i in range(len(checks) - 1)
            if checks[i]["stability"] != checks[i+1]["stability"]] == branch["fold_brackets"]
    assert len(data["turns"]) == len(branch["turn_localization"]["turns"]) == 2
    for turn in data["turns"]:
        assert turn["stability"] == "unresolved" and turn["transverse_multiplier"] is None
        assert abs(turn["fine"]["log_multiplier"]) < turn["log_resolution_margin"]
    maximum = {k: max(c[k] for c in checks) for k in
               ("node_error", "period_error", "amplitude_error", "closure", "log_error")}
    assert maximum["log_error"] < {32: 5e-5, 64: 3e-6, 128: 2e-7}[intervals]
    assert maximum["node_error"] < {32: 8e-5, 64: 5e-6, 128: 4e-7}[intervals]
    selected = {0, 113, *sum(branch["fold_brackets"], [])}
    for key in maximum:
        selected.add(max(range(len(checks)), key=lambda i: checks[i][key]))
    return dict(settings=settings, points=len(checks), count=counts, maximum=maximum,
                total_work=branch["work_units"], diagnostic_work=data["work_units"],
                minimum_absolute_log=min(abs(c["reference_log"]) for c in checks),
                max_error_margin_ratio=max(c["log_error"]/c["margin"] for c in checks),
                turns=data["turns"], selected_checks=[checks[i] for i in sorted(selected)])


def vdp_reference(mu):
    def rhs(t, state):
        x, y = state
        return [y, mu*(1-x*x)*y-x]

    def maximum(t, state):
        return state[1]

    maximum.direction = -1
    ref = solve_ivp(rhs, [0, 160], [2, 0], method="DOP853", events=maximum,
                    rtol=3e-12, atol=2e-13)
    assert ref.success and len(ref.t_events[0]) >= 3
    times = ref.t_events[0]
    period = float(times[-1] - times[-2])
    seed = ref.y_events[0][-2]
    assert abs(times[-2] - times[-3] - period) < 1e-8

    def extended(t, state):
        return [*rhs(t, state[:2]), mu*(1-state[0]**2)]

    exact = solve_ivp(extended, [0, period], [*seed, 0.], method="DOP853",
                      rtol=2e-12, atol=1e-13)
    closure = float(np.max(np.abs(exact.y[:2, -1] - seed)))
    assert exact.success and closure < 1e-8
    return dict(mu=mu, initial=list(map(float, seed)), period=period,
                log_multiplier=float(exact.y[2, -1]), closure=closure)


def relaxation(cli, mu):
    ref = vdp_reference(mu)
    x, y = ref["initial"]
    cases = []
    if mu == 12:
        plans = [("multiple", n, 0, grid, 8192, "unresolved")
                 for n in (16, 32) for grid in (4096, 8192)]
    else:
        plans = [("multiple", 32, 0, 4096, 8192, "stable")]
        for passes in (0, 2):
            plans.append(("collocation", 128, passes, 2048, 2048, "stable" if mu == 1 else "unresolved"))
    for method, segments, passes, grid, fine, expected in plans:
        settings = [("method", method), ("segments", segments), ("redistributions", passes),
                    ("grid", grid), ("period", ref["period"]*1.001), ("param", f"mu={mu}"),
                    ("initial", f"x={x}"), ("initial", f"y={y}"), ("vary", "mu"),
                    ("ds", .025), ("steps", 2), ("tol", 1e-9), ("stability-grid", fine)]
        branch, data = run(cli, VDP, settings)
        p = data["points"][0]
        assert p["stability"] == expected
        error = abs(p["fine"]["log_multiplier"] - ref["log_multiplier"])
        if expected == "stable":
            assert error < 1e-5 and 0 < p["transverse_multiplier"] < 1
        else:
            assert p["transverse_multiplier"] is None and p["message"]
        if mu == 12:
            if segments == 16:
                assert p["fine"]["projected_log_multiplier"] is None
            if grid == 8192:
                assert error < 2e-4 and error < cases[-1]["log_error"]/10
            else:
                # Negative control. A plausible log estimate still misses the refined target.
                assert 2e-4 < error < .001
        cases.append(dict(settings=settings, first=p, log_error=error, total_work=branch["work_units"],
                          period_error=abs(branch["points"][0]["period"]-ref["period"]),
                          diagnostic_work=data["work_units"]))
    return dict(reference=ref, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve()
    data = dict(scipy=scipy.__version__, cli_sha256=digest(cli),
                prism_sha256=digest(SOURCE), van_der_pol_sha256=digest(VDP))
    data["van_der_pol"] = [relaxation(cli, mu) for mu in (1., 5., 12.)]
    data["prism"] = [prism(cli, m) for m in (32, 64, 128)]
    for coarse, fine in zip(data["prism"], data["prism"][1:]):
        for key in ("node_error", "log_error"):
            assert coarse["maximum"][key] > 12*fine["maximum"][key]
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

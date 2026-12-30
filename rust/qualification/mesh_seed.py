"""Start periodic branches from state guesses and nonuniform times.

The repelling unit cycle has an exact trajectory and transverse multiplier.
For the stiff van der Pol family both the initial mesh and held-out comparisons
use SciPy, independently of the Rust collocation and variational code.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import scipy
from scipy.integrate import cumulative_trapezoid, solve_ivp

from mesh_stability import digest, run, vdp_reference, VDP

REPELLER = "par a=2.5\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone\n"


def encoded(values):
    return ",".join(format(x, ".17g") for x in values)


def supplied(nodes, edges=None):
    rows = [("nodes", ";".join(encoded(row) for row in nodes))]
    if edges is not None:
        rows.append(("knots", encoded(edges)))
    return rows


def refused(cli, path, options):
    args = [cli, "mesh-branch", path]
    for key, value in options:
        args += ["--" + key, str(value)]
    p = subprocess.run(args, capture_output=True, timeout=100)
    assert p.returncode
    result = json.loads(p.stdout or p.stderr)
    assert not result.get("points") and result.get("checkpoint") is None
    return result


def analytic(cli, path):
    path.write_bytes(REPELLER.encode("ascii"))
    cases = []
    for method, counts in [("multiple", (8, 16, 32)), ("collocation", (32, 64, 128))]:
        for m in counts:
            settings = [("method", method), ("segments", m), ("vary", "a"),
                        ("period", 6.24), ("grid", 1024), ("tol", 1e-10),
                        ("ds", .02), ("steps", 4), ("stability-grid", 2048)]
            negative = refused(cli, path, settings)["error"]
            assert "nonfinite" in negative
            times = np.arange(m+1)/m
            if method == "collocation":
                times += .05*np.sin(math.tau*times)
            angle = math.tau*times[:-1]
            nodes = 1.001*np.column_stack((np.cos(angle), np.sin(angle)))
            settings += supplied(nodes, times if method == "collocation" else None)
            branch, study = run(cli, path, settings)
            assert branch["normalized_edges"] == times.tolist()
            assert branch["mesh_seed"]["nodes"] == nodes.tolist()
            period, phase, log = [], [], []
            labels = []
            for point, estimate in zip(branch["points"], study["points"]):
                xy = np.asarray(point["nodes"])
                theta = angle + math.atan2(xy[0, 1], xy[0, 0])
                exact = np.column_stack((np.cos(theta), np.sin(theta)))
                period.append(abs(point["period"]-math.tau))
                phase.append(float(np.max(np.linalg.norm(xy-exact, axis=1))))
                log.append(abs(estimate["fine"]["log_multiplier"] - 2*math.tau*point["parameter"]))
                labels.append(estimate["stability"])
                assert labels[-1] in ("unstable", "unresolved")
                if labels[-1] == "unstable":
                    assert estimate["transverse_multiplier"] > 4e13
                else:
                    assert estimate["transverse_multiplier"] is None and estimate["message"]
            if method == "multiple":
                assert max(period) < 2e-9 and max(phase) < 2e-9 and max(log) < 1e-6
                assert labels == ["unstable"]*4
            if method == "collocation" and m == 128:
                assert max(period) < 1.1e-7 and max(phase) < 5e-8 and max(log) < 4e-6
                assert labels == ["unstable"]*4
            cases.append(dict(method=method, segments=m, unseeded_error=negative,
                              work_units=branch["work_units"], maximum_period_error=max(period),
                              maximum_node_error=max(phase), maximum_log_error=max(log), labels=labels))
    for a, b in zip(cases[-3:], cases[-2:]):
        for key in ("maximum_period_error", "maximum_node_error", "maximum_log_error"):
            assert a[key] > 12*b[key]
    return dict(model_sha256=digest(path), cases=cases)


def dynamics(mu):
    def rhs(t, state):
        x, y = state
        return [y, mu*(1-x*x)*y-x]
    return rhs


def reference_orbit(ref):
    path = solve_ivp(dynamics(ref["mu"]), [0, ref["period"]], ref["initial"],
                     method="DOP853", dense_output=True, rtol=2e-12, atol=1e-13)
    assert path.success and np.max(np.abs(path.y[:, -1]-ref["initial"])) < 1e-8
    return path.sol


def time_mesh(ref, sol):
    """Mix physical time with the square root of scaled acceleration."""
    t = np.linspace(0, 1, 100001)
    x, y = sol(t*ref["period"])
    mu = ref["mu"]
    dy = mu*(1-x*x)*y-x
    ddy = -2*mu*x*y*y+mu*(1-x*x)*dy-y
    monitor = np.sqrt(np.hypot(dy/np.ptp(x), ddy/np.ptp(y)))
    cdf = cumulative_trapezoid(monitor, t, initial=0.)
    return t, .5*(t+cdf/cdf[-1])


def nonlinear_return(point, ref):
    """Locate a full nonlinear return, not a local variational approximation."""
    def maximum(t, state):
        return state[1]

    maximum.direction = -1
    x0, y0 = point["nodes"][0]
    hits = []
    for offset in (0., -.001, .001):
        r = solve_ivp(dynamics(point["parameter"]), [0, 1.25*ref["period"]],
                      [x0+offset, y0], method="DOP853", events=maximum,
                      rtol=2e-12, atol=1e-13)
        assert r.success
        active = r.t_events[0] > .5*ref["period"]
        assert active.sum() == 1
        hits.append((float(r.t_events[0][active][0]), float(r.y_events[0][active][0][0])))
    # At mu=12 the contraction is far below the accuracy of this finite
    # perturbation test. Report differences, never a measured multiplier.
    reference_error = max(abs(x-ref["initial"][0]) for _, x in hits)
    assert reference_error < 1e-9
    return dict(return_time_error=abs(hits[0][0]-point["period"]),
                return_x_error=abs(hits[0][1]-x0), max_reference_x_error=reference_error,
                max_perturbed_difference=max(abs(x-hits[0][1]) for _, x in hits[1:]))


def independent_reference(ref, times, exact):
    """Cross-check a whole cycle between maxima from a separate Radau solve."""
    mu = ref["mu"]
    rhs = dynamics(mu)

    def extended(t, state):
        return [*rhs(t, state[:2]), mu*(1-state[0]**2)]

    def jacobian(t, state):
        x, y, _ = state
        # The auxiliary divergence integral has a structurally zero column.
        return [[0., 1., 0.], [-1.-2*mu*x*y, mu*(1-x*x), 0.], [-2*mu*x, 0., 0.]]

    def maximum(t, state):
        return state[1]

    maximum.direction = -1
    r = solve_ivp(extended, [0, 2.25*ref["period"]], [2., 0., 0.],
                  method="Radau", jac=jacobian, events=maximum, dense_output=True,
                  rtol=1e-10, atol=5e-12)
    assert r.success and len(r.t_events[0]) >= 3
    a, b = r.t_events[0][-2:]
    xy = r.sol(a+(b-a)*times[:-1])[:2].T
    log = r.y_events[0][-1, 2]-r.y_events[0][-2, 2]
    comparison = dict(period=float(abs((b-a)-ref["period"])),
                      nodes=float(np.max(abs(xy-exact))), log=float(abs(log-ref["log_multiplier"])))
    assert comparison["period"] < 1e-8 and comparison["nodes"] < 1e-7 and comparison["log"] < 1e-7
    return comparison


def check_stiff_point(point, estimate, times):
    # Reclose each orbit at its actual corrected parameter. Only the first
    # guess below used a separate trajectory, at precisely mu=12.
    ref = vdp_reference(point["parameter"])
    exact = reference_orbit(ref)(ref["period"]*times[:-1]).T
    error = float(np.max(np.abs(np.asarray(point["nodes"])-exact)))
    assert estimate["stability"] == "unresolved" and estimate["message"]
    assert estimate["transverse_multiplier"] is None
    log_error = abs(estimate["fine"]["log_multiplier"]-ref["log_multiplier"])
    return dict(mu=point["parameter"], period=point["period"], reference_period=ref["period"],
                period_error=abs(point["period"]-ref["period"]), node_error=error,
                reference_closure=ref["closure"], reference_log=ref["log_multiplier"],
                log_error=log_error, diagnostic=estimate["message"],
                radau_difference=independent_reference(ref, times, exact), **nonlinear_return(point, ref))


def vdp(cli):
    ref = vdp_reference(12.)
    orbit = reference_orbit(ref)
    t, cdf = time_mesh(ref, orbit)
    x, y = ref["initial"]
    common = [("method", "collocation"), ("vary", "mu"), ("param", "mu=12"),
              ("initial", f"x={x}"), ("initial", f"y={y}"), ("period", 1.001*ref["period"]),
              ("tol", 1e-9), ("ds", .02), ("steps", 4)]
    controls = []
    cases = []
    # A passed local screen cannot bound the global error in node position.
    times = np.interp(np.arange(65)/64, cdf, t)
    coarse_settings = common + [("segments", 64), ("grid", 2048), ("stability-grid", 2048),
                                ("redistributions", 2)]
    coarse, report = run(cli, VDP, coarse_settings + supplied(orbit(times[:-1]*ref["period"]).T, times))
    first = coarse["points"][0]
    exact = orbit(ref["period"]*np.array(coarse["normalized_edges"][:-1])).T
    warning = dict(segments=64, grid=2048, redistributions=2, work_units=coarse["work_units"],
                   node_error=float(np.max(abs(np.asarray(first["nodes"])-exact))),
                   period_error=abs(first["period"]-ref["period"]),
                   guard=coarse["defect_guard"]["checks"][0],
                   stability=report["points"][0]["stability"], diagnostic=report["points"][0]["message"])
    assert warning["guard"]["accepted"] and warning["stability"] == "unresolved"
    assert warning["node_error"] > .05 and warning["period_error"] < .001
    for m in (128, 192, 240):
        settings = common+[("segments", m), ("grid", m*32), ("stability-grid", m*32)]
        uniform = np.arange(m+1)/m
        times = np.interp(uniform, cdf, t)
        guesses = supplied(orbit(times[:-1]*ref["period"]).T, times)
        if m == 128:
            failure = refused(cli, VDP, settings)
            assert "line search" in failure["error"]
            controls.append(dict(start="forward", failure=failure["error"]))
            uniform_nodes = supplied(orbit(uniform[:-1]*ref["period"]).T)
            for name, grid in [("uniform", uniform_nodes), ("mixed", guesses)]:
                result = refused(cli, VDP, settings+grid)
                guard = result["defect_guard"]
                assert result["termination"] == "defect_limit" and guard["target"] == 1e-3
                assert len(guard["checks"]) == 1 and not guard["checks"][0]["accepted"]
                trial = guard["checks"][0]
                controls.append(dict(start=name, work_units=result["work_units"],
                                     period_error=abs(trial["period"]-ref["period"]), **trial))
            assert controls[1]["period_error"] > 5 and controls[1]["scaled_integrated_defect"] > 1
            assert controls[2]["period_error"] < .001 and controls[2]["scaled_defect"] > .001
        branch, diagnostic = run(cli, VDP, settings+guesses+[("redistributions", 1)])
        guard = branch["defect_guard"]
        assert guard["target"] == 1e-3 and all(c["accepted"] for c in guard["checks"])
        assert branch["mesh_seed"]["knots"] == times.tolist()
        edges = np.asarray(branch["normalized_edges"])
        assert not np.array_equal(edges, times)
        points = [check_stiff_point(p, estimate, edges) for p, estimate in
                  zip(branch["points"], diagnostic["points"])]
        worst = {key: max(p[key] for p in points) for key in
                 ("period_error", "node_error", "log_error", "return_time_error", "return_x_error")}
        assert worst["period_error"] < 5e-5 and worst["node_error"] < .01
        assert worst["return_time_error"] < .001
        cases.append(dict(segments=m, grid=m*32, redistributions=1, work_units=branch["work_units"],
                          stability_work=diagnostic["work_units"], maximum=worst,
                          peak_defect=max(c["scaled_defect"] for c in guard["checks"]),
                          peak_mismatch=max(c["scaled_integrated_defect"] for c in guard["checks"]),
                          points=points))
    assert cases[-1]["maximum"]["node_error"] < .0005
    assert cases[-1]["maximum"]["period_error"] < 3e-6
    for coarse, fine in zip(cases, cases[1:]):
        for key in ("period_error", "node_error", "log_error"):
            assert coarse["maximum"][key] > 1.5*fine["maximum"][key]
    return dict(model_sha256=digest(VDP), controls=controls, coarse_warning=warning, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve()
    data = dict(cli_sha256=digest(cli), numpy=np.__version__, scipy=scipy.__version__)
    with tempfile.TemporaryDirectory() as d:
        data["repeller"] = analytic(cli, Path(d)/"repeller.ode")
    data["van_der_pol"] = vdp(cli)
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

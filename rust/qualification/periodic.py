"""Cross-check native shooting/continuation with SciPy DOP853 and retained C AUTO.

Run from any directory with xpplab, NumPy and SciPy installed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp
import xpplab as xs

ROOT = Path(__file__).resolve().parents[2]
PRISM = ROOT / "examples/studies/square-prism-galloping/prism.ode"
NORMAL = ROOT / "examples/studies/hopf-criticality/bautin.ode"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cli, cmd, path, *args):
    p = subprocess.run([cli, cmd, path, *map(str, args)], capture_output=True, text=True, timeout=90)
    if p.returncode:
        raise RuntimeError(f"{cmd} {path.name} {args}: {p.stderr}")
    return json.loads(p.stdout)


def observation(result):
    return {k: result[k] for k in ("state", "period", "residual", "phase_residual", "neutral_error",
                                   "neutral_flow_error", "multipliers", "divergence_integral",
                                   "bordered_condition", "stability", "grid", "iterations")}


def crossing(field, duration, seed, coordinate, direction):
    def section(t, state):
        return state[coordinate]
    section.direction = direction
    sol = solve_ivp(field, (0, duration), seed, method="DOP853", events=section,
                    rtol=2e-12, atol=1e-13)
    assert sol.success and len(sol.t_events[0]) >= 3
    return sol.y_events[0][-1], np.diff(sol.t_events[0])[-1]


def verify_mesh(cli, path, names, seed, period, params, rhs, jac):
    args = [word for name, val in zip(names, seed) for word in ("--initial", f"{name}={val:.17g}")]
    args += [word for name, val in params.items() for word in ("--param", f"{name}={val}")]
    runs = []
    for grid in (128, 256, 512):
        result = run(cli, "periodic", path, "--period", period, "--grid", grid, "--tol", 1e-10, *args)
        # Integrate the independent physical-coordinate variational system from Rust's
        # actual phase point, so both fundamental matrices use precisely the same basis.
        x0 = result["state"]
        def field(t, y):
            a = jac(y[:2])
            return np.r_[rhs(t, y[:2]), (a @ y[2:6].reshape(2, 2)).ravel(), np.trace(a)]
        sol = solve_ivp(field, (0, result["period"]), np.r_[x0, np.eye(2).ravel(), 0.],
                        method="DOP853", atol=1e-13, rtol=3e-13)
        assert sol.success
        end = sol.y[:, -1]
        entry = observation(result)
        entry.update(independent_closure=float(np.max(abs(end[:2]-x0))),
                     monodromy_error=float(np.max(abs(end[2:6].reshape(2, 2)-result["monodromy"]))),
                     log_determinant_error=abs(end[-1]-result["divergence_integral"]))
        runs.append(entry)
    assert abs(runs[-1]["period"]-period) < 4e-6
    assert runs[-1]["independent_closure"] < 6e-6
    assert runs[-1]["monodromy_error"] < 6e-5
    assert runs[-1]["log_determinant_error"] < 5e-5
    assert runs[-1]["stability"] == "stable"
    return {"model_sha256": sha(path), "section_seed": seed.tolist(), "section_period": period,
            "parameters": params, "meshes": runs}


def oscillators(cli):
    cases = {}
    for mu in (0.1, 1.):
        def rhs(t, s):
            x, y = s
            return [y, mu*(1-x*x)*y-x]
        def jac(s):
            x, y = s
            return np.array([[0, 1], [-1-2*mu*x*y, mu*(1-x*x)]])
        seed, period = crossing(rhs, 650, [2, 0], 1, -1)
        cases[f"vdp_mu_{mu}"] = verify_mesh(cli, ROOT/"examples/classics/vanderpol.ode", ["x", "y"],
                                             seed, period, {"mu": mu}, rhs, jac)
    def fhn(t, s):
        v, w = s
        return [v-v**3/3-w+0.5, 0.2*(v+0.7-0.8*w)]
    def fhn_jac(s):
        return np.array([[1-s[0]**2, -1], [0.2, -0.16]])
    seed, period = crossing(fhn, 300, [-1, 1], 0, 1)
    cases["fhn_moderate"] = verify_mesh(cli, ROOT/"examples/classics/fitzhugh_nagumo.ode", ["v", "w"],
                                        seed, period, {"eps": 0.2}, fhn, fhn_jac)
    def lecar(t, s):
        v, w = s
        m = 0.5*(1+np.tanh((v+0.01)/0.15))
        n = 0.5*(1+np.tanh((v-0.1)/0.145))
        rate = 0.333*np.cosh((v-0.1)/0.29)
        return [0.1+0.5*(-0.5-v)+2*w*(-0.7-v)-m*(v-1), rate*(n-w)]
    def lecar_jac(s):
        v, w = s
        u, z = (v+0.01)/0.15, (v-0.1)/0.145
        m, n = 0.5*(1+np.tanh(u)), 0.5*(1+np.tanh(z))
        rate = 0.333*np.cosh(z/2)
        return np.array([[-0.5-2*w-m-(v-1)/(0.3*np.cosh(u)**2), 2*(-0.7-v)],
                         [0.333*np.sinh(z/2)*(n-w)/0.29+rate/(0.29*np.cosh(z)**2), -rate]])
    seed, period = crossing(lecar, 380, [-0.144, 0.03], 0, 1)
    original = ROOT/"engine/xppaut/ode/lecar.ode"
    # Preserve the original RHS, parameters and function definitions exactly.
    # The full source also exposes a fixed expression as an identically named
    # auxiliary and contains historical interactive commands.
    block, rest = original.read_bytes().split(b"aux cur=", 1)
    assert b"aux ica=ica" in rest
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"morris-lecar-field.ode"
        path.write_bytes(block+b"done\n")
        cases["morris_lecar"] = verify_mesh(cli, path, ["v", "w"], seed, period, {"iapp": 0.1}, lecar, lecar_jac)
        b = run(cli, "periodic-branch", path, "--period", period, "--initial", f"v={seed[0]}",
                "--initial", f"w={seed[1]}", "--param", "iapp=0.1", "--vary", "iapp", "--ds", 0.1,
                "--steps", 8, "--grid", 256)
    cases["morris_lecar"]["original_sha256"] = sha(original)
    assert b["termination"] == "completed"
    cases["morris_lecar"]["branch"] = [[p["parameter"], p["period"]] for p in b["points"]]
    return cases


def prisms(cli):
    with xs.load(PRISM) as model:
        hb = model.auto.equilibria("wind").first("HB")
        c_branch = model.auto.continue_from(hb, "periodic", normmax=45)
        folds = [p.value for p in c_branch.special("LP")]
        assert len(folds) == 2
        comparison = []
        for lo, hi in [(3, 6), (7, 10), (10, 14)]:
            p = min((p for p in c_branch if lo < p.umax["Q"] < hi), key=lambda p: abs(p.value-45))
            r = run(cli, "periodic", PRISM, "--period", p.period, "--param", f"wind={p.value}",
                    "--initial", f"q={p.umax['Q']}", "--grid", 512)
            mi = max(p.multipliers, key=lambda x: abs(x-1))
            mr = r["multipliers"][1-r["neutral_index"]][0]
            assert abs(mi.imag) < 1e-8 and abs(mi.real-mr) < 2e-5
            assert abs(r["period"]-p.period) < 1e-6
            assert abs(r["state"][0]-p.umax["Q"]) < 0.002
            assert (r["stability"] == "stable") == bool(p.stable)
            comparison.append(dict(wind=p.value, auto_peak=p.umax["Q"], auto_period=p.period,
                                   auto_multiplier=mi.real, rust=observation(r)))
    studies = []
    for step, grid, points in [(0.25, 128, 170), (0.125, 128, 330)]:
        r = run(cli, "periodic-branch", PRISM, "--initial", "q=4.5", "--param", "wind=45",
                "--period", 6.28, "--vary", "wind", "--ds", step, "--steps", points, "--grid", grid)
        assert r["termination"] == "completed" and len(r["fold_brackets"]) == 2, (r["termination"], r["message"])
        found = []
        for (i, j), auto in zip(r["fold_brackets"], folds):
            window = r["points"][i-1:j+2]
            # Interpolate wind versus peak displacement on the four sampled neighboring
            # orbits. The direction reversal is bracketed in arclength, not wind.
            q = np.array([p["state"][0] for p in window])
            w = np.array([p["parameter"] for p in window])
            fit = np.polynomial.Polynomial.fit(q, w, 3)
            roots = [x.real for x in fit.deriv().roots() if abs(x.imag) < 1e-10 and min(q) <= x.real <= max(q)]
            assert len(roots) == 1
            estimate = fit(roots[0])
            assert abs(estimate-auto) < 0.05
            found.append(dict(indices=[i, j], peak_interval=q[1:3].tolist(),
                              wind_interval=w[1:3].tolist(), interpolated_wind=estimate,
                              auto=auto, error=abs(estimate-auto)))
        studies.append(dict(ds=step, grid=grid, point_count=points, folds=found))
    return dict(model_sha256=sha(PRISM), matched_wind=comparison, branches=studies)


def hopf_points(cli):
    results = []
    for c, expected in [(-1., "supercritical"), (1., "subcritical"), (0., "unresolved"), (1e-8, "unresolved")]:
        with xs.load(NORMAL) as model:
            model.set(c=c)
            hb = model.auto.equilibria("a").first("HB")
            ref = model.auto.hopf_criticality(hb)
            args = ["--vary", "a", "--param", "a=0", "--param", f"c={c}"]
            got = run(cli, "hopf", NORMAL, *args)
            assert got["classification"] == ref.classification == expected
            assert abs(got["coefficient"]-ref.l1) < 3e-6
            assert abs(got["omega"]-ref.omega) < 5e-8
            assert abs(got["crossing_speed"]-1) < 1e-10
            result = dict(c=c, classification=expected, rust_coefficient=got["coefficient"],
                          c_coefficient=ref.l1, rust_resolution=got["resolution"],
                          c_resolution=ref.resolution, rust_three_meshes=got["coefficients"],
                          rust_omega=got["omega"], c_omega=ref.omega, crossing_speed=got["crossing_speed"])
            if expected != "unresolved":
                cycles = model.auto.continue_from(hb, "periodic", ds=.025, dsmax=.025,
                                                  nmax=15, ntst=30, ncol=4, parmin=-1, parmax=1)
                rows = []
                for point in cycles[4::4]:
                    amplitude = float(np.hypot(point.u0["X"], point.u0["Y"]))
                    orbit = run(cli, "hopf-orbit", NORMAL, *args, "--amplitude", amplitude)
                    assert abs(orbit["orbit_parameter"]-point.value) < 1e-5
                    assert abs(orbit["period"]-point.period) < 1e-6
                    assert (orbit["stability"] == "stable") == bool(point.stable)
                    rows.append(dict(amplitude=amplitude, auto_parameter=point.value, rust_parameter=orbit["orbit_parameter"],
                                     auto_period=point.period, rust_period=orbit["period"], stability=orbit["stability"]))
                result["amplitude_controls"] = rows
            results.append(result)
    return {"model_sha256": sha(NORMAL), "points": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve()
    data = {"schema": 1, "rust_cli_sha256": sha(cli), "c_engine_sha256": sha(xs.find_engine_library()),
            "python": platform.python_version(), "scipy": scipy.__version__, "numpy": np.__version__,
            "oscillators": oscillators(cli), "galloping": prisms(cli), "hopf": hopf_points(cli)}
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print("Wrote", args.out)


if __name__ == "__main__":
    main()

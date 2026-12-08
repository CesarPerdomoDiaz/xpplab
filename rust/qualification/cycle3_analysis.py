"""Independent spectral, feedback, continuation and dense-output checks for Cycle III."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.linalg import eigvals, solve_continuous_are
from scipy.optimize import brentq, linear_sum_assignment

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python/src"))
import xpplab


def command(cli, command, path, *args):
    run = subprocess.run([cli, command, path, *map(str, args)], capture_output=True,
                         text=True, timeout=30)
    if run.returncode:
        raise RuntimeError(f"{command} {path.name}: {run.stderr[-1000:]}")
    if command == "run":
        return np.loadtxt(io.StringIO(run.stdout), delimiter=",", skiprows=1, ndmin=2), json.loads(run.stderr)
    return json.loads(run.stdout)


def spectrum_error(modes, target):
    actual = np.array([complex(*m["value"]) for m in modes])
    distances = abs(actual[:, None] - np.array(target)[None, :])
    i, j = linear_sum_assignment(distances)
    return float(max(distances[i, j]))


def matrices(cli, work):
    rng = np.random.default_rng(7639)
    worst_value = worst_vector = 0.
    count = vectors = 0
    for n in range(1, 9):
        for trial in range(4):
            a = rng.normal(size=(n, n))
            if trial == 1:
                a = a + a.T
            if trial == 2:
                a = np.triu(a)
            if trial == 3:
                a = np.eye(n)
            source = ["par u=0"]
            for i, row in enumerate(a):
                equation = "+".join(f"({v:.16g})*x{j}" for j, v in enumerate(row))
                source.append(f"x{i}'={equation}+u")
            path = work / "matrix.ode"
            path.write_text("\n".join(source + ["done", ""]), encoding="ascii")
            data = command(cli, "linearize", path, "--input", "u")
            np.testing.assert_allclose(data["a"], a, atol=1e-13)
            np.testing.assert_allclose(data["b"], np.ones(n), atol=1e-13)
            worst_value = max(worst_value, spectrum_error(data["modes"], eigvals(a)))
            for mode in data["modes"]:
                if mode["vector"] is None:
                    assert trial == 3 and n > 1
                    continue
                v = np.array([complex(*z) for z in mode["vector"]])
                np.testing.assert_allclose(np.linalg.norm(v), 1., atol=1e-12)
                err = np.linalg.norm(a @ v - complex(*mode["value"]) * v, np.inf)
                worst_vector = max(worst_vector, float(err))
                vectors += 1
            count += 1
    assert worst_value < 1e-9 and worst_vector < 1e-9
    return dict(seed=7639, matrices=count, resolved_vectors=vectors,
                max_eigenvalue_error=worst_value, max_vector_residual=worst_vector)


def control(cli, work):
    path = work / "control.ode"
    path.write_text("par u=0\nx'=y\ny'=z\nz'=-2*x-3*y-z+u\ndone\n", encoding="ascii")
    q = [1., 2., 3.]
    r = 2.
    data = command(cli, "lqr", path, "--input", "u", "--values", "1,2,3", "--r", r)
    a, b = np.array(data["a"]), np.array(data["b"])[:, None]
    p = solve_continuous_are(a, b, np.diag(q), [[r]])
    assert data["controllability_rank"] == data["observability_rank"] == 3
    np.testing.assert_allclose(data["riccati"], p, atol=2e-8, rtol=2e-8)
    np.testing.assert_allclose(data["gain"], (b.T @ p / r).ravel(), atol=2e-8)
    np.testing.assert_allclose(data["steady_sensitivity"], [.5, 0, 0], atol=1e-12)
    placement = command(cli, "place-poles", path, "--input", "u", "--values", "-2,-3,-4")
    np.testing.assert_allclose(placement["gain"], [22, 23, 8], atol=1e-10)
    locus = command(cli, "root-locus", path, "--input", "u", "--values", "-1,0,1,3")
    for row in locus["locus"]:
        assert spectrum_error(row["modes"], eigvals(a - b @ [[row["gain"], 0., 0.]])) < 1e-9
    return dict(care_max_absolute=float(np.max(abs(data["riccati"] - p))),
                residual=data["residual"], placed_gain=placement["gain"],
                root_locus_gains=len(locus["locus"]))


def branches(cli, engine, work):
    models = {
        "fold3": ("par mu=1\nx'=mu-x*x\ny'=x-y\nz'=y-z\ninit x=1,y=1,z=1",
                  -0.035, 53, "fold", "LP", 0.),
        "oscillator": ("par mu=-.5\nx'=mu*x-y-(x*x+y*y)*x\ny'=x+mu*y-(x*x+y*y)*y\nz'=-2*z",
                       .03, 20, "oscillatory_spectral_crossing", "HB", 0.),
        "goodwin": ("par mu=2\nx'=mu/(1+z^10)-x\ny'=x-y\nz'=y-z\ninit x=1,y=1,z=1",
                    .06, 70, "oscillatory_spectral_crossing", "HB", 5 * 4**.1),
    }
    out = {}
    for name, (source, ds, steps, kind, label, expected) in models.items():
        path = work / (name + ".ode")
        path.write_text(source + "\ndone\n", encoding="ascii")
        branch = command(cli, "branch-report", path, "--vary", "mu", "--ds", ds, "--steps", steps)
        points = [p for p in branch["special"] if p["kind"] == kind]
        assert len(points) == 1, (name, branch["special"])
        point = points[0]["point"]
        assert abs(point["parameter"] - expected) < 3e-6 and point["residual"] < 1.1e-10
        with xpplab.load(path, engine_library=engine) as legacy:
            curve = legacy.auto.equilibria("mu", ds=ds/2, dsmax=abs(ds), nmax=520, parmin=-2., parmax=12.,
                                               epss=1e-9, epsl=1e-10, epsu=1e-10)
            ref = min(curve.special(label), key=lambda p: abs(p.value - expected))
            assert abs(ref.value - expected) < 1e-4, (name, ref.value)
        saved = branch["points"][steps // 2]
        args = ["--param", f"mu={saved['parameter']}", "--tangent", ",".join(map(str, saved["tangent"]))]
        for var, v in zip("xyz", saved["state"]):
            args.extend(["--initial", f"{var}={v}"])
        restarted = command(cli, "branch-report", path, "--vary", "mu", "--ds", ds, "--steps", 2, *args)
        np.testing.assert_allclose(restarted["points"][0]["tangent"], saved["tangent"], atol=1e-8)
        out[name] = dict(source_sha256=branch["source_sha256"], points=len(branch["points"]),
                         rust_parameter=point["parameter"], analytic_parameter=expected, auto_parameter=ref.value,
                         auto_label=label, rust_label=kind, bracket_width=points[0]["bracket_width"])
    path=work/"transcritical.ode"
    path.write_text("par mu=-.47\nx'=mu*x-x*x\ny'=-y\ndone\n", encoding="ascii")
    branch=command(cli,"branch-report",path,"--vary","mu","--ds",.041,"--steps",16)
    assert [p["kind"] for p in branch["special"]]==["real_zero_candidate"]
    candidate=branch["special"][0]["point"]["parameter"]
    assert abs(candidate)<1e-7
    out["transcritical"]=dict(source_sha256=branch["source_sha256"],analytic_parameter=0.,
                              rust_label="real_zero_candidate",rust_parameter=candidate)
    return out


def morris_lecar(cli, work):
    # The canonical source also includes graphical sets and a tutorial.
    # This controlled mathematical projection contains its original equations.
    original=ROOT/"engine/xppaut/canonical/lecar.ode"
    source=original.read_text(encoding="ascii").split("# some options",1)[0]
    path=work/"morris-lecar-equations.ode"
    path.write_text(source+"init v=-.44,w=0\ndone\n",encoding="ascii")
    args=["--param","v3=0","--param","v4=.3","--param","gca=1.1","--param","phi=.2","--param","iapp=.05"]
    report=command(cli,"branch-report",path,"--vary","iapp","--ds",.007,"--steps",63,*args)
    golden=ROOT/"tests/golden/auto/lecar_hopf_iapp.txt"
    data=np.loadtxt(golden)
    ref=data[(data[:,0]==1)&(data[:,2]==3)][0,4]
    crossing=min((p["point"] for p in report["special"] if p["kind"]=="oscillatory_spectral_crossing"),
                 key=lambda p:abs(ref-p["parameter"]))
    def ninf(v): return .5*(1+np.tanh(v/.3))
    def minf(v): return .5*(1+np.tanh((v+.01)/.15))
    def current(v): return -.5*(-.5-v)-2*ninf(v)*(-.7-v)+1.1*minf(v)*(v-1)
    def trace(v):
        mp=.5/.15/np.cosh((v+.01)/.15)**2
        return -.5-2*ninf(v)-1.1*(mp*(v-1)+minf(v))-.2*np.cosh(v/.6)
    exact=float(current(brentq(trace,-.23,-.17)))
    # The archived AUTO file used the original localization settings.
    assert abs(ref-exact)<2e-5 and abs(crossing["parameter"]-exact)<2e-7,(crossing,exact,ref)
    j=command(cli,"jacobian",path,*args,"--initial","v=-.25","--initial","w=.05")
    delta=float(np.max(abs(np.asarray(j["automatic"])-j["finite_difference"])))
    assert delta<1e-8
    return dict(original_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
                numerical_projection_sha256=report["source_sha256"],auto_hopf=float(ref),analytic_crossing=exact,
                spectral_crossing=crossing["parameter"],ad_finite_difference_max=delta)


def adaptive(cli, work):
    cases = {}
    path = work / "duffing.ode"
    path.write_text("x'=v\nv'=-.2*v-x-x*x*x+.3*cos(t)\ninit x=1,v=.2\ndone\n", encoding="ascii")
    def rhs(t, y):
        x, v = y
        return [v, -.2*v-x-x**3+.3*np.cos(t)]
    for dt in [.073, -.073]:
        end = 173 * dt
        ref = solve_ivp(rhs, (0., end), [1., .2], method="DOP853", rtol=2.3e-13, atol=2e-14, dense_output=True)
        assert ref.success
        for method in ["dopri5", "bs32"]:
            errors = []
            for tol in (1e-4, 1e-6, 1e-8):
                rows, d = command(cli, "run", path, "--method", method, "--rtol", tol, "--atol", tol/100,
                                  "--dt", dt, "--steps", 173)
                assert rows.shape == (174, 3) and np.all(np.diff(rows[:, 0])*dt > 0)
                assert d["status"] == "completed" and abs(rows[-1, 0]-end) < 2e-12
                if method == "dopri5":
                    assert d["rhs_evaluations"] == 1 + 6*(d["accepted_steps"] + d["rejected_steps"])
                err = float(np.max(abs(ref.sol(rows[:, 0]).T - rows[:, 1:])))
                cases[f"{method}/{dt:g}/{tol:g}"] = dict(max_dense_error=err, accepted=d["accepted_steps"],
                    rejected=d["rejected_steps"], rhs=d["rhs_evaluations"], endpoint=d["achieved_time"])
                errors.append(err)
            assert all(later < earlier*.25 for earlier, later in zip(errors, errors[1:])), errors
            assert errors[-1] < (8e-6 if dt > 0 else 8e-4), errors
    return cases


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        w = Path(temp)
        result = dict(numpy=np.__version__, scipy=scipy.__version__, cli_sha256=hashlib.sha256(a.cli.read_bytes()).hexdigest(),
                      spectra=matrices(a.cli, w), control=control(a.cli, w),
                      branches=branches(a.cli, a.engine, w), morris_lecar=morris_lecar(a.cli,w), adaptive=adaptive(a.cli, w))
    a.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

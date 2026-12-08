"""Compare the explicitly selected source BDF and corrected XPPAUT CVODE on identical grids."""
import argparse
import json
from pathlib import Path
import platform
import subprocess

import numpy as np
import scipy
from scipy.integrate import solve_ivp

from study import HERE, REPO, hodgkin_huxley, kinetics, scientific_metrics, sha, xpplab


def exact_rlc(t):
    fast, slow = np.exp(-1000*t), np.exp(-t)
    return np.column_stack(((1000*slow-fast)/999, 1000*(fast-slow)/999))


def exact_actuator(t):
    fast, s, c = np.exp(-1000*t), np.sin(t), np.cos(t)
    return np.column_stack((1-c + (c-1000*s-fast)/1_000_001,
                            s + (-s-1000*c+1000*fast)/1_000_001, 1-fast))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bdf", "engine", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    bdf, engine = [p.resolve(strict=True) for p in (args.bdf, args.engine)]
    report = {"platform": platform.platform(), "scipy": scipy.__version__, "numpy": np.__version__,
              "bdf_sha256": sha(bdf), "c_library_sha256": sha(engine), "cases": {}}
    for name, path, end, ic, reference, exact, budget in [
        ("forced", HERE/"forced.ode", 4, [1.], None, lambda t: np.cos(t)[:,None], [1e-6]),
        ("robertson-onset", HERE/"robertson.ode", 1/64, [1.,0.,0.], kinetics, None, [1e-7,1e-9,1e-7]),
        ("robertson", HERE/"robertson.ode", 100, [1.,0.,0.], kinetics, None, [1e-6,1e-9,1e-6]),
        ("hodgkin-huxley", REPO/"examples/classics/hodgkin_huxley.ode", 20, [-65,.053,.596,.318],
         hodgkin_huxley, None, [.012,1.5e-4,1e-4,1e-4]),
        ("series-rlc", HERE/"series-rlc.ode", 1, [1.,0.], None, exact_rlc, [2e-6,2e-6]),
        ("actuator-spring", HERE/"actuator-spring.ode", 2, [0.,0.,0.], None, exact_actuator, [2e-6]*3),
    ]:
        times = np.linspace(0, end, 129)
        if exact:
            target = exact(times)
        else:
            oracle = solve_ivp(reference, (0,end), ic, method="Radau", rtol=3e-12, atol=1e-14, t_eval=times)
            assert oracle.success
            target = oracle.y.T
        trials = []
        report["cases"][name] = dict(source_sha256=sha(path), observations=len(times), end=end, trials=trials)
        for rtol, atol in [(1e-4, 1e-9), (1e-7, 1e-12)]:
            trial = {"rtol":rtol, "atol":atol}
            for backend in ("dense","sparse"):
                cmd = [bdf, backend, path, str(rtol), str(atol), ",".join(map(str,times))]
                results = json.loads(subprocess.check_output(cmd, timeout=30))
                assert results["model_sha256"] == sha(path) and results["status"] == "completed"
                np.testing.assert_array_equal(results["time"], times)
                metrics = scientific_metrics(name, np.asarray(results["states"]), target, times)
                trial[backend] = {k:results[k] for k in ("accepted_steps","error_test_failures","linear_setups",
                    "jacobian_products","rhs_calls","nonlinear_iterations","nonlinear_failures","structural_entries")}
                trial[backend].update(metrics)
            with xpplab.load(path, engine_library=engine) as model:
                sol = model.run(meth="cvode", tol=rtol, atol=atol, cvodeold=0, total=end, dt=end/128)
                assert sol.diagnostics["status"] == "completed"
                assert sol.diagnostics["effective_rtol"] == rtol and sol.diagnostics["effective_atol"] == atol
                np.testing.assert_array_equal(sol.t, times)
                data = np.column_stack([sol[s] for s in model.variables])
                trial["corrected_cvode"] = scientific_metrics(name, data, target, times)
            if rtol == 1e-7:
                for backend in ("dense", "sparse", "corrected_cvode"):
                    assert np.all(np.asarray(trial[backend]["max_abs_error_by_state"]) < budget), (name,backend,trial)
            trials.append(trial)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

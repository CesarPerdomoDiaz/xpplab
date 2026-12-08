"""Measure Diffsol BDF and XPPAUT CVODE on the same stiff initial value problems."""

import argparse
import hashlib
import json
import math
import platform
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import psutil
import scipy
from scipy.integrate import solve_ivp

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "python/src"))
import xpplab


def kinetics(_, y):
    a, b, c = y
    r1, r2, r3 = 0.04 * a, 1e4 * b * c, 3e7 * b * b
    return [-r1 + r2, r1 - r2 - r3, r3]


def hodgkin_huxley(_, y):
    # Independent rates include the removable singularities.
    v, m, h, n = y

    def ratio(u):
        return 1.0 if u == 0.0 else u / -math.expm1(-u)

    am, bm = ratio((v + 40) / 10), 4 * math.exp(-(v + 65) / 18)
    ah, bh = 0.07 * math.exp(-(v + 65) / 20), 1 / (1 + math.exp(-(v + 35) / 10))
    an, bn = 0.1 * ratio((v + 55) / 10), 0.125 * math.exp(-(v + 65) / 80)
    dv = 10 - 120 * m**3 * h * (v - 50) - 36 * n**4 * (v + 77) - 0.3 * (v + 54.4)
    return [dv, am * (1-m) - bm*m, ah * (1-h) - bh*h, an * (1-n) - bn*n]


def worker(command, times, jacobian_counter):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as process:
        deadline = threading.Timer(45, process.kill)
        deadline.start()
        try:
            rows = []
            for line in process.stdout:
                if line.startswith("DONE "):
                    counters = list(map(int, line.split()[1:]))
                    mem = psutil.Process(process.pid).memory_info()
                    process.stdin.write("\n")
                    process.stdin.flush()
                    break
                rows.append([float(value) for value in line.strip().split(",")])
            else:
                raise RuntimeError(f"{command[0]} failed: {process.stderr.read()}")
            if process.wait() != 0:
                raise RuntimeError(f"{command[0]} failed after solve: {process.stderr.read()}")
        finally:
            deadline.cancel()
            if process.poll() is None:
                process.kill()
    names = ["steps", "error_test_failures", "nonlinear_fails", "linear_setups",
             "rhs_calls_including_directional_differences", jacobian_counter]
    stats = dict(zip(names, counters, strict=True))
    stats["worker_rss_bytes"] = mem.rss
    if hasattr(mem, "peak_wset"):
        stats["peak_working_set_bytes"] = mem.peak_wset
    table = np.array(rows)
    np.testing.assert_array_equal(table[:, 0], times)
    return table[:, 1:], stats


def c_trial(engine, counter, model, times, public_tol, public_atol, mode):
    end = times[-1]
    command = [counter, model, str(public_tol), str(public_atol), str(end), str(mode)]
    data, stats = worker(command, times, "dense_jacobians")
    with xpplab.load(model, engine_library=engine) as m:
        sol = m.run(meth="cvode", total=end, dt=end/128, tol=public_tol, atol=public_atol, cvodeold=mode)
        if sol.diagnostics["status"] != "completed":
            raise ValueError(sol.diagnostics)
        np.testing.assert_array_equal(sol.t, times)
        np.testing.assert_array_equal(data, np.column_stack([sol[s] for s in m.variables]))
    stats.update(public_tol=public_tol, public_atol=public_atol)
    return data, stats


def scientific_metrics(name, data, expected, times):
    if data.shape != expected.shape or not np.isfinite(data).all():
        raise ValueError("invalid observations")
    metrics = dict(max_abs_error_by_state=np.abs(data-expected).max(axis=0).tolist(),
                   final_state=data[-1].tolist())
    if name.startswith("robertson"):
        metrics["max_mass_error"] = float(np.abs(data.sum(axis=1)-1).max())
        metrics["min_concentration"] = float(data.min())
    if name == "hodgkin-huxley":
        metrics["sampled_peak_voltage"] = float(data[:, 0].max())
        metrics["sampled_peak_time"] = float(times[np.argmax(data[:, 0])])
    return metrics


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def candidate_checks(name, trials):
    loose, tight = [t["diffsol"] for t in trials]
    loose_err = np.array(loose["max_abs_error_by_state"])
    tight_err = np.array(tight["max_abs_error_by_state"])
    # These regression budgets describe the accuracy required of a rerun.
    budgets = {
        "forced": [1e-6],
        "robertson-onset": [1e-8, 1e-9, 1e-8],
        "robertson": [1e-6, 1e-9, 1e-6],
        "hodgkin-huxley": [0.01, 1e-4, 1e-4, 1e-4],
    }[name]
    checks = dict(tight_error_budgets=budgets,
                  within_budgets=bool(np.all(tight_err < budgets)),
                  all_states_improved=bool(np.all(tight_err < loose_err)))
    if name.startswith("robertson"):
        checks["mass_within_1e_10"] = max(t["max_mass_error"] for t in (loose, tight)) < 1e-10
        checks["nonnegative_within_1e_12"] = min(t["min_concentration"] for t in (loose, tight)) >= -1e-12
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ["probe", "engine", "c-counter", "output"]:
        parser.add_argument("--" + opt, type=Path, required=True)
    args = parser.parse_args()
    exe, engine, counter = (p.resolve(strict=True) for p in (args.probe, args.engine, args.c_counter))
    cases = [
        ("forced", HERE/"forced.ode", 4, [1.], None),
        ("robertson-onset", HERE/"robertson.ode", 1/64, [1., 0., 0.], kinetics),
        ("robertson", HERE/"robertson.ode", 100, [1., 0., 0.], kinetics),
        ("hodgkin-huxley", REPO/"examples/classics/hodgkin_huxley.ode",
         20, [-65, 0.053, 0.596, 0.318], hodgkin_huxley),
    ]
    report = dict(platform=platform.platform(), numpy=np.__version__, scipy=scipy.__version__,
                  probe_sha256=sha(exe), engine_sha256=sha(engine), c_counter_sha256=sha(counter),
                  lock_sha256=sha(HERE/"Cargo.lock"), cases={})
    for name, model, end, ic, rhs in cases:
        times = np.linspace(0, end, 129)
        if rhs is None:
            expected = np.cos(times)[:, None]
        else:
            ref = solve_ivp(rhs, (0, end), ic, t_eval=times, method="Radau", atol=1e-14, rtol=3e-12)
            if not ref.success:
                raise ValueError(ref.message)
            expected = ref.y.T
        case = report["cases"][name] = dict(source_sha256=sha(model), observations=len(times), end=end, trials=[])
        for rtol, atol in [(1e-4, 1e-9), (1e-7, 1e-12)]:
            probe_cmd = [exe, model, str(rtol), str(atol), ",".join(map(str, times))]
            modes = {
                "diffsol": worker(probe_cmd, times, "jacobian_vector_calls"),
                "cvode_historical": c_trial(engine, counter, model, times, rtol, atol, 1),
                "cvode_corrected": c_trial(engine, counter, model, times, rtol, atol, 0),
            }
            trial = dict(rtol=rtol, atol=atol)
            for mode, (data, stats) in modes.items():
                trial[mode] = stats | scientific_metrics(name, data, expected, times)
            case["trials"].append(trial)
        case["candidate_checks"] = candidate_checks(name, case["trials"])
    with tempfile.TemporaryDirectory() as tmp:
        negative = {}
        for label, source, diagnostic in [
            ("invalid_initial_rhs", "x'=sqrt(x)\ninit x=-1\ndone\n", "nonfinite expression in 'x' at t=0"),
            ("invalid_rhs_after_t_quarter", "x'=sqrt(.25-t)\ninit x=0\ndone\n", "nonfinite expression in 'x' at t="),
            ("discrete_map", "x(t+1)=x+1\ndone\n", "BDF requires a continuous ODE"),
        ]:
            path = Path(tmp) / (label + ".ode")
            path.write_text(source, encoding="ascii")
            try:
                res = subprocess.run([exe, path, "1e-5", "1e-10", "0,1"], input="",
                                     text=True, capture_output=True, timeout=10)
                negative[label] = dict(refused=res.returncode == 1 and not res.stdout and diagnostic in res.stderr,
                                       status=res.returncode, message=res.stderr.strip())
            except subprocess.TimeoutExpired:
                negative[label] = dict(refused=False, status="timeout", message="10 s watchdog")
        report["negative_cases"] = negative
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not all(r["refused"] for r in negative.values()) or not all(
        flag for case in report["cases"].values()
        for flag in case["candidate_checks"].values() if isinstance(flag, bool)
    ):
        raise SystemExit("candidate regression criteria failed; see report")


if __name__ == "__main__":
    main()

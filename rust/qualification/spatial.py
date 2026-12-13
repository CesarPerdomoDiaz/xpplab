"""Reproduce the full unedited Amari and 100-site Kuramoto experiments."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import tempfile
import time

import numpy as np
import psutil
from scipy.ndimage import correlate1d

from compare import ROOT, sha, xpplab


def rust_run(rust, model, args):
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as error:
        start = time.perf_counter()
        proc = subprocess.Popen([rust, "run", model, *args], stdout=output, stderr=error)
        handle = psutil.Process(proc.pid)
        peak = 0
        while proc.poll() is None:
            try:
                info = handle.memory_info()
                peak = max(peak, getattr(info, "peak_wset", info.rss))
            except psutil.NoSuchProcess:
                pass
            time.sleep(.005)
        elapsed = time.perf_counter() - start
        error.seek(0)
        status = json.load(error)
        assert proc.returncode == 0 and status["status"] == "completed", status
        output.seek(0)
        return np.loadtxt(output, delimiter=",", skiprows=1), status, dict(
            cli_wall_seconds=elapsed, cli_peak_working_set_bytes=peak)


def c_run(engine, source):
    with xpplab.load(source, engine_library=engine) as model:
        start = time.perf_counter()
        trajectory = model.run()
        elapsed = time.perf_counter() - start
        assert trajectory.diagnostics["status"] == "completed"
        return np.column_stack([trajectory[k] for k in trajectory.columns]), elapsed


def boundary_controls(rust, engine, work):
    report = {}
    u, p = np.array([1., 3., 5., 7.]), np.array([2., 4., 6., 8.])
    for mode, scipy_mode in [("even", "mirror"), ("zero", "constant"), ("periodic", "wrap")]:
        for functional in [False, True]:
            call = f"fconv({mode},4,1,w,p0,u0,f)" if functional else f"conv({mode},4,1,w,u0)"
            source = work / "boundary.ode"
            source.write_text(f"par s=1\ntable w % 3 10 12 s*(t-8)\nf(pre,post)=pre+10*post\n"
                              f"special z={call}\nu[0..3]'=z([j])\np[0..3]'=0\n"
                              "init u0=1,u1=3,u2=5,u3=7,p0=2,p1=4,p2=6,p3=8\ndone\n")
            for scale in [1., 2.]:
                weights = scale*np.array([2., 3., 4.])
                expected = correlate1d(u, weights, mode=scipy_mode)
                if functional:
                    expected += 10*p*correlate1d(np.ones(4), weights, mode=scipy_mode)
                actual = json.loads(subprocess.check_output([rust, "rhs", source, "--param", f"s={scale}"]))
                with xpplab.load(source, engine_library=engine) as model:
                    model.set(s=scale)
                    c = model.rhs()
                np.testing.assert_array_equal(expected, actual["rhs"][:4])
                np.testing.assert_array_equal(expected, c[:4])
                report[f"{mode}-{'fconv' if functional else 'conv'}-{scale:g}"] = expected.tolist()
    return report


def periodicity(kuramoto):
    # First two complex order parameters reduce the all-pairs sine coupling
    # exactly in real arithmetic. This independent O(N) formulation also
    # tests phase origins: a uniform coordinate shift leaves the RHS invariant.
    omega = np.arange(100)/100
    a, b = .5, .2

    def field(y):
        z = np.exp(1j*y)
        return omega + (np.exp(1j*a)*z.mean()*z.conj()).imag - np.sin(a) + b*((z*z).mean()*z.conj()**2).imag

    x = np.zeros(100)
    maximum = 0.
    for row in kuramoto[1:]:
        dt = .05
        k1 = field(x)
        k2 = field(x + dt*k1/2)
        k3 = field(x + dt*k2/2)
        k4 = field(x + dt*k3)
        x += dt*(k1 + 2*k2 + 2*k3 + k4)/6
        maximum = max(maximum, np.max(np.abs(x-row[1:])))
    assert maximum < 1e-9, maximum
    np.testing.assert_allclose(field(x+.83), field(x), atol=3e-14, rtol=0)
    return dict(order_parameter_final=float(abs(np.exp(1j*x).mean())), harmonic_reference_max_abs=float(maximum))


def field_reference(data, gaussian):
    x = np.arange(-50, 51)*.1
    b = .25 if gaussian else .5
    if gaussian:
        w = (np.exp(-x*x) - 1.05*b*np.exp(-(b*x)**2))*.1
    else:
        w = (np.exp(-abs(x)) - 1.05*b*np.exp(-b*abs(x)))*.1
    state = np.zeros(200)
    state[90:111] = .8
    maximum = 0.
    for row in data[1:]:
        activity = correlate1d(np.asarray(state >= 0, dtype=float), w, mode="mirror")
        state += .05*(-state - .15 + activity)
        maximum = max(maximum, np.max(np.abs(state-row[1:])))
    assert maximum < 3e-12, maximum
    active = np.flatnonzero(state >= 0)
    return dict(scipy_mirror_max_abs=float(maximum), final_center=float(state[100]),
                final_active_sites=active.tolist(), kernel_sum=float(w.sum()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ["rust", "engine", "output"]:
        p.add_argument("--"+flag, type=Path, required=True)
    args = p.parse_args()
    rust, engine = args.rust.resolve(), args.engine.resolve()
    results = dict(platform=platform.platform(), rust_sha256=sha(rust), engine_sha256=sha(engine), cases={})
    with tempfile.TemporaryDirectory() as work:
        results["boundaries"] = boundary_controls(rust, engine, Path(work))
    for name in ["amari", "amarig", "amari2", "kuramot100"]:
        file = ROOT / f"engine/xppaut/ode/{name}.ode"
        native, status, perf = rust_run(rust, file, ["--research-work", "2000000000"])
        historical, c_seconds = c_run(engine, file)
        assert native.shape == historical.shape
        np.testing.assert_array_equal(native.astype(np.float32), historical.astype(np.float32))
        record = dict(source_sha256=sha(file), states=native.shape[1]-1, rows=len(native),
                      steps=status["steps"], rhs_evaluations=status["rhs_evaluations"],
                      rhs_work_units=status["work_units_per_rhs"], research_work_limit=status["work_limit"],
                      trajectory_bytes=native.nbytes, matched_all_stored_binary32=True,
                      c_in_process_integration_seconds=c_seconds, **perf)
        if name == "kuramot100":
            record.update(pair_interactions=100*100*status["rhs_evaluations"], **periodicity(native))
        else:
            record.update(kernel_products=200*101*status["rhs_evaluations"], **field_reference(native, name=="amarig"))
        results["cases"][name] = record
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

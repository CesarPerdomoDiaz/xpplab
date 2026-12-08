"""Measure corrected CVODE, its historical mode, two stock releases and a frozen wheel."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from scipy.integrate import solve_ivp

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "rust/qualification/stiff"))
from study import hodgkin_huxley, kinetics, scientific_metrics, sha
import xpplab


def run_library(engine, path, times, rtol, atol, mode=None):
    with xpplab.load(path, engine_library=engine) as model:
        settings = dict(meth="cvode", tol=rtol, atol=atol, dt=times[-1]/128, total=times[-1])
        if mode is not None:
            settings["cvodeold"] = mode
        sol = model.run(**settings)
        np.testing.assert_array_equal(sol.t, times)
        if sol.diagnostics:
            assert sol.diagnostics["status"] == "completed"
            if mode is not None:
                assert sol.diagnostics["effective_rtol"] == (atol if mode else rtol)
                assert sol.diagnostics["effective_atol"] == (rtol if mode else atol)
        return np.column_stack([sol[name] for name in model.variables])


def run_frozen(wheel, engine, path, times, rtol, atol):
    # The archived candidate has ABI 26. Use its own wheel as the import
    # source, then explicitly load the exact DLL extracted from that wheel.
    worker = """import json, sys, numpy as np
sys.path.insert(0,sys.argv[1])
import xpplab
with xpplab.load(sys.argv[3],engine_library=sys.argv[2]) as model:
    end,rtol,atol = map(float,sys.argv[4:])
    sol=model.run(meth='cvode',total=end,dt=end/128,tol=rtol,atol=atol)
    print(json.dumps(np.column_stack([sol.t,*[sol[k] for k in model.variables]]).tolist()))
"""
    trial = subprocess.run([sys.executable, "-c", worker, wheel, engine, path,
                            str(times[-1]), str(rtol), str(atol)], check=True,
                           cwd=engine.parent, capture_output=True, timeout=30, text=True)
    data = np.asarray(json.loads(trial.stdout))
    np.testing.assert_array_equal(data[:,0], times)
    return data[:,1:]


def run_stock(exe, model, directory):
    out = directory / "out.dat"
    out.unlink(missing_ok=True)
    subprocess.run([exe, model, "-silent", "-outfile", out.name], cwd=directory,
                   env=dict(os.environ, HOME=str(directory), USERPROFILE=str(directory)),
                   stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30)
    a = np.loadtxt(out)
    assert a.shape == (129, 4)
    return a


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("engine", "stock80", "stock842", "patched80", "patched842", "candidate-wheel", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    args.engine = args.engine.resolve(strict=True)
    wheel = args.candidate_wheel.resolve(strict=True)
    result = dict(platform=platform.platform(), engine_sha256=sha(args.engine),
                  candidate_wheel_sha256=sha(wheel), cases={}, stock={})
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        # Extract only the archived engine into private scratch. Preserve the archive.
        with zipfile.ZipFile(wheel) as archive:
            members = [n for n in archive.namelist() if n.startswith("xpplab/_lib/") and
                       n.endswith((".dll", ".so", ".dylib")) and "xppe" in Path(n).name]
            assert len(members) == 1, members
            frozen = work / Path(members[0]).name
            frozen.write_bytes(archive.read(members[0]))
        result["candidate_engine_sha256"] = sha(frozen)
        for name, path, end, ic, rhs in [
            ("forced", REPO/"rust/qualification/stiff/forced.ode", 4, [1.], None),
            ("robertson-onset", HERE/"robertson.ode", 1/64, [1.,0.,0.], kinetics),
            ("robertson", HERE/"robertson.ode", 100, [1.,0.,0.], kinetics),
            ("hodgkin-huxley", REPO/"examples/classics/hodgkin_huxley.ode",
             20, [-65,.053,.596,.318], hodgkin_huxley),
        ]:
            times = np.linspace(0, end, 129)
            if rhs:
                ref = solve_ivp(rhs, (0,end), ic, t_eval=times, method="Radau", rtol=3e-12, atol=1e-14)
                assert ref.success
                expected = ref.y.T
            else:
                expected = np.cos(times)[:,None]
            trials = result["cases"][name] = []
            for rtol, atol in ((1e-4,1e-9), (1e-7,1e-12)):
                corrected = run_library(args.engine, path, times, rtol, atol, 0)
                historical = run_library(args.engine, path, times, rtol, atol, 1)
                candidate = run_frozen(wheel, frozen, path, times, rtol, atol)
                np.testing.assert_array_equal(candidate, historical)
                np.testing.assert_array_equal(run_frozen(wheel,frozen,path,times,atol,rtol), corrected)
                trial = dict(public_tol=rtol, public_atol=atol, historical_equals_candidate=True,
                             reversed_candidate_equals_corrected=True)
                for label, data in [("corrected",corrected),("historical",historical)]:
                    trial[label] = scientific_metrics(name,data,expected,times)
                    trial[label]["f32_sha256"] = hashlib.sha256(data.astype("<f4").tobytes()).hexdigest()
                trials.append(trial)
                if name == "robertson" and rtol == 1e-4:
                    assert historical.min() < -6 and corrected.min() >= 0
                    assert np.abs(corrected-expected).max() < 5e-5
                    for label in ("stock80","stock842","patched80","patched842"):
                        exe = getattr(args,label).resolve(strict=True)
                        table = run_stock(exe, HERE/"robertson.ode", work)
                        np.testing.assert_array_equal(table[:,0].astype("f4"), times.astype("f4"))
                        library = corrected if label.startswith("patched") else historical
                        # XPPAUT's CLI traditionally uses %.8g. Rounding the binary32
                        # observations to that documented text precision should match every cell.
                        np.testing.assert_allclose(table[:,1:],library,rtol=7e-8,atol=1e-18)
                        result["stock"][label] = dict(exe_sha256=sha(exe),minimum=float(table[:,1:].min()),
                            max_delta_from_matching_library=float(np.abs(table[:,1:]-library).max()),
                            **scientific_metrics(name,table[:,1:],expected,times))
            # Voltage and concentrations need independent per-state checks.
            tight = trials[-1]["corrected"]["max_abs_error_by_state"]
            limits = {"forced":[2e-6], "robertson-onset":[1e-6,1e-9,1e-6],
                      "robertson":[1e-6,1e-9,1e-6], "hodgkin-huxley":[.012,1.5e-4,1e-4,1e-4]}
            assert np.all(np.asarray(tight) < limits[name]), (name, tight)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()

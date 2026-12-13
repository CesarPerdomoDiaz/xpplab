"""Verify physical two-point trajectories against SciPy collocation, C shooting and exact solutions."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.integrate import solve_bvp
from scipy.optimize import brentq

from compare import ROOT, sha, xpplab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["rust", "engine", "output"]:
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    rust, engine = args.rust.resolve(), args.engine.resolve()
    cases = {}
    for case in ["killed-cable", "sealed-cable", "mixed-endpoints", "Bratu-lower", "Bratu-upper", "forced"]:
        params, initials, end = {}, {}, 1.
        if case.endswith("cable"):
            file = ROOT/"engine/xppaut/ode/cable.ode"
            a, b = (1, 0) if case == "killed-cable" else (0, 1)
            params.update(a=a, b=b)
            slope = -1/np.tanh(1) if a else -np.tanh(1)
            def exact(x):
                return np.array([np.cosh(x) + slope*np.sinh(x), np.sinh(x) + slope*np.cosh(x)])
            def field(t, y):
                return np.array([y[1], y[0]])
            def bc(left, right):
                return [left[0]-1, a*right[0]+b*right[1]]
        elif case == "mixed-endpoints":
            file = ROOT/"engine/xppaut/ode/dumbbvp.ode"
            u0 = np.cosh(1)/(1-np.sinh(1))
            def exact(x):
                return np.array([u0*np.cosh(x)+np.sinh(x), u0*np.sinh(x)+np.cosh(x)])
            def field(t, y):
                return np.array([y[1], y[0]])
            def bc(left, right):
                return [left[0]-right[1], left[1]-1]
        elif case.startswith("Bratu"):
            file = ROOT/"engine/xppaut/tstauto/exp.ode"
            params.update(p0=2)
            initials.update(u1=1 if case == "Bratu-lower" else 8)
            # u(x)=2 log(cosh(a/2)/cosh(a(x-1/2))) and lambda=2a^2 sech^2(a/2).
            bracket = (0, 2) if case == "Bratu-lower" else (3, 10)
            a = brentq(lambda z: 2*z*z/np.cosh(z/2)**2-2, *bracket)
            def exact(x):
                return np.array([2*np.log(np.cosh(a/2)/np.cosh(a*(x-.5))), -2*a*np.tanh(a*(x-.5))])
            def field(t, y):
                return np.array([y[1], -2*np.exp(y[0])])
            def bc(left, right):
                return [left[0], right[0]]
        else:
            file = ROOT/"engine/xppaut/help/odes/bvp1.ode"
            end = 2.
            exact = None
            def field(t, y):
                return np.array([y[1], np.sin(t*y[0])])
            def bc(left, right):
                return [left[0]-1, right[0]]
        mesh=np.linspace(0, end, 33)
        if case == "Bratu-upper":
            guess = np.vstack([8*mesh*(1-mesh),8*(1-2*mesh)])
        else:
            guess = np.zeros((2, len(mesh)))
        collocation = solve_bvp(field, bc, mesh, guess, tol=1e-10, max_nodes=10_000)
        assert collocation.success, collocation.message
        overrides = [s for kind, values in [("--param",params),("--initial",initials)]
                     for k, v in values.items() for s in (kind, f"{k}={v}")]
        grids = []
        for n in [32,64,128,256]:
            result = json.loads(subprocess.check_output([rust,"bvp",file,"--end",str(end),
                       "--grid",str(n),"--tol","1e-11",*overrides]))
            assert result["status"] == "converged" and result["source_sha256"]==sha(file)
            times = np.asarray(result["times"])
            y = np.asarray(result["states"])
            np.testing.assert_array_equal(times,np.linspace(0,end,n+1))
            residual = np.max(np.abs(bc(y[0],y[-1])))
            assert residual < 1e-11
            er = float(np.max(np.abs(y.T-collocation.sol(times))))
            row=dict(steps=n, scipy_collocation_max_abs=er, independent_endpoint_residual=float(residual),
                     corrected_initial=y[0].tolist(), iterations=result["iterations"], shots=result["shots"],
                     rhs_evaluations=result["rhs_evaluations"])
            if exact:
                row["closed_form_max_abs"] = float(np.max(np.abs(y.T-exact(times))))
            grids.append(row)
        assert grids[-1]["scipy_collocation_max_abs"] < 6e-8, (case,grids)
        assert grids[0]["scipy_collocation_max_abs"] > 20*grids[-1]["scipy_collocation_max_abs"], (case,grids)
        with xpplab.load(file, engine_library=engine) as model:
            model.set(dt=end/256,total=end,**params,**initials)
            sol = model.bvp(tolerance=1e-10, max_iterations=30)
            c = np.column_stack([sol[v] for v in sol.columns[1:]])
        assert c.shape == y.shape
        c_error = float(np.max(np.abs(c-y)))
        assert c_error < 2e-6, (case,c_error)
        cases[case] = dict(source=file.relative_to(ROOT).as_posix(), source_sha256=sha(file),
            c_max_abs_in_stored_precision=c_error, c_rows=len(c), grids=grids)
    args.output.write_text(json.dumps(dict(rust_sha256=sha(rust),c_sha256=sha(engine),cases=cases),
                           indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

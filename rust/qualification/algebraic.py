"""Check historical algebraic sampling and independent reduced physical dynamics."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from compare import ROOT, sha, xpplab
from source_corpus import one


def native(cli, source, *options):
    r = subprocess.run([cli, "run", source, *options], capture_output=True, check=True)
    assert json.loads(r.stderr)["status"] == "completed"
    return np.loadtxt(io.BytesIO(r.stdout), skiprows=1, delimiter=",")


def pendulum(_, y):
    _, v, angle, omega = y
    c, s = np.cos(angle), np.sin(angle)
    accelerations = np.linalg.solve([[6, c], [c, 1]], [s*omega**2, -9.8*s])
    return [v, accelerations[0], omega, accelerations[1]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["rust", "engine", "output"]:
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    cli, engine = args.rust.resolve(), args.engine.resolve()
    folder = ROOT/"engine/xppaut/ode"
    report = dict(rust_sha256=sha(cli), engine_sha256=sha(engine), originals=[], reduced_controls={})
    # Eliminate constraints independently; these functions do not use native
    # finite-difference Newton tolerances or its prior RK-stage roots.
    physical = {
        "dae": ([3.], lambda t, x: [brentq(lambda z: z+z**3+z**5+x[0], -3, 3)]),
        "dae_ex1": ([1.], lambda t, x: [-x[0]]),
        "dae_ex2": ([-3.7182], lambda t, x: [brentq(lambda z: z+np.exp(z)+x[0], -5, 3)]),
        "pend-cart1": ([0., 0., 1.5, 0.], pendulum),
    }
    for name, (y0, rhs) in physical.items():
        path = folder / (name+".ode")
        original = one(cli, engine, path)
        assert all(original[k]["classification"]=="completed-binary32-equal" for k in ("short_grid","source_defaults")), original
        report["originals"].append(original)
        data = native(cli, path, "--total", "2")
        t = data[:,0]
        ref = solve_ivp(rhs, (t[0],t[-1]), y0, t_eval=t, method="DOP853", rtol=2e-13, atol=1e-14)
        assert ref.success
        state = data[:,1:1+len(y0)]
        error = np.max(abs(state-ref.y.T),axis=0)
        limits = {"dae": 3e-5, "dae_ex1": 4e-8, "dae_ex2": 1e-5, "pend-cart1": 3e-5}
        assert max(error) < limits[name], (name,error)
        item=dict(duration=float(t[-1]), maximum_state_errors=error.tolist(),initial_stored_aux=data[0,1+len(y0):].tolist())
        if name == "dae_ex1":
            closed = float(np.max(abs(state[:,0]-np.exp(-t))))
            assert closed < 4e-8
            item["closed_form_x_max_abs"] = closed
        if name == "pend-cart1":
            v,angle,omega=state[:,1:].T
            energy=3*v**2 + np.cos(angle)*v*omega+.5*omega**2+9.8*(1-np.cos(angle))
            momentum=6*v+np.cos(angle)*omega
            item.update(energy_max_drift=float(np.max(abs(energy-energy[0]))),
                        momentum_max_drift=float(np.max(abs(momentum-momentum[0]))))
            assert item["energy_max_drift"]<8e-5 and item["momentum_max_drift"]<2e-5
        report["reduced_controls"][name]=item
    with tempfile.TemporaryDirectory() as work:
        source=Path(work)/"fixed.ode"
        source.write_text("par c=4\nh=z*z\nf(v)=v*v\nx'=h\n0=f(z)-x-c\nsolv z=1\naux alg=z\n@ newt_tol=1e-8,jac_eps=.01,newt_iter=12,dt=.03125,total=.5\ndone\n")
        data=native(cli,source)
        with xpplab.load(source,engine_library=engine) as m:
            effective={k:m.get(k) for k in ("newt_tol","jac_eps","newt_iter")}
            c=m.run()
            np.testing.assert_array_equal(data.astype(np.float32),np.column_stack([c[k] for k in c.columns]).astype(np.float32))
        assert effective==dict(newt_tol=.001,jac_eps=.001,newt_iter=100)
        err=float(max(abs(data[:,1]-4*np.expm1(data[:,0]))))
        assert err<.001 and data[0,2]==1
        report["fixed_binding_control"]=dict(written=dict(newt_tol=1e-8,jac_eps=.01,newt_iter=12),
                                             observed_c_controls=effective,closed_form_max_abs=err)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

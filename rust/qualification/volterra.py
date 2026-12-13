"""Verify unedited regular Volterra equations, mesh convergence and historical kernel snapshots."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.integrate import quad

from compare import ROOT, sha, xpplab
from source_corpus import one


def native(cli, source, *args):
    p = subprocess.run([cli, "run", source, *args], capture_output=True, check=True)
    return np.loadtxt(io.BytesIO(p.stdout), delimiter=",", skiprows=1), json.loads(p.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["rust", "engine", "output"]:
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    rust, engine = args.rust.resolve(), args.engine.resolve()
    paths = [ROOT / f"engine/xppaut/ode/voltex{i}.ode" for i in range(1,5)]
    originals = [one(rust, engine, path) for path in paths]
    assert all(r[key]["classification"]=="completed-binary32-equal" for r in originals for key in ("short_grid","source_defaults"))
    report = dict(rust_sha256=sha(rust), engine_sha256=sha(engine), originals=originals, refinements={})
    controls = [
        ("two-time-sine", paths[0].read_text(), np.sin),
        ("lag-sine", paths[1].read_text(), np.sin),
        ("lag-damped", paths[2].read_text(), lambda t: 2/np.sqrt(3)*np.sin(np.sqrt(3)*t/2)*np.exp(-t/2)),
        ("manufactured-two-time-exponential",
         "u(t)=exp(4*t)+(exp(t*(t+4))-1)/(t+4)-int{exp(t*t')*u}\ninit u=1\ndone\n",
         lambda t: np.exp(4*t)),
    ]
    with tempfile.TemporaryDirectory() as work:
        source = Path(work)/"control.ode"
        for key,text,exact in controls:
            errors=[]
            for n in [16,32,64,128]:
                # Set DT in the source before loading: XPPAUT caches lag samples
                # from source settings and original parameter values.
                lines=text.strip().splitlines()
                lines.insert(-1, f"@ dt={1/n},total=1")
                source.write_text("\n".join(lines)+"\n")
                data,status=native(rust,source)
                assert status["status"]=="completed" and status["rhs_evaluations"]==0 and len(data)==n+1
                e=float(np.max(abs(data[:,1]-exact(data[:,0]))))
                errors.append(e)
                with xpplab.load(source, engine_library=engine) as model:
                    c=model.run()
                    assert c.diagnostics["status"]=="completed"
                    np.testing.assert_array_equal(data.astype(np.float32),np.column_stack([c[k] for k in c.columns]).astype(np.float32))
            ratios=np.asarray(errors[:-1])/errors[1:]
            assert np.all((ratios>3.7)&(ratios<4.3)), (key,errors)
            report["refinements"][key]=dict(intervals=[16,32,64,128],max_abs=errors,ratios=ratios.tolist())
        source.write_text("par c=1\nu(t)=1+int{c+t#u}\n@ dt=.2,total=.4\ndone\n")
        for overrides in [[], ["--param","c=2"]]:
            data,meta=native(rust,source,"--dt",".1",*overrides)
            assert meta["source_lag_dt"]==.2 and abs(data[1,1]-(1+.05*1.2)/.95)<1e-14
            with xpplab.load(source,engine_library=engine) as m:
                c=m.run(dt=.1,**({"c":2} if overrides else {}))
                np.testing.assert_array_equal(data[:,1].astype(np.float32),c["U"].astype(np.float32))
        report["frozen_lag_control"]=dict(source_dt=.2,requested_dt=.1,source_c=1,overridden_c=2,
                                           first_step=float(data[1,1]))
    # The fourth historical source writes a plus exp(-(t+4)) in its
    # forcing. Substitution of its advertised exp(4t) leaves a defect.
    defect=[]
    for t in [0.,.25,.5,1.]:
        forcing=np.exp(4*t)+(np.exp(t*(t+4))+np.exp(-(t+4)))/(t+4)
        integral=quad(lambda s:np.exp(t*s)*np.exp(4*s),0,t,epsabs=1e-13)[0]
        residual=forcing-integral-np.exp(4*t)
        np.testing.assert_allclose(residual,(1+np.exp(-(4+t)))/(4+t),rtol=0,atol=4e-14)
        defect.append(dict(t=t,forcing_minus_integral_minus_advertised_value=residual))
    report["voltex4_advertised_solution_defect"]=defect
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

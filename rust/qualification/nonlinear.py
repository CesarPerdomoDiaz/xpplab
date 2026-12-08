"""Independently qualify finite-time spectra, periodic adjoints and first-order phase interactions."""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp
import xpplab as xs

from periodic import ROOT, run, sha


def spectra(cli, temp):
    cases = []
    def check(name, path, duration, transient, interval, dt, expect=None):
        args = ["--duration", duration, "--transient", transient, "--interval", interval, "--dt", dt]
        rust = run(cli, "spectrum", path, *args)
        assert rust["termination"] == "completed" and rust["rows"][-1]["elapsed"] == duration
        row = rust["rows"][-1]
        with xs.load(path) as model:
            tab = model.lyapunov_spectrum(duration, transient=transient, interval=interval, tolerance=1e-10)
            cc = [float(tab[c][-1]) for c in tab.columns if c.startswith("lambda")]
            div = float(tab["mean_divergence"][-1]) if "mean_divergence" in tab.columns else None
        rs = np.array(row["rates"])
        if expect is not None:
            # The deterministic generic frame retains a 1/T orientation bias.
            tolerance = 2e-6 if name == "linear" and duration == 40 else 4e-7
            np.testing.assert_allclose(rs, expect, atol=tolerance, rtol=0)
            np.testing.assert_allclose(cc, expect, atol=tolerance, rtol=0)
        else:
            assert .7 < rs[0] < 1.1 and abs(rs[1]) < .12 and -15 < rs[2] < -14
            assert .7 < cc[0] < 1.1 and abs(cc[1]) < .12
            assert abs(sum(cc)+41/3) < 1e-6
            assert abs(sum(rs)+41/3) < 4e-5
        cases.append(dict(name=name, model_sha256=sha(path), duration=duration, transient=transient,
                          interval=interval, rust_step=dt, rust_rates=row["rates"], c_rates=cc,
                          rust_mean_divergence=row["mean_divergence"], c_mean_divergence=div))
    path = temp/"linear.ode"
    exact = [.25, 0, -.5, -1, -2]
    path.write_text("\n".join(f"v{i}'={r}*v{i}" for i, r in enumerate(exact))+"\ninit v0=0,v1=0,v2=0,v3=0,v4=0\ndone\n")
    for interval in (.25, 1.):
        for t in (40, 160):
            check("linear", path, t, 20, interval, .0125, exact)
        errors = [np.max(abs(np.array(item["rust_rates"])-exact)) for item in cases[-2:]]
        assert errors[1] < .3 * errors[0]
    path = temp/"phases.ode"
    path.write_text("par g=.4\np'=1+g*sin(q-p)\nq'=1-g*sin(q-p)\ninit p=0,q=.2\n@ bound=1000\ndone\n")
    check("coupled_phases", path, 40, 35, .5, .0125, [0., -.8])
    path = temp/"map.ode"
    path.write_text("x(t+1)=.8*x\ny(t+1)=-1.2*y\ninit x=0,y=0\n@ meth=discrete\ndone\n")
    check("map", path, 63, 53, 4, 1, np.log([1.2,.8]))
    for t, interval in [(60, .25), (150, .25), (150, .5)]:
        check("lorenz", ROOT/"examples/classics/lorenz.ode", t, 20, interval, .005)
    return cases


def phases(cli, periodic):
    inputs = json.loads(periodic.read_text())
    out = {}
    fixtures = [
        ("lambda_omega", ROOT/"tests/models/lambda_omega.ode", [1.,0.], 2*np.pi/1.5, ["x","y"], {"w":1.5}),
        ("vdp_mu_1.0", ROOT/"examples/classics/vanderpol.ode", None, None, ["x","y"], {"mu":1.}),
        ("fhn_moderate", ROOT/"examples/classics/fitzhugh_nagumo.ode", None, None, ["v","w"], {"eps":.2}),
    ]
    for name, path, seed, period, names, pars in fixtures:
        if seed is None:
            ref = inputs["oscillators"][name]
            seed, period = ref["section_seed"], ref["section_period"]
        fixed = [w for k,v in pars.items() for w in ("--param",f"{k}={v}")]
        fixed += [w for k,v in zip(names,seed) for w in ("--initial",f"{k}={v:.17g}")]
        fixed += ["--period", period]
        def field(y):
            x,v = y
            if name == "vdp_mu_1.0":
                return np.array([v,(1-x*x)*v-x]), np.array([[0,1],[-1-2*x*v,1-x*x]])
            if name == "fhn_moderate":
                return np.array([x-x**3/3-v+.5,.2*(x+.7-.8*v)]), np.array([[1-x*x,-1],[.2,-.16]])
            g=1-x*x-v*v
            w=1.5+1.5*g
            return np.array([x*g-v*w,v*g+x*w]), np.array([
                [g-2*x*(x-1.5*v),-w-2*v*(x-1.5*v)],
                [w-2*x*(v+1.5*x),g-2*v*(v+1.5*x)]])
        runs = []
        for grid in (256,512):
            r=run(cli,"phase-response",path,*fixed,"--grid",grid)
            t=np.array(r["times"])
            z=np.array(r["adjoint"])
            orbit=np.array(r["samples"])
            def extended(t,y):
                f,j=field(y[:2])
                return np.r_[f, (j@y[2:].reshape(2,2)).ravel()]
            flow=solve_ivp(extended,(0,t[-1]),np.r_[orbit[0],np.eye(2).ravel()],method="DOP853",
                           dense_output=True,rtol=3e-13,atol=1e-14)
            assert flow.success
            vals,vec=np.linalg.eig(flow.y[2:,-1].reshape(2,2).T)
            zz=np.real_if_close(vec[:,np.argmin(abs(vals-1))])
            zz=zz/np.dot(zz,field(orbit[0])[0])
            sol=solve_ivp(lambda s,v: -field(flow.sol(s)[:2])[1].T@v, (t[-1],0), zz, t_eval=t[::-1],
                          method="DOP853",rtol=3e-13,atol=1e-14)
            assert sol.success
            sci_error=float(np.max(abs(z-sol.y[:,::-1].T)))
            with xs.load(path) as model:
                model.set(**pars,**dict(zip(names,orbit[0])),dt=t[-1]/(grid*4),total=t[-1],maxstor=grid*4+10)
                model.run()
                c=model.adjoint(tolerance=1e-9)
                ct=c[c.columns[0]]
                zc=np.column_stack([np.interp(t,ct,c[k.upper()]) for k in names])
                c_error=float(np.max(abs(zc-z)))
                c_relative=c_error/float(np.max(abs(z)))
            record=dict(grid=grid,boundary_error=r["boundary_error"],normalization_error=r["normalization_error"],
                        rust_vs_scipy_max=sci_error,rust_vs_c_max=c_error,rust_vs_c_relative=c_relative)
            if name=="lambda_omega":
                exact=np.column_stack((-1.5*orbit[:,0]-orbit[:,1],orbit[:,0]-1.5*orbit[:,1]))/1.5
                record["rust_vs_analytic_max"]=float(np.max(abs(z-exact)))
            runs.append(record)
        assert runs[-1]["rust_vs_scipy_max"] < 2e-5, (name,runs)
        assert runs[-1]["rust_vs_c_relative"] < 0.015, (name,runs)
        out[name]=dict(source_sha256=sha(path),seed=seed,period_guess=period,parameters=pars,meshes=runs)
        if name=="lambda_omega":
            h=run(cli,"phase-interaction",path,*fixed,"--grid",512,"--lags",128,"--matrix","1,0;0,1")
            psi=1.5*np.array(h["lags"])
            hh=(np.sin(psi)-1.5*(np.cos(psi)-1))/1.5
            max_error=float(np.max(abs(hh-h["interaction"])))
            assert max_error<1e-6 and [k["stability"] for k in h["locks"]]==["stable","unstable"]
            with xs.load(path) as model:
                model.set(w=1.5,dt=h["period"]/2048,total=h["period"],maxstor=2060)
                model.run()
                model.adjoint(tolerance=1e-9)
                table=model.phase_model(["x'-x","y'-y"])
                h_c=np.interp(h["lags"],table["phase"],table["H"])
            c_error=float(np.max(abs(h_c-h["interaction"])))
            assert c_error<1e-3
            out[name]["phase_interaction"]=dict(matrix=[[1,0],[0,1]],grid=512,lags=128,
                analytic_error=max_error,c_error=c_error,locks=h["locks"])
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--periodic",type=Path,default=ROOT/"rust/qualification/cycle-iv-periodic.json")
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        result=dict(schema=1,rust_cli_sha256=sha(a.cli),c_engine_sha256=sha(xs.find_engine_library()),
                    numpy=np.__version__,scipy=scipy.__version__,spectra=spectra(a.cli.resolve(),Path(temp)),phase=phases(a.cli.resolve(),a.periodic))
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Wrote",a.out)

"""Reproduce the spring fit, square-prism onset and a three-state basin with persistent models."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares
from cycle3_analysis import command, ROOT

sys.path.insert(0,str(ROOT/"python/src"))
import xpplab


def portable(run):
    keys=("executed_backend","method","status","seed","t0","dt","rtol","atol",
          "requested_endpoint","achieved_time","accepted_steps","rejected_steps","rows","rhs_evaluations")
    return {k:run.diagnostics[k] for k in keys if k in run.diagnostics}


def spring(a):
    path=ROOT/"examples/studies/nonlinear-spring/spring.ode"
    settings=dict(total=4, dt=1/64)
    with xpplab.load(path, engine_library=a.engine) as legacy:
        ref=legacy.run(**settings)
        times=np.asarray(ref.t)
        measured=np.asarray(ref["x"])
    starts=[[.8,.4],[1.,2.8],[3.1,.8],[2.5,2.4]]
    def fit(start):
        with owner.fork() as m:
            def trajectory(p):
                return m.run(**settings, meth="dopri5", rtol=2e-10, atol=1e-12, alpha=p[0], beta=p[1])
            def residual(p):
                return np.asarray(trajectory(p)["x"])-measured
            result=least_squares(residual,start,bounds=([.2,.1],[4.,4.]),xtol=1e-11,ftol=1e-11,gtol=1e-11)
            run=trajectory(result.x)
            assert result.success and np.max(np.abs(result.x-[2,1.5]))<3e-6
            np.testing.assert_array_equal(run.t,times)
            return dict(start=start,estimate=result.x.tolist(),rms=float(np.linalg.norm(result.fun)/np.sqrt(len(times))),
                        evaluations=result.nfev,diagnostics=portable(run))
    with xpplab.load(path,backend="rust",rust_library=a.library) as owner, ThreadPoolExecutor(4) as pool:
        fits=list(pool.map(fit,starts))
    return dict(model_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),measurements="C RK4 binary32, noise-free",
                times=[float(times[0]),float(times[-1])],observations=len(times),fits=fits)


def prism(a):
    path=ROOT/"examples/studies/square-prism-galloping/prism.ode"
    threshold=.04/(.0005*2.69)
    branch=command(a.cli,"branch-report",path,"--vary","wind","--ds",.25,"--steps",24)
    crossing=[p["point"]["parameter"] for p in branch["special"] if p["kind"]=="oscillatory_spectral_crossing"]
    assert len(crossing)==1 and abs(crossing[0]-threshold)<2e-6
    runs=[]
    with xpplab.load(path,backend="rust",rust_library=a.library) as m, xpplab.load(path,engine_library=a.engine) as c:
        assert m.branch_report("wind",.25,24)=={**branch,"transport":"native"}
        for wind,q0 in [(25.,1.),(45.,1.),(45.,4.)]:
            def rhs(_,state):
                q,v=state
                s=v/wind
                lift=s*(2.69+s*s*(-168+s*s*(6270-59900*s*s)))
                return [v,-q-.04*v+.0005*wind**2*lift]
            params=dict(wind=wind,q=q0,dt=1/32,total=32)
            run=m.run(**params,meth="dopri5",atol=1e-11,rtol=1e-8)
            old=c.run(**params)
            ref=solve_ivp(rhs,(0.,32.),[q0,0.],method="DOP853",t_eval=run.t,rtol=2e-12,atol=1e-13)
            assert ref.success
            trace=np.array([run["q"],run["v"]])
            dual=np.array([old["q"],old["v"]])
            error=float(np.max(abs(trace-ref.y)))
            c_error=float(np.max(abs(dual-ref.y)))
            assert error<3e-6 and c_error<1e-4
            runs.append(dict(wind=wind,initial_q=q0,max_error_rust=error,max_error_c=c_error,
                             endpoint=trace[:,-1].tolist(),diagnostics=portable(run)))
    return dict(model_sha256=branch["source_sha256"],analytic_onset=threshold,rust_crossing=crossing[0],runs=runs)


def basins(a,path):
    path.write_text("x'=x-x^3\ny'=x-y\nz'=y-z\n@ dt=.03125,total=16\ndone\n",encoding="ascii")
    seeds=np.random.default_rng(93121).uniform(-1.6,1.6,(24,3))
    with ExitStack() as context:
        c=context.enter_context(xpplab.load(path,engine_library=a.engine))
        owner=context.enter_context(xpplab.load(path,backend="rust",rust_library=a.library))
        models=[context.enter_context(owner.fork()) for _ in range(4)]
        def batch(i):
            output=[]
            for j in range(i,len(seeds),4):
                guess=dict(zip("xyz",seeds[j]))
                run=models[i].run(**guess)
                end=[float(run[k][-1]) for k in "xyz"]
                classification=int(np.sign(seeds[j,0]))
                assert np.max(np.abs(np.array(end)-classification))<.035
                eq=models[i].equilibrium(guess)
                point=np.array([eq[k] for k in "xyz"])
                assert max(abs(point-round(point[0])))<1e-8 and abs(round(point[0]))<=1
                output.append((j,dict(seed=seeds[j].tolist(),endpoint=end,basin=classification,
                                      newton_root=round(point[0]),residual=eq.residual)))
            return output
        with ThreadPoolExecutor(4) as pool:
            outcomes=dict(item for group in pool.map(batch,range(4)) for item in group)
        for j,seed in enumerate(seeds):
            run=c.run(**dict(zip("xyz",seed)))
            np.testing.assert_array_equal(np.array(outcomes[j]["endpoint"],dtype="<f4"),
                                          np.array([run[k][-1] for k in "xyz"],dtype="<f4"))
    return dict(model_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),seed=93121,workers=4,
                method="RK4",dt=1/32,total=16,samples=[outcomes[j] for j in range(len(seeds))])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("engine","library","cli","report"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as work:
        result=dict(binaries_sha256={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in vars(a).items() if k!="report"},spring=spring(a),galloping=prism(a),basins=basins(a,Path(work)/"basin.ode"))
    a.report.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")

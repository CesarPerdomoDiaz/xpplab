"""Locate the contributor's Goodwin spectral crossing and measure the nearby periodic family."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, root
from periodic import ROOT,run,sha


def reference(a,seed=None):
    s=brentq(lambda z:z*(1+z**10)-a,0,2)
    def field(t,y):
        x,v,z=y
        return np.array([a/(1+z**10)-x,x-v,v-z])
    def section(t,y):
        return y[0]-s
    section.direction=1
    control=dict(method="DOP853",rtol=2e-11,atol=1e-12)
    settled=solve_ivp(field,[0,320],[1,1,1] if seed is None else seed,events=section,**control)
    hits=settled.t_events[0]
    assert settled.success and len(hits)>=3
    guess=[*settled.y_events[0][-1,1:],hits[-1]-hits[-2]]
    def residual(q):
        y=[s,*q[:2]]
        return solve_ivp(field,[0,q[-1]],y,**control).y[:,-1]-y
    sol=root(residual,guess,tol=1e-10)
    if not sol.success or sol.x[-1]<3 or max(abs(residual(sol.x)))>1e-9:
        raise ValueError(f"SciPy shooting failed for a={a}")
    y0=np.array([s,*sol.x[:2]])
    def tangent(t,state):
        x,y,z=state[:3]
        jac=np.array([[-1.,0.,-10*a*z**9/(1+z**10)**2],[1.,-1.,0.],[0.,1.,-1.]])
        return np.r_[field(t,state[:3]),(jac@state[3:].reshape(3,3)).ravel()]
    period=sol.x[-1]
    flow=solve_ivp(tangent,[0,period],np.r_[y0,np.eye(3).ravel()],t_eval=np.linspace(0,period,257),**control)
    return y0,period,np.linalg.eigvals(flow.y[3:,-1].reshape(3,3)),np.ptp(flow.y[0])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    model=ROOT/"examples/classics/goodwin.ode"
    exact=5*4**.1
    eq=run(args.rust,"branch-report",model,"--param","a=4","--vary","a","--ds",.05,"--steps",65)
    point=next(p["point"] for p in eq["special"] if p["kind"]=="oscillatory_spectral_crossing")
    if abs(point["parameter"]-exact)>1e-6:
        raise ValueError("the Goodwin spectral crossing moved")
    report=dict(source_sha256=sha(model),native_sha256=sha(args.rust),hill_exponent=10,
                analytical_crossing=exact,native_crossing=point["parameter"],limiting_period=2*np.pi/np.sqrt(3),orbits=[])
    seed=None
    for a in [7.,6.15,5.86]:
        seed,period,spectrum,amplitude=reference(a,seed)
        options=[item for k,v in zip("xyz",seed) for item in ("--initial",f"{k}={v:.17g}")]
        orbit=run(args.rust,"periodic",model,"--param",f"a={a}","--period",period,"--grid",384,"--tol",1e-10,*options)
        mu=np.array([complex(m["re"],m["im"]) if isinstance(m,dict) else complex(*m) for m in orbit["multipliers"]])
        error=float(max(abs(np.sort_complex(mu)-np.sort_complex(spectrum))))
        if abs(orbit["period"]-period)>2e-6 or amplitude<.01 or error>2e-6:
            raise ValueError(f"unresolved Goodwin orbit a={a}, multipliers={orbit['multipliers']}")
        report["orbits"].append(dict(a=a,seed=seed.tolist(),period=orbit["period"],independent_period=period,
                  peak_to_peak_x=amplitude,multipliers=orbit["multipliers"],max_spectrum_error=error,
                  stability=orbit["stability"],neutral_error=orbit["neutral_error"],residual=orbit["residual"]))
    if not all(report["orbits"][i]["peak_to_peak_x"]>report["orbits"][i+1]["peak_to_peak_x"] for i in [0,1]):
        raise ValueError("the sampled near-Hopf family did not shrink")
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

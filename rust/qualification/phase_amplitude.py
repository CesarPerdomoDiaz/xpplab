"""Independently check native phase-amplitude recovery and bounded planar isochrons."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
import xpplab as xs
from periodic import ROOT, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = json.loads((ROOT/"rust/qualification/cycle-iv-periodic.json").read_text())["oscillators"]
    report = dict(rust_sha256=sha(args.library), cases={})
    clock = (ROOT/"tests/models/lambda_omega.ode", {"w":1.5}, [1.,0.], 2*np.pi/1.5)
    vdp = (ROOT/"examples/classics/vanderpol.ode", {"mu":1}, base["vdp_mu_1.0"]["section_seed"], base["vdp_mu_1.0"]["section_period"])
    fhn = (ROOT/"examples/classics/fitzhugh_nagumo.ode", {"eps":.2}, base["fhn_moderate"]["section_seed"], base["fhn_moderate"]["section_period"])
    for kind, (source, params, seed, period) in zip(("clock","vdp","fhn"), (clock,vdp,fhn)):
        def field(t, y):
            x,v = y
            if kind == "vdp":
                return [v, (1-x*x)*v-x]
            if kind == "fhn":
                return [x-x**3/3-v+.5, .2*(x+.7-.8*v)]
            g = 1-x*x-v*v
            w = 1.5+1.5*g
            return [x*g-v*w,v*g+x*w]
        entry = report["cases"][kind] = dict(source_sha256=sha(source), parameters=params, recovery=[])
        with xs.Model.from_text(source.read_text(), backend="rust", rust_library=args.library) as m:
            m.set(**params)
            at = dict(zip(m.variables, seed))
            times = np.linspace(0, period, 101)
            for displacement in (.002, .02, .2):
                delta = np.array([displacement, -.5*displacement])
                result = m.phase_amplitude(period, delta, times, grid=512, at=at)
                initial = np.asarray(result["orbit"][0])+delta
                sol = solve_ivp(field, [0,times[-1]], initial, method="DOP853", rtol=2e-12, atol=1e-13, t_eval=times)
                assert sol.success
                e = np.linalg.norm(np.asarray(result["phase_only"])-sol.y.T, axis=1)
                ea = np.linalg.norm(np.asarray(result["phase_amplitude"])-sol.y.T, axis=1)
                entry["recovery"].append(dict(displacement=displacement, rms_phase=float(np.sqrt(np.mean(e**2))),
                                             rms_amplitude=float(np.sqrt(np.mean(ea**2))),
                                             max_phase=float(max(e)), max_amplitude=float(max(ea)),
                                             endpoint_phase=float(e[-1]), endpoint_amplitude=float(ea[-1])))
                assert result["exponent"]<0 and result["boundary_error"]<1e-5
                if displacement==.002:
                    assert max(ea)<max(e)
                if kind=="clock":
                    assert abs(result["exponent"]+2)<1e-7
                entry["exponent"] = result["exponent"]
            curves = m.isochrons(2, period=period, reach=.10, steps=3, periods=3, grid=512, at=at)
            entry["isochrons"] = dict(termination=curves["termination"], curves=[])
            assert curves["termination"]=="completed"
            orbit=np.asarray(result["orbit"])
            for c in curves["curves"]:
                target=orbit[round(c["phase"]*512)]
                returns=[]
                for pt in c["points"][1:]:
                    sol=solve_ivp(field,[0,4*result["period"]],pt["state"],method="DOP853",rtol=2e-12,atol=1e-13)
                    assert sol.success
                    distance=float(np.linalg.norm(sol.y[:,-1]-target))
                    assert distance<3e-5, (kind, c["phase"],distance)
                    returns.append(distance)
                    if kind=="clock":
                        x,y=pt["state"]
                        asym=np.arctan2(y,x)-1.5*np.log(np.hypot(x,y))-2*np.pi*c["phase"]
                        assert abs(np.arctan2(np.sin(asym),np.cos(asym)))<2e-7
                entry["isochrons"]["curves"].append(dict(phase=c["phase"],points=len(c["points"]),
                        terminal_offset=c["points"][-1]["offset"], independent_return_error=max(returns)))
        print(kind, entry["exponent"], entry["recovery"][0], flush=True)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

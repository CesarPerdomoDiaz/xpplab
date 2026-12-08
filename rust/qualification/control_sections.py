"""Cross-check local MIMO gains and physical Poincaré sections using C, SciPy and analytic controls."""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np
from scipy import linalg
from compare import command,sha,xpplab


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ["rust","engine","output"]:
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    report=dict(binaries={k:sha(getattr(args,k)) for k in ("engine","rust")},section=[],mimo={})
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/"control.ode"
        path.write_text("par drive=0,base=0\nx'=v+base\nv'=drive-4*x-.5*v-.2*x^3\ninit x=.5,v=0\ndone\n",encoding="utf-8")
        plant=json.loads(command([args.rust,"mimo",path,"--inputs","drive,base","--outputs","v,x","--omega","0,.1,1,2,5,50"]).stdout)
        a=np.array([[0,1],[-4.15,-.5]])
        b=np.array([[0,1],[1,0]])
        c=np.array([[0,1],[1,0]])
        with xpplab.load(path,engine_library=args.engine) as legacy:
            def rhs(state):
                return np.asarray(legacy.rhs(state))
            y=np.array([.5,0.])
            ca=np.column_stack([(rhs(y+1e-5*e)-rhs(y-1e-5*e))/2e-5 for e in np.eye(2)])
            cb=[]
            for name in ("drive","base"):
                legacy.set(**{name:.125})
                hi=rhs(y)
                legacy.set(**{name:-.125})
                lo=rhs(y)
                legacy.set(**{name:0})
                cb.append((hi-lo)/.25)
        np.testing.assert_allclose(plant["A"],ca,rtol=0,atol=1e-9)
        np.testing.assert_allclose(plant["B"],np.transpose(cb),rtol=0,atol=1e-9)
        errors=[]
        for row in plant["frequency_response"]:
            reference=c@linalg.solve(1j*row["omega"]*np.eye(2)-a,b)
            actual=np.array(row["real"])+1j*np.array(row["imaginary"])
            errors.append(float(np.max(abs(actual-reference))))
        assert max(errors)<1e-8
        assert plant["controllability_rank"]==np.linalg.matrix_rank(np.column_stack((b,a@b)))==2
        assert plant["observability_rank"]==np.linalg.matrix_rank(np.vstack((c,c@a)))==2
        report["mimo"]=dict(source_sha256=sha(path),state_order=["x","v"],input_order=["drive","base"],output_order=["v","x"],
                operating_residual=plant["operating_residual"],A=plant["A"],B=plant["B"],
                frequency_response=plant["frequency_response"],scipy_max_complex_error=max(errors),
                c_jacobian_max_abs=float(np.max(abs(np.array(plant["A"])-ca))))
        for dt in [.125,.0625,.03125]:
            path.write_text(f"x'=v\nv'=-x\ninit x=0,v=1\n@ dt={dt},total=24\ndone\n",encoding="utf-8")
            for label,sign in [("rising",1),("falling",-1)]:
                result=json.loads(command([args.rust,"section",path,"--axis","x","--direction",label]).stdout)
                t=np.array(result["times"])
                expected=(np.arange(len(t))+(1 if sign==1 else 0.5))*2*np.pi
                with xpplab.load(path,engine_library=args.engine) as legacy:
                    run=legacy.run(poimap="section",poivar="x",poipln=0,poisgn=sign)
                np.testing.assert_allclose(run.t,t,rtol=0,atol=3e-6)
                np.testing.assert_allclose(run["V"],np.array(result["points"])[:,1],rtol=0,atol=3e-6)
                report["section"].append(dict(dt=dt,source_sha256=sha(path),direction=label,
                    counts=len(t),mean_period=result["mean_period"],max_analytical_time_error=float(max(abs(t-expected))),
                    max_c_time_error=float(max(abs(t-run.t)))))
        for label in ["rising","falling"]:
            group=[r for r in report["section"] if r["direction"]==label]
            if not group[-1]["max_analytical_time_error"]<group[0]["max_analytical_time_error"]:
                raise RuntimeError("harmonic crossing time failed to refine")
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

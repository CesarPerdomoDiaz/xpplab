"""Compare every reset against a passive C observer and measure physical refinement."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np
from compare import ROOT, sha, xpplab

FILES = ["examples/classics/bouncing_ball.ode"] + [
    f"engine/xppaut/ode/{name}.ode" for name in ("delta", "iaf", "lorliap", "lorpecor", "rossler-pecora")]
FIELDS = ("event_id", "time", "before (state order)", "after (state order)")


def reference(path, library, output):
    with xpplab.load(path, engine_library=library) as model:
        run = model.run()
        if run.diagnostics["status"] != "completed":
            raise ValueError(run.diagnostics)
        np.save(output, np.column_stack([run[k] for k in run.columns]))


def with_controls(source, dt, total):
    lines = []
    for line in source.splitlines():
        if line.startswith("@"):
            options = [opt for opt in re.split("[, ]+", line[1:].strip()) if opt and
                       opt.split("=")[0].lower() not in ("dt","total","trans","transient","nout","meth","maxstor")]
            if options:
                lines.append("@ " + ",".join(options))
        elif line.strip().lower() in ("d","done"):
            lines.extend([f"@ dt={dt},total={total},meth=rk4,nout=1,maxstor=160000", "done"])
        else:
            lines.append(line)
    return "\n".join(lines)+"\n"


def load_trace(file):
    return np.loadtxt(file, delimiter=",", ndmin=2)


def compare_rows(a,b):
    if a.shape != b.shape:
        return {"shapes": [list(a.shape),list(b.shape)]}
    return dict(binary32_equal=bool(np.array_equal(a.astype("f4"), b.astype("f4"))),
                max_time_abs=float(max(abs(a[:,0]-b[:,0]))),
                max_state_aux_abs=float(np.max(abs(a[:,1:]-b[:,1:]))))


def compare_hits(a,b):
    n = min(len(a),len(b))
    dim = (a.shape[1]-2)//2
    return dict(counts=[len(a),len(b)], matched_ids=bool(np.array_equal(a[:n,0],b[:n,0])),
                first_time=[a[0,1],b[0,1]],last_time=[a[-1,1],b[-1,1]],
                first_pre_post_abs=float(np.max(abs(a[0,2:]-b[0,2:]))),
                max_time_abs=float(np.max(abs(a[:n,1]-b[:n,1]))),
                max_pre_abs=float(np.max(abs(a[:n,2:2+dim]-b[:n,2:2+dim]))),
                max_post_abs=float(np.max(abs(a[:n,2+dim:]-b[:n,2+dim:]))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["trace","observer","engine","output","single"]:
        parser.add_argument("--"+key, type=Path)
    args = parser.parse_args()
    if args.single:
        reference(args.single,args.engine,args.output)
        return
    report = dict(ledger_fields=FIELDS, library_hashes={k:sha(getattr(args,k)) for k in ("engine","observer","trace")},
                  comparisons={}, refinement={})
    with tempfile.TemporaryDirectory() as work:
        d=Path(work)

        def native(source,method,max_step=None):
            cmd=[args.trace,source,method,d/"out.csv",d/"hits.csv"]
            if max_step is not None:
                cmd.append(str(max_step))
            subprocess.run(cmd,check=True,timeout=120)
            return load_trace(d/"out.csv"),load_trace(d/"hits.csv")

        def control(source,library,ledger):
            env=dict(os.environ)
            if ledger:
                (d/"c.csv").write_bytes(b"")
                env["XPPLAB_QUAL_EVENT_LEDGER"]=str(d/"c.csv")
            subprocess.run([sys.executable,__file__,"--single",source,"--engine",library,"--output",d/"ref.npy"],
                           env=env,check=True,timeout=120,stdout=subprocess.DEVNULL)
            return np.load(d/"ref.npy")

        for file in FILES:
            source=ROOT/file
            baseline=control(source,args.engine,False)
            observed=control(source,args.observer,True)
            if not np.array_equal(baseline,observed):
                raise ValueError(f"{file}: the observer changed C's scientific output")
            hits=load_trace(d/"c.csv")
            result = dict(source_sha256=sha(source),c_rows=len(observed),c_guards=len(hits))
            for method in ["historical","refined"]:
                samples,events=native(source,method)
                result[method]=dict(samples=compare_rows(samples,observed),hits=compare_hits(events,hits))
            report["comparisons"][file]=result

        # Exact positive crossing sequences for free fall, leaky integrate-and-fire and two phase clocks.
        cases=[(FILES[0],(.0125,.00625,.003125),3.7),
               (FILES[2],(.2,.1,.05),12),(FILES[1],(.25,.125,.0625),15),
               ("engine/xppaut/ode/duck.ode",(.04,.02,.01),1000)]
        for file,dts,total in cases:
            original=(ROOT/file).read_text(encoding="utf-8")
            group=[]
            for dt in dts:
                test=d/"study.ode"
                test.write_text(with_controls(original,dt,total),encoding="utf-8",newline="\n")
                row=dict(dt=dt,source_sha256=sha(test))
                for method in ("historical","refined","dopri5"):
                    max_step=20*dt if file.endswith("duck.ode") and method=="dopri5" else None
                    _,hits=native(test,method,max_step)
                    t=hits[:,1]
                    entry=dict(count=len(t),first=t[0],last=t[-1])
                    if max_step is not None:
                        entry["max_internal_step"]=max_step
                    if file==FILES[0]:
                        drop=math.sqrt(2/9.81)
                        exact=drop*(1+2*.8*(1-.8**np.arange(len(t)))/(1-.8))
                        entry["max_restitution_error"]=float(np.max(abs(hits[:,5]+.8*hits[:,3])))
                    elif file==FILES[2]:
                        exact=math.log(6)+np.arange(len(t))*math.log(8.5)
                    elif file==FILES[1]:
                        exact=2*math.pi*(1+(np.arange(len(t))//2))
                    else:
                        exact=None
                    if exact is not None:
                        entry["max_analytic_time_error"]=float(max(abs(t-exact)))
                    row[method]=entry
                group.append(row)
            report["refinement"][file]=group
        args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
        for file,result in report["comparisons"].items():
            vintage=result["historical"]
            hit=vintage["hits"]
            if (not vintage["samples"].get("binary32_equal") or hit["counts"][0]!=hit["counts"][1]
                or not hit["matched_ids"] or max(hit[k] for k in ("max_time_abs","max_pre_abs","max_post_abs"))>1e-10):
                raise ValueError(f"{file}: historical event replay regression on this reference platform")
        for file,group in report["refinement"].items():
            if file.endswith("duck.ode"):
                # The coarse RK4 grid generates additional dips. Preserve that negative control.
                if (group[0]["historical"]["count"]==3 or group[0]["refined"]["count"]==3 or
                    any(row[method]["count"]!=3 for row in group[1:] for method in ("historical","refined","dopri5")) or
                    group[0]["dopri5"]["count"]!=3):
                    raise ValueError("drinking duck dip-count regression")
            elif group[-1]["dopri5"]["max_analytic_time_error"]>1e-6:
                raise ValueError(f"{file}: analytical event-time regression")


if __name__=="__main__":
    main()

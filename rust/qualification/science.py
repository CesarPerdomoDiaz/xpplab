"""Independent C AUTO and stochastic controls for the native analysis operations."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"python/src"))
import xpplab


def table(exe,*args):
    return list(csv.DictReader(io.StringIO(subprocess.check_output([exe,*map(str,args)],text=True,timeout=60))))


def folds(cli,engine,tmp):
    result={}
    for name in ("scalar","planar"):
        source="par mu=1\nx'=mu-x*x\ninit x=1\n"
        if name=="planar":
            source+="y'=x-y\ninit y=1\n"
        path=tmp/(name+".ode")
        path.write_text(source+"done\n", encoding="ascii")
        rows=table(cli,"branch",path,"--vary","mu","--ds","-0.05","--steps","85")
        x=np.array([float(r["x"]) for r in rows])
        mu=np.array([float(r["parameter"]) for r in rows])
        with xpplab.load(path,engine_library=engine) as c:
            pts=c.auto.equilibria("mu",ds=-.025,dsmax=.025,nmax=240,parmin=-.5,parmax=3.)
            cx=np.array([p.u0["X"] for p in pts])
            cm=np.array([p.value for p in pts])
            turns=pts.special("LP")
            assert turns and abs(turns[0].value)<1e-5
        assert min(x)<-1 and min(cx)<-1 and max(x)>=1 and max(cx)>=1
        assert np.all(np.diff(x)<0) and np.all(np.diff(cx)<=1e-9)
        reverse=np.argsort(cx)
        query=np.linspace(-.9,.9,181)
        difference=abs(np.interp(query,x[::-1],mu[::-1])-np.interp(query,cx[reverse],cm[reverse]))
        residual=float(max(abs(mu-x*x)))
        assert residual<1.1e-10 and max(difference)<1e-3
        assert all(r["stability"]=="stable" for r in rows if float(r["x"])>.01)
        assert all(r["stability"] in ("saddle","unstable") for r in rows if float(r["x"])<-.01)
        result[name]=dict(rust_points=len(rows),auto_points=len(pts),max_branch_residual=residual,
            auto_lp_parameter=turns[0].value,max_parameter_difference_on_shared_x=float(max(difference)),
            min_rust_parameter=float(min(mu)),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return result


def events(executable,engine,tmp):
    channels=tmp/"channels.ode"
    channels.write_text("p1=1\np2=3\nspecial z=gill(0,p1,p2)\ntr'=tr+z(0)\nx'=x+z(1)\ny'=y+z(2)\n"
        "aux elapsed=z(0)\naux first=z(1)\naux second=z(2)\n@ meth=discrete,total=32,njmp=1\ndone\n",encoding="ascii")
    results={}
    for seed in (1,17,37,91):
        for kind,source,iterations,keys in [
            ("constant",channels,32,["TR","ELAPSED","FIRST","SECOND"]),
            ("absorption",ROOT/"tests/fixtures/gill_observation.ode",4,["TR","ELAPSED","FIRED","INACTIVE","RATE"])]:
            data=table(executable,kind,seed,iterations)
            rustkeys=["event_time","increment","channel_1","channel_2","rate_1"][:len(keys)]
            rust=np.array([[float(r[k]) for k in rustkeys] for r in data])
            with xpplab.load(source,engine_library=engine) as c:
                out=c.run(seed=seed)
                legacy=np.column_stack([out[k] for k in keys])
            np.testing.assert_array_equal(rust.astype("<f4"),legacy.astype("<f4"))
            results[f"{kind}/{seed}"]=dict(rows=len(data),columns=len(keys),binary32_sha256=hashlib.sha256(legacy.astype("<f4").tobytes()).hexdigest())
    return results

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ["cli","engine","events"]:p.add_argument("--"+key,type=Path,required=True)
    opt=p.parse_args()
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps({"auto":folds(opt.cli,opt.engine,Path(work)),"gillespie":events(opt.events,opt.engine,Path(work))},indent=2))

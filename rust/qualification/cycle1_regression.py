"""Replay the preserved Cycle I oscillator and 128 full-grid sweep fingerprints."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"rust/bench"), str(ROOT/"python/src")]
import xpplab
from run import workload

SOURCE = "x'=v\nv'=-x\ninit x=1,v=0\n@ meth=rungekutta,dt=.00390625,total=2048,maxstor=530000\ndone\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli","engine","native","reference"):
        parser.add_argument("--"+name,type=Path,required=True)
    opt = parser.parse_args()
    cli, engine, native, reference = (getattr(opt,k).resolve(strict=True) for k in ("cli","engine","native","reference"))
    os.environ["XPPLAB_ENGINE"] = str(engine)
    controls=json.loads((ROOT/"rust/bench/windows-samples.json").read_text())["qualification"]
    results={}
    for name,path in [("decay",ROOT/"rust/fixtures/decay.ode"),("lorenz",ROOT/"examples/classics/lorenz.ode")]:
        _,c=workload(reference,path,"check",64)
        _,r=workload(native,path,"check",64,threads=4)
        sha=hashlib.sha256(" ".join(c).encode("ascii")).hexdigest()
        assert c==r and len(c)==64 and sha==controls[name]["per_case_digest_list_sha256"],name
        results[name]=sha
    with tempfile.TemporaryDirectory() as work:
        source=Path(work)/"long.ode"
        source.write_text(SOURCE,encoding="ascii")
        def run(steps):
            csv=Path(work)/"trajectory.csv"
            with csv.open("wb") as stream:
                subprocess.run([cli,"run",source,"--dt",str(2048/steps),"--steps",str(steps)],
                               stdout=stream,stderr=subprocess.PIPE,timeout=120,check=True)
            data=np.loadtxt(csv,delimiter=",",skiprows=1)
            assert data.shape==(steps+1,3)
            t=data[:,0]
            error=float(np.max(np.hypot(data[:,1]-np.cos(t),data[:,2]+np.sin(t))))
            return data,error
        fine,error=run(524288)
        with xpplab.load(source,engine_library=engine) as legacy:
            sol=legacy.run()
            assert sol.diagnostics["status"]=="completed"
            c=np.column_stack([sol.t,sol["X"],sol["V"]]).astype("<f4")
        assert c.tobytes()==fine.astype("<f4").tobytes()
        sha=hashlib.sha256(c.tobytes()).hexdigest()
        assert sha=="35c0f1462d9a03036544a6fd2c51e64f90d50341dd69d2fd5251b8470e686e6b"
        _,coarse=run(262144)
        assert error<4.1e-9 and 15.8<coarse/error<16.2
        results["oscillator"]={"rows":len(c),"sha256":sha,"max_state_error":error,"refinement_ratio":coarse/error}
    print(json.dumps(results,indent=2))

if __name__=="__main__":
    main()

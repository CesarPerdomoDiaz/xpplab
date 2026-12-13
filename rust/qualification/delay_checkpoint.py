"""Compare retarded source-model checkpoints with uninterrupted runs, C and a method-of-steps solution."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "python/src"))
import xpplab


def exact(t):
    # For 0 -> 1 at the origin each word of i short and j long lags
    # contributes prod(coefficients) * (t - total_lag)_+^(i+j) / (i+j)!.
    t = np.asarray(t)
    y = (t >= 0).astype(float)
    for k in range(1, 1 + math.floor(max(t)/.4375)):
        for i in range(k+1):
            j = k-i
            y += math.comb(k,i)*.5**i*.25**j*np.maximum(t-i*.4375-j*.75,0)**k/math.factorial(k)
    return y


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cli, *args):
    return subprocess.run([cli,*map(str,args)],check=True,capture_output=True,timeout=45)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli","engine","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    cli=args.cli.resolve(strict=True)
    engine=args.engine.resolve(strict=True)
    fixture=HERE/"delay-jump.ode"
    receipt={"platform":platform.platform(),"source_sha256":sha(fixture),"cli_sha256":sha(cli),
             "c_library_sha256":sha(engine),"physical_duration":4,"lags":[.4375,.75],"modes":{}}
    with tempfile.TemporaryDirectory() as work:
        for mode in (0,1):
            trials=[]
            receipt["modes"][str(mode)]=trials
            path=Path(work)/f"mode{mode}.ode"
            path.write_bytes(fixture.read_bytes().replace(b"ddehist=1",f"ddehist={mode}".encode()))
            for denominator in (32,64,128,256):
                n=4*denominator
                dt=1/denominator
                times=np.arange(n+1)*dt
                source=invoke(cli,"run",path,"--dt",dt,"--steps",n)
                grid=np.loadtxt(io.BytesIO(source.stdout),delimiter=",",skiprows=1)
                np.testing.assert_array_equal(grid[:,0],times)
                expected=np.column_stack((exact(times),exact(times-.4375)))
                error=np.max(abs(grid[:,1:]-expected),axis=0)
                all_steps=json.loads(invoke(cli,"delay-checkpoint",path,"--steps",n,"--dt",dt).stdout)
                last=0
                seeds=[]
                for split in (1,denominator//4,denominator,2*denominator+1,n):
                    dest=Path(work)/f"cp-{mode}-{denominator}-{split}.bin"
                    options=["--restore",seeds[-1]] if seeds else []
                    partial=json.loads(invoke(cli,"delay-checkpoint",path,"--steps",split-last,"--dt",dt,*options,"--save",dest).stdout)
                    assert partial["status"]=="completed" and partial["total_steps"]==split
                    assert partial["checkpoint_sha256"]==sha(dest)
                    np.testing.assert_array_equal([partial["time"],*partial["state"],*partial["auxiliaries"]],grid[split])
                    seeds.append(dest);last=split
                assert partial["checkpoint_sha256"]==all_steps["checkpoint_sha256"]
                with xpplab.load(path,engine_library=engine) as model:
                    ref=model.run(dt=dt,total=4)
                    assert ref.diagnostics["status"]=="completed"
                    np.testing.assert_array_equal(ref.t,times)
                    cvals=np.column_stack((ref["x"],ref["past"]))
                    parity=np.max(np.abs(cvals-grid[:,1:]),axis=0)
                    cerror=np.max(abs(cvals-expected),axis=0)
                    equal=np.array_equal(cvals.astype(np.float32),grid[:,1:].astype(np.float32))
                    assert np.all(parity < 2e-6), (mode, dt, parity)
                trials.append(dict(dt=dt,rows=n+1,source_sha256=sha(path),restart_count=len(seeds)-1,
                    checkpoint_bytes=all_steps["checkpoint_bytes"],final_checkpoint_sha256=all_steps["checkpoint_sha256"],
                    max_state_aux_error=error.tolist(),c_max_state_aux_error=cerror.tolist(),
                    c_rust_max_abs_difference=parity.tolist(),equal_at_c_storage_precision=equal))
            for coarse, fine in zip(trials,trials[1:]):
                ratio=np.asarray(coarse["max_state_aux_error"])/fine["max_state_aux_error"]
                assert np.all((ratio>1.8)&(ratio<2.2)), (mode, ratio)
            assert max(trials[-1]["max_state_aux_error"])<.011
    args.output.write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()

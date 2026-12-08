"""Cross-check regenerated and frozen uniform grid tables using the C engine and an analytic integral."""
import argparse
import io
import json
from pathlib import Path
import tempfile

import numpy as np
from compare import command,sha,xpplab


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ["rust","engine","output"]:
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    report=dict(binaries={k:sha(getattr(args,k)) for k in ("engine","rust")},results=[])
    with tempfile.TemporaryDirectory() as work:
        for mode in [1,0]:
            path=Path(work)/"lookup.ode"
            path.write_text(f"par gain=2\nf(z)=gain*z\ntable slope % 5 -1 1 f(t)\nx'=slope(t)\ninit x=2\n@ dt=.125,t0=-2,total=4,autoeval={mode}\ndone\n",encoding="utf-8")
            for gain in [2,-3,8]:
                with xpplab.load(path,engine_library=args.engine) as model:
                    model.set(gain=gain)
                    sol=model.run()
                    c=np.column_stack([sol[k] for k in sol.columns])
                output=command([args.rust,"run",path,"--param",f"gain={gain}"])
                native=np.loadtxt(io.StringIO(output.stdout),delimiter=",",skiprows=1,ndmin=2)
                error=float(np.max(abs(native[:,1]-(2+(gain if mode else 2)*(native[:,0]**2-4)/2))))
                same=np.array_equal(c.astype("f4"),native.astype("f4"))
                report["results"].append(dict(source_sha256=sha(path),autoeval=mode,gain=gain,rows=len(c),
                                              analytical_max_abs=error,identical_to_c=bool(same)))
                if not same or error>1e-12:
                    raise ValueError(report["results"][-1])
    args.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

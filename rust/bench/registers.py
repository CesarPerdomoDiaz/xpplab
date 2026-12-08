"""Compare checked Rust register/stack execution and the two existing C evaluator paths."""
import argparse
import csv
import ctypes
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import tempfile
import time

import numpy as np
from large_systems import timed
from scientific import ROOT, KernelCache, fixture, hardware, preflight, xpplab
from xpplab._engine import Engine


def digest(b):
    return hashlib.sha256(b).hexdigest()


def raw_vectors(path, engine, n):
    result = np.empty((2, 101, n), dtype="<f8")
    vec = ctypes.c_double*n
    with xpplab.load(path, engine_library=engine) as model:
        for i, gain in enumerate((8, 4)):
            model.set(gain=gain)
            seed = 931021
            for sample in range(101):
                state = []
                for _ in range(n):
                    seed = (1664525*seed+1013904223) & 0xffffffff
                    state.append((seed >> 8)/16777216 - .5)
                out = vec()
                model._engine.call("xppe_rhs", sample/16, vec(*state), out)
                result[i,sample] = list(out)
    return result


def control(path, a, work, n):
    c = preflight(path, a.cli, a.engine)
    args = [a.cli, "run", path, "--param", "gain=4"]
    def trajectory(mode):
        p = subprocess.run([*args, "--evaluator", mode], capture_output=True, check=True, timeout=180)
        assert json.loads(p.stderr)["evaluator"] == mode
        return p.stdout
    stack = trajectory("stack")
    registers = trajectory("register")
    assert registers == stack, path.name
    raw = []
    for mode in ("stack", "register"):
        dest = work/f"{mode}.bin"
        subprocess.run([a.native, path, mode, dest], check=True, timeout=180)
        raw.append(dest.read_bytes())
    assert raw[0] == raw[1] and len(raw[0]) == 8*202*n
    native = np.frombuffer(raw[0], dtype="<f8")
    legacy = raw_vectors(path, a.engine, n).ravel()
    assert legacy.astype("<f4").tobytes() == native.astype("<f4").tobytes()
    return dict(c_storage=c, rust_trajectory_csv_sha256=digest(stack), rust_binary64_trajectory_equal=True,
                raw_rhs_vectors=202, rust_binary64_rhs_sha256=digest(raw[0]),
                c_binary64_rhs_sha256=digest(legacy.tobytes()), max_c_rust_rhs_error=float(np.max(abs(legacy-native))))


def summarize(values):
    med=statistics.median(values)
    return dict(median=med, mad=statistics.median(abs(x-med) for x in values))


def c_loads(engine, path, count):
    elapsed=[]
    for _ in range(count):
        private=Engine(engine)
        try:
            start=time.perf_counter()
            private.call("xppe_load",os.fsencode(path),0,None)
            elapsed.append(time.perf_counter()-start)
        finally:
            private.close()
    return elapsed


def physical_sources(a):
    results={}
    for path,overrides in [(ROOT/"examples/studies/square-prism-galloping/prism.ode", {"wind":45,"q":11}),
                           (ROOT/"examples/classics/goodwin.ode", {})]:
        with xpplab.load(path, engine_library=a.engine) as model:
            model.set(maxstor=50000, **overrides)
            trace=model.run()
            c=np.column_stack([trace.t,*[trace[k] for k in model.variables]]).astype("<f4")
            flags=[w for name,value in overrides.items() for w in (
                "--initial" if name.upper() in [k.upper() for k in model.variables] else "--param", f"{name}={value}")]
        modes={}
        for mode in ("stack","register"):
            p=subprocess.run([a.cli,"run",path,"--evaluator",mode,"--maxstor","50000",*flags],
                             capture_output=True,check=True,timeout=60)
            assert json.loads(p.stderr)["status"]=="completed"
            modes[mode]=p.stdout
        assert modes["stack"]==modes["register"]
        rows=csv.reader(io.StringIO(modes["stack"].decode()))
        next(rows)
        rs=np.asarray(list(rows),dtype="<f4")
        assert rs.shape==c.shape and rs.tobytes()==c.tobytes()
        samples=[]
        for rep in range(a.repeats+1):
            batch={}
            for mode in (("register","stack") if rep%2 else ("stack","register")):
                cmd=[a.native,path,mode,"--physical",*[f"{k}={v}" for k,v in overrides.items()]]
                batch[mode]=timed(cmd)
                assert batch[mode]["result"]["rows"]==len(c)
            samples.append(batch)
        results[path.stem]=dict(source_sha256=digest(path.read_bytes()),overrides=overrides,maxstor=50000,
            rows=len(c),c_binary32_trajectory_sha256=digest(c.tobytes()),rust_csv_sha256=digest(modes["stack"]),
            first=samples[0],samples=samples[1:],median_s={m:summarize([r[m]["result"]["run_s"] for r in samples[1:]]) for m in modes})
    return results


def rust_trajectory_peak(path, native, expected_rows):
    peaks = {}
    for mode in ("stack", "register"):
        sample = timed([native, path, mode, "--physical-memory", "gain=4"])
        assert sample["result"]["rows"] == expected_rows and sample["peak_rss_bytes"] > 0
        peaks[mode] = sample["peak_rss_bytes"]
    return peaks


def study(a,work):
    cache=KernelCache(work,a.probe,a.compiler)
    report=dict(hardware=hardware(), python=platform.python_version(), numpy=np.__version__, repetitions=a.repeats,
                c_compiler=subprocess.check_output([a.compiler,"--version"],text=True).splitlines()[0],
                c_flags=list(cache.flags),
                binaries={k:digest(getattr(a,k).read_bytes()) for k in ("engine","probe","cli","native")}, models={})
    for family,n in [("reaction-diffusion",64),("reaction-diffusion",256),("forced-oscillators",256),("advection",1000),("user-function",64)]:
        path=work/f"{family}-{n}.ode"
        source=re.sub(r"(?m)^@.*$", "@ meth=rungekutta,total=6,dt=.02,nout=1", fixture(family,n))
        path.write_text(source,encoding="ascii")
        verified=control(path,a,work,n)
        kernel=cache.prepare(path)
        if not kernel.library:
            raise RuntimeError(kernel.reason)
        load_times=c_loads(a.engine,path,a.repeats+1)
        split_peak={mode:timed([a.probe,"memory",path,*([kernel.library] if mode=="compiled_c" else [])])["result"]["peak_kib"]
                    for mode in ("c","compiled_c")}
        runs=[]
        commands={"c":[a.probe,"measure",path,kernel.library],"c_fit":[a.probe,"identify",path,kernel.library],
                  "stack":[a.native,path,"stack"],"register":[a.native,path,"register"]}
        for rep in range(a.repeats+1):
            order=list(commands)
            offset=rep%len(order)
            order=order[offset:]+order[:offset]
            results={key:timed(commands[key]) for key in order}
            baseline=results["c_fit"]["result"]
            for key in ("stack","register"):
                result=results[key]["result"]
                assert result["rows"]==verified["c_storage"]["rows"]
                assert result["estimated_gain"]==baseline["estimated_gain"]==3.75
                np.testing.assert_array_equal(result["mean_squared_errors"],baseline["mean_squared_errors"])
            runs.append(results)
        stats={}
        for name,(key,method) in {"c":("c","interpreter"),"compiled_c":("c","compiled"),"stack":("stack",""),"register":("register","")}.items():
            stats[name]={}
            metrics=({"rhs_s":method+"_rhs_s","run_s":method+"_run_s"} if method
                     else {m:m for m in ("rhs_s","run_s","fit_s","parse_s","compile_s")})
            for label,m in metrics.items():
                stats[name][label]=summarize([r[key]["result"][m] for r in runs[1:]])
            if method:
                stats[name]["fit_s"]=summarize([r["c_fit"]["result"][method+"_s"] for r in runs[1:]])
            stats[name]["process_peak_bytes"]=summarize([r[key]["peak_rss_bytes"] for r in runs[1:]])
        saving=stats["stack"]["run_s"]["median"]-stats["register"]["run_s"]["median"]
        c_saving=stats["c"]["run_s"]["median"]-stats["compiled_c"]["run_s"]["median"]
        setup=kernel.emit_s+kernel.compiler_s+statistics.median(r["c"]["result"]["kernel_load_s"] for r in runs[1:])
        report["models"][path.stem]=dict(source_sha256=digest(path.read_bytes()),verified=verified,
            kernel_sha256=digest(kernel.library.read_bytes()),kernel_emit_s=kernel.emit_s,kernel_compile_s=kernel.compiler_s,
            c_model_load_s=load_times,c_separate_peak_kib=split_peak,
            rust_separate_peak_bytes=rust_trajectory_peak(path,a.native,verified["c_storage"]["rows"]),
            register_plan=runs[0]["register"]["result"]["plan"],stats=stats,
            register_break_even_runs=math.ceil(stats["register"]["compile_s"]["median"]/saving) if saving>0 else None,
            c_break_even_runs=math.ceil(setup/c_saving) if c_saving>0 else None,
            first=runs[0],samples=runs[1:])
        print(path.stem, [round(stats[k]["run_s"]["median"]*1000,2) for k in stats],flush=True)
    report["physical_sources"]=physical_sources(a)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("engine","probe","cli","native","out"):
        parser.add_argument("--"+name,type=lambda s:Path(s).resolve(),required=True)
    parser.add_argument("--compiler",required=True)
    parser.add_argument("--repeats",type=int,choices=range(3,16),default=5)
    args=parser.parse_args()
    os.environ["XPPLAB_ENGINE"]=str(args.engine)
    with tempfile.TemporaryDirectory() as work:
        result=study(args,Path(work))
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")

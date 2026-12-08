"""Time the same full RK4 trajectory and two-stage identification task on larger models."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
import threading
import time

import numpy as np
import psutil
from scientific import KernelCache, fixture, hardware, preflight


def timed(argv):
    start = time.perf_counter()
    process = subprocess.Popen([str(v) for v in argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    peak = 0
    stop = threading.Event()
    def sample():
        nonlocal peak
        child = psutil.Process(process.pid)
        while not stop.is_set():
            try:
                info = child.memory_info()
                peak = max(peak, getattr(info, "peak_wset", info.rss))
            except psutil.NoSuchProcess:
                break
            stop.wait(.005)
    observer = threading.Thread(target=sample)
    observer.start()
    try:
        try:
            stdout, stderr = process.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
    finally:
        stop.set()
        observer.join()
    if process.returncode:
        raise RuntimeError(stderr[-900:].decode(errors="replace") or str(process.returncode))
    return dict(result=json.loads(stdout), wall_s=time.perf_counter()-start, peak_rss_bytes=peak)


def study(a, work):
    cache = KernelCache(work, a.probe, a.compiler)
    out = {}
    for family, n in [("reaction-diffusion", 64), ("reaction-diffusion", 256),
                      ("forced-oscillators", 256), ("advection", 1000)]:
        path = work / f"{family}-{n}.ode"
        source = re.sub(r"(?m)^@.*$", "@ meth=rungekutta,total=6,dt=.02,nout=1", fixture(family, n))
        path.write_text(source, encoding="ascii")
        agreed = preflight(path, a.cli, a.engine)
        kernel = cache.prepare(path)
        if not kernel.library:
            raise RuntimeError(f"{path.name}: {kernel.reason}")
        record = dict(model_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), control=agreed,
                      emit_s=kernel.emit_s, compile_s=kernel.compiler_s, samples=[])
        for rep in range(4):
            actions = {"c":[a.probe, "measure", path, kernel.library],
                       "fit":[a.probe, "identify", path, kernel.library], "rust":[a.native, path]}
            if n==64:
                actions["previous_rust"]=[a.previous_native,path]
            names = list(actions)
            batch = {key:timed(actions[key]) for key in (names if rep%2 else names[::-1])}
            fit, rust = batch["fit"]["result"], batch["rust"]["result"]
            assert rust["rows"] == batch["c"]["result"]["rows"] == agreed["rows"]
            np.testing.assert_array_equal(rust["mean_squared_errors"], fit["mean_squared_errors"])
            assert rust["estimated_gain"] == fit["estimated_gain"] == 3.75
            if n == 64:
                np.testing.assert_array_equal(rust["mean_squared_errors"], batch["previous_rust"]["result"]["mean_squared_errors"])
            if rep:
                record["samples"].append(batch)
            else:
                record["first"]=batch
        def summary(key, metric):
            values=[sample[key]["result"][metric] for sample in record["samples"]]
            median=statistics.median(values)
            return dict(median=median,mad=statistics.median(abs(v-median) for v in values))
        stats={"c":summary("c","interpreter_run_s"),"compiled_c":summary("c","compiled_run_s"),
               "rust":summary("rust","run_s"), "rust_parse":summary("rust","parse_s"),
               "rust_fit":summary("rust","fit_s")}
        saved=stats["c"]["median"]-stats["compiled_c"]["median"]
        setup=kernel.emit_s+kernel.compiler_s+summary("c","kernel_load_s")["median"]
        record["break_even_runs"]=math.ceil(setup/saved) if saved>0 else None
        record["seconds"]=stats
        out[path.stem]=record
    return out


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("probe","cli","engine","native","previous-native","report"):
        p.add_argument("--"+name,required=True,type=Path)
    p.add_argument("--compiler",required=True)
    a=p.parse_args()
    os.environ["XPPLAB_ENGINE"]=str(a.engine)
    with tempfile.TemporaryDirectory() as work:
        result=dict(hardware=hardware(), executable_sha256={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in vars(a).items() if isinstance(v,Path) and k!="report"},
                    models=study(a,Path(work)))
    a.report.write_text(json.dumps(result,indent=2)+"\n", encoding="utf-8")

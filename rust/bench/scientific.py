"""Qualify full trajectories before benchmarking Rust, the C interpreter and generated C kernels."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import tempfile

import numpy as np
from run import digest, hardware, workload

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "python/src"), str(ROOT / "tools")]
from benchmark_compiled_rhs import fixture
from xpplab._compiled_kernel import KernelCache
import xpplab


def receipt(*args):
    return json.loads(subprocess.check_output(args, stderr=subprocess.PIPE, timeout=180))


def preflight(model, cli, engine):
    with xpplab.load(model, engine_library=engine) as legacy:
        legacy.parameters["gain"] = 4
        sol = legacy.run()
        ref = np.column_stack([sol.t, *[sol[v] for v in legacy.variables]]).astype("<f4")
        assert sol.diagnostics["status"] == "completed"
    result = subprocess.run([cli, "run", model, "--param", "gain=4"], text=True,
                            capture_output=True, check=True, timeout=180)
    reader = csv.reader(io.StringIO(result.stdout))
    assert next(reader)[0] == "time"
    native = np.array(list(reader), dtype="<f4")
    assert ref.shape == native.shape and ref.tobytes() == native.tobytes(), model.name
    return {"rows": len(ref), "columns": ref.shape[1], "binary32_sha256": hashlib.sha256(ref.tobytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("probe", "cli", "scientific", "native", "reference", "engine", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--compiler", default="gcc")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    args = argparse.Namespace(**{k: v.resolve() if isinstance(v, Path) else v for k,v in vars(args).items()})
    if not 3 <= args.repeats <= 25:
        parser.error("use 3 to 25 timed repetitions")
    os.environ["XPPLAB_ENGINE"] = str(args.engine)
    report = {"hardware": hardware(), "python": platform.python_version(), "repeats": args.repeats,
              "base_revision": subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip(),
              "binaries": {k:digest(getattr(args,k)) for k in ("probe","cli","scientific","native","reference","engine")},
              "models": {}, "parallel": {}}
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        cache = KernelCache(directory, args.probe, args.compiler)
        for family in ("reaction-diffusion", "user-function"):
            path = directory/(family+".ode")
            # Specify the same fixed-step settings for all three engines. The generator's
            # CVODE tolerances have no role in this RK4 workload.
            source = re.sub(r"(?m)^@.*$", "@ meth=rungekutta,total=6,dt=.02,nout=1", fixture(family,32))
            path.write_text(source, encoding="ascii")
            control = preflight(path, args.cli, args.engine)
            kernel = cache.prepare(path)
            if not kernel.library:
                raise RuntimeError(kernel.reason)
            data = dict(control=control, source_sha256=digest(path), kernel_sha256=digest(kernel.library),
                        emit_s=kernel.emit_s, compile_s=kernel.compiler_s, samples=[])
            for repeat in range(args.repeats+1):
                def c_run():
                    return receipt(args.probe, "measure", path, kernel.library), receipt(args.probe, "identify", path, kernel.library)
                if repeat % 2:
                    rust = receipt(args.scientific, path)
                    c, fit = c_run()
                else:
                    c, fit = c_run()
                    rust = receipt(args.scientific, path)
                assert rust["rows"] == c["rows"] == control["rows"]
                assert fit["estimated_gain"] == rust["estimated_gain"] == 3.75
                np.testing.assert_array_equal(fit["mean_squared_errors"], rust["mean_squared_errors"])
                if repeat:
                    data["samples"].append({"c": c, "c_fit": fit, "rust": rust})
            report["models"][family] = data
            if family == "reaction-diffusion":
                sweep_path = directory/"sweep.ode"
                src = re.sub(r"(?m)^@.*$", "@ total=1,dt=0.000244140625,meth=rungekutta,nout=1",path.read_text())
                sweep_path.write_text(src, encoding="ascii")
                # All 16 trajectories include every stored time and state in the digest.
                _, reference = workload(args.reference, sweep_path, "check",16,1,1)
                _, native = workload(args.native,sweep_path,"check",16,1,4)
                assert reference == native and len(native)==16
                report["sweep_input"] = dict(sha256=digest(sweep_path), case_count=16, rows_per_case=4097,
                    per_case_digests=reference)
                for workers in (1,2,4,8):
                    samples = {"C":[],"Rust":[]}
                    for repeat in range(args.repeats+1):
                        outputs = {}
                        for label in (("C","Rust") if repeat%2 else ("Rust","C")):
                            c = label=="C"
                            sample,outputs[label]=workload(args.reference if c else args.native,
                                sweep_path,"sweep",16,workers if c else 1,1 if c else workers)
                            if repeat: samples[label].append(sample)
                        assert outputs["C"]==outputs["Rust"]
                    report["parallel"][str(workers)] = samples
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n", encoding="utf-8")
    for model, result in report["models"].items():
        samples=result["samples"]
        print(model,"median integration ms (C interpreter, compiled C, Rust)",
            *[round(1000*statistics.median(s[k][v] for s in samples),3) for k,v in (
                ("c","interpreter_run_s"),("c","compiled_run_s"),("rust","run_s"))])
    print("C and Rust sweep wall ms", {j:{k:round(statistics.median(r["wall_ms"] for r in v),2)
        for k,v in runs.items()} for j,runs in report["parallel"].items()})


if __name__=="__main__":
    main()

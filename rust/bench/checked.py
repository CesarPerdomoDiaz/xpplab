"""Compare release builds of the checked Rust evaluator after parity checks."""
import argparse
from contextlib import ExitStack
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import numpy as np
import psutil

from registers import control, summarize
from scientific import ROOT, fixture, hardware, xpplab


def digest(data):
    return hashlib.sha256(data).hexdigest()


def release(root):
    suffix = ".exe" if os.name == "nt" else ""
    return SimpleNamespace(cli=root / ("xpplab-rs"+suffix),
                           native=root / "examples" / ("scientific-bench"+suffix))


def trajectory(cli, path, mode, flags):
    proc = subprocess.run([cli, "run", path, "--evaluator", mode, *flags],
                          capture_output=True, check=True, timeout=180)
    report = json.loads(proc.stderr)
    assert report["status"] == "completed" and report["evaluator"] == mode
    return proc.stdout


def synthetic(work, builds, engine):
    """Reuse the Cycle V equations, raw RHS vectors and C trajectory controls."""
    for family, n in [("reaction-diffusion", 64), ("reaction-diffusion", 256),
                      ("forced-oscillators", 256), ("advection", 1000), ("user-function", 64)]:
        path = work / f"{family}-{n}.ode"
        text = re.sub(r"(?m)^@.*$", "@ meth=rungekutta,total=6,dt=.02,nout=1", fixture(family, n))
        path.write_text(text, encoding="ascii", newline="\n")
        before, after = builds["before"], builds["after"]
        tests = control(path, SimpleNamespace(engine=engine, **vars(after)), work, n)
        previous = trajectory(before.cli, path, "register", ["--param", "gain=4"])
        assert digest(previous) == tests["rust_trajectory_csv_sha256"]
        raw = work / "before.bin"
        subprocess.run([before.native, path, "register", raw], check=True, timeout=180)
        assert digest(raw.read_bytes()) == tests["rust_binary64_rhs_sha256"]
        assert tests["c_storage"]["rows"] == 301
        yield path, [], tests


def physical(builds, engine):
    """Check all stored observations against C on two original model files."""
    for name, changes in [("examples/classics/goodwin.ode", {}),
                          ("examples/studies/square-prism-galloping/prism.ode", {"wind": 45, "q": 11})]:
        path = ROOT / name
        flags = ["--maxstor", "50000"]
        with xpplab.load(path, engine_library=engine) as model:
            model.set(maxstor=50000, **changes)
            for key, value in changes.items():
                flags += ["--initial" if key.upper() in model.variables else "--param", f"{key}={value}"]
            trace = model.run()
            assert trace.diagnostics["status"] == "completed"
            c = np.column_stack([trace.t, *[trace[k] for k in model.variables]]).astype("<f4")
        reference = trajectory(builds["after"].cli, path, "stack", flags)
        for build in builds.values():
            assert trajectory(build.cli, path, "register", flags) == reference
        rows = csv.reader(io.StringIO(reference.decode("utf-8")))
        assert next(rows)[0] == "time"
        native = np.asarray(list(rows), dtype="<f4")
        assert native.shape == c.shape and len(native) == 10001 and native.tobytes() == c.tobytes()
        tests = dict(c_storage=dict(rows=len(c), columns=c.shape[1], binary32_sha256=digest(c.tobytes())),
                     rust_binary64_trajectory_equal=True, rust_trajectory_csv_sha256=digest(reference),
                     settings=dict(maxstor=50000, **changes))
        yield path, ["--physical", *[f"{k}={v}" for k, v in changes.items()]], tests


def measure(build, path, flags):
    result = subprocess.run([build.native, path, "register", *flags],
                            capture_output=True, check=True, timeout=180)
    data = json.loads(result.stdout)
    if not flags:
        assert data["estimated_gain"] == 3.75
        assert data["evaluator"] == "register" and len(data["mean_squared_errors"]) == 10
    return data


def paired_stats(rows, key):
    before, after = ([x[build][key] for x in rows] for build in ("before", "after"))
    assert all(v > 0 and math.isfinite(v) for v in before+after)
    gains = [a/b for a, b in zip(before, after)]
    return dict(before=summarize(before), after=summarize(after), paired_ratio=summarize(gains),
                faster_pairs=sum(x > 1 for x in gains))


def benchmark(case, builds, repeats):
    path, flags, evidence = case
    print(path.stem, flush=True)
    records, reference = [], None
    psutil.cpu_percent()
    for i in range(repeats+1):
        order = ["before", "after"] if i%2 else ["after", "before"]
        row = dict(order=order)
        for key in order:
            sample = measure(builds[key], path, flags)
            assert sample["rows"] == evidence["c_storage"]["rows"]
            signature = {name: v for name, v in sample.items() if not name.endswith("_s")}
            if reference is None:
                reference = signature
            assert signature == reference
            row[key] = {name: v for name, v in sample.items() if name.endswith("_s")}
        row["machine_cpu_percent"] = psutil.cpu_percent()
        records.append(row)
    stats = {key: paired_stats(records[1:], key) for key in records[0]["before"]}
    for key in ("compile_s", "rhs_s", "run_s", "fit_s"):
        if key in stats:
            m = stats[key]
            print(f'  {key} {1000*m["before"]["median"]:.3f} -> {1000*m["after"]["median"]:.3f} ms'
                  f'   paired {m["paired_ratio"]["median"]:.3f}x, {m["faster_pairs"]}/{repeats}')
    return dict(source_sha256=digest(path.read_bytes()), control=evidence, checks=reference,
                warmup=records[0], measurements=records[1:], stats=stats)


def library(root):
    if os.name == "nt":
        return root / "xpplab_native.dll"
    return root / ("libxpplab_native.dylib" if sys.platform == "darwin" else "libxpplab_native.so")


def loaded(case, libraries, batch, repeats):
    """Time complete Python calls on prepared native handles, then check every value."""
    path, _, evidence = case
    print(path.stem, "loaded", flush=True)
    records = []
    with ExitStack() as context:
        def model(key, evaluator):
            m = context.enter_context(xpplab.load(path, backend="rust", transport="native",
                                                  rust_library=libraries[key], evaluator=evaluator))
            m.set(**evidence.get("settings", {"gain": 4}))
            return m

        reference = model("after", "stack")
        variables = reference.variables

        def values(trace):
            assert trace.diagnostics["status"] == "completed"
            data = np.column_stack([trace.t, *[trace[k] for k in variables]])
            assert np.isfinite(data).all()
            assert data.shape == (evidence["c_storage"]["rows"], evidence["c_storage"]["columns"])
            return data

        expected = values(reference.run())
        assert digest(expected.astype("<f4").tobytes()) == evidence["c_storage"]["binary32_sha256"]
        full = digest(expected.astype("<f8").tobytes())
        models = {k: model(k, "register") for k in libraries}
        psutil.cpu_percent()
        for i in range(repeats+1):
            order = ["before", "after"] if i%2 else ["after", "before"]
            pair = dict(order=order)
            for key in order:
                run = models[key].run
                start = time.perf_counter_ns()
                results = [run() for _ in range(batch)]
                pair[key] = dict(run_s=(time.perf_counter_ns()-start)/1e9/batch)
                assert all(digest(values(r).astype("<f8").tobytes()) == full for r in results)
                del results
            pair["machine_cpu_percent"] = psutil.cpu_percent()
            records.append(pair)
    stats = paired_stats(records[1:], "run_s")
    print(f'  prepared {1000*stats["before"]["median"]:.3f} -> {1000*stats["after"]["median"]:.3f} ms'
          f'   paired {stats["paired_ratio"]["median"]:.3f}x, {stats["faster_pairs"]}/{repeats}')
    return dict(batch=batch, rust_binary64_trajectory_sha256=full, warmup=records[0],
                measurements=records[1:], stats=stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "engine", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--native-batch", type=int, default=0,
                        help="also measure 1 to 16 runs per batch with native libraries kept open")
    args = parser.parse_args()
    if not 0 <= args.native_batch <= 16:
        parser.error("use native batches of at most 16")
    if not 4 <= args.repeats <= 30 or args.repeats%2:
        parser.error("use an even number of repetitions from 4 to 30")
    if not __debug__:
        parser.error("run without -O so numerical checks are active")
    builds = {key: release(getattr(args, key).resolve()) for key in ("before", "after")}
    engine = args.engine.resolve()
    os.environ["XPPLAB_ENGINE"] = str(engine)
    versions = {key: {k: digest(v.read_bytes()) for k, v in vars(build).items()}
                for key, build in builds.items()}
    if args.native_batch:
        libraries = {key: library(build.cli.parent) for key, build in builds.items()}
        for key, path in libraries.items():
            versions[key]["library"] = digest(path.read_bytes())
    report = dict(hardware=hardware(), python=platform.python_version(), numpy=np.__version__,
                  engine_sha256=digest(engine.read_bytes()), binaries=versions,
                  repetitions=args.repeats, same_binary_control=versions["before"] == versions["after"],
                  models={})
    with tempfile.TemporaryDirectory() as work:
        cases = list(synthetic(Path(work), builds, engine)) + list(physical(builds, engine))
        for case in cases:
            report["models"][case[0].stem] = benchmark(case, builds, args.repeats)
        if args.native_batch:
            for case in cases:
                report["models"][case[0].stem]["loaded"] = loaded(case, libraries, args.native_batch, args.repeats)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

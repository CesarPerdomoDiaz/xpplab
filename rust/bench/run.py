"""Verify binary32 trajectories and measure release-mode native drivers. Requires psutil."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import time

import psutil


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hardware():
    cpu = platform.processor()
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return dict(cpu=cpu, system=platform.system(), os_version=platform.version(),
                logical_cpus=psutil.cpu_count(), physical_cores=psutil.cpu_count(logical=False),
                memory_bytes=psutil.virtual_memory().total)


def close_process(process):
    if process.poll() is None:
        process.kill()
    process.wait()
    process.stdin.close()
    process.stdout.close()


def start(executable, model, mode, count, first, threads):
    return subprocess.Popen([executable, mode, model, str(count), str(first), str(threads)],
                            text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def signal(process):
    process.stdin.write("\n")
    process.stdin.flush()


def workload(executable, model, mode, count, processes=1, threads=1):
    """Report worker-internal time and the controller's go-to-DONE wall interval."""
    with ExitStack() as cleanup:
        workers = []
        for i in range(processes):
            first = count*i//processes
            proc = start(executable, model, mode, count*(i+1)//processes-first, first, threads)
            cleanup.callback(close_process, proc)
            workers.append(proc)
        for p in workers:
            if p.stdout.readline().strip() != "READY":
                raise RuntimeError(f"{executable.name} failed preparing {mode}")
        begin = time.perf_counter_ns()
        for p in workers:
            signal(p)
        lines = [p.stdout.readline().split() for p in workers]
        wall_ms = (time.perf_counter_ns()-begin)/1e6
        if any(len(line) < 3 or line[0] != "DONE" for line in lines):
            raise RuntimeError(f"{executable.name} failed running {mode}: {lines}")
        memory = [psutil.Process(p.pid).memory_info() for p in workers]
        detailed = [psutil.Process(p.pid).memory_full_info() for p in workers]
        for p in workers:
            signal(p)
        if any(p.wait(timeout=30) != 0 for p in workers):
            raise RuntimeError(f"{executable.name} did not exit cleanly")
    sample = dict(wall_ms=wall_ms, worker_ms=max(float(line[1])*1000 for line in lines),
                  resident_bytes=sum(m.rss for m in memory))
    if all(hasattr(m, "uss") for m in detailed):
        sample["private_resident_bytes"] = sum(m.uss for m in detailed)
        sample["nonprivate_resident_bytes"] = sum(max(0, m.rss-m.uss) for m in detailed)
    if all(hasattr(m, "peak_wset") for m in memory):
        sample["peak_bytes"] = sum(m.peak_wset for m in memory)
    return sample, [result for line in lines for result in line[2:]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["native", "reference", "engine", "lorenz", "output"]:
        parser.add_argument("--"+arg, required=True, type=Path)
    parser.add_argument("--decay", type=Path, default=Path(__file__).resolve().parents[1]/"fixtures/decay.ode")
    parser.add_argument("--repeats", type=int, default=7)
    args = parser.parse_args()
    if not 3 <= args.repeats <= 100:
        parser.error("--repeats must be between 3 and 100")
    binaries = {"C": args.reference.resolve(), "Rust": args.native.resolve()}
    models = {"decay": args.decay.resolve(), "lorenz": args.lorenz.resolve()}
    os.environ["XPPLAB_ENGINE"] = str(args.engine.resolve())
    report = dict(hardware=hardware(), repeats=args.repeats, python=platform.python_version(),
                  psutil=psutil.__version__, sources={}, qualification={}, timings={})
    for key, path in {**binaries, **models, "C engine": args.engine}.items():
        report["sources"][key] = dict(bytes=path.stat().st_size, sha256=digest(path))
    for key, model in models.items():
        # Fold all rows in row-major order (time, then states) after f32 rounding.
        _, c = workload(binaries["C"], model, "check", 64)
        _, rust = workload(binaries["Rust"], model, "check", 64, threads=4)
        if len(c) != 64 or c != rust:
            raise RuntimeError(f"{key}: full-grid trajectory digest mismatch")
        report["qualification"][key] = dict(rows_per_case=4097, cases=64,
            per_case_digest_list_sha256=hashlib.sha256(" ".join(c).encode("ascii")).hexdigest())
    cases = [
        ("decay","load",1,1), ("decay","load",8,1), ("decay","churn",16,1),
        ("decay","rhs",200000,1), ("lorenz","rhs",200000,1),
        ("decay","sweep",1,1), ("lorenz","sweep",1,1),
        ("decay","sweep",64,1), ("decay","sweep",64,4),
        ("lorenz","sweep",64,1), ("lorenz","sweep",64,4),
    ]
    for model_key, mode, count, workers in cases:
        label = f"{model_key}/{mode}/{count}/{workers}"
        print(label, flush=True)
        data = {"C": [], "Rust": []}
        for repetition in range(args.repeats + 1):
            outputs = {}
            for name in (("C","Rust") if repetition % 2 == 0 else ("Rust","C")):
                sample, outputs[name] = workload(binaries[name], models[model_key], mode, count,
                                                  processes=workers if name=="C" else 1,
                                                  threads=workers if name=="Rust" else 1)
                if repetition:
                    data[name].append(sample)
            if outputs["C"] != outputs["Rust"]:
                raise RuntimeError(f"{label}: different output or RHS checksum")
        report["timings"][label] = data
    startup = {"C": [], "Rust": []}
    for repetition in range(args.repeats + 1):
        for name in (("C","Rust") if repetition % 2 == 0 else ("Rust","C")):
            begin = time.perf_counter_ns()
            subprocess.run([binaries[name], "startup"], check=True, timeout=30)
            elapsed = (time.perf_counter_ns()-begin)/1e6
            if repetition:
                startup[name].append(elapsed)
    report["startup_ms"] = startup
    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    for label, rows in report["timings"].items():
        metric = "wall_ms" if "/sweep/64/" in label else "worker_ms"
        print(label, *[f"{statistics.median(s[metric] for s in rows[k]):.4f} ms" for k in ("C","Rust")])


if __name__ == "__main__":
    main()

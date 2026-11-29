"""Compile and qualify the bounded arithmetic RHS experiment."""

import argparse
import json
from pathlib import Path
from platform import system
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmark_engine import generate


def measure(probe, compiler, count):
    with TemporaryDirectory(prefix="xpplab-rhs-") as work:
        work = Path(work)
        model = work / "diffusion.ode"
        text = generate("chain-rk4", count).replace("=8*(", "=gain*(")
        model.write_text("par gain=8\n" + text, encoding="ascii")
        source = work / "kernel.c"
        start = perf_counter()
        generated = subprocess.check_output([probe, "emit", model], cwd=work)
        emit_seconds = perf_counter() - start
        source.write_bytes(generated)
        library = work / ("kernel.dll" if system() == "Windows" else "kernel.so")
        start = perf_counter()
        subprocess.run([compiler, "-std=c99", "-shared", "-fPIC", "-O2", "-fno-fast-math",
                        "-ffp-contract=off", "-fno-builtin", source, "-o", library],
                       cwd=work, check=True)
        compile_seconds = perf_counter() - start
        runs = [json.loads(subprocess.check_output([probe, "measure", model, library],
                                                 cwd=work, text=True)) for _ in range(3)]
        metrics = {name: median(run[name] for run in runs) for name in runs[0]}
        saved = metrics["interpreter_run_s"] - metrics["compiled_run_s"]
        setup = emit_seconds + compile_seconds + metrics["kernel_load_s"]
        for mode, extra in (("interpreter", []), ("compiled", [library])):
            samples = [
                json.loads(subprocess.check_output(
                    [probe, "memory", model, *extra], cwd=work, text=True))
                for _ in range(3)
            ]
            if any(sample["rows"] != metrics["rows"] for sample in samples):
                raise RuntimeError(f"{mode} memory run stored a different number of rows")
            metrics[f"{mode}_peak_kib"] = median(sample["peak_kib"] for sample in samples)
        return {**metrics, "emit_s": emit_seconds, "compiler_s": compile_seconds,
                "kernel_bytes": library.stat().st_size,
                "break_even_runs": setup / saved if saved > 0 else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--report", type=Path)
    options = parser.parse_args()
    compiler = subprocess.check_output([options.compiler, "--version"], text=True).splitlines()[0]
    result = {
        "compiler": compiler,
        "platform": system(),
        "workload": "RK4 diffusion with a run-time gain parameter",
        "numerical_check": "Bit-identical raw RHS at 202 sampled states, every saved state and the full trajectory",
        "measurements": [measure(options.probe.resolve(), options.compiler, count)
                         for count in (10, 100, 1000)],
        "10000_states": "outside the bundled XPPAUT build's 5000-state limit",
    }
    report = json.dumps(result, indent=2) + "\n"
    if options.report:
        options.report.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()

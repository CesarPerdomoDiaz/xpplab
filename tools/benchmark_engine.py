"""Generate deterministic XPPAUT models and benchmark the interpreter."""

import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import time

import numpy as np
import xpplab


TOTAL = 6.0
DT = 0.02
CASES = ("chain-rk4", "chain-cvode", "chain-cvode-band", "ring-rk4")


def initial_state(family, size):
    if family == "chain":
        return ((np.arange(size) % 17) - 8) / 16
    return (2 * np.arange(size) - size + 1) / (2 * (size - 1))


def generate(case, size):
    family = case.split("-", 1)[0]
    initial = initial_state(family, size)
    lines = [f"# {case}, {size} states"]
    for i, value in enumerate(initial):
        name = f"u{i}"
        if family == "chain":
            left = f"u{i - 1}" if i else "0"
            right = f"u{i + 1}" if i < size - 1 else "0"
            rhs = f"8*({left}-2*{name}+{right})-0.3*{name}"
        else:
            left = f"u{(i - 1) % size}"
            right = f"u{(i + 1) % size}"
            rhs = f"{(i % 17 + 1) / 50:.2f}+0.6*(sin({left}-{name})+sin({right}-{name}))"
        lines.extend((f"{name}'={rhs}", f"init {name}={value:.16g}"))
    method = "cvode" if "cvode" in case else "rungekutta"
    lines.append(f"@ meth={method},total={TOTAL},dt={DT},tol=1e-8,atol=1e-10,nout=1")
    if case == "chain-cvode-band":
        lines.append("@ bandup=1,bandlo=1")
    return "\n".join([*lines, "done", ""])


def expected_rhs(family, x):
    if family == "ring":
        frequency = (np.arange(x.size) % 17 + 1) / 50
        return frequency + 0.6 * (np.sin(np.roll(x, 1) - x) + np.sin(np.roll(x, -1) - x))
    padded = np.pad(x, 1)
    return 8 * (padded[:-2] - 2 * x + padded[2:]) - 0.3 * x


def read_run(model):
    # Stored XPPAUT values are IEEE single precision; the API widens them
    # losslessly. Round-trip them to little-endian float32 and retain time.
    engine = model._engine
    rows = engine.call("xppe_rows")
    values = np.empty((rows, len(model.variables) + 1), dtype="<f4")
    column = (ct.c_double * rows)()
    for index in range(values.shape[1]):
        if engine.call("xppe_column", index, column, rows) != rows:
            raise ValueError(f"missing values in XPPAUT column {index}")
        values[:, index] = np.ctypeslib.as_array(column)
    return values


def check_run(case, values):
    times = values[:, 0].astype(float)
    expected_times = np.arange(round(TOTAL / DT) + 1) * DT
    np.testing.assert_allclose(times, expected_times, rtol=0, atol=4e-7)
    if not np.isfinite(values).all():
        raise ValueError("trajectory contains nonfinite values")
    size = values.shape[1] - 1
    if case.startswith("chain-"):
        # Dirichlet diffusion is diagonal in the discrete sine basis.
        angle = np.pi * np.arange(1, size + 1) / (size + 1)
        basis = np.sin(np.outer(np.arange(1, size + 1), angle))
        eigenvalues = -32 * np.sin(angle / 2) ** 2 - 0.3
        amplitude = (2 / (size + 1)) * (initial_state("chain", size) @ basis)
        exact = (np.exp(np.outer(times, eigenvalues)) * amplitude) @ basis
        error = float(np.max(np.abs(values[:, 1:] - exact)))
        if error > 0.001:
            raise ValueError(f"chain differs from the analytical solution by {error:.6g}")
        return {"max_absolute_error": error}
    # Each undirected edge contributes opposite sine terms at its endpoints.
    mean_frequency = np.mean((np.arange(size) % 17 + 1) / 50)
    exact_mean = np.mean(initial_state("ring", size)) + mean_frequency * times
    mean_error = float(np.max(np.abs(values[:, 1:].mean(axis=1, dtype=float) - exact_mean)))
    if mean_error > 1e-6:
        raise ValueError(f"ring violates the mean phase identity by {mean_error:.6g}")
    return {"mean_phase_max_absolute_error": mean_error}


def store_array(directory, name, values, reference):
    path = directory / f"{name}.npy"
    np.save(path, values, allow_pickle=False)
    result = {
        "file": path.name,
        "sha256_raw": hashlib.sha256(values.tobytes()).hexdigest(),
        "shape": list(values.shape),
        "dtype": values.dtype.str,
    }
    if reference:
        baseline = np.load(reference / path.name, allow_pickle=False)
        if baseline.shape != values.shape or baseline.dtype != values.dtype:
            raise ValueError(f"{name} differs from the reference shape or dtype")
        result["reference_bit_identical"] = baseline.tobytes() == values.tobytes()
        result["reference_max_absolute_error"] = float(np.max(np.abs(baseline - values)))
    return result


def timing(samples, calls):
    return {
        "calls_per_sample": calls,
        "sample_seconds": samples,
        "median_seconds_per_call": statistics.median(samples) / calls,
    }


def benchmark(args, case, size, path):
    family = case.split("-", 1)[0]
    with xpplab.load(path, engine_library=args.engine) as model, model._engine.batch() as engine:
        result = {"model_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        if args.component in {"both", "rhs"}:
            state = initial_state(family, size)
            x = (ct.c_double * size)(*state)
            output = (ct.c_double * size)()
            rhs = engine._lib.xppe_rhs
            if rhs(0.0, x, output) != 0:
                raise ValueError("xppe_rhs failed during warm-up")
            samples = []
            for _ in range(args.repeat):
                start = time.perf_counter()
                for _ in range(args.rhs_calls):
                    rc = rhs(0.0, x, output)
                samples.append(time.perf_counter() - start)
                if rc != 0:
                    raise ValueError("xppe_rhs failed during timing")
            values = np.asarray(output, dtype="<f8")
            np.testing.assert_allclose(values, expected_rhs(family, state), rtol=0, atol=1e-12)
            result["rhs"] = timing(samples, args.rhs_calls)
            result["rhs"].update(store_array(args.output, f"{path.stem}-rhs", values, args.reference))
        if args.component in {"both", "run"}:
            engine.call("xppe_run")
            values = read_run(model)
            data = values.tobytes()
            samples = []
            for _ in range(args.repeat):
                start = time.perf_counter()
                engine.call("xppe_run")
                samples.append(time.perf_counter() - start)
                if read_run(model).tobytes() != data:
                    raise ValueError("XPPAUT stored different bytes on a repeated run")
            result["run"] = timing(samples, 1)
            result["run"]["model_check"] = check_run(case, values)
            result["run"].update(store_array(args.output, f"{path.stem}-run", values, args.reference))
        return result


def configuration(args):
    cache = args.cmake_cache.read_text(encoding="utf-8")
    fields = {}
    for line in cache.splitlines():
        match = re.fullmatch(
            r"(CMAKE_(?:C_COMPILER|C_FLAGS|BUILD_TYPE|GENERATOR)\w*|HAVE_FP_CONTRACT_OFF):[^=]+=(.*)",
            line,
        )
        if match:
            fields[match[1]] = match[2]
    compiler = subprocess.check_output([fields["CMAKE_C_COMPILER"], "--version"], text=True)
    return {
        "source_revision": args.source,
        "cmake": fields,
        "compiler": compiler,
        "engine_sha256": hashlib.sha256(args.engine.read_bytes()).hexdigest(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "numpy": np.__version__,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--cmake-cache", type=Path, required=True)
    parser.add_argument("--source", required=True, help="commit used to build the engine")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path, help="previous output directory for bitwise comparison")
    parser.add_argument("--size", type=int, action="append", help="state count, repeat to select several")
    parser.add_argument("--case", choices=CASES, action="append", help="repeat to select several")
    parser.add_argument("--component", choices=("rhs", "run", "both"), default="both")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--rhs-calls", type=int, default=4000)
    args = parser.parse_args()
    sizes = sorted(set(args.size or (2, 100, 1000)))
    if not all(2 <= size <= 1000 for size in sizes) or min(args.repeat, args.rhs_calls) < 1:
        parser.error("sizes must be 2–1000 and repeat counts must be positive")
    args.engine = args.engine.resolve(strict=True)
    args.output = args.output.resolve()
    if args.reference:
        args.reference = args.reference.resolve(strict=True)
        if args.reference == args.output:
            parser.error("reference and output directories must differ")
    report = {"configuration": configuration(args), "cases": {}}
    args.output.mkdir(parents=True, exist_ok=False)
    for size in sizes:
        for case in dict.fromkeys(args.case or CASES):
            path = args.output / f"{case}-{size}.ode"
            path.write_text(generate(case, size), encoding="ascii", newline="\n")
            if args.reference and path.read_bytes() != (args.reference / path.name).read_bytes():
                raise ValueError(f"{path.name} differs from the reference model")
            result = benchmark(args, case, size, path)
            report["cases"][path.stem] = result
            for component in ("rhs", "run"):
                if component in result:
                    sample = result[component]
                    print(f"{path.stem:24} {component:3} {sample['median_seconds_per_call']:.6g} s", flush=True)
    content = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    (args.output / "report.json").write_text(content + "\n", encoding="utf-8", newline="\n")
    if any(sample.get("reference_bit_identical") is False
           for result in report["cases"].values() for sample in result.values()
           if isinstance(sample, dict)):
        parser.exit(1, "raw numerical results differ from the reference\n")


if __name__ == "__main__":
    main()

"""Run a bounded RK4 model with the native interpreter or checked compiled evaluator."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from ._batch_source import checked_model
from ._compiled_kernel import Build, KernelCache, digest
from ._engine import EngineError, find_engine_library
from .model import load


def _reference(model, updates, states, expected_rows):
    start = perf_counter()
    try:
        solution = model.run(**updates)
    except EngineError as error:
        if not getattr(error, "diagnostics", None):
            raise
        solution = model.last_run()
    elapsed = perf_counter() - start
    data = np.stack([solution[name] for name in ["T", *states]])
    info = solution.diagnostics
    if not info or info["samples"] != data.shape[1]:
        raise RuntimeError("The native run has no matching diagnostic snapshot")
    complete = info["status"] == "completed"
    if complete and (data.shape[1] != expected_rows or not np.isfinite(data).all()):
        raise RuntimeError("Completed trajectory has inconsistent coverage or nonfinite values")
    return data, {"reference_process_s": elapsed, "reference_diagnostics": info,
                  "complete": complete, "rows": data.shape[1]}


def _candidate(cache, build, source, parameter, value, reference, entry):
    candidate = cache.work / "candidate.bin"
    candidate.unlink(missing_ok=True)
    start = perf_counter()
    try:
        result = subprocess.run([cache.probe, "trial", source, candidate, parameter or "-",
                                 repr(value if parameter else 0.), build.library],
                                cwd=cache.work, text=True, capture_output=True, timeout=30, check=True)
        meta = json.loads(result.stdout)
        raw = candidate.read_bytes()
        if (meta["states"] + 1 != reference.shape[0] or meta["rows"] != reference.shape[1]
                or not meta["compiled_calls"] or raw != reference.tobytes()):
            raise ValueError("compiled trajectory differs from the native reference")
        entry.update(backend="compiled", compiled_process_s=perf_counter()-start, **meta)
        return np.frombuffer(raw, dtype=np.float64).reshape(reference.shape)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        entry["reason"] = str(error)
        return reference


def run_batch(model, output, *, backend="interpreter", parameter=None, values=None,
              probe=None, compiler="cc"):
    """Save a trajectory or parameter sweep and return its execution report.

    Supply a fresh output directory for each study. A compiled request uses a
    user-selected native helper and verifies every stored value against the
    package engine. A missing helper or compiler selects the interpreter.
    The input profile and refusals are the same in both modes. A partial
    native run keeps its valid rows and reports complete=False.
    """
    if backend not in ("interpreter", "compiled"):
        raise ValueError("backend must be interpreter or compiled")
    if (values is None) != (parameter is None):
        raise ValueError("give both a parameter and its values for a sweep")
    trials = [None] if parameter is None else [float(value) for value in values]
    if not 1 <= len(trials) <= 64 or (parameter and not all(math.isfinite(v) for v in trials)):
        raise ValueError("provide between 1 and 64 finite parameter values")
    path = Path(model)
    with path.open("rb") as stream:
        raw = stream.read(32769)
    states, settings, numerical_source = checked_model(raw, parameter)
    expected_rows = round(settings["total"] / settings["dt"]) + 1
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"choose a new output directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="xpplab-batch-", dir=output.parent) as tmp:
        work = Path(tmp).resolve()
        source = work / "model.ode"
        source.write_bytes(numerical_source.encode("ascii"))
        cache = None
        build = Build("", reason="interpreter requested")
        if backend == "compiled":
            build.reason = "compiled helper unavailable"
            if probe is not None and Path(probe).is_file():
                cache = KernelCache(work, Path(probe).resolve(), compiler)
                try:
                    build = cache.prepare(source)
                except (OSError, subprocess.SubprocessError) as error:
                    build.reason = str(error)
        results = work / "results"
        results.mkdir()
        entries = []
        with load(source) as native, (results / "sweep.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow((["parameter_value"] if parameter else []) + ["t", *states])
            for value in trials:
                data, entry = _reference(native, {parameter: value} if parameter else {}, states, expected_rows)
                entry.update(value=value, backend="interpreter", reason=build.reason)
                if not entry["complete"]:
                    entry["reason"] = "native reference stopped before completion"
                elif build.library is not None:
                    data = _candidate(cache, build, source, parameter, value, data, entry)
                entry["trace_sha256"] = sha256(data.tobytes()).hexdigest()
                entries.append(entry)
                for row in data.T:
                    writer.writerow(([value] if parameter else []) + list(row))
        report = {"requested_backend": backend, "model_sha256": sha256(raw).hexdigest(),
                  "numerical_source_sha256": digest(source), "engine_sha256": digest(find_engine_library()),
                  "parameter": parameter, "settings": settings, "toolchain": cache.identity if cache else {},
                  "kernel_key": build.key, "emit_s": build.emit_s, "compile_s": build.compiler_s,
                  "complete": all(trial["complete"] for trial in entries), "trials": entries}
        (results / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                              encoding="utf-8")
        results.rename(output)
    return report


def main(default_backend="interpreter"):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--backend", choices=("interpreter", "compiled"), default=default_backend)
    parser.add_argument("--probe", type=Path, help="path to the optional source-built RHS helper")
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--parameter")
    parser.add_argument("--values", type=float, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run_batch(**vars(args))
    for trial in report["trials"]:
        print(trial["value"], trial["backend"], trial["rows"], trial["reference_diagnostics"]["status"])
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

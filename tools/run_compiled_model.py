"""Experimental checked parameter sweeps with the native compiled-RHS probe."""
import argparse
from array import array
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python/src"))
from xpplab._batch_source import checked_model, check_expression
from xpplab._compiled_kernel import KernelCache, digest


def sweep(model, parameter, values, probe, compiler, output):
    with model.open("rb") as stream:
        raw = stream.read(32769)
    states, settings, numerical_source = checked_model(raw, parameter)
    if not 1 <= len(values) <= 64 or not all(math.isfinite(value) for value in values):
        raise ValueError("provide between 1 and 64 finite parameter values")
    output.mkdir(parents=True, exist_ok=True)
    records = []
    with TemporaryDirectory(prefix="xpplab-sweep-") as tmp:
        work = Path(tmp)
        source = work / "model.ode"
        source.write_bytes(numerical_source.encode("ascii"))
        cache = KernelCache(work, probe.resolve(), compiler)
        build = cache.prepare(source)
        traces = []
        for value in values:
            def trial(path, library):
                start = perf_counter()
                proc = subprocess.run([cache.probe, "trial", source, path, parameter,
                                       repr(value), library], cwd=work, capture_output=True,
                                      check=True, text=True, timeout=30)
                return json.loads(proc.stdout), perf_counter() - start

            reference = work / "reference.bin"
            metadata, reference_s = trial(reference, "-")
            rows = metadata["rows"]
            trace = array("d")
            trace.frombytes(reference.read_bytes())
            expected_rows = round(settings["total"] / settings["dt"]) + 1
            if (metadata["states"] != len(states) or rows != expected_rows
                    or len(trace) != rows * (len(states) + 1) or trace[0] != 0
                    or not math.isclose(trace[rows-1], settings["total"], rel_tol=1e-6)
                    or not all(math.isfinite(x) for x in trace)):
                raise RuntimeError("interpreter returned an incomplete or nonfinite trajectory")
            entry = {"value": value, "reference_process_s": reference_s,
                     "backend": "interpreter", "reason": build.reason}
            if build.library:
                candidate = work / "candidate.bin"
                try:
                    result, elapsed = trial(candidate, build.library)
                    if not result["compiled_calls"] or reference.read_bytes() != candidate.read_bytes():
                        raise ValueError("stored compiled trajectory differs from interpreter")
                    trace = array("d")
                    trace.frombytes(candidate.read_bytes())
                    entry.update(backend="compiled", compiled_process_s=elapsed, **result)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    entry["reason"] = str(error)
            entry["trace_sha256"] = digest(reference)
            records.append(entry)
            traces.append((value, trace, rows))
        with (output / "sweep.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["parameter_value", "t", *states])
            for value, trace, rows in traces:
                for i in range(rows):
                    writer.writerow([value, *(trace[j*rows+i] for j in range(len(states)+1))])
        report = {"model_sha256": sha256(raw).hexdigest(), "numerical_source_sha256": digest(source),
                  "parameter": parameter, "settings": settings,
                  "toolchain": cache.identity, "kernel_key": build.key, "emit_s": build.emit_s,
                  "compile_s": build.compiler_s, "trials": records}
        (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--parameter", required=True)
    parser.add_argument("--values", type=float, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sweep(args.model, args.parameter, args.values, args.probe, args.compiler, args.output)

"""Time complete grid studies and check each observation against a harmonic oscillator."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import tempfile
from time import perf_counter

import numpy as np

from xpplab.studies import MAX_GRID_WORKERS, read_grid, run_grid


SOURCE = """par w=1
x'=y
y'=-w*w*x
init x=1,y=0
@ meth=rungekutta
done
"""
FREQUENCY = ("w", .5, 2., 7)
DISPLACEMENT = ("X", -1., 1., 5)
CASES = {"short": (8, 1 / 64, 8), "medium": (512, 1 / 1024, 256), "long": (2048, 1 / 1024, 1024)}


def run(folder, case, workers, **controls):
    total, dt, nout = CASES[case]
    return run_grid(SOURCE, FREQUENCY, DISPLACEMENT, "X", measure="final",
                    values={"total": total, "dt": dt, "nout": nout}, workdir=folder,
                    workers=workers, **controls)


def validate(study, case):
    total, dt, nout = CASES[case]
    frequencies = np.linspace(*FREQUENCY[1:])
    x0 = np.linspace(*DISPLACEMENT[1:])[:, None]
    expected = x0 * np.cos(total * frequencies)
    steps = int(total / dt)
    if not study.complete or not np.all(study.status == "measured"):
        raise RuntimeError(f"Missing measurements in {study.path}")
    for trial in study.record["diagnostics"]:
        if (trial["status"] != "completed" or trial["samples"] != 1 + steps // nout
                or trial["last_sample_time"] != total or trial["solver_time"] != total):
            raise RuntimeError(f"Unexpected sampling in {study.path}: {trial}")
    # RK4's Taylor remainder on the imaginary axis, accumulated over N steps
    # in the stable interval, plus binary32 storage and a binary64 allowance.
    theta = dt * frequencies.max()
    truncation = steps * theta**5 / 120
    threshold = truncation + np.finfo(np.float32).eps + 64 * steps * np.finfo(float).eps
    maximum = float(np.max(np.abs(study.values - expected)))
    if not maximum <= threshold:
        raise RuntimeError(f"Analytical check failed in {study.path}: {maximum} > {threshold}")
    return maximum, float(threshold)


def agree(original, candidate):
    report = original.compare(candidate)
    if (not report["same_results"] or not report["same_source"] or report["changed_settings"]
            or report["changed_software"] or report["measured_pairs"] != original.values.size):
        raise RuntimeError(f"Grid mismatch at {candidate.path}: {report}")


def benchmark(folder, case, workers, repeats):
    elapsed = {n: [] for n in (1, workers)}
    baseline = None
    maximum = 0.
    for i in range(repeats):
        for count in ((1, workers) if i % 2 == 0 else (workers, 1)):
            before = perf_counter()
            result = run(folder, case, count)
            elapsed[count].append(perf_counter() - before)
            error, threshold = validate(result, case)
            maximum = max(maximum, error)
            if baseline is None:
                baseline = result
            else:
                agree(baseline, result)
    total, dt, nout = CASES[case]
    measurements = {
        "total": total, "dt": dt, "nout": nout, "shape": list(baseline.values.shape),
        "steps_per_trial": int(total / dt), "observations": baseline.completed,
        "max_error": maximum, "error_limit": threshold,
        "seconds": elapsed, "median_seconds": {n: median(samples) for n, samples in elapsed.items()},
        "serial_over_parallel": median(elapsed[1]) / median(elapsed[workers]),
    }
    return baseline, measurements


def study(folder, workers, repeats, cases):
    timings = {}
    for case in cases:
        control, timings[case] = benchmark(folder, case, workers, repeats)
    # Repeat the short experiment with cancellation inside a row, moving the
    # archive to a separate directory and restoring with a different pool size.
    events = []
    part = run(folder, "short", workers, progress=events.append, cancelled=lambda: len(events) == 10)
    if part.stop != "cancelled" or part.completed != 10:
        raise RuntimeError("Unexpected cancellation point")
    copied = folder / "copied"
    copied.mkdir(exist_ok=True)
    archive = copied / part.path.name
    archive.write_bytes(part.path.read_bytes())
    finished = read_grid(archive).resume()
    validate(finished, "short")
    agree(run(folder, "short", 1), finished)
    agree(finished, finished.replay())
    settings = control.record["settings"]
    return {
        "system": platform.platform(), "python": platform.python_version(),
        "logical_cpus": os.cpu_count(), "workers": workers, "repeats": repeats,
        "xpplab": control.record["xpplab"], "numpy": control.record["numpy"],
        "engine": settings["engine"], "api": settings["api"],
        "engine_sha256": settings["engine_sha256"], "source_sha256": control.record["source_sha256"],
        "timings": timings,
        "cancelled": part.record["execution"], "resumed": finished.record["execution"],
        "serial_replay_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2, choices=range(2, MAX_GRID_WORKERS + 1))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--case", choices=CASES, help="benchmark a single case")
    parser.add_argument("--output", type=Path, help="also retain the study files here")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    cases = [args.case] if args.case else list(CASES)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        report = study(args.output, args.workers, args.repeats, cases)
    else:
        with tempfile.TemporaryDirectory() as folder:
            report = study(Path(folder), args.workers, args.repeats, cases)
    print(json.dumps(report, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()

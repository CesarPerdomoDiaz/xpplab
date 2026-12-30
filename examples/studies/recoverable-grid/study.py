"""Time complete grid studies and check each observation against a harmonic oscillator."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median, stdev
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


def distribution(samples):
    middle = median(samples)
    return dict(min=min(samples), median=middle, max=max(samples),
                median_absolute_deviation=median(abs(x-middle) for x in samples),
                sample_standard_deviation=stdev(samples) if len(samples) > 1 else None)


def evidence(study):
    """Cover every ordered numerical outcome, including the solver clocks."""
    data = dict(axes=study.record["axes"], statuses=study.status.tolist(),
                values=study.values.tolist(), diagnostics=study.record["diagnostics"])
    encoded = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def measure(folder, case, count, host):
    arrivals = []

    def accepted(item):
        arrivals.append((item.index, perf_counter()))

    if host:
        host.cpu_percent()
    before = perf_counter()
    result = run(folder, case, count, progress=accepted)
    after = perf_counter()
    busy = host.cpu_percent() if host else None
    if [n for n, t in arrivals] != list(range(1, result.values.size + 1)):
        raise RuntimeError("Missing or reordered cell progress")
    return result, dict(workers=count, seconds=after-before, first_cell_s=arrivals[0][1]-before,
                        between_cells_s=arrivals[-1][1]-arrivals[0][1], drain_s=after-arrivals[-1][1],
                        system_busy_percent=busy, study=result.path.name,
                        record_sha256=result.record["record_sha256"], outcomes_sha256=evidence(result))


def _ready(spec, barrier):
    # This optional probe intentionally uses the implementation under test.
    # Run the same import, C model load and effective-input verification as
    # a real worker, then wait until *every* process has reached this point.
    from xpplab._grid_workers import _initialize

    _initialize(spec)
    barrier.wait(timeout=180)


def startup_probe(control, workers, host):
    """Time one fresh worker pool separately, without running any trajectories."""
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    spec = {key: control.record[key] for key in ("settings", "axes", "source_latin1", "variable",
                                                "measure", "transient", "xpplab", "numpy")}
    barrier = context.Barrier(workers + 1)
    if host:
        host.cpu_percent()
    before = perf_counter()
    with ProcessPoolExecutor(max_workers=workers, mp_context=context, initializer=_ready,
                             initargs=(spec, barrier)) as pool:
        # Force lazy workers to launch. The barrier prevents a single
        # early worker from draining the queue before the rest start.
        tasks = [pool.submit(os.getpid) for _ in range(workers)]
        barrier.wait(timeout=180)
        ready = perf_counter()
        for task in tasks:
            task.result()
        drain = perf_counter()
    after = perf_counter()
    return dict(ready_s=ready-before, release_s=drain-ready, shutdown_s=after-drain,
                system_busy_percent=host.cpu_percent() if host else None)


def benchmark(folder, case, workers, repeats, host=None):
    elapsed = {n: [] for n in (1, workers)}
    baseline = None
    maximum = 0.
    results = []
    for i in range(repeats):
        for count in ((1, workers) if i % 2 == 0 else (workers, 1)):
            result, sample = measure(folder, case, count, host)
            sample["pair"] = i + 1
            results.append(sample)
            elapsed[count].append(sample["seconds"])
            error, threshold = validate(result, case)
            maximum = max(maximum, error)
            if baseline is None:
                baseline = result
            else:
                agree(baseline, result)
                if sample["outcomes_sha256"] != results[0]["outcomes_sha256"]:
                    raise RuntimeError("The exact serialized cell evidence differs")
    total, dt, nout = CASES[case]
    measurements = {
        "total": total, "dt": dt, "nout": nout, "shape": list(baseline.values.shape),
        "steps_per_trial": int(total / dt), "observations": baseline.completed,
        "max_error": maximum, "error_limit": threshold,
        "seconds": elapsed, "median_seconds": {n: median(samples) for n, samples in elapsed.items()},
        "serial_over_parallel": median(elapsed[1]) / median(elapsed[workers]),
        "paired_ratios": [a/b for a, b in zip(elapsed[1], elapsed[workers])],
        "distribution_s": {n: distribution(samples) for n, samples in elapsed.items()},
        "first_cell_s": {n: distribution([row["first_cell_s"] for row in results if row["workers"] == n])
                         for n in elapsed},
        "verified_observations": len(results) * baseline.completed,
        "outcomes_sha256": results[0]["outcomes_sha256"], "runs": results,
    }
    return baseline, measurements


def study(folder, workers, repeats, cases, *, warmup=False, probe=False, host=None):
    started = datetime.now(timezone.utc).isoformat()
    warmups = []
    if warmup:
        for count in (1, workers):
            sample, data = measure(folder, "short", count, host)
            validate(sample, "short")
            warmups.append(data)
        if warmups[0]["outcomes_sha256"] != warmups[1]["outcomes_sha256"]:
            raise RuntimeError("The warm-up runs disagree")
    timings = {}
    for case in cases:
        control, timings[case] = benchmark(folder, case, workers, repeats, host)
    startup = [startup_probe(control, workers, host) for _ in range(repeats)] if probe else []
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
        "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "system": platform.platform(), "python": platform.python_version(),
        "logical_cpus": os.cpu_count(), "workers": workers, "repeats": repeats,
        "xpplab": control.record["xpplab"], "numpy": control.record["numpy"],
        "engine": settings["engine"], "api": settings["api"],
        "engine_sha256": settings["engine_sha256"], "source_sha256": control.record["source_sha256"],
        "timings": timings, "warmups": warmups, "worker_probes": startup,
        "worker_probe_input": control.path.name if probe else None,
        "worker_ready_s": distribution([p["ready_s"] for p in startup]) if probe else None,
        "worker_shutdown_s": distribution([p["shutdown_s"] for p in startup]) if probe else None,
        "processor": platform.processor(), "psutil": host.__version__ if host else None,
        "thread_limits": {k: os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                                                        "OMP_NUM_THREADS")},
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cancelled": part.record["execution"], "resumed": finished.record["execution"],
        "serial_replay_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2, choices=range(2, MAX_GRID_WORKERS + 1))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--case", choices=CASES, help="benchmark a single case")
    parser.add_argument("--output", type=Path, help="also retain the study files here")
    parser.add_argument("--warmup", action="store_true", help="record a separate short warm-up pair first")
    parser.add_argument("--probe-startup", action="store_true",
                        help="also measure fresh pool startup and shutdown without integration")
    parser.add_argument("--host-load", action="store_true",
                        help="include system-wide CPU utilization using optional psutil")
    parser.add_argument("--report", type=Path, help="write the JSON report to a new file")
    args = parser.parse_args()
    host = None
    if args.host_load:
        try:
            import psutil as host
        except ImportError:
            parser.error("--host-load requires psutil")
    options = dict(warmup=args.warmup, probe=args.probe_startup, host=host)
    if args.report and args.report.exists():
        parser.error("--report must be a new file")
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    cases = [args.case] if args.case else list(CASES)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        report = study(args.output, args.workers, args.repeats, cases, **options)
    else:
        with tempfile.TemporaryDirectory() as folder:
            report = study(Path(folder), args.workers, args.repeats, cases, **options)
    encoded = json.dumps(report, allow_nan=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("x", encoding="utf-8") as file:
            file.write(encoded + "\n")
        print(args.report)
    else:
        print(encoded)


if __name__ == "__main__":
    main()

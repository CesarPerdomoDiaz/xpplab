"""Run the published experiment scripts against a single explicit C library.

The experiment scripts contain the independent mathematical checks. This
driver additionally checks the saved archives and their provenance. It
runs without the desktop, even when called from the integrated CI job.
"""

import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "examples" / "studies"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    def invalid(value):
        raise ValueError(f"{path} contains {value}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid)


def verify_files(path, report):
    hashes = report["sha256"]
    if not hashes:
        raise ValueError(f"Empty manifest in {path}")
    for name, expected in hashes.items():
        member = path.parent / name
        if member.resolve().parent != path.parent or digest(member) != expected:
            raise ValueError(f"Invalid manifest entry {name!r} in {path}")
    return len(hashes)


def read_record(directory):
    path, = directory.rglob("record.json")
    record = read(path)
    count = verify_files(path, record)
    return dict(manifest=str(path.relative_to(directory)), sha256=digest(path),
                files_verified=count), record


def check_study(name, directory, log, engine_hash):
    if name == "delay-coverage":
        path, = directory.rglob("record.json")
        record = read(path)
        if (record["software"]["engine_sha256"] != engine_hash or
                record["script_sha256"] != digest(path.with_name("study.py")) or
                record["script_sha256"] != digest(STUDIES / name / "study.py")):
            raise ValueError("The delay record, script or C engine changed")
        rows = record["rows"]
        if (len(rows) != 15 or not record["missed_pair_rows"] or
                not all(row["coverage"]["positive_roots"] == 2 for row in rows[:-1]) or
                rows[-1]["coverage"]["status"] != "axis_unresolved"):
            raise ValueError("The independent delay root count or conditioning control changed")
        return {"sha256": digest(path), "missed_pair_rows": record["missed_pair_rows"],
                "cases": len(rows), "unresolved": 1}
    if name == "curved-basins":
        result = read(log)
        if not result["comparison"]["same_results"] or result["newton_starts"] != 16:
            raise ValueError("The basin labels or search changed on replay")
        return {"counts": result["counts"], "step_changed": result["step_changed"],
                "horizon_changed": result["horizon_changed"]}
    if name == "recoverable-grid":
        report = read(directory / "benchmark.json")
        if (report["engine_sha256"] != engine_hash or not report["serial_replay_verified"]
                or report["workers"] != 2 or report["repeats"] != 6
                or len(report["worker_probes"]) != 6 or len(report["warmups"]) != 2):
            raise ValueError("The timing or provenance record is incomplete")
        counts = {row["steps_per_trial"]: row["verified_observations"]
                  for row in report["timings"].values()}
        if counts != {512: 420, 524288: 420, 2097152: 420}:
            raise ValueError(f"Unexpected benchmark coverage {counts}")
        return {"verified_observations": sum(counts.values()),
                "benchmark_sha256": digest(directory / "benchmark.json")}
    summary, record = read_record(directory)
    if name == "known-force-identification":
        rows = record["summary"]
        if set(rows) != {"free", "weak", "strong"} or any(
                data["total_starts"] != 72 or len(data["resolved_ranks"]) != 24
                for data in rows.values()):
            raise ValueError("The paired load experiment missed a replicate or an initial condition")
        summary.update(designs=rows)
    elif name == "equilibrium-search":
        methods = ("wide", "narrow", "targeted", "basins")
        counts = record["comparison"]
        if (record["software"]["engine_sha256"] != engine_hash or
                not all(record[key]["comparison"]["same_results"] for key in methods) or
                record["targeted"]["counts"]["recorded_attempts"] != 81 or
                len(record["basins"]["stages"]) != 3 or
                counts != {"same_sink": 16, "wrong_sink": 20, "non_sink": 28, "axis": 17}):
            raise ValueError("The equilibrium search, basin assignment or replay changed")
        summary.update(comparison=counts, stage_cells=3 * sum(counts.values()),
                       attempts={k: record[k]["counts"] for k in methods})
    elif name == "ordered-sweep":
        if record["software"]["engine_sha256"] != engine_hash or len(record["results"]) != 12:
            raise ValueError("The sweep inventory or C library changed")
    elif name == "finite-returns":
        if not record["replay_agreement"]["same_results"]:
            raise ValueError("The return study did not replay")
        summary.update(returns=record["return_counts"])
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    parser.add_argument("--benchmark", action="store_true", help="run the timing study separately")
    args = parser.parse_args()
    output = args.out.resolve()
    engine = Path(os.environ["XPPLAB_ENGINE"]).resolve(strict=True)
    env = dict(os.environ, XPPLAB_ENGINE=str(engine), PYTHONPATH=str(ROOT / "python/src"),
               MPLBACKEND="Agg", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1")
    env.pop("XPPLAB_APP", None)
    packages = ["numpy", "scipy", "matplotlib"] + (["psutil"] if args.benchmark else [])
    report = dict(python=platform.python_version(), system=platform.platform(),
                  packages={key: version(key) for key in packages}, engine_sha256=digest(engine),
                  studies={})
    output.mkdir(parents=True, exist_ok=False)
    cases = {
        "delay-coverage": [],
        "equilibrium-search": ["--plot"],
        "ordered-sweep": ["--plot"],
        "ordered-calibration": ["--interrupt", "--plot"],
        "curved-basins": ["--plot"],
        "finite-returns": ["--plot"],
        "known-force-identification": ["--seed", "17", "--replicates", "24", "--plot"],
    }
    if args.benchmark:
        cases = {"recoverable-grid": [
            "--workers", "2", "--repeats", "6", "--warmup", "--probe-startup", "--host-load",
            "--report", str(output / "recoverable-grid" / "benchmark.json")]}
    failures = []
    for name, options in cases.items():
        directory, log = output / name, output / f"{name}.log"
        script = STUDIES / name / "study.py"
        entry = report["studies"][name] = dict(script_sha256=digest(script), passed=False)
        start = time.monotonic()
        try:
            with log.open("xb") as stream:
                subprocess.run([sys.executable, str(script), "--output", str(directory), *options],
                               cwd=output, env=env, stdout=stream, check=True, timeout=1800)
            entry.update(check_study(name, directory, log, report["engine_sha256"]))
            entry.update(passed=True)
        except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as exc:
            entry["error"] = str(exc)
            failures.append(name)
            print(f"{name} failed. {exc}", file=sys.stderr)
        finally:
            entry["elapsed_s"] = time.monotonic() - start
            print(f"{name} passed={entry['passed']} in {entry['elapsed_s']:.2f} s", flush=True)
            (output / "index.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n",
                                               encoding="utf-8")
    if failures:
        raise SystemExit(f"Failed studies {', '.join(failures)}")


if __name__ == "__main__":
    main()

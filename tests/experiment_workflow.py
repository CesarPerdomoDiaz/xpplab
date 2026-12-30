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


CONTINUATION_STUDIES = {
    "sheared-floquet": ("sheared-floquet/study.py", "sheared.ode", 18),
    "sheared-hopf": ("sheared-floquet/hopf.py", "sheared.ode", 45),
    "floquet-cancellation": ("floquet-cancellation/audit.py", "pulses.ode", 27),
}


def check_continuation(name, directory, engine_hash):
    program, source, expected = CONTINUATION_STUDIES[name]
    script = STUDIES / program
    path, = directory.rglob("record.json")
    record = read(path)
    if record["software"]["engine_sha256"] != engine_hash:
        raise ValueError(f"{name} used a different C engine")
    for key, file in (("script", script), ("model", script.with_name(source))):
        if not record[key + "_sha256"] == digest(file) == digest(path.with_name(file.name)):
            raise ValueError(f"{name} changed its {key}")
    runs = [r for s in record["scans"] for r in [s, *s.get("extensions", [])]]
    if len(runs) != expected or len({r["archive"] for r in runs}) != expected:
        raise ValueError(f"{name} did not cover all {expected} runs")
    for run in runs:
        file = path.parent / run["archive"]
        if file.resolve().parent != path.parent or digest(file) != run["sha256"]:
            raise ValueError(f"{name} archive changed after its check")
    result = dict(sha256=digest(path), archives=expected)
    rows = [p for r in runs for p in r["rows"][1:]]
    if name == "sheared-hopf":
        simple = [s for s in runs if s["sense"]]
        if len(simple) != 42 or not all(r["bracket"] is not None for r in simple):
            raise ValueError("Missing spectral bracket on a simple analytic crossing")
        resolved = [s for s in runs if s["checked"]["estimate"] is not None]
        if (len(rows) != 1020 or len(resolved) != 36
                or any((s["checked"]["estimate"] is not None) != (abs(s["sense"]) > 1e-9)
                       for s in runs)):
            raise ValueError("Missing or unwarranted crossing estimate")
        result.update(bracketed=len(simple), missed=sum(r["status"] == "missed" for r in simple),
                      resolved=len(resolved), withheld=len(runs) - len(resolved),
                      resolved_without_hb=sum(s["status"] == "missed" for s in resolved),
                      max_location_error=max(abs(s["checked"]["estimate"]["value"]) for s in resolved),
                      measured=len(rows), max_mode_error=max(p["max_error"] for p in rows))
    elif name == "floquet-cancellation":
        wrong = [p for p in rows if p["description"] not in ("unknown", p["reference"])]
        known = [p for p in rows if p["description"] != "unknown"]
        if wrong or len(rows) != 81 or {p["description"] for p in known} != {"stable", "unstable"}:
            raise ValueError("A sign disagreed with the analytic spectrum or all signs were withheld")
        if any(not p["variation"] for p in known):
            raise ValueError("Resolved a sign without both independent returns")
        result.update(measured=len(rows), withheld=len(rows)-len(known), incorrect=len(wrong),
                      raw_mismatches=sum(p["raw_mismatch"] for p in rows))
    else:
        for p in rows:
            expected = {"attracting": "stable", "repelling": "unstable"}.get(p["diagnosis"])
            if p["stability_description"] not in (expected, "unknown"):
                raise ValueError("An independent shear control disputes a reported sign")
        if not all(any(p["stability_description"] == sign for p in rows)
                   for sign in ("stable", "unstable")):
            raise ValueError("The shear controls did not resolve both signs")
        result.update(measured=len(rows),
                      withheld=sum(p["stability_description"] == "unknown" for p in rows),
                      saved_orbits=sum(bool(p["orbit"]) for r in runs for p in r["rows"]))
    return result


def check_study(name, directory, log, engine_hash):
    if name in CONTINUATION_STUDIES:
        return check_continuation(name, directory, engine_hash)
    if name == "saddle-boundary":
        summary, record = read_record(directory)
        files = {"boundary.ode", "flip.ode", "study.py"}
        if (record["engine_sha256"] != engine_hash or
                any(record["sha256"][p] != digest(STUDIES / name / p) for p in files) or
                not {"branches.npz", "summary.png"}.issubset(record["sha256"])):
            raise ValueError("Saddle model, study, archive or engine mismatch")
        scans, basin, flip = record["branches"], record["basins"], record["flip"]
        samples = sum(8 * s["samples_per_branch"] for s in scans)
        if (len(scans) != 9 or samples != 58312 or
                not all(s["section_error"] < 1 / 3200 and s["matched_error"] <= 1e-6 for s in scans)
                or not record["translated"]["max_sine"] < 1e-6
                or basin["counts"]["consistent"] != 45 or basin["counts"]["unresolved"] != 5
                or not basin["exact_replay"] or basin["dwell"] != {"checked": 150, "unavailable": 0}
                or flip["forward"] != 2 or flip["inverse_available"] or not flip["maximum_error"] < 3e-7):
            raise ValueError("Incorrect saddle geometry, basin replay or map direction")
        summary.update(samples=samples, counts=basin["counts"], dwell=basin["dwell"], flip=flip,
                       section_error=max(s["section_error"] for s in scans),
                       translated_sine=record["translated"]["max_sine"])
        return summary
    if name == "spectral-boundary":
        path = directory / "record.json"
        record = read(path)
        files = {"flow.ode", "map.ode", "study.py"}
        if (set(record["sha256"]) != files or verify_files(path, record) != len(files) or
                record["software"]["engine_sha256"] != engine_hash or
                any(record["sha256"][p] != digest(STUDIES / name / p) for p in files)):
            raise ValueError("The equilibrium controls, script or engine changed")
        summary = {"sha256": digest(path)}
        for family in ("flow", "map"):
            rows = record["scans"][family]
            neutral = [p for p in rows if p["reference"] == "neutral"]
            regular = [p for p in rows if p["feed"] == 0 and p not in neutral]
            known = [p for p in rows if p["status"] != "unresolved"]
            if (len(rows) != 56 or len({(p["feed"], p["alpha"]) for p in rows}) != 56
                    or len(neutral) != 8 or len(regular) != 6
                    or not all(p["valid"] for p in rows)
                    or any(p["status"] != "unresolved" for p in neutral)
                    or any(p["status"] != p["reference"] for p in regular)
                    or any(p["status"] != p["reference"] or
                           p["checked_unstable"] != p["reference_unstable"] for p in known)):
                raise ValueError(f"Incorrect spectral decision for {family}")
            summary[family] = dict(correct=len(known), withheld=len(rows) - len(known),
                                   raw_misses=sum(p["raw_count"] == 0 and p["reference"] == "unstable"
                                                  for p in rows))
        return summary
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
        **{name: [] for name in CONTINUATION_STUDIES},
        "delay-coverage": [],
        "spectral-boundary": [],
        "saddle-boundary": ["--plot"],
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
        script = (STUDIES / CONTINUATION_STUDIES[name][0] if name in CONTINUATION_STUDIES
                  else STUDIES / name / "study.py")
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

"""Replay the three shipped source folders on Rust and the independent C engine."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

import numpy as np

from compare import ROOT, sha, xpplab
from language_inventory import FOLDERS, examine
from original_sources import cycle_iv_results, original_sources


def paired(rust, engine, path, meta, full=False, steps=32, dt=None, grow=False, historical=False,
           research_work=None):
    """Run each family through its real entry point, including RNG/history initialization."""
    dt = dt or (1.0 if meta["method"] == "discrete" else min(1 / 128, 2.**math.floor(math.log2(abs(meta["dt"])))))
    options = {} if full else dict(dt=dt, total=steps * dt, nout=1, trans=0)
    arguments = [] if full else ["--dt", str(dt), "--steps", str(steps), "--nout", "1", "--trans", "0"]
    if grow:
        arguments.extend(["--storage", "grow"])
    if historical:
        arguments.extend(["--event-mode", "xppaut8"])
    if research_work is not None:
        arguments.extend(["--research-work", str(research_work)])
    with xpplab.load(path, engine_library=engine) as model:
        names = [name.lower() for name in model.columns]
        if names != ["t", *meta["states"], *meta["auxiliaries"]]:
            raise ValueError(f"model column order differs: {names}")
        sol = model.run(**options)
        reference = np.column_stack([sol[name] for name in sol.columns])
        c_status = sol.diagnostics["status"]
        c_time = sol.diagnostics["solver_time"]
    with tempfile.TemporaryFile(mode="w+b") as output:
        proc = subprocess.run([rust, "run", path, *arguments], stdout=output, stderr=subprocess.PIPE, timeout=90)
        diagnostic = json.loads(proc.stderr)
        if "status" not in diagnostic:
            return dict(classification="native-refusal", diagnostic=diagnostic.get("error", str(diagnostic)),
                        c_status=c_status, c_rows=len(reference), c_solver_time=c_time)
        output.seek(0)
        header = next(csv.reader([output.readline().decode().strip()]))
        if header != ["time", *names[1:]]:
            raise ValueError(f"trajectory column order differs: {header}")
        native = np.loadtxt(output, delimiter=",", ndmin=2)
    result = dict(rows=[len(reference), len(native)], statuses=[c_status, diagnostic["status"]],
                  solver_times=[c_time, diagnostic["achieved_time"]], rhs_evaluations=diagnostic["rhs_evaluations"])
    if not full:
        result.update(steps=steps, dt=dt)
    if grow:
        result["native_storage_policy"] = "grow"
    if historical:
        result["event_mode"] = "xppaut8"
    if research_work is not None:
        result.update(native_work_limit=diagnostic["work_limit"], work_units_per_rhs=diagnostic["work_units_per_rhs"])
    if diagnostic.get("message"):
        result["native_message"] = diagnostic["message"]
    if native.shape != reference.shape or not len(native):
        return dict(classification="different-output-grid", **result)
    if not np.isfinite(native).all() or not np.isfinite(reference).all():
        return dict(classification="nonfinite-output", **result)
    delta = np.abs(native-reference)
    stored = native.astype(np.float32)
    equal = np.array_equal(stored, reference.astype(np.float32))
    result.update(binary32_equal=bool(equal), max_time_abs=float(delta[:, 0].max()),
                  max_state_aux_abs=float(delta[:, 1:].max()), endpoint_state_aux_abs=float(delta[-1, 1:].max()))
    if c_status != diagnostic["status"]:
        category = "different-termination"
    elif c_status != "completed":
        category = "partial-trajectory"
    elif equal:
        category = "completed-binary32-equal"
    else:
        category = "completed-different-samples"
    return dict(classification=category, **result)


def one(rust, engine, path):
    doc = path.read_bytes()
    result = dict(path=path.relative_to(ROOT).as_posix(), source_sha256=sha(path))
    inspection = examine(rust, path, doc.decode(errors="replace").splitlines())
    if not inspection["accepted"]:
        return dict(**result, refusal=inspection)
    meta = json.loads(subprocess.check_output([rust, "inspect", path], timeout=30))
    result.update(method=meta["method"], dynamics=meta["dynamics"], states=len(meta["states"]),
                  auxiliaries=meta["auxiliaries"], settings={k: meta[k] for k in ("dt", "total", "t0", "nout", "trans")})
    for key in ("short_grid", "source_defaults"):
        try:
            result[key] = paired(rust, engine, path, meta, full=key == "source_defaults")
        except Exception as exc:
            result[key] = dict(classification="execution-error", diagnostic=str(exc))
    default = result["source_defaults"]
    if default.get("classification") == "native-refusal" and "work units" in default.get("diagnostic", ""):
        try:
            result["full_duration_with_work_budget"] = paired(rust, engine, path, meta, full=True, research_work=2_000_000_000)
        except Exception as exc:
            result["full_duration_with_work_budget"] = dict(classification="execution-error", diagnostic=str(exc))
    if meta["dynamics"] == "hybrid" and default.get("classification") == "completed-different-samples":
        try:
            result["historical_crossings"] = paired(rust, engine, path, meta, full=True, historical=True)
        except Exception as exc:
            result["historical_crossings"] = dict(classification="execution-error", diagnostic=str(exc))
    if default.get("statuses", [None, None])[1] == "storage_limit":
        try:
            result["full_duration_with_capacity"] = paired(rust, engine, path, meta, full=True, grow=True)
        except Exception as exc:
            result["full_duration_with_capacity"] = dict(classification="execution-error", diagnostic=str(exc))
    return result


def verify_qualified_runs(previous, current):
    """Preserve each qualified trajectory, including bound-stopped prefixes."""
    actual = {r["path"]: r for r in current}
    for baseline in previous:
        if "short_grid" not in baseline:
            continue
        path = baseline["path"]
        record = actual.get(path, {})
        if record.get("source_sha256") != baseline["source_sha256"]:
            raise RuntimeError(f"{path}: missing or changed qualified source")
        for key in ("short_grid", "source_defaults", "full_duration_with_capacity", "historical_crossings",
                    "full_duration_with_work_budget"):
            expected = baseline.get(key, {})
            if not expected.get("binary32_equal"):
                continue
            result = record.get(key, {})
            if (not result.get("binary32_equal") or result.get("statuses") != expected["statuses"]
                    or result.get("rows") != expected["rows"]):
                raise RuntimeError(f"{path}: {key} no longer reproduces the qualified trajectory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["rust", "engine", "output", "one"]:
        parser.add_argument("--"+key, type=Path, required=key in ("rust", "engine"))
    args = parser.parse_args()
    archives = {Path(__file__).with_name(f"cycle-{cycle}-source-corpus.json").resolve()
                for cycle in ("iii", "iv", "v")}
    if args.output and args.output.resolve() in archives:
        parser.error("choose a new output file to preserve the archived corpus receipts")
    if args.one:
        args.output.write_text(json.dumps(one(args.rust, args.engine, args.one), allow_nan=False), encoding="utf-8")
        return
    original = original_sources()
    contributed = sorted({p for folder in FOLDERS for p in (ROOT / folder).glob("*.ode")} - original.keys())
    files = [*original, *contributed]
    with tempfile.TemporaryDirectory() as work:
        def independently(path):
            output = Path(work) / (str(files.index(path)) + ".json")
            command = [sys.executable, __file__, "--rust", args.rust.resolve(), "--engine", args.engine.resolve(),
                       "--one", path, "--output", output]
            try:
                # The reference C API owns process-global state. Each source gets a fresh process.
                proc = subprocess.run(command, capture_output=True, timeout=110,
                                      env=dict(os.environ, OPENBLAS_NUM_THREADS="1"))
                if proc.returncode:
                    raise ValueError(f"worker exit {proc.returncode}: {proc.stderr[-300:]!r}")
                return json.loads(output.read_text(encoding="utf-8"))
            except Exception as exc:
                return dict(path=path.relative_to(ROOT).as_posix(), source_sha256=sha(path), worker_error=str(exc))
        with ThreadPoolExecutor(4) as pool:
            all_records = list(pool.map(independently, files))
    records = all_records[:len(original)]
    totals = {key:dict(Counter(r[key]["classification"] for r in records if key in r))
              for key in ("short_grid", "source_defaults", "full_duration_with_capacity", "historical_crossings", "full_duration_with_work_budget")}
    receipt = dict(platform=platform.platform(), binary_sha256=dict(rust=sha(args.rust), engine=sha(args.engine)),
                   order_of_pairs=["C engine", "native Rust"], counts=totals, sources=records,
                   contributed_sources=all_records[len(original):])
    text = json.dumps(receipt, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text)
    if any("worker_error" in rec or rec.get("short_grid",{}).get("classification","completed-binary32-equal")
           != "completed-binary32-equal" for rec in all_records):
        raise RuntimeError("a corpus worker or short-grid reference check failed; see report")
    baseline = cycle_iv_results()
    verify_qualified_runs(baseline["sources"], records)
    verify_qualified_runs(baseline["contributed_sources"], receipt["contributed_sources"])
    current_baseline = json.loads(Path(__file__).with_name("cycle-v-source-corpus.json").read_text(encoding="utf-8"))
    verify_qualified_runs(current_baseline["sources"], records)
    verify_qualified_runs(current_baseline["contributed_sources"], receipt["contributed_sources"])


if __name__ == "__main__":
    main()

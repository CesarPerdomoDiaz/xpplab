"""Assign whole ModelDB downloads to workers and check their combined results."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))  # Also works under python -I.
from modeldb_check import CLASSES, MANIFEST  # noqa: E402

WORKERS = 4
STATUSES = {"ok", "exit", "nooutput", "timeout", "unsafe"}


def read_json(path):
    def unique(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError(f"duplicate JSON key in {path}")
        return values
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def partition(entries):
    """Keep downloads intact, spreading large collections across workers."""
    groups = [[] for _ in range(WORKERS)]
    ids = set()
    for entry in entries:
        mid = entry["id"]
        if type(mid) is not int or mid <= 0 or mid in ids:
            raise ValueError(f"invalid or duplicate ModelDB ID {mid!r}")
        ids.add(mid)
        names = [m["name"] for m in entry["models"]]
        if len(set(names)) != len(names) or not all(isinstance(n, str) and n for n in names):
            raise ValueError(f"invalid or duplicate model path for {mid}")
    # An empty selection would fetch the entire catalogue without --only.
    if len(entries) < WORKERS:
        raise ValueError("every worker must have at least one download")

    # Alternate direction after each group of four so the same worker
    # doesn't always receive the largest collection in the group.
    ordered = sorted(entries, key=lambda e: (len(e["models"]), e["id"]), reverse=True)
    for i, entry in enumerate(ordered):
        row, col = divmod(i, WORKERS)
        groups[col if row % 2 == 0 else -1 - col].append(entry)
    return [sorted(group, key=lambda e: e["id"]) for group in groups]


def fetch(manifest, worker, folder):
    if not 1 <= worker <= WORKERS:
        raise ValueError("invalid ModelDB worker")
    entries = partition(manifest["models"])[worker - 1]
    folder.mkdir(parents=True, exist_ok=True)
    subset = folder / "subset.json"
    subset.write_text(json.dumps({**manifest, "models": entries}), encoding="utf-8")
    command = [sys.executable, "-I", str(ROOT / "tools/fetch_modeldb.py"), "--jobs", "1"]
    for entry in entries:
        command.extend(["--only", str(entry["id"])])
    subprocess.run(command, check=True)


def summarize(entries, results):
    """Verify coverage and recount classifications without changing any record."""
    if not isinstance(results, list):
        raise ValueError("expected a list of model results")
    missing = {(e["id"], m["name"]) for e in entries for m in e["models"]}
    counts = dict.fromkeys(CLASSES, 0)
    for row in results:
        key = row["id"], row["model"]
        if type(row["id"]) is not int or key not in missing:
            raise ValueError(f"unexpected or duplicate model {key!r}")
        missing.remove(key)
        label = row["class"]
        if label not in counts:
            raise ValueError(f"unknown result class {label!r} for {key!r}")
        for side in ("ours", "ref"):
            if row[side]["status"] not in STATUSES:
                raise ValueError(f"unknown {side} status for {key!r}")
        elapsed = row["seconds"]
        if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError(f"invalid elapsed time for {key!r}")
        counts[label] += 1
    if missing:
        raise ValueError(f"missing models: {sorted(missing)}")
    return {"models": len(results), "entries": len(entries),
            "entries_without_model_files": [e["id"] for e in entries if not e["models"]],
            "counts": counts}


def merge(entries, folder):
    groups = partition(entries)
    reports = folder / "workers"
    # Compare literal directory entries. MSYS2 Python can spell the parent
    # path differently during enumeration and construction. Path equality
    # also ignores case on Windows, but the artifact names are exact.
    expected_names = [f"modeldb-worker-{i}" for i in range(1, WORKERS + 1)]
    found = sorted(os.listdir(reports))
    if found != sorted(expected_names):
        raise ValueError(f"missing or unexpected ModelDB worker report in {reports}: {found!r}")
    combined = []
    for name, group in zip(expected_names, groups):
        path = reports / name
        source = path / "results.json"
        if os.listdir(path) != ["results.json"] or not source.is_file():
            raise ValueError(f"expected only {source}")
        report = read_json(source)
        results = report["results"]
        expected = summarize(group, results)
        # Compare JSON types too. Python alone equates True with 1.
        if json.dumps(report["summary"], sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError(f"inconsistent summary in {source}")
        combined.extend(results)

    combined.sort(key=lambda r: (r["id"], r["model"]))
    summary = summarize(entries, combined)
    output = {"summary": summary, "results": combined}
    (folder / "results.json").write_text(json.dumps(output, indent=1, allow_nan=False) + "\n",
                                          encoding="utf-8")
    print("summary:", json.dumps(summary))
    counts = summary["counts"]
    return 1 if counts["differs"] or counts["ours-fails"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT / "build-modeldb")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("fetch").add_argument("worker", type=int, choices=range(1, WORKERS + 1))
    commands.add_parser("merge")
    args = parser.parse_args()
    manifest = read_json(MANIFEST)
    if args.action == "fetch":
        fetch(manifest, args.worker, args.folder)
        return 0
    return merge(manifest["models"], args.folder)


if __name__ == "__main__":
    sys.exit(main())

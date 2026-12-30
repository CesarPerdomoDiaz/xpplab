"""Exercise the hosted ModelDB partition and aggregation entirely offline."""
from collections import Counter
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tests/modeldb_workers.py"


@pytest.fixture
def workers(monkeypatch):
    monkeypatch.setattr(sys, "path", sys.path.copy())
    return SimpleNamespace(**runpy.run_path(str(SCRIPT)))


def test_pinned_downloads_are_disjoint_and_complete(workers, monkeypatch, tmp_path):
    manifest = workers.read_json(workers.MANIFEST)
    entries = manifest["models"]
    groups = workers.partition(entries)
    assert groups == workers.partition(entries[::-1])
    assert len(groups) == 4
    seen = []
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda command, *, check: calls.append((command, check)))
    for i, group in enumerate(groups, 1):
        workers.fetch(manifest, i, tmp_path)
        assert workers.read_json(tmp_path / "subset.json") == {**manifest, "models": group}
        command, check = calls[-1]
        assert check and command[:2] == [sys.executable, "-I"]
        assert Path(command[2]) == ROOT / "tools/fetch_modeldb.py"
        assert command[3:5] == ["--jobs", "1"]
        assert command[5::2] == ["--only"] * len(group)
        ids = list(map(int, command[6::2]))
        assert ids and ids == [e["id"] for e in group]
        seen.extend(ids)
    assert len(calls) == 4
    assert Counter(seen) == Counter(e["id"] for e in entries)
    assert sorted(e["id"] for g in groups for e in g if not e["models"]) == sorted(
        e["id"] for e in entries if not e["models"])
    with pytest.raises(ValueError):
        workers.fetch({"models": []}, 1, tmp_path)
    with pytest.raises(ValueError):
        workers.fetch(manifest, 0, tmp_path)
    assert len(calls) == 4


def test_reject_duplicate_ids_and_model_files(workers):
    entries = [{"id": i, "models": [{"name": "same.ode"}]} for i in range(1, 5)]
    assert len(workers.partition(entries)) == 4  # Paths may repeat across IDs.
    with pytest.raises(ValueError, match="duplicate ModelDB ID"):
        workers.partition(entries + [entries[0]])
    entries[0]["models"] *= 2
    with pytest.raises(ValueError, match="duplicate model path"):
        workers.partition(entries)


def write_reports(workers, entries, tmp_path):
    paths, original = [], []
    for i, group in enumerate(workers.partition(entries), 1):
        path = tmp_path / "workers" / f"modeldb-worker-{i}" / "results.json"
        path.parent.mkdir(parents=True)
        rows = [{"id": e["id"], "model": m["name"], "class": "identical", "seconds": .1,
                 "ours": {"status": "ok", "sha256": "a"*64, "rows": 2, "cols": 3},
                 "ref": {"status": "ok", "sha256": "a"*64, "rows": 2, "cols": 3},
                 "extra": {"measurements": [1, 2, 3]}}
                for e in group for m in e["models"]]
        summary = {"entries": len(group), "models": len(rows),
                   "entries_without_model_files": [e["id"] for e in group if not e["models"]],
                   "counts": {c: len(rows) if c == "identical" else 0 for c in workers.CLASSES}}
        path.write_text(json.dumps({"summary": summary, "results": rows}), encoding="utf-8")
        paths.append(path)
        original.extend(rows)
    return paths, sorted(original, key=lambda r: (r["id"], r["model"]))


@pytest.mark.parametrize("failure", [None, "differs", "ours-fails"])
def test_isolated_merge_preserves_evidence_and_exit_status(workers, tmp_path, failure):
    entries = workers.read_json(workers.MANIFEST)["models"]
    paths, original = write_reports(workers, entries, tmp_path)
    if failure:
        report = workers.read_json(paths[0])
        row = report["results"][0]
        row["class"] = failure
        if failure == "ours-fails":
            row["ours"] = {"status": "exit", "code": 1}
        else:
            row["ours"]["sha256"] = "b"*64
        indexed = {(r["id"], r["model"]): r for r in original}
        indexed[row["id"], row["model"]].update(row)
        counts = report["summary"]["counts"]
        counts["identical"] -= 1
        counts[failure] += 1
        paths[0].write_text(json.dumps(report), encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(SCRIPT), "--folder", str(tmp_path), "merge"],
                         cwd=tmp_path, capture_output=True, text=True)
    assert run.returncode == int(bool(failure)), run.stderr
    assert (tmp_path / "results.json").is_file(), run.stderr
    result = workers.read_json(tmp_path / "results.json")
    assert result["results"] == original
    summary = result["summary"]
    assert summary["entries"] == len(entries)
    assert summary["models"] == len(original)
    assert summary["entries_without_model_files"] == [e["id"] for e in entries if not e["models"]]
    assert summary["counts"]["identical"] == len(original) - int(bool(failure))
    if failure:
        assert summary["counts"][failure] == 1


@pytest.mark.parametrize("damage", [
    "worker", "missing", "extra", "duplicate", "dropped", "id", "path", "outcome",
    "status", "time", "counts", "entries", "empty", "models", "key", "boolean",
])
def test_invalid_reports_do_not_publish_a_summary(workers, tmp_path, damage):
    entries = [{"id": i, "models": [{"name": "a.ode"}, {"name": "b.ode"}]}
               for i in range(1, 5)] + [{"id": 5, "models": []}]
    paths, _ = write_reports(workers, entries, tmp_path)
    path = paths[0]
    data = workers.read_json(path)
    rows, summary = data["results"], data["summary"]
    if damage == "worker":
        path.parent.rename(tmp_path / "outside")
    elif damage == "missing":
        path.rename(path.with_suffix(".missing"))
    elif damage == "extra":
        (path.parent / "duplicate.json").write_text("{}", encoding="utf-8")
    elif damage == "duplicate":
        rows[1] = rows[0]
    elif damage == "dropped":
        rows.pop()
    elif damage == "id":
        rows[0]["id"] = workers.read_json(paths[1])["results"][0]["id"]
    elif damage == "path":
        rows[0]["model"] = "elsewhere.ode"
    elif damage == "outcome":
        rows[0]["class"] = "unknown"
    elif damage == "status":
        rows[0]["ours"]["status"] = "unknown"
    elif damage == "time":
        rows[0]["seconds"] = -1
    elif damage == "counts":
        summary["counts"]["identical"] += 1
    elif damage == "boolean":
        summary["entries"] = True
    elif damage == "key":
        path.write_text('{"summary":{},' + json.dumps(data)[1:], encoding="utf-8")
    elif damage == "empty":
        summary["entries_without_model_files"].append(42)
    else:
        summary[damage] += 1
    if path.exists() and damage != "key":
        path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        workers.merge(entries, tmp_path)
    assert not (tmp_path / "results.json").exists()


def test_worker_names_are_exact_under_alternate_parent_spelling(workers, tmp_path):
    entries = [{"id": i, "models": [{"name": "same.ode"}]} for i in range(1, 5)]
    # The same parent can have multiple spellings in the runner's temp area.
    folder = tmp_path / "job with spaces"
    paths, original = write_reports(workers, entries, folder)
    alternate = folder / "workers" / ".."
    assert workers.merge(entries, alternate) == 0
    assert workers.read_json(folder / "results.json")["results"] == original
    # Rename through a third name so this tests case-insensitive filesystems too.
    temporary = paths[0].rename(paths[0].with_name("temporary.json"))
    temporary.rename(paths[0].with_name("RESULTS.json"))
    with pytest.raises(ValueError, match="expected only"):
        workers.merge(entries, alternate)

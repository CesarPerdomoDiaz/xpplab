"""Compare all three batch executables on one host. Never updates the goldens."""

import argparse
from collections import Counter
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import golden


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capture(exe, model, evidence):
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        # Includes, tables and any files written by batch commands are private to this run.
        work = Path(tmp) / "model"
        shutil.copytree(model.parent, work)
        out = work / "qualification.dat"
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, LC_ALL="C")
        try:
            p = subprocess.run([exe, model.name, "-silent", "-outfile", out.name],
                               cwd=work, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=golden.TIMEOUT)
            code, log = p.returncode, p.stdout
        except subprocess.TimeoutExpired as e:
            code, log = None, e.stdout or b""
        with gzip.open(evidence / "log.txt.gz", "wb") as stream:
            stream.write(log)
        record = {"exit_code": code}
        if out.exists():
            record["output_sha256"] = sha(out)
            with out.open("rb") as source, gzip.open(evidence / "output.dat.gz", "wb") as stream:
                shutil.copyfileobj(source, stream)
        if code is None:
            return dict(record, status="timeout"), None
        if code:
            return dict(record, status="exit"), None
        if not out.exists() or not out.stat().st_size:
            return dict(record, status="nooutput"), None
        try:
            rows = golden.load_rows(out.read_text(encoding="latin-1"))
        except ValueError:
            return dict(record, status="malformed"), None
        if not rows or not all(len(row) == len(rows[0]) for row in rows):
            return dict(record, status="malformed"), None
        if not all(math.isfinite(x) for row in rows for x in row):
            return dict(record, status="nonfinite"), None
        return dict(record, status="ok", rows=len(rows), columns=len(rows[0]),
                    numeric_sha256=golden.digest(rows)), rows


def compare(a, b, tol):
    ra, va = a
    rb, vb = b
    if va is None or vb is None:
        return {"result": f"{ra['status']}/{rb['status']}"}
    if ra["numeric_sha256"] == rb["numeric_sha256"]:
        return {"result": "identical-values"}
    diff = golden.compare(va, vb, tol)
    return {"result": "different", "detail": diff} if diff else {"result": "within-tolerance"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    engines = ("stock80", "embedded", "stock842")
    for engine in engines:
        parser.add_argument("--" + engine, required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--only", help="Run one exact family/stem, for smoke tests")
    args = parser.parse_args()
    executables = {e: getattr(args, e).resolve(strict=True) for e in engines}
    tol = 1e-6
    report = {"schema": 1, "platform": platform.platform(), "machine": platform.machine(),
              "python": sys.version, "rtol": tol, "timeout_seconds": golden.TIMEOUT,
              "command": ["<exe>", "<model>", "-silent", "-outfile", "qualification.dat"],
              "binary_sha256": {e: sha(p) for e, p in executables.items()}, "models": {}}
    counts = {}
    for family, model in golden.models():
        key = f"{family}/{model.stem}"
        if args.only and key != args.only:
            continue
        data = {e: capture(exe, model, args.out / "raw" / key / e)
                for e, exe in executables.items()}
        outcomes = {}
        for a, b in itertools.combinations(engines, 2):
            name = f"{a}..{b}"
            outcomes[name] = compare(data[a], data[b], tol)
            counts.setdefault(name, Counter())[outcomes[name]["result"]] += 1
        report["models"][key] = {"input_sha256": sha(model), "embedded_options": [
            s.strip() for s in model.read_text(encoding="latin-1").splitlines()
            if s.lstrip().startswith("@")], "runs": {e: data[e][0] for e in engines},
            "comparisons": outcomes}
    if not report["models"]:
        parser.error("no matching models")
    report["pair_counts"] = counts
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, indent=2))
    for e in engines:
        if not any(item["runs"][e]["status"] == "ok" for item in report["models"].values()):
            raise SystemExit(f"{e} returned no finite numerical output")


if __name__ == "__main__":
    main()

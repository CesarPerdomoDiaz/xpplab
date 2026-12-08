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
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import golden

# Version-specific observations on the golden corpus. Each changed fixture
# uses delay() or del_shft(). Every other model must retain its old outcome.
DELAY_DIFFERENCES = {
    "ode/dde", "ode/delay", "ode/dlog", "ode/fr", "ode/junk", "ode/myret",
    "ode/vtst", "canonical/fp", "canonical/mackey",
}
DELAY_ROUNDOFF = {"canonical/sine-circle", "ode/sine-circel"}

# Both stock versions save these prefixes and exit zero. The embedded driver
# also saves them, then reports where the integration stopped (exit code 3).
EMBEDDED_STOPS = {
    "ode/cable": ("5.3", "V out of bounds"),
    "ode/dae_ex3": ("0.5", "solver or delay evaluation failed"),
    "ode/gausvolt": ("8.35", "X out of bounds"),
    "ode/lecwave": ("10.6", "W out of bounds"),
    "ode/lin": ("3.95", "X out of bounds"),
    "tstauto/wcbiwave": ("11.06", "W out of bounds"),
}


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture(exe, model, evidence, expected_stop=None, *, option=None, historical_cvode=False):
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        # Includes, tables and any files written by batch commands are private to this run.
        work = Path(tmp) / "model"
        shutil.copytree(model.parent, work)
        if option:
            path = work / model.name
            source = path.read_bytes()
            end = re.search(rb"(?im)^[ \t]*d(?:one)?[ \t]*\r?$", source)
            assert end is not None, f"no end directive in {model}"
            at = end.start()
            path.write_bytes(source[:at] + ("@ " + option + "\n").encode("ascii") + source[at:])
        out = work / "qualification.dat"
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, LC_ALL="C")
        try:
            p = subprocess.run([exe, model.name, "-silent", "-outfile", out.name]
                               + (["-with", "CVODEOLD=1"] if historical_cvode else []),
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
        if expected_stop:
            time, reason = expected_stop
            diagnostic = f"Integration incomplete at t={time}: {reason}".encode("ascii")
            stops = [line for line in log.splitlines() if line.startswith(b"Integration incomplete at t=")]
            if code != 3 or stops != [diagnostic]:
                return dict(record, status="unexpected-termination"), None
            record["termination"] = {"solver_time": float(time), "reason": reason}
        elif code:
            return dict(record, status="exit"), None
        if not out.exists() or not out.stat().st_size:
            return dict(record, status="nooutput"), None
        try:
            rows = golden.load_rows(out.read_text(encoding="latin-1"))
        except ValueError:
            return dict(record, status="malformed"), None
        if not rows or not all(len(row) == len(rows[0]) for row in rows):
            return dict(record, status="malformed"), None
        first_invalid = next(((i, j, str(x)) for i, row in enumerate(rows)
                              for j, x in enumerate(row) if not math.isfinite(x)), None)
        if first_invalid is not None:
            return dict(record, status="nonfinite", first_invalid=first_invalid), rows
        return dict(record, status="partial" if expected_stop else "ok", rows=len(rows), columns=len(rows[0]),
                    numeric_sha256=golden.digest(rows)), rows


def compare(key, a, b, tol):
    ra, va = a
    rb, vb = b
    if key == "canonical/gb_wnet" and va and vb:
        # GILL's initial auxiliary values can contain uninitialized memory.
        # Only the five initial auxiliaries can differ under this explanation.
        # Stock can emit negative zero from this uninitialized memory. Python
        # compares it equal to positive zero, while the recorded digest retains
        # its sign. Keep the exception confined to those five initial cells.
        aux_a, aux_b = va[0][4:], vb[0][4:]
        auxiliaries_differ = aux_a != aux_b or any(
            x == y == 0 and math.copysign(1, x) != math.copysign(1, y)
            for x, y in zip(aux_a, aux_b)
        )
        if (len(va[0]) == len(vb[0]) == 9 and auxiliaries_differ
                and golden.digest([va[0][:4]]) == golden.digest([vb[0][:4]])
                and golden.digest(va[1:]) == golden.digest(vb[1:])
                and all(math.isfinite(x) for x in va[0][:4])
                and all(math.isfinite(x) for row in va[1:] for x in row)):
            return {"result": "initial-Gillespie-auxiliaries"}
    if ra["status"] not in ("ok", "partial") or rb["status"] not in ("ok", "partial"):
        return {"result": f"{ra['status']}/{rb['status']}"}
    if (ra["rows"], ra["columns"]) != (rb["rows"], rb["columns"]):
        return {"result": "different-shape"}
    if ra["numeric_sha256"] == rb["numeric_sha256"]:
        return {"result": "identical-values"}
    diff = golden.compare(va, vb, tol)
    return {"result": "different", "detail": diff} if diff else {"result": "within-tolerance"}


def verify(report, only):
    baseline = json.loads((golden.GOLDEN / "index.json").read_text())
    if not only and report["models"].keys() != baseline.keys():
        raise SystemExit("fixture list differs from the original golden index")
    failures = []
    for key, model in report["models"].items():
        reference = baseline[key]
        for pair, comparison in model["comparisons"].items():
            allowed = {"identical-values"} if reference["status"] == "ok" else {"nooutput/nooutput"}
            if "stock842" in pair:
                if key in DELAY_DIFFERENCES:
                    allowed = {"different"}
                if key in DELAY_ROUNDOFF:
                    allowed = {"identical-values", "within-tolerance"}
            if key == "canonical/gb_wnet":
                allowed.add("initial-Gillespie-auxiliaries")
            if key in golden.REFERENCE_NONDETERMINISTIC and "stock80" in pair:
                allowed.update(("different", "within-tolerance"))
            if comparison["result"] not in allowed:
                failures.append(f"{key} {pair}: {comparison}")
        if key == "canonical/gb_wnet" and not model["runs"]["embedded"].get("zero_initial_event"):
            failures.append(f"{key}: embedded initial event record must be all zero")
        if os.name == "nt" and reference["status"] == "ok":
            if model["runs"]["embedded"].get("numeric_sha256") != reference["sha256"]:
                failures.append(f"{key}: embedded Windows output differs from the historical golden")
    if failures:
        raise SystemExit("\n".join(failures))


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
              "embedded_compatibility": ["-with", "CVODEOLD=1"],
              "command": ["<exe>", "<model>", "-silent", "-outfile", "qualification.dat"],
              "binary_sha256": {e: sha(p) for e, p in executables.items()}, "models": {}}
    counts = {}
    for family, model in golden.models():
        key = f"{family}/{model.stem}"
        if args.only and key != args.only:
            continue
        data = {e: capture(exe, model, args.out / "raw" / key / e,
                           EMBEDDED_STOPS.get(key) if e == "embedded" else None,
                           historical_cvode=e == "embedded")
                for e, exe in executables.items()}
        if key == "canonical/gb_wnet":
            record, rows = data["embedded"]
            record["zero_initial_event"] = bool(rows and rows[0] == [0, 0, 1000, 2000, 0, 0, 0, 0, 0])
        outcomes = {}
        for a, b in itertools.combinations(engines, 2):
            name = f"{a}..{b}"
            outcomes[name] = compare(key, data[a], data[b], tol)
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
    verify(report, args.only)


if __name__ == "__main__":
    main()

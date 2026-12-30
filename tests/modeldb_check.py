"""Run the XPPAUT models published on ModelDB through XPP Lab and through
unmodified XPPAUT 8.0, and compare.

The models come from tools/fetch_modeldb.py (build-modeldb/models/<id>/,
listed in tests/modeldb/manifest.json). Every model file is run in batch mode
(-silent -outfile) by each executable, each in its own copy of the model's
download, and classified:

    identical     both ran and wrote the same numbers
    fixed         they differ only because XPP Lab fixes an upstream bug
                  (docs/upstream-issues.md), checked by rerunning XPPAUT
                  without the bug's trigger where that can be done
    historical    CVODE replays match exactly in both tolerance conventions
    partial       the same failed prefix was verified, never a full solution
    capacity-refused  invalid storage, verified separately at a legal capacity
    differs       both ran, the numbers differ
    ours-fails    XPPAUT ran it, XPP Lab did not
    ref-fails     XPP Lab ran it, XPPAUT did not
    both-fail     neither wrote output (the log says why)
    too-slow      both were still running after --timeout seconds

    python -I tests/modeldb_check.py --exe build/cli/xppaut-headless.exe \\
        --reference ../refbuild/xppaut-ref.exe [--only 45513] [--jobs 8]

Results go to build-modeldb/results.json. The model files are untrusted:
nothing in them is executed, and a copy that holds a program or library is
not run (XPPAUT would load or start it from the current directory).
"""
import argparse
import glob
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(ROOT / "tools"))
import golden  # noqa: E402
from fetch_modeldb import (BINARY_MAGIC, CACHE, MANIFEST,  # noqa: E402
                           RUNNABLE)

TIMEOUT = 600
RESULTS = CACHE.parent / "results.json"
OUTPUT_OPTION = re.compile(r"^\s*@.*?\boutput\s*=\s*([^\s,]+)", re.I | re.M)
DONE = re.compile(r"^\s*#?done", re.I | re.M)
# An init statement naming a variable of 10 or more characters.
LONG_INIT = re.compile(r"^\s*(i|init|initial)\s[^\n]*?\b[A-Za-z_]\w{9,}\s*=",
                       re.I | re.M)
CLASSES = ["identical", "fixed", "differs", "ours-fails", "ref-fails",
           "both-fail", "too-slow", "historical", "partial", "capacity-refused"]
INCOMPLETE = re.compile(r"^Integration incomplete at t=[^\r\n]+", re.M)
CVODE = re.compile(r"^CVODE (corrected|historical) tolerances: "
                   r"relative=(\S+) absolute=(\S+) \(CVODEOLD=([01])\)", re.M)


def unsafe_files(folder):
    """Programs and libraries in a model folder (there should be none)."""
    bad = []
    for p in folder.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() in RUNNABLE:
            bad.append(p)
            continue
        with open(p, "rb") as f:
            if f.read(4).startswith(BINARY_MAGIC):
                bad.append(p)
    return bad


def find_output(work, name):
    """The output files written for -outfile/output=name: name itself, or
    name.0, name.1, ... from a range run (@ range=1)."""
    if (work / name).is_file() and (work / name).stat().st_size:
        return [work / name]
    parts = [p for p in work.glob(glob.escape(name) + ".*")
             if p.suffix[1:].isdigit()]
    return sorted(parts, key=lambda p: int(p.suffix[1:]))


def read_output(paths):
    text = "".join(p.read_text(encoding="latin-1") for p in paths)
    try:
        rows = golden.load_rows(text)
    except ValueError:
        # Windows UCRT emits -nan(ind) for an indeterminate result. Keep
        # the exact text digest. Inspect the shape without counting it as
        # numeric output or declaring a nonfinite row a valid trajectory.
        info = {"status": "ok", "nonnumeric": True,
                "sha256": hashlib.sha256(text.encode("latin-1")).hexdigest()}
        if "(ind)" in text:
            try:
                invalid = golden.load_rows(re.sub(r"(?i)\bnan\(ind\)", "nan", text))
            except ValueError:
                return info, None
            if len(invalid) == 1 and invalid[0] and any(math.isnan(x) for x in invalid[0]):
                info.update(rows=1, cols=len(invalid[0]), finite=False,
                            first_time=invalid[0][0] if math.isfinite(invalid[0][0]) else None)
        return info, None
    cols = len(rows[0]) if rows else 0
    return {"status": "ok", "rows": len(rows), "cols": cols,
            "finite": bool(cols) and all(len(row) == cols and all(map(math.isfinite, row))
                                         for row in rows),
            "first_time": rows[0][0] if rows and math.isfinite(rows[0][0]) else None,
            "last_time": rows[-1][0] if rows and math.isfinite(rows[-1][0]) else None,
            "sha256": golden.digest(rows)}, rows


def run_xpp(exe, work, model, out, timeout, *, historical=False):
    """golden.run_model() for a model that may sit in a folder below the
    working directory, with this check's time limit."""
    env = dict(os.environ, HOME=str(work))  # keep ~/.xpprc out of the run
    try:
        proc = subprocess.run(
            [str(exe), Path(os.path.relpath(model, work)).as_posix(),
             "-silent", "-outfile", out] + (["-with", "CVODEOLD=1"] if historical else []),
            cwd=work, env=env, capture_output=True, timeout=timeout,
            stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}, None
    log = (proc.stdout + proc.stderr).decode("latin-1")
    if proc.returncode != 0:
        failure = {"status": "exit", "code": proc.returncode, "log": log[-400:]}
        stop = INCOMPLETE.search(log)
        if proc.returncode == 3 and stop:
            failure["termination"] = stop.group()
            failure["log"] = stop.group()
            if (work / out).is_file() and (work / out).stat().st_size:
                prefix, rows = read_output([work / out])
                failure["prefix"] = prefix
                if match := CVODE.search(log):
                    failure["cvode"] = match.group()
                return failure, rows
        return failure, None
    if not (work / out).is_file() or not (work / out).stat().st_size:
        return {"status": "nooutput", "log": log[-400:]}, None
    info, rows = read_output([work / out])
    if match := CVODE.search(log):
        info["cvode"] = match.group()
    return info, rows


def run(exe, source, run_in, model, tmp, timeout, edit=None, *, historical=False):
    """Run one model in a fresh copy of its folder; return (info, rows).
    edit(text) -> text changes the copy of the model file first."""
    top = Path(tempfile.mkdtemp(dir=tmp))
    try:
        # The whole download: some models write to ../output or similar.
        shutil.copytree(source, top, dirs_exist_ok=True)
        if unsafe_files(top):
            return {"status": "unsafe"}, None
        work, target = top / run_in, top / model
        if edit:
            text = target.read_bytes().decode("latin-1")
            target.write_bytes(edit(text).encode("latin-1"))
        out = target.stem + ".golden.dat"
        info, rows = run_xpp(exe, work, target, out, timeout, historical=historical)
        if info["status"] == "nooutput":
            # A range run writes out.0, out.1, ...; an "@ output=file" line
            # in the model overrides -outfile.
            text = target.read_text(encoding="latin-1")
            names = OUTPUT_OPTION.findall(text)  # quotes stay in the name
            for name in [out] + names + [s.strip("'\"") for s in names]:
                files = find_output(work, name)
                if files:
                    info, rows = read_output(files)
                    info["output"] = files[0].name + (
                        f" (+{len(files) - 1})" if len(files) > 1 else "")
                    break
        return info, rows
    finally:
        shutil.rmtree(top, ignore_errors=True)


def first_line(log):
    """The most telling line of an XPPAUT log, for the report."""
    lines = [s.strip() for s in (log or "").splitlines() if s.strip()]
    for s in reversed(lines):
        if re.search(r"error|cannot|can't|unable|illegal|unknown|not |"
                     r"too many|bad|fail|duplicate|problem", s, re.I):
            return s[:160]
    return lines[-1][:160] if lines else ""


def same(a, b):
    return a["status"] == b["status"] == "ok" and a["sha256"] == b["sha256"]


def explain(text, ours, ref, args, source, m, tmp):
    """Check whether a known, fixed upstream bug explains the difference."""
    reasons = []
    if not DONE.search(text):
        # Unmodified XPPAUT parses the last line twice when there is no
        # "done" (form_ode.c read_a_line). Give it one and run it again.
        r2, _ = run(args.reference, source, m["run_in"], m["name"], tmp,
                    args.timeout, edit=lambda t: t.rstrip("\r\n") + "\ndone\n")
        if same(ours, r2):
            return "fixed", "no `done` line: XPPAUT parses the last line twice"
        reasons.append("no `done` line (adding one does not make them agree)")
    export = re.search(r"^\s*export\s*\{", text, re.I | re.M)
    if re.search(r"\bint\s*\[", text) or export:
        # Unmodified XPPAUT reads int[mu] from an unterminated buffer, and
        # export outputs from uninitialised memory when the library is
        # missing: its results vary from run to run.
        for _ in range(5):
            r2, _ = run(args.reference, source, m["run_in"], m["name"], tmp,
                        args.timeout)
            if same(ours, r2):
                return "fixed", (
                    "export without its library: XPPAUT copies uninitialised "
                    "memory into the exported variables" if export else
                    "int[mu]: XPPAUT reads mu from an unterminated buffer "
                    "and varies run to run")
        reasons.append("uses export" if export else "uses int[mu]")
    if ours["status"] != "ok":
        return None, "; ".join(reasons)
    if re.search(r"\bdel(mmult|sparse)\b", text, re.I):
        return "fixed", "delmmult/delsparse: XPPAUT uses the delayed value " \
                        "of the next variable"
    if export and ref["status"] == "exit":
        return "fixed", "export: XPPAUT overflows the heap and crashes"
    if LONG_INIT.search(text):
        return "fixed", "init with a 10-character name: XPPAUT overruns " \
                        "name[10] in compile_em(), then crashes or drops the " \
                        "rest of the line"
    opts = options(text)
    try:
        small_dt = abs(float(opts.get("dt", ".05"))) < abs(float(opts["dtmin"]))
    except (KeyError, ValueError):
        small_dt = False
    if (opts.get("meth", opts.get("method", "")).lower().startswith("cv")
            and small_dt and ref["status"] == "exit"):
        return "fixed", "CVODE with dt below dtmin: XPPAUT frees CVODE " \
                        "memory it never allocated and crashes"
    return None, "; ".join(reasons)


def options(text):
    """The model's @ options, lower-case names; the last setting wins."""
    opts = {}
    for line in re.findall(r"^\s*@(.*)$", text, re.M):
        for name, value in re.findall(r"(\w+)\s*=\s*([^\s,]+)", line):
            opts[name.lower()] = value
    return opts


def swap_cvode(text):
    """Exchange the two public settings in a private stock copy, nothing else.

    XPPAUT defaults both to 0.001. Its TOL prefix does not include RTOL.
    Accept repeated declarations only if they agree. Never read a rounded
    value out of the CLI log and feed that to the reference.
    """
    lines = re.compile(r"^[ \t]*@[^\r\n]*", re.M)
    settings = re.compile(r"(?<!\w)(a?tol(?:er)?[ \t]*=[ \t]*)([^,\s]+)", re.I)
    values = {}
    for line in lines.finditer(text):
        for m in settings.finditer(line.group()):
            key = m[1][0].lower()
            if values.setdefault(key, m[2]) != m[2]:
                return None
    if not values:
        return None
    relative, absolute = values.get("t", "0.001"), values.get("a", "0.001")
    try:
        if not all(math.isfinite(float(x)) and float(x) > 0 for x in (relative, absolute)):
            return None
    except ValueError:
        return None
    if float(relative) == float(absolute):
        return None

    def exchange(m):
        if m[1][0].lower() == "t":
            return m[1] + absolute + ("" if "a" in values else ",atol=" + relative)
        return m[1] + relative + ("" if "t" in values else ",tol=" + absolute)

    return lines.sub(lambda line: settings.sub(exchange, line.group()), text)


def verify_controls(result, target, replay):
    """Keep the original outcome and require an independent, exact control.

    replay() runs a fresh numerical copy. No rerun changes the manifest,
    the distributed model or the original output digest.
    """
    a, b = result["ours"], result["ref"]
    key = result["id"]
    if b["status"] != "ok" or result.get("ours_varies"):
        return
    if key == 152113 and a["status"] == "exit" and a.get("code") in (255, 0xffffffff):
        reason = "MAXSTOR must be a positive integer in the C int range"
        if reason not in a.get("why", ""):
            return
        # The published file requests 10^16 rows. Stock atoi consumes
        # just '10' and grows storage. Do not silently clamp the request.
        original = target.read_bytes()
        if hashlib.sha256(original).hexdigest() != (
                "98aa16497bc9095a35d836e5e702502767f6126d294ffbd10e507a8f150d6b44"):
            return
        if not (b.get("finite") and b["rows"] == 260001 and b["cols"] == 19
                and b["first_time"] == 0 and b["last_time"] == 13):
            return
        edited = original.replace(b"maxstore=10e15", b"maxstore=260002")
        if hashlib.sha256(edited).hexdigest() != (
                "84fb00702ecf542c47ca494b1294c6c48b4029ac7ada2279d18340afdd49212f"):
            return
        result["bounded_ours"] = replay("ours", edited)
        result["bounded_ref"] = replay("ref", edited)
        if all(same(result[k], b) for k in ("bounded_ours", "bounded_ref")):
            result["class"] = "capacity-refused"
            result["note"] = "10e15 rejected. Both 260002-row capacity copies match stock exactly."
        return

    prefix = a.get("prefix")
    if prefix is not None:
        if a.get("code") != 3 or not a.get("termination"):
            return
        if key in (267047, 267157):
            # The only row contains undefined currents. Matching invalid
            # output is evidence of a shared stop, never a valid solution.
            if (a["termination"] == "Integration incomplete at t=0.01: V_E is NaN"
                    and b.get("rows") == 1 and b["cols"] == 47 and b["first_time"] == 0
                    and not b["finite"] and same(prefix, b)):
                result["class"] = "partial"
                result["note"] = "Shared nonfinite initial row. No numerical solution."
            return
        if (key != 118014 or a["termination"] != "Integration incomplete at t=2.44: VDOT out of bounds"
                or b.get("rows") != 244 or b["cols"] != 10 or b["last_time"] != 2.4300001):
            return

    trace = prefix or a
    if not (trace.get("finite") and b.get("finite") and trace.get("rows") == b.get("rows")
            and trace["cols"] == b["cols"] and trace["last_time"] == b["last_time"]):
        return
    current = CVODE.fullmatch(a.get("cvode", ""))
    if not current or current[1] != "corrected" or current[4] != "0":
        return
    text = target.read_bytes().decode("latin-1")
    if prefix is None:
        # A match between two truncated runs proves nothing about the
        # requested interval. Check the last reported time as well.
        try:
            end = float(options(text)["total"])
        except (KeyError, ValueError):
            return
        if not math.isfinite(end) or trace["first_time"] != 0 or trace["last_time"] != end:
            return
    swapped = swap_cvode(text)
    if swapped is None:
        return
    old = result["historical"] = replay("ours", historical=True)
    stock = result["stock_swapped"] = replay("ref", swapped.encode("latin-1"))
    legacy = CVODE.fullmatch(old.get("cvode", ""))
    if not (legacy and legacy[1] == "historical" and legacy[4] == "1"
            and (legacy[2], legacy[3]) == (current[3], current[2])
            and old.get("termination") == a.get("termination") and old["status"] == a["status"]
            and same(old.get("prefix", old), b) and same(stock, trace)):
        return
    result["class"] = "partial" if prefix else "historical"
    result["note"] = "Exact in both CVODE tolerance conventions."
    if prefix:
        result["note"] += " Matched only up to the bound stop."


def check_one(job, args, tmp):
    entry, m = job
    source = args.cache / str(entry["id"])
    model = source / m["name"]
    text = model.read_text(encoding="latin-1")
    t0 = time.time()
    a, ra = run(args.exe, source, m["run_in"], m["name"], tmp, args.timeout)
    b, rb = run(args.reference, source, m["run_in"], m["name"], tmp,
                args.timeout)
    res = {"id": entry["id"], "model": m["name"], "ours": a, "ref": b}
    for side in (a, b):
        side["why"] = first_line(side.pop("log", ""))
        if not side["why"]:
            del side["why"]
    if same(a, b):
        res["class"] = "identical"
    elif a["status"] == "ok" and b["status"] == "ok":
        res["class"] = "differs"
        res["detail"] = (golden.compare(rb, ra, 0.0) if ra and rb else
                         "outputs differ (not all numbers)")
        # Is either side different from one run to the next?
        del ra, rb
        a2 = run(args.exe, source, m["run_in"], m["name"], tmp, args.timeout)[0]
        if not same(a, a2):
            res["ours_varies"] = True
    elif a["status"] == "ok":
        res["class"] = "ref-fails"
    elif b["status"] == "ok":
        res["class"] = "ours-fails"
    elif a["status"] == b["status"] == "timeout":
        res["class"] = "too-slow"
    else:
        res["class"] = "both-fail"
        if a["status"] != b["status"]:
            res["detail"] = f"ours: {a['status']}, reference: {b['status']}"
    if res["class"] in ("differs", "ours-fails"):
        def replay(side, data=None, *, historical=False):
            exe = args.exe if side == "ours" else args.reference
            edit = None if data is None else lambda _: data.decode("latin-1")
            info = run(exe, source, m["run_in"], m["name"], tmp, args.timeout,
                       edit=edit, historical=historical)[0]
            info.pop("log", None)
            return info

        verify_controls(res, model, replay)

    # A failed control must stay a failure, even in a model containing
    # another construct the old comparator recognizes as an upstream bug.
    if (res["class"] in ("differs", "ref-fails", "ours-fails")
            and not res.get("ours_varies") and "historical" not in res
            and "bounded_ours" not in res and "prefix" not in a):
        cls, why = explain(text, a, b, args, source, m, tmp)
        if cls:
            res["class"], res["fixed"] = cls, why
        elif why:
            res["note"] = why
    res["seconds"] = round(time.time() - t0, 1)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", type=Path, required=True,
                    help="XPP Lab's build/cli/xppaut-headless")
    ap.add_argument("--reference", type=Path, required=True,
                    help="unmodified XPPAUT 8.0")
    ap.add_argument("--cache", type=Path, default=CACHE)
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--only", action="append",
                    help="model id, or text in the model's path (repeatable)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--timeout", type=int, default=TIMEOUT)
    ap.add_argument("--results", type=Path, default=RESULTS)
    args = ap.parse_args()
    for name in ("exe", "reference"):
        p = getattr(args, name).resolve()
        if not p.exists() and p.with_suffix(".exe").exists():
            p = p.with_suffix(".exe")
        setattr(args, name, p)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    jobs = [(e, m) for e in manifest["models"] for m in e["models"]
            if not args.only or any(o == str(e["id"]) or o in m["name"]
                                    for o in args.only)]
    no_files = [e for e in manifest["models"] if not e["models"]]
    missing = [e["id"] for e, _ in jobs
               if not (args.cache / str(e["id"])).is_dir()]
    if missing:
        sys.exit(f"not fetched: {sorted(set(missing))}; "
                 f"run python -I tools/fetch_modeldb.py")

    results = []
    with tempfile.TemporaryDirectory(prefix="xpps-modeldb-") as tmp, \
            ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(check_one, j, args, tmp) for j in jobs]
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            extra = res.get("fixed") or res.get("detail") or res.get("note") \
                or res["ours"].get("why") or ""
            print(f"{res['class']:10s} {res['id']:>7} {res['model']}  "
                  f"{extra}", flush=True)
    results.sort(key=lambda r: (r["id"], r["model"]))

    counts = {c: sum(r["class"] == c for r in results) for c in CLASSES}
    summary = {"models": len(results), "entries": len(manifest["models"]),
               "entries_without_model_files": [e["id"] for e in no_files],
               "counts": counts}
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(json.dumps({"summary": summary,
                                        "results": results}, indent=1) + "\n")
    print("summary:", json.dumps(counts))
    print(f"{len(no_files)} ModelDB entries have no model files (web links)")
    bad = counts["differs"] + counts["ours-fails"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

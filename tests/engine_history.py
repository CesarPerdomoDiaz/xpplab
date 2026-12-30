r"""Opt-in ABI check using the current clients and eleven local historical engines.

Run from a full checkout with CMake, Git, a C
compiler and the Python client's dependencies installed. On Windows use
MinGW-w64 and Ninja on PATH. The historical C99 complex arithmetic is
incompatible with MSVC. Build the current
engine_compat target first, then for example run

    python tests/engine_history.py --loader build/tests/engine_compat \
        --output build/engine-history.json --jobs 2

The script uses local Git objects and the current checkout's Python client.
Each pinned source archive and CMake tree lives temporarily under build/.
Old build systems cannot quote a checkout path containing spaces. In that
case use a private directory under the system temporary folder instead.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import warnings
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
# The second API 28 revision is the immediate child of the first. It
# introduced DDEHIST on a separate line of development. The last column
# describes the capability in each pinned revision.
PINS = (
    (28, "246611002f7554ac94b58e4cf20a724a2aea0d2f", False),
    (28, "79f8e2a1ec893d6340050a46f080a06d5efaac38", True),
    (29, "ad6a69b7ac518aab5a6e14b3a7a4e014d42baf42", False),
    (30, "f04fbdb1a428dea330bab672e78c3dfc64175ed5", False),
    (31, "fb3e665f532d18ca98d3491e51a2dec3ef232975", True),
    (32, "8f41a68333c2f7021b7dca1f998cc849683a816e", True),
    (33, "281eedfd50a2d5c3e2fee0f0d0af3dbd4c09dabb", True),
    (34, "46dc0ac6b3fca8a3471247ef13bf6160f858506a", True),
    (35, "c81b769cfe89510637d05f2808d0f68ff739a01a", True),
    (36, "a81d4b99c8fa0054bea8eb0861e430d84f7e7b41", True),
    (37, "bc79636890da122d83b34183106776c1c0b9988b", True),
)

LINE = "par k=2\nx'=k\ny'=x\ninit x=1,y=0\n@ dt=.125,total=1,nout=2,meth=rungekutta\ndone\n"
DELAY = "x'=1\naux history=delay(x,.5)\n@ delay=1,total=1,dt=.05\ndone\n"


def case_name(api, history):
    return f"api-{api}-{'with' if history else 'without'}-ddehist"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def python_probe():
    """Run in a fresh interpreter, so even a native crash fails just one check."""
    sys.path.insert(0, str(ROOT / "python/src"))
    import xpplab as xs
    from xpplab import _engine

    if Path(xs.__file__).resolve().parent != ROOT / "python/src/xpplab":
        raise RuntimeError("The Python client must come from this checkout")

    def trace(run):
        return dict(t=run.t.tolist(), x=run["X"].tolist(), y=run["Y"].tolist())

    with xs.Model.from_text(LINE) as model:
        first = model.run()
        joined = model.continue_run(first, 1)
        result = dict(api=model._engine.api_version, library_sha256=digest(model._engine._path),
                      initial=trace(first), continued=trace(joined),
                      restored=[model.get_option("T0"), model.get_option("TOTAL"),
                                model.get("X"), model.get("Y")])

    # Prior engines loaded maps but drew F_i = 0. Keep map simulation
    # available while refusing the obsolete contours through this client.
    with xs.Model.from_text("x(t+1)=.5*x+1\ny(t+1)=.25*y-.75\n"
                            "@ meth=discrete,dt=1,total=1\ndone\n") as model:
        try:
            model.nullclines("x", "y", (-3, 3), (-4, 4))
        except ValueError as exc:
            if "map displacement contours require engine API 38" not in str(exc):
                raise
            result["map_contours"] = "refused"
        result["map_first_step"] = trace(model.run())

    with xs.Model.from_text(DELAY) as model:
        try:
            result["ddehist"] = model.get_option("DDEHIST")
        except xs.EngineError as error:
            if error.code != _engine.ERR_NAME:
                raise
            result["ddehist"] = None

        first = model.run()
        result["delay_start"] = [len(first), first.t[-1], first["X"][-1]]
        # X'=1 is independent of the delayed auxiliary. Continuing X can
        # succeed on old engines even though the prehistory is restarted.
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                joined = model.continue_run(first, 1)
            except ValueError as error:
                if "complete history interval" not in str(error):
                    raise
                result["delay_end"] = None
            else:
                result["delay_end"] = [len(joined), joined.t[-1], joined["X"][-1]]
        refused = result["delay_end"] is None
        result["delay_continuation"] = "refused" if refused else "restarted"
        result["restarted_history_at_1_25"] = None if refused else joined["HISTORY"][25]
        full = model.run(total=2)
        result["uninterrupted"] = dict(samples=len(full), t=full.t[25], history=full["HISTORY"][25],
                                       final_x=full["X"][-1])
        result["legacy_warnings"] = [w.category is RuntimeWarning and
                                     "older engine" in str(w.message) for w in seen]
    print(json.dumps(result, allow_nan=False))


def expected(api, history, sha256):
    # Every sample of x=1+2t, y=t+t² is exactly representable even in
    # XPPAUT's binary32 output. Check both sides of the continuation seam.
    def trace(n):
        t = [i / 4 for i in range(n)]
        return dict(t=t, x=[1 + 2*s for s in t], y=[s + s*s for s in t])

    return dict(api=api, library_sha256=sha256, initial=trace(5), continued=trace(9),
                restored=[0, 1, 1, 0], ddehist=0 if history else None,
                map_contours="refused", map_first_step=dict(t=[0, 1], x=[0, 1], y=[0, -.75]),
                delay_start=[21, 1, 1], delay_end=None if history else [41, 2, 2],
                delay_continuation="refused" if history else "restarted",
                restarted_history_at_1_25=None if history else 0,
                uninterrupted=dict(samples=41, t=1.25, history=.75, final_x=2),
                legacy_warnings=[] if history else [True])


def git(*args):
    # Explicitly disallow lazy object downloads in partial clones.
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    return subprocess.check_output(["git", "-c", "protocol.allow=never", *args],
                                   cwd=ROOT, env=env, stderr=subprocess.PIPE).strip()


def build(work, revision, jobs):
    archive, src, out = work / "engine.zip", work / "source", work / "out"
    git("archive", "--format=zip", "--output", archive, revision, "--",
        "CMakeLists.txt", "LICENSE", "engine", "packaging")
    with zipfile.ZipFile(archive) as snapshot:
        snapshot.extractall(src)
    # A new temporary build tree does not inherit the loader's generator.
    # Default to the project's Windows toolchain without overriding user choices.
    generator = ["-G", "Ninja"] if sys.platform == "win32" and not os.getenv("CMAKE_GENERATOR") else []
    subprocess.run(["cmake", *generator, "-S", src, "-B", out, "-DCMAKE_BUILD_TYPE=Release",
                    "-DXPPS_BUILD_CLI=OFF", "-DXPPS_BUILD_APP=OFF",
                    "-DXPPS_BUILD_TESTS=OFF", "-DXPPS_FETCH_SDL3=OFF"],
                   check=True, capture_output=True)
    subprocess.run(["cmake", "--build", out, "--target", "xppe", "--config", "Release",
                    "--parallel", str(jobs)], check=True, capture_output=True)
    filename = {"win32": "libxppe.dll", "darwin": "libxppe.dylib"}.get(sys.platform, "libxppe.so")
    library, = (out / "engine").rglob(filename)
    return library


def check_clients(row, library, loader, work):
    """Require affirmative evidence from both clients, even on a zero exit."""
    api = row["api"]
    env = dict(os.environ, XPPLAB_ENGINE=str(library), TMPDIR=str(work), TEMP=str(work),
               TMP=str(work), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    row["library_sha256"] = digest(library)
    native = subprocess.run([loader, library, str(api)], cwd=work, env=env,
                            capture_output=True, timeout=120)
    row["loader"] = "passed" if (
        native.returncode == 0 and native.stdout.strip() == f"Loaded native engine ABI {api}".encode()
    ) else "failed"
    code = "import runpy, sys; runpy.run_path(sys.argv[1])['python_probe']()"
    client = subprocess.run([sys.executable, "-I", "-B", "-c", code, Path(__file__).resolve()],
                            cwd=work, env=env, capture_output=True, timeout=120)
    row["python"] = "failed"
    if client.returncode == 0:
        actual = json.loads(client.stdout)
        goal = expected(api, row["has_ddehist"], row["library_sha256"])
        if actual == goal:
            row.update(python="passed", observations=actual)
        else:
            row["mismatches"] = [key for key, value in goal.items()
                                 if not isinstance(actual, dict) or key not in actual or actual[key] != value]
    if native.returncode or client.returncode:
        row.update(loader_exit=native.returncode, python_exit=client.returncode)


def build_parent():
    if not any(c.isspace() for c in str(BUILD)):
        return BUILD
    parent = Path(tempfile.gettempdir()).resolve()
    if any(c.isspace() for c in str(parent)):
        raise ValueError("set TMPDIR to a directory without spaces for historical builds")
    return parent


def check_revision(api, revision, history, loader, jobs):
    row = dict(case=case_name(api, history), api=api, revision=revision, has_ddehist=history,
               loader="not_run", python="not_run", status="failed")
    started = time.monotonic()
    stage = "build"
    try:
        with tempfile.TemporaryDirectory(dir=build_parent(), prefix=f"abi-{api}-") as folder:
            work = Path(folder)
            library = build(work, revision, jobs)
            stage = "clients"
            check_clients(row, library, loader, work)
            stage = "cleanup"
        if row["loader"] == row["python"] == "passed":
            row["status"] = "passed"
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        # Child output can include machine paths, compiler details and logins.
        row.update(stage=stage, error=type(error).__name__)
        if isinstance(error, subprocess.CalledProcessError):
            if "archive" in error.cmd:
                row["stage"] = "archive"
            elif "-S" in error.cmd:
                row["stage"] = "configure"
            row["exit"] = error.returncode
    row["seconds"] = round(time.monotonic() - started, 3)
    return row


def write_report(output, report):
    output.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n"
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        tmp.write(data.encode())
    os.replace(tmp.name, output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--loader", required=True, type=Path, help="Current engine_compat executable")
    parser.add_argument("--output", required=True, type=Path, help="Write the JSON report here")
    parser.add_argument("--jobs", type=int, default=2, help="Parallel build jobs per revision (default 2)")
    args = parser.parse_args(argv)
    loader, output = args.loader.resolve(), args.output.absolute()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if output.resolve() in (loader, Path(__file__).resolve()):
        parser.error("Choose a separate output file")
    report = dict(format="xpplab.engine-history/1", status="incomplete", jobs=args.jobs, results=[])
    try:
        cases = [case_name(api, history) for api, _, history in PINS]
        if ([p[0] for p in PINS] != [28, *range(28, 38)]
                or len(set(cases)) != len(PINS) or len({p[1] for p in PINS}) != len(PINS)):
            raise ValueError("the required API 28 through 37 pins are incomplete")
        if not loader.is_file() or not os.access(loader, os.X_OK):
            raise ValueError("build the current engine_compat executable and pass it with --loader")
        build_parent()
        if BUILD.resolve() != BUILD:
            raise ValueError("use a local ignored build directory for the historical sources")
        report.update(loader_sha256=digest(loader), script_sha256=digest(Path(__file__)),
                      client_revision=git("rev-parse", "HEAD").decode("ascii"))
        git("check-ignore", "-q", "build/engine-history")
        for _, revision, _ in PINS:
            git("cat-file", "-e", revision + "^{commit}")
        BUILD.mkdir(exist_ok=True)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        message = (str(error) if isinstance(error, ValueError) else
                   "check the loader and local Git history (full checkout, fetch-depth 0)")
        report.update(status="failed", error=message)
        write_report(output, report)
        print(message, file=sys.stderr)
        return 1

    write_report(output, report)
    for api, revision, history in PINS:
        print(f"Building {case_name(api, history)} from {revision[:12]}", file=sys.stderr, flush=True)
        row = check_revision(api, revision, history, loader, args.jobs)
        report["results"].append(row)
        write_report(output, report)
        print(f"{row['case']} {row['status']} in {row['seconds']} s "
              f"(C {row['loader']}, Python {row['python']})", file=sys.stderr, flush=True)

    passed = [r["case"] for r in report["results"] if r["status"] == "passed"]
    ok = passed == cases
    report.update(status="passed" if ok else "failed", passed=len(passed))
    write_report(output, report)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

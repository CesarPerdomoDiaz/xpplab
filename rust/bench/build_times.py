"""Time clean and incremental Rust/C release CLI builds from a Git source snapshot."""
import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile
import time
import zipfile


def version(*argv):
    return subprocess.check_output(argv, text=True).splitlines()[0]


def measure(argv, cwd, env, log):
    with log.open("ab") as out:
        start = time.perf_counter()
        try:
            subprocess.run(argv, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, timeout=900)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"build failed; see {log}") from exc
        return time.perf_counter() - start


def check_trajectory(engine, exe, source, work):
    model = source / "rust/fixtures/decay.ode"
    env = dict(os.environ, HOME=str(work), USERPROFILE=str(work), LC_ALL="C")
    if engine == "rust":
        args = [exe, "run", model, "--dt", "0.0078125", "--steps", "128"]
        run = subprocess.run(args, cwd=work, env=env, capture_output=True, check=True,
                             text=True, timeout=30)
        rows = list(csv.reader(io.StringIO(run.stdout)))[1:]
    else:
        subprocess.run([exe, model, "-silent", "-outfile", "decay.dat"], cwd=work,
                       env=env, capture_output=True, check=True, timeout=30)
        rows = [line.split() for line in (work / "decay.dat").read_text().splitlines() if line.strip()]
    if len(rows) != 129:
        raise ValueError(f"{engine} returned {len(rows)} samples")
    # C's batch program writes %.8g from its binary32 trajectory; Rust writes binary64.
    for i, row in enumerate(rows):
        t, x = map(float, row)
        if not (abs(t - i / 128) < 1e-8 and abs(x - 2 * math.exp(-0.5 * t)) < 2e-7):
            raise ValueError(f"{engine} trajectory mismatch at row {i}")


def trial(engine, base, source, jobs, cc):
    base.mkdir()
    build = base / "out"
    log = base / "build.log"
    ext = ".exe" if os.name == "nt" else ""
    env = dict(os.environ)
    if engine == "rust":
        cwd = source / "rust"
        env["CARGO_TARGET_DIR"] = str(build)
        build_cmd = ["cargo", "build", "--release", "--offline", "--locked", "-j", str(jobs),
                     "-p", "xpplab-cli", "--bin", "xpplab-rs"]
        configure = 0.0
        main = cwd / "crates/cli/src/main.rs"
        exe = build / "release" / ("xpplab-rs" + ext)
    else:
        cwd = source
        configure = measure(["cmake", "-S", ".", "-B", build, "-G", "Ninja",
                             "-DCMAKE_BUILD_TYPE=Release", "-DXPPS_BUILD_APP=OFF",
                             "-DXPPS_BUILD_TESTS=OFF", f"-DCMAKE_C_COMPILER={cc}"], cwd, env, log)
        build_cmd = ["cmake", "--build", build, "--target", "xppaut-headless", "--parallel", str(jobs)]
        main = cwd / "cli/xppaut_headless.c"
        exe = build / "cli" / ("xppaut-headless" + ext)
    compile_time = measure(build_cmd, cwd, env, log)
    binary_bytes = exe.stat().st_size
    no_change = measure(build_cmd, cwd, env, log)
    original = main.read_bytes()
    try:
        main.write_bytes(original + b"\n// Build-time benchmark edits this private snapshot.\n")
        changed = measure(build_cmd, cwd, env, log)
    finally:
        main.write_bytes(original)
    check_trajectory(engine, exe, source, base)
    return dict(configure_s=configure, compile_s=compile_time, clean_s=configure + compile_time,
                noop_s=no_change, edit_s=changed, binary_bytes=binary_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--out", type=Path, required=True, help="Parent for a new unique run directory")
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if args.jobs < 1 or args.trials < 1:
        parser.error("--trials and --jobs must be positive")
    cc = shutil.which(args.cc)
    if not cc:
        parser.error(f"C compiler not on PATH: {args.cc}")
    cc = Path(cc).resolve().as_posix()
    git = ["git", "-C", str(args.repo.resolve())]
    revision = subprocess.check_output([*git, "rev-parse", "--verify", args.revision + "^{commit}"],
                                       text=True).strip()
    args.out.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="build-times-", dir=args.out.resolve()))
    source = base / "source"
    source.mkdir()
    # Archive only committed public source. Leave existing build caches and working files alone.
    archive = base / "source.zip"
    subprocess.run([*git, "archive", "--format=zip", "-o", archive, revision,
                    "CMakeLists.txt", "LICENSE", "cli", "engine", "rust", "packaging"], check=True)
    with zipfile.ZipFile(archive) as snapshot:
        snapshot.extractall(source)
    print(f"Benchmark output {base}", flush=True)
    tools = {name: version(name, "--version") for name in ["cmake", "ninja"]}
    tools["cc"] = version(cc, "--version")
    # Resolve Rust via the snapshot's pinned rust-toolchain.toml.
    for name in ["cargo", "rustc"]:
        tools[name] = subprocess.check_output([name, "--version"], cwd=source / "rust", text=True).strip()
    result = dict(revision=revision, platform=platform.platform(), tools=tools, jobs=args.jobs,
                  trials={"rust": [], "c": []})
    for i in range(args.trials):
        for engine in (["rust", "c"] if i % 2 == 0 else ["c", "rust"]):
            print(f"Trial {i + 1}/{args.trials} {engine}", flush=True)
            row = trial(engine, base / f"{i + 1}-{engine}", source, args.jobs, cc)
            result["trials"][engine].append(row)
            print(json.dumps(row), flush=True)
    summaries = {}
    for engine, rows in result["trials"].items():
        summaries[engine] = {}
        for key in rows[0]:
            values = [row[key] for row in rows]
            summaries[engine][key] = dict(median=statistics.median(values),
                                          minimum=min(values), maximum=max(values))
    result["summary"] = summaries
    (base / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()

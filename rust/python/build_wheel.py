"""Build a local-version XPP Lab wheel containing both C and Rust engines."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-isolation", action="store_true", help="use installed Python build dependencies")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory(prefix="xpplab-wheel-") as directory:
        work = Path(directory)
        target = work / "cargo"
        subprocess.run(["cargo", "build", "--release", "--locked", "--offline", "-p", "xpplab-cli",
                        "-p", "xpplab-native", "--target-dir", target], cwd=ROOT / "rust", check=True)
        stage = work / "source"
        stage.mkdir()
        # A release wheel uses the original pyproject. Only this staging copy
        # acquires the local version and the platform's Rust executable.
        for folder in ["engine", "cli", "packaging", "examples/classics", "docs/manual", "python/src"]:
            shutil.copytree(ROOT / folder, stage / folder, ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", "_bin", "_lib"))
        for filename in ["CMakeLists.txt", "LICENSE", "THIRD-PARTY-NOTICES.md", "python/README.md"]:
            shutil.copy2(ROOT / filename, stage / filename)
        cfg = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        cfg, count = re.subn(r'^version = "(\d+\.\d+\.\d+)"$', r'version = "\1+rust.5"', cfg, flags=re.M)
        if count != 1:
            raise RuntimeError("expected one base project version")
        (stage / "pyproject.toml").write_text(cfg, encoding="utf-8")
        destination = stage / "python/src/xpplab/_bin"
        destination.mkdir()
        shutil.copy2(target / "release" / ("xpplab-rs" + suffix), destination)
        library = ("xpplab_native.dll" if os.name == "nt" else
                   "libxpplab_native.dylib" if sys.platform == "darwin" else "libxpplab_native.so")
        libdir = stage / "python/src/xpplab/_lib"
        libdir.mkdir()
        shutil.copy2(target / "release" / library, libdir)
        shutil.copy2(ROOT / "THIRD-PARTY-NOTICES.md", destination)
        env = dict(os.environ, CMAKE_GENERATOR="Ninja", CMAKE_BUILD_PARALLEL_LEVEL="4")
        cmd = [sys.executable, "-m", "build", "--wheel", "--outdir", out,
               "-Ccmake.define.XPPS_BUILD_APP=OFF"]
        if args.no_isolation:
            cmd.append("--no-isolation")
        subprocess.run(cmd, cwd=stage, env=env, check=True)


if __name__ == "__main__":
    main()

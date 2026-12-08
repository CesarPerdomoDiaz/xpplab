"""Install and qualify a portable experimental Windows desktop using the selected wheel's runner."""
import argparse
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


NAME = "xpplab-rust-experimental-windows-x86_64"
RUNNER = "xpplab/_bin/xpplab-rs.exe"
NATIVE = "xpplab/_lib/xpplab_native.dll"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("build", "wheel", "out"):
        parser.add_argument("--" + opt, type=Path, required=True)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("build the portable Windows desktop on Windows")
    build = args.build.resolve(strict=True)
    wheel = args.wheel.resolve(strict=True)
    if not re.fullmatch(r"xpplab-\d+(?:\.\d+)*\+rust\.\d+-py3-none-win_amd64\.whl", wheel.name):
        parser.error("expected a win_amd64 experimental xpplab wheel")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="portable-stage-", dir=out) as tmp:
        stage = Path(tmp) / NAME
        subprocess.run(["cmake", "--install", build, "--component", "app", "--prefix", stage], check=True)
        with ZipFile(wheel) as package:
            worker = package.read(RUNNER)
            native = package.read(NATIVE)
        (stage / "xpplab-rs.exe").write_bytes(worker)
        (stage / "xpplab_native.dll").write_bytes(native)
        for required in ("xpplab.exe", "xpplab-batch.exe", "libxppe.dll", "SDL3.dll",
                         "LICENSE", "THIRD-PARTY-NOTICES.md", "examples/classics/lorenz.ode",
                         "python/xpplab/__init__.py"):
            if not (stage / required).is_file():
                raise RuntimeError(f"Missing desktop component {required}")
        if not any((stage / "licenses").glob("*")):
            raise RuntimeError("Missing third-party license texts")
        archive = Path(shutil.make_archive(str(out / NAME), "zip", tmp, NAME))
        # Test what the user unpacks, including space-containing installation paths.
        install = Path(tmp) / "Unpacked desktop"
        with ZipFile(archive) as packed:
            packed.extractall(install)
        app = install / NAME / "xpplab.exe"
        if (app.with_name("xpplab-rs.exe").read_bytes() != worker or
                app.with_name("xpplab_native.dll").read_bytes() != native):
            raise RuntimeError("Packaged native engine or reference executable differs from the wheel")
        subprocess.run([sys.executable, "-I", Path(__file__).with_name("check_desktop.py"),
                        "--app", app, "--adjacent-runner", "--out", out / "acceptance"], check=True)
    print(f"Portable archive {archive} SHA-256 {hashlib.sha256(archive.read_bytes()).hexdigest()}")
    print(f"Wheel and desktop runner SHA-256 {hashlib.sha256(worker).hexdigest()}")


if __name__ == "__main__":
    main()

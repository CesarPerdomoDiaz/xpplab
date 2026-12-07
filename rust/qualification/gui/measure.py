"""Compare existing-renderer and standalone egui windows on a qualified oscillator CSV (Windows)."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import time

import psutil


def has_window(pid):
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found = False

    @callback
    def visit(hwnd, unused):
        nonlocal found
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found = True
            return False
        return True

    user32.EnumWindows(visit, 0)
    return found


def measure(argv, env, cwd):
    started = time.perf_counter()
    with subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as child:
        process = psutil.Process(child.pid)
        visible = None
        peak = 0
        while child.poll() is None:
            elapsed = time.perf_counter() - started
            if elapsed > 90:
                child.kill()
                raise TimeoutError(str(argv[0]))
            if visible is None and has_window(child.pid):
                visible = round(elapsed * 1000, 3)
            try:
                peak = max(peak, process.memory_info().rss)
            except psutil.NoSuchProcess:
                pass
            time.sleep(.01)
        output = child.stdout.read()
        if child.returncode:
            raise RuntimeError(f"{argv[0]} returned {child.returncode}: {output}")
        return dict(window_ms=visible, elapsed_ms=round((time.perf_counter()-started)*1000, 3),
                    sampled_parent_peak_bytes=peak), output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("app", "prototype", "cli", "qualification", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Win32 visible-window observation requires Windows")
    app, prototype, cli, qualification = [p.resolve(strict=True) for p in
                                          (args.app, args.prototype, args.cli, args.qualification)]
    source = qualification / "oscillator.ode"
    expected = (qualification / "desktop.csv").read_bytes()
    args.out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="gui-compare-", dir=args.out.resolve()))
    env = dict(os.environ, XPPLAB_RUST_CLI=str(cli))
    runs = {"sdl": [], "egui": []}
    for i in range(3):
        png, csv = work / f"sdl-{i}.png", work / f"sdl-{i}.csv"
        sdl = [app, source, "--size", "680x620", "--frames", "10", "--screenshot", png,
               "--reset-layout", "--no-serve"]
        for cmd in ["rust open", "rust set k=4", "rust set x=0.5", "rust run", "rust wait",
                    f"rust export {csv}"]:
            sdl += ["--then", cmd]
        sample, _ = measure(sdl, env, work)
        assert csv.read_bytes() == expected and png.stat().st_size > 1000
        runs["sdl"].append(sample)
        sample, output = measure([prototype, csv, "--check", work / f"egui-{i}.ppm"], env, work)
        assert "key=Space series=T,V phase=X,V" in output and "rows=65" in output
        sample["first_update_ms"] = float(re.search(r"first_update_ms=([\d.]+)", output)[1])
        runs["egui"].append(sample)
    report = dict(platform=platform.platform(), model_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  csv_sha256=hashlib.sha256(expected).hexdigest(), runs=runs,
                  executable_bytes={"sdl": app.stat().st_size, "egui": prototype.stat().st_size,
                                    "rust_numerical_worker": cli.stat().st_size})
    (work / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(work)


if __name__ == "__main__":
    main()

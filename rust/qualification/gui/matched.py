"""Alternate complete SDL and egui model workflows and independently replay their exports."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time

import numpy as np
import psutil
import xpplab as xs
from xpplab._rust_native import library_name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("app", "prototype", "out"):
        parser.add_argument("--"+arg, required=True, type=Path)
    args = parser.parse_args()
    model = Path(__file__).with_name("oscillator.ode").resolve()
    exe = {"sdl_native": args.app.resolve(), "sdl_cli": args.app.resolve(), "egui": args.prototype.resolve()}
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    package = Path(xs.__file__).parent
    env.setdefault("XPPLAB_RUST_LIBRARY", str(package/"_lib"/library_name()))
    env.setdefault("XPPLAB_RUST_CLI", str(package/"_bin"/("xpplab-rs.exe" if os.name == "nt" else "xpplab-rs")))
    samples = {engine: [] for engine in exe}
    digest = None
    for trial in range(3):
        for engine in list(exe)[trial:]+list(exe)[:trial]:
            work = args.out/f"{engine}-{trial}"
            work.mkdir(exist_ok=True)
            local = work/model.name
            local.write_bytes(model.read_bytes())
            if engine == "egui":
                command = [exe[engine], "--model", local, "--check-model", work]
            else:
                command = [exe[engine], local, "--size", "900x650", "--no-serve", "--reset-layout",
                           "--screenshot", work/"frame.png", "--frames", "12", "--log", work/"app.log"]
                actions = ["rust open", "rust "+engine.removeprefix("sdl_"), "rust set k=4", "rust set x=.5"]
                actions += ["rust run", "rust wait"]*6
                actions += ["rust zoom .5 1.5 -1 1", "rust export run.csv", "script replay.py"]
                for action in actions:
                    command += ["--then", action]
            begin = time.perf_counter()
            peak = 0
            with (work/"stdout.log").open("w") as log:
                with subprocess.Popen(command, cwd=work, stdout=log, stderr=subprocess.STDOUT, env=env) as proc:
                    ps = psutil.Process(proc.pid)
                    while proc.poll() is None:
                        if time.perf_counter()-begin > 90:
                            proc.kill()
                            raise TimeoutError(engine)
                        try:
                            peak = max(peak, ps.memory_info().rss)
                        except psutil.NoSuchProcess:
                            break
                        time.sleep(.01)
                    assert proc.wait() == 0, (work/"stdout.log").read_text(errors="replace")[-2000:]
            elapsed = time.perf_counter()-begin
            if engine == "egui":
                log = (work/"stdout.log").read_text(errors="replace")
                times = json.loads(re.search(r"submit_to_collection_ms=(\[[^\]]+\])", log)[1])
                assert (work/"frame.ppm").stat().st_size > 10000
            else:
                log = (work/"app.log").read_text(errors="replace")
                times = [float(t) for t in re.findall(r"Rust submit_to_collection_ms=([0-9.]+)", log)]
                assert (work/"frame.png").stat().st_size > 1000
            assert len(times) == 6, log[-2000:]
            csv = work/"run.csv"
            original = csv.read_bytes()
            matrix = np.loadtxt(csv, delimiter=",", skiprows=1)
            assert matrix.shape == (65,3)
            np.testing.assert_allclose(matrix[:,1], .5*np.cos(2*matrix[:,0]), atol=3e-7)
            np.testing.assert_allclose(matrix[:,2], -np.sin(2*matrix[:,0]), atol=6e-7)
            obtained = hashlib.sha256(original).hexdigest()
            digest = digest or obtained
            assert obtained == digest
            csv.replace(work/"captured.csv")
            subprocess.run([sys.executable, work/"replay.py"], cwd=work, env=env, check=True, timeout=30)
            assert csv.read_bytes() == original
            samples[engine].append({"submit_to_collection_ms": times, "launch_through_capture_s": elapsed,
                                    "sampled_parent_peak_mib": peak/2**20})
    summary = {engine: {"first_submit_ms":statistics.median(r["submit_to_collection_ms"][0] for r in rows),
                        "warm_submit_ms":statistics.median(v for r in rows for v in r["submit_to_collection_ms"][1:]),
                        "launch_through_capture_s":statistics.median(r["launch_through_capture_s"] for r in rows),
                        "sampled_parent_peak_mib":statistics.median(r["sampled_parent_peak_mib"] for r in rows)}
               for engine, rows in samples.items()}
    receipt = {"platform":platform.platform(),"architecture":platform.machine(),
               "source_sha256":hashlib.sha256(model.read_bytes()).hexdigest(),"csv_sha256":digest,
               "observations":65, "executables_bytes":{name:path.stat().st_size for name,path in exe.items()},
               "medians":summary, "trials":samples}
    (args.out/"matched.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

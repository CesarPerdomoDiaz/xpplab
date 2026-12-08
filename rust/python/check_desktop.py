"""Verify the experimental desktop window, cancellation, exports and Python replay."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import xpplab as xs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--adjacent-runner", action="store_true",
                        help="exercise the portable Windows package with system-only PATH")
    args = parser.parse_args()
    app = args.app.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="rust-desktop-", dir=args.out.resolve()))
    env = os.environ.copy()
    if args.adjacent_runner:
        if os.name != "nt" or not app.with_name("xpplab-rs.exe").is_file():
            parser.error("--adjacent-runner requires a Windows app with the Rust executable beside it")
        for key in ("XPPLAB_RUST_LIBRARY", "XPPLAB_RUST_CLI", "XPPLAB_ENGINE", "PYTHONPATH"):
            env.pop(key, None)
        system = Path(os.environ["SystemRoot"])
        env["PATH"] = os.pathsep.join(map(str, (system / "System32", system)))
    else:
        from xpplab._rust_native import library_name
        env.setdefault("XPPLAB_RUST_LIBRARY", str(Path(xs.__file__).parent / "_lib" / library_name()))
        env.setdefault("XPPLAB_RUST_CLI", str(Path(xs.__file__).parent / "_bin" /
                                              ("xpplab-rs.exe" if os.name == "nt" else "xpplab-rs")))
    tic = work / "oscillator.ode"
    tic.write_text("par k=1\nx'=v\nv'=-k*x\ninit x=1,v=0\n"
                   "@ meth=rungekutta,dt=.03125,total=2,maxstor=1000\ndone\n", encoding="ascii")

    def desktop(source, commands, label):
        argv = [app, source, "--screenshot", work / (label + ".png"), "--frames", "10",
                "--log", work / (label + ".log"), "--no-serve", "--reset-layout"]
        for cmd in commands:
            argv += ["--then", cmd]
        subprocess.run(argv, cwd=work, env=env, check=True, timeout=90)
        assert (work / (label + ".png")).stat().st_size > 1000
        log = (work / (label + ".log")).read_text(encoding="utf-8", errors="replace")
        print(log[-2400:])
        return log

    log = desktop(tic, ["rust open", "rust set k=4", "rust set x=0.5", "rust workspace", "rust wait",
                        "rust export run.csv", "script replay.py"], "completed")
    assert '"status":"completed"' in log and '"executed_backend":"rust"' in log
    assert "Added Rust trajectory to workspace plots (65 rows)." in log
    expected = (work / "run.csv").read_bytes()
    result = np.loadtxt(work / "run.csv", skiprows=1, delimiter=",")
    assert result.shape == (65, 3)
    np.testing.assert_allclose(result[:, 1], .5*np.cos(2*result[:, 0]), atol=3e-7)
    np.testing.assert_allclose(result[:, 2], -np.sin(2*result[:, 0]), atol=6e-7)
    script = (work / "replay.py").read_text(encoding="utf-8")
    assert "backend='rust'" in script and hashlib.sha256(tic.read_bytes()).hexdigest() in script
    (work / "run.csv").rename(work / "desktop.csv")
    subprocess.run([sys.executable, work / "replay.py"], cwd=work, env=env, check=True, timeout=40)
    assert (work / "run.csv").read_bytes() == expected

    log = desktop(tic, ["set k=4 x=.5", "run backend rust", "run", "rust wait",
                        "export selected.csv rust", "run backend c", "script selected.py"], "selected-backend")
    assert "Added Rust trajectory to workspace plots (65 rows)." in log
    assert (work / "selected.csv").read_bytes() == expected
    (work / "selected.csv").rename(work / "desktop-selected.csv")
    subprocess.run([sys.executable, work / "selected.py"], cwd=work, env=env, check=True, timeout=40)
    assert (work / "selected.csv").read_bytes()==expected

    log = desktop(tic, ["builder backend rust","builder par k 3","builder expression 3 -2*k*x",
                        "builder undo","builder redo","builder check rust","builder write edited.ode",
                        "script edits.py"], "source-editor")
    assert "Rust compiled the current editor text." in log
    edited=(work/"edited.ode").read_bytes()
    assert b"par k=3" in edited and b"v'=-2*k*x" in edited
    (work/"edited.ode").rename(work/"desktop-edited.ode")
    subprocess.run([sys.executable, work/"edits.py"], cwd=work, env=env, check=True, timeout=40)
    assert (work/"edited.ode").read_bytes()==edited

    event = work / "event.ode"
    event.write_text("x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=1\ndone\n", encoding="ascii")
    log = desktop(event, ["rust open", "rust run", "rust wait", "rust export event.csv",
                          "script event_replay.py"], "event")
    assert '"status":"event"' in log and '"event":1' in log
    expected_event = (work / "event.csv").read_bytes()
    (work / "event.csv").rename(work / "desktop-event.csv")
    subprocess.run([sys.executable, work / "event_replay.py"], cwd=work, env=env, check=True, timeout=40)
    assert (work / "event.csv").read_bytes() == expected_event

    cycle = work / "hopf.ode"
    cycle.write_text("par mu=1\nx'=mu*x-y-(x*x+y*y)*x\ny'=x+mu*y-(x*x+y*y)*y\ninit x=1,y=0\ndone\n", encoding="ascii")
    log = desktop(cycle, ["rust open", "rust periodic 6.28 256", "rust wait", "rust report orbit.json",
                          "rust periodic-branch mu 6.28 .05 5 256", "rust wait", "rust report branch.json",
                          "script cycle-replay.py"], "periodic")
    assert "Floquet multipliers" in log
    results = [json.loads((work / f).read_text()) for f in ("orbit.json","branch.json")]
    assert abs(results[0]["period"]-2*np.pi)<1e-6 and len(results[1]["points"])==5
    for f in ("orbit.json","branch.json"):
        (work / f).rename(work / ("desktop-"+f))
    subprocess.run([sys.executable, work / "cycle-replay.py"], cwd=work, env=env, check=True, timeout=40)
    for f, original in zip(("orbit.json","branch.json"),results):
        replay = json.loads((work / f).read_text())
        assert replay.pop("transport")=="native" and replay==original

    log = desktop(cycle, ["rust open", "rust evaluator register", "rust science-current spectrum", "rust wait",
                          "rust report lyapunov.json", "rust science periodic-multiple", "rust wait",
                          "rust report multiple.json", "script scientific-replay.py"], "science")
    assert "Finite-time Lyapunov spectrum" in log, log
    reports = {f: json.loads((work / f).read_text()) for f in ("lyapunov.json", "multiple.json")}
    assert reports["lyapunov.json"]["rhs_evaluator"] == "register"
    assert reports["multiple.json"]["termination"] == "completed"
    for f in reports:
        (work / f).rename(work / ("desktop-" + f))
    subprocess.run([sys.executable, work / "scientific-replay.py"], cwd=work, env=env, check=True, timeout=40)
    for f, original in reports.items():
        replay = json.loads((work / f).read_text())
        assert replay.pop("transport") == "native" and replay == original

    boundary=work/"boundary.ode"
    boundary.write_text("x'=v\nv'=0\nbndry x-2\nbndry x'-5\ninit x=0,v=0\n@ dt=.1,total=1\ndone\n",encoding="ascii")
    desktop(boundary,["rust science-current bvp","rust wait","rust report boundary.json","script boundary.py"],"bvp")
    boundary_report=json.loads((work/"boundary.json").read_text())
    assert boundary_report["status"]=="converged" and abs(boundary_report["states"][0][1]-3)<1e-8
    subprocess.run([sys.executable,work/"boundary.py"],cwd=work,env=env,check=True,timeout=40)
    actual=json.loads((work/"boundary.json").read_text())
    assert actual.pop("transport")=="native" and actual==boundary_report

    reset = work / "reset.ode"
    reset.write_text("x'=1\nglobal 1 x-.37 {x=0}\n@ dt=.1,total=1\ndone\n",encoding="ascii")
    log=desktop(reset, ["rust open","rust events xppaut8","rust run","rust wait",
                        "rust export reset.csv","script reset.py"],"historical")
    assert '"event_mode":"xppaut8_secant"' in log and '"event_count":2' in log
    reset_csv=(work/"reset.csv").read_bytes()
    (work/"reset.csv").rename(work/"desktop-reset.csv")
    subprocess.run([sys.executable, work/"reset.py"],cwd=work,env=env,check=True,timeout=40)
    assert (work/"reset.csv").read_bytes()==reset_csv

    for name, source, commands in [
        ("qualrk", "x'=-x\ninit x=1\n@ meth=qualrk,dt=.25,total=1,tol=1e-8,dtmin=1e-11,nout=3\ndone", []),
        ("table", "par a=2,b=1\ntable tab % 3 0 2 sqrt(a-b)+t\nx'=a+tab(0)\ninit x=1\n@ dt=.1,total=.2\ndone",
         ["rust set a=-1", "rust set b=-5"]),
    ]:
        model = work / (name+".ode")
        model.write_text(source, encoding="ascii")
        log = desktop(model, ["rust open", *commands, "rust run", "rust wait", f"rust export {name}.csv",
                              f"script {name}.py"], name)
        if name=="qualrk":
            assert '"method":"qualrk"' in log and '"nout":1' in log
        path = work / (name+".csv")
        expected_csv = path.read_bytes()
        rows = np.loadtxt(path,delimiter=",",skiprows=1)
        assert abs(rows[-1,1]-(np.exp(-1) if name=="qualrk" else 1.2))<2e-8
        path.rename(work / ("desktop-"+name+".csv"))
        subprocess.run([sys.executable, work/(name+".py")], cwd=work, env=env, check=True, timeout=40)
        assert path.read_bytes() == expected_csv

    long = work / "long.ode"
    long.write_text("x'=v\nv'=-x\ninit x=1,v=0\n"
                    "@ meth=rungekutta,dt=.00001,total=.5,maxstor=50002\ndone\n", encoding="ascii")
    log = desktop(long, ["rust open", "rust run", "rust cancel", "rust wait",
                         "rust export cancelled.csv"], "cancelled")
    assert '"status":"cancelled"' in log and not (work / "cancelled.csv").exists()
    print(json.dumps({"directory": str(work), "rows": len(result),
                      "replay_csv_sha256": hashlib.sha256(expected).hexdigest(),
                      "cancellation": "observed"}))


if __name__ == "__main__":
    main()

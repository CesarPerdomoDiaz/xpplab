"""Exercise run history, project I/O and numerical checks without a window."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MODEL = """par damping=0.25
x'=v
v'=-x-2*damping*v
init x=1,v=0
@ total=4,dt=0.125,nout=1,meth=rungekutta
done
"""


def main(batch):
    library = next(p for folder in (batch.parent, batch.parent.parent / "Resources",
                                    batch.parent.parent / "Frameworks")
                   for p in folder.glob("libxppe.*") if p.suffix in (".dll", ".so", ".dylib"))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        env = dict(os.environ, XPPLAB_PYTHON=sys.executable, PYTHONUTF8="1", MPLBACKEND="Agg",
                   XPPLAB_DOCUMENTS=work, XPPLAB_ENGINE=str(library),
                   PYTHONPATH=str(ROOT / "python/src"))
        model = root / "resorte.ode"
        model.write_text(MODEL, encoding="utf-8")
        path = root / "primer ensayo á.xpplab"
        script = root / "session.py"

        def run(*cmds, ok=True, echo=False):
            args = [batch, model]
            for cmd in cmds:
                args.extend(["-c", cmd])
            if echo:
                args.extend(["--script", script])
            result = subprocess.run(args, cwd=root, env=env, encoding="utf-8", errors="replace",
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            assert (result.returncode == 0) == ok, result.stdout
            return result.stdout

        # A local Python module must not be imported by the inspector.
        trap = root / "xpplab.py"
        trap.write_text("raise RuntimeError('wrong package')", encoding="utf-8")
        out = run("run", "export before.csv", "study pin baseline",
                  "set damping=1", "set x=2", "set meth=euler", "set dt=0.0625", "run",
                  "set damping=3", "study diff 1", "study restore 1", "export after.csv",
                  "set damping=4", "study check", f"study save {path}",
                  f"study inspect {path}", "export inspected.csv", echo=True)
        for part in ("0.25 -> 1", "initial_conditions.", "options.DT", "options.METH",
                     "Exact replay", "Half-step", "Read-only inspection", "checksums verified"):
            assert part in out, (part, out)
        assert ((root / "before.csv").read_bytes() == (root / "after.csv").read_bytes()
                == (root / "inspected.csv").read_bytes())
        trap.unlink()
        with script.open("a", encoding="utf-8") as f:
            f.write("\nassert step_check['samples'] == 33 and step_check['states'] == 2\n")
            f.write("assert 0 < step_check['max_abs'] < 1e-4\n")
            f.write("assert project.manifest['settings']['parameters']['damping'] == 0.25\n")
            f.write("assert project.replay(trusted=True).columns == project_run.columns\n")
        original = path.read_bytes()
        subprocess.run([sys.executable, script], cwd=root, env=env, check=True, timeout=90)
        run("run", f"study save {path}", ok=False)
        assert original == path.read_bytes()
        path.unlink()
        subprocess.run([sys.executable, script], cwd=root, env=env, check=True, timeout=90)
        assert path.is_file()
        run("run", "study pin test", "erase", "study restore 1", ok=False)
        run("run", "continue 1", "study check", ok=False)
        run("run", "study restore 0", ok=False)
        run("set bound=0.2", "run", "study check", ok=False)
        path.write_bytes(b"not an archive")
        run(f"study inspect {path}", ok=False)
        print("Run inputs, exact restore, half-step, inspection, Python replay and refusal cases passed.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())

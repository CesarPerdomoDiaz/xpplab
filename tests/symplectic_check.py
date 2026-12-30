"""Check the legacy driver, including the original dissipative bound case."""
from pathlib import Path
import subprocess
import sys
import tempfile


def run(exe, model, expected, message, count, last):
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "model.ode"
        data = Path(work) / "rows.dat"
        source.write_bytes(model)
        proc = subprocess.run([exe, source, "-silent", "-outfile", data], cwd=work,
                              capture_output=True, timeout=30)
        log = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        if proc.returncode != expected or message not in log:
            raise RuntimeError(f"exit {proc.returncode}, expected {expected} and {message}\n{log}")
        rows = data.read_text(encoding="ascii").splitlines()
        if len(rows) != count or float(rows[-1].split()[0]) != last:
            raise RuntimeError(f"unexpected prefix: {len(rows)} rows, tail {rows[-1:]}\n{log}")


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    run(exe, b"x'=1\ninit x=1\n@ meth=ymp,dt=.01,total=1\ndone\n", 3,
        "Symplectic is only for even dimensions", 1, 0)
    # Legacy XPPAUT accepts a two-state dissipative model, ignores its
    # position derivative and hits BOUND. The API rejects it before stepping.
    models = Path(__file__).resolve().parents[1] / "engine" / "xppaut" / "ode"
    lecar = (models / "lecar.ode").read_bytes().replace(b"@ TOTAL=30", b"@ meth=ymp,TOTAL=30")
    run(exe, lecar, 3, "Integration incomplete at t=7.55: IK out of bounds", 151, 7.5)

"""Check historical and corrected scalar bindings via the real Node/WASM batch CLI."""
from pathlib import Path
import math
import subprocess
import sys
import tempfile


def run(exe, directory, source, selector=None):
    (directory / "case.ode").write_text(source, encoding="ascii")
    output = directory / "out.dat"
    output.unlink(missing_ok=True)
    command = [exe, "case.ode", "-silent", "-outfile", output.name]
    if selector is not None:
        command.extend(["-with", f"CVODEOLD={selector}"])
    subprocess.run(command, cwd=directory, check=True, capture_output=True, timeout=30)
    rows = [list(map(float, row.split())) for row in output.read_text().splitlines()]
    assert len(rows) == 129 and all(len(r) == 4 and all(map(math.isfinite,r)) for r in rows)
    return rows


def main():
    exe = Path(sys.argv[1]).resolve(strict=True)
    fixture = Path(__file__).resolve().parents[2] / "tests/upstream/cvode/robertson.ode"
    source = fixture.read_text(encoding="ascii")
    reversed_source = source.replace("tol=1e-4,atol=1e-9", "tol=1e-9,atol=1e-4")
    assert reversed_source != source
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        correct = run(exe, directory, source)
        assert correct == run(exe, directory, source, 0)
        old = run(exe, directory, source, 1)
        assert old != correct
        assert old == run(exe, directory, reversed_source, 0)
        assert correct == run(exe, directory, reversed_source, 1)
        assert min(min(row[1:]) for row in correct) >= -1e-9
        assert abs(correct[-1][1] - .617234882396) < 1e-4
    print("Both CVODE bindings verified over 129 observations.")


if __name__ == "__main__":
    main()

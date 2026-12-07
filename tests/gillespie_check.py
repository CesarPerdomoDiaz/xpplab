"""Verify the Gillespie event record across fresh native processes."""

import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    exe = Path(sys.argv[1]).resolve(strict=True)
    fixture = Path(__file__).parent / "fixtures" / "gill_observation.ode"
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for i in range(12):
            # Exercise the model default and an explicit seed.
            source = fixture.read_text()
            if i % 2:
                source = source.replace("total=4", "seed=17,total=4")
            model = work / "one.ode"
            model.write_text(source)
            output = work / f"result-{i}.dat"
            run = subprocess.run([exe, model.name, "-silent", "-outfile", output.name],
                                 cwd=work, capture_output=True, check=True, timeout=30)
            assert output.exists(), (run.stdout, run.stderr)
            rows = [list(map(float, s.split())) for s in output.read_text().splitlines()]
            assert len(rows) == 5
            assert rows[0] == [0, 0, 1, 0, 0, 0, 2], rows[0]
            wait = rows[1][1]
            assert 0 < wait < float("inf")
            assert rows[1] == [1, wait, 0, wait, 1, 0, 0], rows[1]
            for step, row in enumerate(rows[2:], start=2):
                assert row == [step, wait, 0, 0, 0, 0, 0], row
    print("12 fresh processes: initial state, first firing and absorbing clock verified")


if __name__ == "__main__":
    main()

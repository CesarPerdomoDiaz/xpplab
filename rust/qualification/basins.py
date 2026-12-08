"""Compare finite-horizon basins in C and Rust for the positive scalar pitchfork."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python/src"))
import xpplab


def check(cli, engine):
    initial = np.linspace(-2, 2, 129)
    worker_counts = [1, 2, 4, 8]
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "bistable.ode"
        path.write_text(
            "x'=x-x^3\ninit x=0\n@ dt=.03125,total=16,meth=rungekutta\ndone\n",
            encoding="ascii",
        )
        values = ",".join(map(str, initial)) + ",1000"
        command = [cli, "sweep", path, "--vary-initial", "x", "--values", values]
        reference_output = None
        for jobs in worker_counts:
            run = subprocess.run([*command, "--jobs", str(jobs)], capture_output=True, timeout=60)
            assert run.returncode == 1, "the failed seed should set the exit status"
            if reference_output is None:
                reference_output = run.stdout
            assert run.stdout == reference_output, "ordered trajectories differ across worker counts"

        rows = list(csv.DictReader(io.StringIO(reference_output.decode("utf-8"))))
        assert rows[-1]["status"] == "error" and rows[-1]["x"] == ""
        complete = rows[:-1]
        assert len(complete) == len(initial) and all(row["status"] == "ok" for row in complete)
        endpoints = np.array([float(row["x"]) for row in complete])
        with xpplab.load(path, engine_library=engine) as model:
            c_endpoints = np.array([model.run(x=float(x))["x"][-1] for x in initial])
        np.testing.assert_array_equal(endpoints.astype("<f4"), c_endpoints)
        exact = initial / np.sqrt(initial**2 + (1 - initial**2) * np.exp(-32))
        max_error = float(np.max(np.abs(endpoints - exact)))
        assert max_error < 1e-10
        np.testing.assert_array_equal(np.sign(endpoints), np.sign(initial))
        return {
            "cases": len(rows),
            "positive": int(sum(endpoints > 0)),
            "negative": int(sum(endpoints < 0)),
            "separatrix": int(sum(endpoints == 0)),
            "isolated_failures": 1,
            "worker_counts": worker_counts,
            "max_state_error": max_error,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--engine", type=Path, required=True)
    options = parser.parse_args()
    print(json.dumps(check(options.cli.resolve(), options.engine.resolve()), indent=2))

"""Verify seeded XPPAUT finite-step transitions and their stationary distribution."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from compare import ROOT, sha, xpplab
from source_corpus import one


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["rust", "engine", "output"]:
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    rust, engine = args.rust.resolve(), args.engine.resolve()
    originals = [one(rust, engine, ROOT / path) for path in [
        "engine/xppaut/ode/kepler.ode", "engine/xppaut/canonical/ratchet.ode",
        "engine/xppaut/help/odes/ratchet.ode"]]
    assert all(r[key]["classification"] == "completed-binary32-equal" for r in originals
               for key in ("short_grid", "source_defaults"))
    # DT=.25 multiplies off-diagonal rate expressions. Each row makes at
    # most one jump and its diagonal is the residual probability.
    p = np.array([[.70, .10, .20], [.30, .60, .10], [.20, .20, .60]])
    equations = p.T - np.eye(3)
    equations[-1] = 1.
    stationary = np.linalg.solve(equations, [0., 0., 1.])
    counts = np.zeros((3, 3), dtype=int)
    runs = []
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "chains.ode"
        for seed in [17, 1009, 75673, 12345678]:
            # The absorbing first chain still consumes its uniform draw every
            # step. The second chain therefore exercises historical draw ordering.
            source.write_text("x'=0\nmarkov frozen 2\n{0}{0}\n{0}{0}\nmarkov c 3\n"
                              "{0}{.4}{.8}\n{1.2}{0}{.4}\n{.8}{.8}{0}\n"
                              f"@ meth=euler,dt=.25,total=5000,maxstor=20001,seed={seed}\ndone\n")
            with tempfile.TemporaryFile() as output:
                status = subprocess.run([rust, "run", source], stdout=output, stderr=subprocess.PIPE, check=True)
                assert json.loads(status.stderr)["status"] == "completed"
                output.seek(0)
                trajectory = np.loadtxt(output, delimiter=",", skiprows=1)
            with xpplab.load(source, engine_library=engine) as model:
                sol = model.run()
                assert sol.diagnostics["status"] == "completed"
                np.testing.assert_array_equal(trajectory, np.column_stack([sol[k] for k in sol.columns]))
            z = trajectory[:, -1].astype(int)
            assert np.all(trajectory[:, -2] == 0) and len(z) == 20001
            local = np.zeros_like(counts)
            np.add.at(local, (z[:-1], z[1:]), 1)
            counts += local
            runs.append(dict(seed=seed, rows=len(z), source_sha256=sha(source), counts=local.tolist()))
    observed = counts/counts.sum(axis=1, keepdims=True)
    frequencies = counts.sum(axis=1)/counts.sum()
    deviations = abs(observed-p)/np.sqrt(p*(1-p)/counts.sum(axis=1, keepdims=True))
    assert deviations.max() < 5 and max(abs(frequencies-stationary)) < .015
    result = dict(rust_sha256=sha(rust), engine_sha256=sha(engine), originals=originals,
                  seeds=runs, steps=int(counts.sum()), analytical_transition=p.tolist(),
                  empirical_transition=observed.tolist(), exact_stationary=stationary.tolist(),
                  observed_occupancy=frequencies.tolist(), max_conditional_standard_errors=float(deviations.max()))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

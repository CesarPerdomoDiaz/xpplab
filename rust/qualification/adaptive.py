"""Compare native BS3(2) observations and solver diagnostics with SciPy DOP853."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp


SOURCE = """# Smooth van der Pol oscillator for adaptive output qualification.
par mu=1.5
x'=y
y'=mu*(1-x^2)*y-x
init x=2,y=0
aux energy=(x^2+y^2)/2
@ dt=.07,total=12
done
"""


def check(executable):
    def rhs(time, state):
        x, y = state
        return y, 1.5 * (1 - x*x) * y - x

    reference = solve_ivp(rhs, (0., 12.), (2., 0.), method="DOP853",
                          rtol=2e-13, atol=2e-15, dense_output=True)
    if not reference.success:
        raise ValueError(reference.message)
    outcomes = []
    data = SOURCE.encode("ascii")
    with tempfile.TemporaryDirectory() as work:
        model = Path(work) / "vdp.ode"
        model.write_bytes(data)
        for rtol in (1e-4, 1e-6, 1e-8):
            atol = rtol/100
            completed = subprocess.run([executable, "run", model, "--method", "bs32",
                                        "--atol", str(atol), "--rtol", str(rtol)],
                                       capture_output=True, text=True, timeout=30, check=True)
            meta = json.loads(completed.stderr)
            if (meta["status"] != "completed" or meta["method"] != "bs32" or
                    meta["atol"] != atol or meta["rtol"] != rtol or
                    meta["source_fingerprint"] != hashlib.sha256(data).hexdigest() or
                    meta["rhs_evaluations"] != 4*(meta["accepted_steps"] + meta["rejected_steps"])):
                raise ValueError(f"Unexpected numerical metadata {meta}")
            records = csv.reader(io.StringIO(completed.stdout))
            if [x.lower() for x in next(records)] != ["time","x","y","energy"]:
                raise ValueError("Unexpected columns")
            a = np.array(list(records), dtype=float)
            grid = np.append(.07*np.arange(172), 12.)
            np.testing.assert_array_equal(a[:, 0], grid)
            trusted = reference.sol(grid).T
            maximum = float(np.max(np.abs(a[:, 1:3]-trusted)))
            np.testing.assert_allclose(a[:,3], (a[:,1]**2+a[:,2]**2)/2, atol=2e-15)
            if maximum > 100*rtol or (outcomes and maximum > outcomes[-1]["max_state_error"]/20):
                raise ValueError(f"Adaptive state error {maximum} at rtol={rtol}")
            outcomes.append({"rtol":rtol, "atol":atol, "max_state_error":maximum,
                             "accepted":meta["accepted_steps"], "rejected":meta["rejected_steps"],
                             "evaluations":meta["rhs_evaluations"], "rows":len(grid)})
    return {"reference":"SciPy DOP853, rtol=2e-13, atol=2e-15",
            "scipy_version":scipy.__version__, "model_sha256":hashlib.sha256(data).hexdigest(),
            "observations":outcomes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = json.dumps(check(args.executable.resolve()), indent=2) + "\n"
    if args.out:
        args.out.write_text(result, encoding="utf-8")
    print(result, end="")

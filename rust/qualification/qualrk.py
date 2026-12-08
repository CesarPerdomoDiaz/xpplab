"""Replay historical Cash–Karp control semantics against the real C XPPAUT engine."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np

from compare import sha, xpplab
from original_sources import original_sources
from source_corpus import one


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("rust", "engine", "output"):
        parser.add_argument("--"+key, required=True, type=Path)
    args = parser.parse_args()
    rust, engine = [p.resolve(strict=True) for p in (args.rust, args.engine)]
    receipt = dict(native_binary_sha256=sha(rust), c_engine_sha256=sha(engine), analytical=[], original_models=[])
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)/"signed.ode"
        for alias, dt, tol in [("q", .25, 1e-3), ("qualrk", .25, 1e-10),
                               ("qualrk4", -.25, 1e-3), ("qualrk4", -.25, 1e-10)]:
            path.write_text(f"x'=-2*x+sin(t)\ninit x=1\naux xx=x*x\n@ meth={alias},dt={dt},total=2,nout=3,tol={tol},dtmin=1e-14,bound=10000\ndone\n")
            with xpplab.load(path, engine_library=engine) as model:
                c = model.run()
                assert c.diagnostics["method"] == "qualrk" and c.diagnostics["nout"] == 1
                assert c.diagnostics["toler"] == tol and c.diagnostics["dtmin"] == 1e-14
                reference = np.column_stack([c[n] for n in c.columns])
            run = subprocess.run([rust, "run", path], capture_output=True, check=True, text=True, timeout=30)
            rows = np.array(list(csv.reader(io.StringIO(run.stdout)))[1:], dtype=float)
            diag = json.loads(run.stderr)
            np.testing.assert_array_equal(rows.astype("f4"), reference.astype("f4"))
            times = np.arange(9)*dt
            np.testing.assert_array_equal(rows[:,0], times)
            exact = 1.2*np.exp(-2*times)+(2*np.sin(times)-np.cos(times))/5
            error = float(np.max(np.abs(rows[:,1]-exact)))
            if tol < 1e-4:
                assert error < 2e-8
            receipt["analytical"].append(dict(method=alias, dt=dt, tolerance=tol, max_abs_error=error,
                accepted_steps=diag["steps"], rhs_calls=diag["rhs_evaluations"], identical_f32_rows=len(times)))
    # Keep the source files untouched, including the duplicate historical filenames.
    for path in original_sources():
        if not re.search(r"^@[^\n]*\bmeth\s*=\s*(q|qualrk4?)\b", path.read_text(errors="replace"), re.I | re.M):
            continue
        result = one(rust, engine, path)
        if "refusal" not in result:
            assert result["short_grid"]["classification"] == "completed-binary32-equal", result
        receipt["original_models"].append(result)
    args.output.write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

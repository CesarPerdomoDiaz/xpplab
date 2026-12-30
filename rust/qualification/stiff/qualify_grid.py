"""Compare physical-time BDF state and auxiliary output with closed forms and corrected C CVODE."""
import argparse
import json
import platform
from pathlib import Path

import numpy as np
from study import HERE, sha, xpplab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bdf", "cli", "engine", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    times = np.linspace(3., 11., 8193)
    path = HERE / "shifted-grid.ode"
    with xpplab.load(path, backend="rust", transport="cli", rust_executable=args.cli) as model:
        # The source supplies the initial value at t=3, including the fast transient.
        transient = (model.get("x")-np.cos(times[0]))*np.exp(-80*(times-times[0]))
        expected = np.column_stack((np.cos(times)+transient, transient, -80*transient-np.sin(times)))
        receipt = {"platform": platform.platform(), "source_sha256": sha(path),
                   "cli_sha256": sha(args.cli), "bdf_sha256": sha(args.bdf),
                   "c_library_sha256": sha(args.engine), "observations": len(times),
                   "physical_interval": [3., 11.], "rtol": 1e-9, "atol": 1e-12,
                   "columns": ["x", "offset", "slope"], "solvers": {}}
        for mode in ("dense", "sparse"):
            report = model.bdf_report(times, executable=args.bdf, linear_solver=mode, rtol=1e-9, atol=1e-12)
            assert report["status"] == "completed" and report["auxiliary_columns"] == ["offset", "slope"]
            np.testing.assert_array_equal(report["time"], times)
            matrix = np.column_stack((report["states"], report["auxiliary_values"]))
            errors = np.max(np.abs(matrix-expected), axis=0)
            assert np.all(errors < [5e-8, 5e-8, 4e-6]), (mode, errors)
            receipt["solvers"][mode] = {k:report[k] for k in (
                "solver_time", "accepted_steps", "error_test_failures", "linear_setups",
                "nonlinear_failures", "nonlinear_iterations", "rhs_calls", "jacobian_products")}
            receipt["solvers"][mode]["max_abs_error"] = errors.tolist()
    with xpplab.load(path, engine_library=args.engine) as model:
        result = model.run(meth="cvode", cvodeold=0, tol=1e-9, atol=1e-12, dt=1/1024, total=8)
        assert result.diagnostics["status"] == "completed" and result.diagnostics["effective_rtol"] == 1e-9
        np.testing.assert_array_equal(result.t, times)
        errors = np.max(np.abs(np.column_stack([result[k] for k in receipt["columns"]])-expected), axis=0)
        assert np.all(errors < [2e-6, 2e-6, 1e-4]), errors
        receipt["solvers"]["corrected_cvode"] = {"max_abs_error":errors.tolist(), "output_precision":"binary32"}
    args.output.write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

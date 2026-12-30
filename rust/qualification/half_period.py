"""Reproduce the two-turn closure counterexamples and compare the true amplitude."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import xpplab


SOURCE = Path(__file__).resolve().parents[2] / "tools/wasm_probe/fixtures/period_doubling.ode"


def measure(model, amplitude):
    model.set(x=.4, y=0, u=0, v=0, a=.16)
    daughter = model.switch_period_doubling("a", math.tau, amplitude, grid=512, tol=1e-12)
    model.set(a=daughter["orbit_parameter"], **dict(zip(model.variables, daughter["state"])))
    # The true nonzero branch at the returned parameter differs from the
    # prescribed-amplitude solution because the discrete switch shifts a.
    actual_gap = 2*math.sqrt(math.sqrt(daughter["orbit_parameter"]) - .4)
    result = dict(amplitude=amplitude, parameter=daughter["orbit_parameter"],
                  exact_parameter=(.4 + amplitude**2)**2,
                  switch_gap=daughter["half_period_separation"],
                  exact_gap_at_returned_parameter=actual_gap, cases=[])
    for method, segments in [("collocation", 32), ("collocation", 64), ("multiple", 16)]:
        settings = dict(parameter="a", ds=-amplitude/5, points=8, period=daughter["period"],
                        segments=segments, grid=512, tol=1e-12, method=method,
                        nodes=daughter["samples"][:-1:512//segments])
        original = model.periodic_mesh_branch(**settings)
        guarded = model.periodic_mesh_branch(**settings, min_half_period_separation=amplitude)
        checks = guarded["half_period_guard"]["checks"]
        n = len(guarded["points"])
        assert guarded["termination"] == "half_period_limit"
        assert len(checks) == n + 1 and not checks[n]["accepted"]
        assert all(c["accepted"] and c["minimum"] >= amplitude for c in checks[:n])
        assert original["points"][:n] == guarded["points"]
        assert n == (0 if segments == 32 and amplitude <= .00025 else 3)
        if n:
            saved = guarded["checkpoint"]
            assert guarded["checkpoint_index"] == n - 1
            retry = model.periodic_mesh_branch(points=3, checkpoint=saved,
                                               min_half_period_separation=amplitude)
            assert retry["termination"] == "half_period_limit"
            assert retry["checkpoint"] == saved and len(retry["points"]) == 1
            assert retry["half_period_guard"]["checks"] == checks[-2:]
        else:
            assert guarded["checkpoint"] is None and guarded["defect_guard"]["checks"][0]["accepted"]
        # Compute distances independently from the unguarded node arrays.
        gaps = []
        for point in original["points"]:
            left = point["nodes"]
            right = left[segments//2:]
            gaps.append(min(math.dist(x, y) for x, y in zip(left, right)))
        for check, gap in zip(checks, gaps):
            assert math.isclose(check["minimum"], gap, rel_tol=1e-14)
        error = abs(gaps[0] / actual_gap - 1)
        result["cases"].append(dict(method=method, segments=segments,
                                    original_stop=original["termination"], minimum_gaps=gaps,
                                    relative_error_at_start=error,
                                    accepted_points=n, stop=guarded["termination"],
                                    original_work=original["work_units"],
                                    guarded_work=guarded["work_units"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with xpplab.load(SOURCE, backend="rust", transport="cli", rust_executable=args.cli) as model:
        runs = [measure(model, amp) for amp in (.005, .00025, .00004)]
        receipt = dict(source_sha256=model.source_sha256,
                       cli_sha256=hashlib.sha256(args.cli.read_bytes()).hexdigest(), runs=runs)
    args.out.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for run in runs:
        print(run["amplitude"], "exact gap at returned parameter", run["exact_gap_at_returned_parameter"])
        for case in run["cases"]:
            print(case["method"], case["segments"], case["minimum_gaps"][0],
                  case["relative_error_at_start"], case["original_stop"], case["accepted_points"])


if __name__ == "__main__":
    main()

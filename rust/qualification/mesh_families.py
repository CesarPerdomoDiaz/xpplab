"""Follow the physical galloping family on both nodal discretizations and integrate its nodes independently."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from scipy.integrate import solve_ivp

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/studies/square-prism-galloping/prism.ode"


def study(cli, auto_receipt):
    reference = json.loads(auto_receipt.read_text(encoding="utf-8"))
    case = next(row for row in reference["special_points"] if row["name"] == "square_prism")
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert case["source_sha256"] == digest
    parents = [row["parameter"] for row in case["stock_auto"]]
    result = dict(source_sha256=digest, c_auto_folds=parents, cases=[])
    for method, segments, passes in [("multiple", 8, 0), ("collocation", 32, 0),
                                     ("collocation", 64, 0), ("collocation", 64, 2)]:
        args = [cli, "mesh-branch", SOURCE, "--method", method, "--segments", str(segments),
                "--grid", "128", "--param", "wind=45", "--initial", "q=4.5", "--period", repr(math.tau),
                "--vary", "wind", "--ds", ".4", "--steps", "114"]
        if passes:
            args.extend(["--redistributions", str(passes)])
        branch = json.loads(subprocess.check_output(args))
        edges = np.asarray(branch["normalized_edges"])
        assert edges.size == segments+1 and edges[0] == 0 and edges[-1] == 1
        assert (np.diff(edges) > 0).all() and branch["redistributions"] == passes
        assert branch["termination"] == "completed" and len(branch["points"]) == 114
        points = branch["points"]
        assert len(branch["fold_brackets"]) == len(parents) == 2
        folds = [[points[i]["parameter"] for i in bracket] for bracket in branch["fold_brackets"]]
        for values, expected in zip(folds, parents):
            assert min(abs(v-expected) for v in values) < .1, (values, expected)
        # Compare actual nodal states across the family, including both sides of each turn.
        checks = []
        indices = sorted({0, 113, *range(10, 114, 10), *sum(branch["fold_brackets"], [])})
        for i in indices:
            point = points[i]
            w, period = point["parameter"], point["period"]
            def rhs(t, y):
                q, v = y
                s = v/w
                aero = s*(2.69+s*s*(-168+s*s*(6270-59900*s*s)))
                return [v, -q-.04*v+.0005*w*w*aero]
            nodes = np.array(point["nodes"])
            ref = solve_ivp(rhs, [0, period], nodes[0], t_eval=edges*period,
                            method="DOP853", rtol=2e-12, atol=1e-13)
            assert ref.success
            delta = np.max(np.abs(ref.y.T-np.vstack((nodes,nodes[0]))))
            checks.append(dict(index=i, parameter=w, period=period, max_error=float(delta)))
        worst = max(v["max_error"] for v in checks)
        assert worst < (2e-4 if segments == 32 else 2e-5), (method, segments, worst)
        result["cases"].append(dict(method=method, segments=segments, grid=128, ds=.4, points=len(points),
                                    redistributions=passes, fold_brackets=folds, max_independent_error=worst,
                                    max_nodal_residual=max(p["residual"] for p in points), checks=checks))
    assert result["cases"][1]["max_independent_error"] > 10*result["cases"][2]["max_independent_error"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--auto", type=Path, default=Path(__file__).with_name("cycle-v-periodic-mesh.json"))
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps(study(args.cli.resolve(), args.auto), indent=2, allow_nan=False)+"\n",
                        encoding="utf-8")

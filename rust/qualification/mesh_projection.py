"""Independent references for bounded transverse reprojection on stiff planar cycles.

Requires a native release Rust CLI, NumPy and SciPy. Every comparison uses
the same branch and checks the equality of all corrected points and the
portable checkpoint before comparing diagnostic errors or work units.
"""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import scipy

from mesh_seed import REPELLER, independent_reference, nonlinear_return, reference_orbit
from mesh_stability import digest, run, vdp_reference, VDP


def modes(cli, path, settings):
    results = {}
    anchor = None
    for name, grid, blocks in [("default", 8192, 1), ("same_steps", 8192, 4), ("fine", 16384, 4)]:
        flags = [("stability-grid", grid)]
        if blocks > 1:
            flags.append(("stability-blocks", blocks))
        branch, report = run(cli, path, settings+flags)
        assert report.get("blocks_per_interval", 1) == blocks
        current = (branch["points"], branch["checkpoint"], branch["work_units"]-report["work_units"])
        if anchor is None:
            anchor = current
        assert anchor == current
        results[name] = dict(fine_grid=grid, blocks=blocks, work_units=report["work_units"],
                             estimates=report["points"])
    assert results["default"]["work_units"] < results["same_steps"]["work_units"] < results["fine"]["work_units"]
    for i in range(len(anchor[0])):
        for kind in ("coarse", "fine"):
            plain = results["default"]["estimates"][i][kind]
            split = results["same_steps"]["estimates"][i][kind]
            assert plain["scaled_endpoint_error"] == split["scaled_endpoint_error"]
            assert abs(plain["log_multiplier"] - split["log_multiplier"]) < 1e-8
    return anchor[0], dict(options=settings, trace_work_units=anchor[2], modes=results)


@lru_cache(maxsize=10)
def independent(mu):
    ref = vdp_reference(mu)
    orbit = reference_orbit(ref)
    times = np.arange(65)/64
    exact = orbit(ref["period"]*times[:-1]).T
    comparison = independent_reference(ref, times, exact)
    return ref, orbit, comparison


def control(point, estimate, count):
    ref, trajectory, comparison = independent(point["parameter"])
    nodes = trajectory(ref["period"]*np.arange(count)/count).T
    mismatch = float(np.max(np.abs(nodes-point["nodes"])))
    period_error = abs(ref["period"]-point["period"])
    log_error = abs(ref["log_multiplier"]-estimate["fine"]["log_multiplier"])
    assert estimate["stability"] == "stable" and estimate["transverse_multiplier"] > 0
    assert log_error < estimate["log_resolution_margin"]
    returns = nonlinear_return(point, ref)
    return dict(parameter=point["parameter"], period=point["period"], period_error=period_error,
                node_error=mismatch, reference_log=ref["log_multiplier"], log_error=log_error,
                radau_difference=comparison, **returns)


def radial(cli, path):
    path.write_bytes(REPELLER.encode("ascii"))
    cases = []
    for a, m in [(-25, 8), (-60, 16)]:
        settings = [("method", "multiple"), ("segments", m), ("vary", "a"),
                    ("param", f"a={a}"), ("period", 6.24), ("grid", 8192),
                    ("tol", 1e-10), ("ds", -.01), ("steps", 2)]
        points, study = modes(cli, path, settings)
        study["exact_logs"] = [2*math.tau*p["parameter"] for p in points]
        for name, result in study["modes"].items():
            for value, estimate in zip(study["exact_logs"], result["estimates"]):
                # The exact radial derivative on the unit circle is 2*a.
                assert abs(estimate["fine"]["log_multiplier"] - value) < 1e-6
                if name == "default" or a == -60:
                    assert estimate["stability"] == "unresolved" and estimate["message"]
                    assert estimate["transverse_multiplier"] is None
                else:
                    assert estimate["stability"] == "stable"
                    measured = math.log(estimate["transverse_multiplier"])
                    assert abs(measured-value) < estimate["log_resolution_margin"]
        if a == -60:
            assert "binary64" in study["modes"]["fine"]["estimates"][0]["message"]
        cases.append(study)
    return dict(model_sha256=digest(path), cases=cases)


def relaxation(cli):
    ref = vdp_reference(12.)
    x, y = ref["initial"]
    cases = []
    for m, grid in [(32, 4096), (32, 8192), (16, 8192)]:
        settings = [("method", "multiple"), ("segments", m), ("grid", grid),
                    ("vary", "mu"), ("param", "mu=12"), ("initial", f"x={x}"),
                    ("initial", f"y={y}"), ("period", 1.001*ref["period"]),
                    ("tol", 1e-9), ("ds", .025), ("steps", 2)]
        points, study = modes(cli, VDP, settings)
        results = study["modes"]
        for name in ("default", "same_steps"):
            for estimate in results[name]["estimates"]:
                assert estimate["stability"] == "unresolved" and estimate["message"]
                assert estimate["transverse_multiplier"] is None
        study["independent"] = [control(point, estimate, m)
                                for point, estimate in zip(points, results["fine"]["estimates"])]
        assert all(p["log_error"] < .001 for p in study["independent"])
        if m == 16:
            same_points, test = run(cli, VDP, settings+[("stability-grid", 16384), ("stability-blocks", 2)])
            assert same_points["points"] == points
            assert test["points"][0]["stability"] == "unresolved"
            assert test["points"][0]["coarse"]["projection_error_sum"] > .01
            study["two_blocks"] = test
        cases.append(study)
    # A finer diagnostic grid alone cannot remove the trajectory error.
    rough, refined = [study["independent"][0] for study in cases[:2]]
    assert rough["log_error"] > 10*refined["log_error"] > 0
    assert refined["log_error"] < 5e-5
    return dict(model_sha256=digest(VDP), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve()
    data = dict(cli_sha256=digest(cli), numpy=np.__version__, scipy=scipy.__version__)
    with tempfile.TemporaryDirectory() as d:
        data["radial"] = radial(cli, Path(d)/"radial.ode")
    data["van_der_pol"] = relaxation(cli)
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

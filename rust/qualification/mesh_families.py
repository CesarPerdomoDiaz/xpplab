"""Follow the physical galloping family on both nodal discretizations and integrate its nodes independently."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/studies/square-prism-galloping/prism.ode"


def integrate_prism(wind, period, initial, times=None):
    """Include the divergence integral for the planar transverse multiplier."""
    def rhs(t, state):
        q, v, _ = state
        s = v / wind
        aero = s*(2.69+s*s*(-168+s*s*(6270-59900*s*s)))
        slope = 2.69+s*s*(-3*168+s*s*(5*6270-7*59900*s*s))
        return [v, -q-.04*v+.0005*wind*wind*aero, -.04+.0005*wind*slope]

    ref = solve_ivp(rhs, [0, period], [*initial, 0.], t_eval=times,
                    method="DOP853", rtol=2e-12, atol=1e-13)
    assert ref.success
    return ref.y.T


def independent_turn(guess, auto):
    # On v=0 require return to q and v and a neutral transverse mode.
    # Check nearby amplitudes independently to distinguish the two extrema.
    def residual(z):
        q, wind, period = z
        return integrate_prism(wind, period, [q, 0.])[-1] - [q, 0., 0.]

    answer = root(residual, guess, tol=1e-10)
    assert answer.success and np.max(np.abs(answer.fun)) < 1e-9
    q, wind, period = map(float, answer.x)
    assert abs(wind - auto["parameter"]) < 4e-5
    assert abs(period - auto["period"]) < 1e-5
    sides = []
    for offset in (-.01, .01):
        amplitude = q + offset
        side = root(lambda z: residual([amplitude, *z])[:2], [wind, period], tol=1e-10)
        assert side.success and np.max(np.abs(side.fun)) < 1e-9
        log_mu = float(residual([amplitude, *side.x])[2])
        sides.append(dict(amplitude=amplitude, parameter=float(side.x[0]), log_mu=log_mu))
    assert sides[0]["log_mu"] * sides[1]["log_mu"] < 0
    return dict(amplitude=q, parameter=wind, period=period, sides=sides,
                residual=float(np.max(np.abs(answer.fun))))


def checkpoint_comparison(cli, turns):
    """Preselected schedule at comparable model work, including restart costs."""
    def run(points, segments, previous=None):
        args = [cli, "mesh-branch", SOURCE, "--param", "wind=45", "--initial", "q=4.5",
                "--steps", str(points)]
        if previous is None:
            args += ["--method", "collocation", "--segments", str(segments), "--grid", "384",
                     "--period", repr(math.tau), "--vary", "wind", "--ds", ".4"]
        else:
            args += ["--checkpoint", previous["checkpoint"], "--remesh", str(segments)]
        report = json.loads(subprocess.check_output(args, timeout=100))
        assert report["termination"] == "completed" and report["segments"] == segments
        assert report["checkpoint_index"] == points - 1 and len(report["points"]) == points
        assert report["work_units"] > 0
        if previous is not None:
            source = bytes.fromhex(previous["checkpoint"])
            assert report["restart_sha256"] == hashlib.sha256(source).hexdigest()
            old, new = report["mesh_checks"]
            assert old["intervals"] == previous["segments"] and new["intervals"] == segments
            assert new["accepted"] and new["tangent_alignment"] > .99
            assert previous["points"][-1]["parameter_tangent"] * report["points"][0]["parameter_tangent"] > 0
        return report

    def verify(branch):
        edges = np.asarray(branch["normalized_edges"])
        planes = branch["points"]
        assert edges.size == branch["segments"] + 1 and np.all(np.diff(edges) > 0)
        assert edges[0] == 0. and edges[-1] == 1.
        errors = []
        for p in planes:
            assert p["residual"] <= branch["tolerance"]
            nodes = np.asarray(p["nodes"])
            ref = integrate_prism(p["parameter"], p["period"], nodes[0], edges * p["period"])
            errors.append(float(np.max(np.abs(ref[:, :2] - np.vstack((nodes, nodes[0]))))))
        # Compare every node, including both representations of each restart.
        assert max(errors) < {32: 2e-4, 48: 5e-5, 64: 2e-5}[branch["segments"]]
        brackets = [[planes[i]["parameter"] for i in pair] for pair in branch["fold_brackets"]]
        return dict(intervals=branch["segments"], points=len(planes), work_units=branch["work_units"],
                    max_node_error=max(errors), mean_node_max=float(np.mean(errors)),
                    fold_brackets=brackets, mesh_checks=branch["mesh_checks"])

    # The 26th and 72nd points were selected before comparing the two paths.
    # Each resumed segment counts its recorrected anchor once.
    fixed = verify(run(114, 48))
    a = run(26, 32)
    b = run(47, 64, a)
    c = run(43, 32, b)
    assert b["fold_brackets"] == c["fold_brackets"] == [[0, 1]]
    stages = list(map(verify, [a, b, c]))
    assert sum(stage["points"] for stage in stages) - 2 == fixed["points"]
    work = sum(stage["work_units"] for stage in stages)
    assert abs(work / fixed["work_units"] - 1) < .02
    for brackets in (fixed["fold_brackets"], [pair for stage in stages for pair in stage["fold_brackets"]]):
        assert len(brackets) == len(turns) == 2
        for values, turn in zip(brackets, turns):
            assert min(abs(v - turn["parameter"]) for v in values) < .1
    return dict(grid=384, ds=.4, fixed=fixed, stages=stages, restart_work_units=work,
                max_restart_error=max(stage["max_node_error"] for stage in stages))


def auto_settings(turns):
    """Keep missed labels visible even if the run reached its requested bound."""
    import xpplab

    tight = dict(epss=1e-9, epsu=1e-9, epsl=1e-9, itmx=20, itnw=12)
    experiments = [{}, dict(ntst=120), dict(epss=1e-5), dict(epss=1e-6),
                   dict(epss=1e-7), dict(epss=1e-8), tight,
                   dict(tight, dsmax=.075, nmax=1800), dict(tight, ntst=120)]
    results = []
    for settings in experiments:
        with xpplab.load(SOURCE, backend="c") as model:
            hopf = model.auto.equilibria("wind").first("HB")
            branch = model.auto.continue_from(hopf, "periodic", normmax=45, **settings)
            labels = list(branch.special("LP"))
            # Match by distance, since either label can be absent.
            reported = []
            for label in labels:
                nearest = min(turns, key=lambda t: abs(t["parameter"] - label.value))
                reported.append(dict(parameter=label.value, period=label.period,
                                     difference=label.value - nearest["parameter"]))
            complete = len(labels) == len(turns) and all(
                min(abs(p.value - t["parameter"]) for p in labels) < 4e-5 for t in turns)
            results.append(dict(settings=settings, termination=branch.termination, points=len(branch),
                                reported=reported, both_turns_matched=complete))
    return results


def check_localization(branch, turns):
    """Reintegrate a corrected reversal through the original physical model."""
    assert branch["trace_termination"] == branch["termination"] == "completed"
    data = branch["turn_localization"]
    assert data["unresolved_bracket"] is None
    assert 0 < data["work_units"] < branch["work_units"]
    assert len(data["turns"]) == len(turns) == 2
    results = []
    for i, (found, ref) in enumerate(zip(data["turns"], turns)):
        assert found["kind"] == ("maximum", "minimum")[i]
        assert found["bracket"] == branch["fold_brackets"][i]
        assert found["width"] <= data["requested_width"] == 1e-6
        assert found["endpoint_slopes"][0] * found["endpoint_slopes"][1] <= 0.
        point = found["point"]
        nodes = np.asarray(point["nodes"])
        times = np.asarray(branch["normalized_edges"]) * point["period"]
        solved = integrate_prism(point["parameter"], point["period"], nodes[0], times)
        err = float(np.max(np.abs(solved[:, :2] - np.vstack((nodes, nodes[0])))))
        assert point["residual"] <= branch["tolerance"]
        assert abs(point["parameter_tangent"]) < 1e-6
        assert abs(point["parameter"] - ref["parameter"]) < 4e-5
        assert abs(point["period"] - ref["period"]) < 2e-5
        assert abs(solved[-1, 2]) < 1e-5
        assert err < (2e-4 if branch["segments"] == 32 else 2e-5)
        results.append(dict(kind=found["kind"], width=found["width"],
                            period=point["period"], parameter=point["parameter"],
                            wind_error=abs(point["parameter"] - ref["parameter"]),
                            node_error=err, log_mu=float(solved[-1, 2]),
                            residual=point["residual"], parameter_tangent=point["parameter_tangent"]))
    return results


def turn_convergence(cli, turns):
    """Hold arclength width fixed and test how changing the mesh affects the result."""
    def trace(method, segments, grid, passes):
        args = [cli, "mesh-branch", SOURCE, "--method", method, "--segments", str(segments),
                "--grid", str(grid), "--param", "wind=45", "--initial", "q=4.5", "--period", repr(math.tau),
                "--vary", "wind", "--ds", ".4", "--steps", "114", "--tol", "1e-12",
                "--turn-tol", "1e-6", "--redistributions", str(passes)]
        branch = json.loads(subprocess.check_output(args, timeout=100))
        found = check_localization(branch, turns)
        return dict(method=method, segments=segments, grid=grid, redistributions=passes,
                    tolerance=branch["tolerance"], turns=found,
                    work_units=branch["work_units"], turn_work_units=branch["turn_localization"]["work_units"])

    cases = [trace("multiple", 8, n, 0) for n in (128, 256)]
    cases += [trace("collocation", n, max(128, 2*n), 0) for n in (32, 64, 128)]
    cases += [trace("collocation", n, 2*n, 2) for n in (64, 128)]
    for coarse, fine in [(0, 1), (2, 3), (3, 4), (5, 6)]:
        for a, b in zip(cases[coarse]["turns"], cases[fine]["turns"]):
            assert a["node_error"] > 12 * b["node_error"]
        # Near neutral cycles the algebraic residual can dominate the wind
        # error. Compare the larger of the two wind discrepancies at each level.
        assert max(t["wind_error"] for t in cases[coarse]["turns"]) > (
            8 * max(t["wind_error"] for t in cases[fine]["turns"]))
    assert max(t["wind_error"] for t in cases[4]["turns"]) < 1e-8
    return cases


def study(cli, auto_receipt):
    reference = json.loads(auto_receipt.read_text(encoding="utf-8"))
    case = next(row for row in reference["special_points"] if row["name"] == "square_prism")
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert case["source_sha256"] == digest
    parents = [row["parameter"] for row in case["stock_auto"]]
    result = dict(source_sha256=digest, c_auto_folds=parents, cases=[])
    turns = [independent_turn(guess, auto) for guess, auto in zip(
        ([8.15, 54.58, 6.2833], [8.82, 36.8, 6.28335]), case["stock_auto"])]
    for method, segments, passes in [("multiple", 8, 0), ("collocation", 32, 0),
                                     ("collocation", 64, 0), ("collocation", 64, 2)]:
        args = [cli, "mesh-branch", SOURCE, "--method", method, "--segments", str(segments),
                "--grid", "128", "--param", "wind=45", "--initial", "q=4.5", "--period", repr(math.tau),
                "--vary", "wind", "--ds", ".4", "--steps", "114", "--turn-tol", "1e-6"]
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
                                    tolerance=branch["tolerance"], turns=check_localization(branch, turns),
                                    max_nodal_residual=max(p["residual"] for p in points), checks=checks))
    assert result["cases"][1]["max_independent_error"] > 10*result["cases"][2]["max_independent_error"]
    assert all(v["parameter"] < turns[0]["parameter"] for v in turns[0]["sides"])
    assert all(v["parameter"] > turns[1]["parameter"] for v in turns[1]["sides"])
    result["independent_turns"] = turns
    result["turn_convergence"] = turn_convergence(cli, turns)
    result["checkpoint_comparison"] = checkpoint_comparison(cli, turns)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--auto", type=Path, default=Path(__file__).with_name("cycle-v-periodic-mesh.json"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--auto-settings", action="store_true",
                        help="also measure C AUTO LP sensitivity with the installed xpplab package")
    args = parser.parse_args()
    data = study(args.cli.resolve(), args.auto)
    if args.auto_settings:
        data["auto_settings"] = auto_settings(data["independent_turns"])
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")

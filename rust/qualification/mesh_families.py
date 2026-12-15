"""Follow the physical galloping family on both nodal discretizations and integrate its nodes independently."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import root

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/studies/square-prism-galloping/prism.ode"
GUESSES = ([8.15, 54.58, 6.2833], [8.82, 36.8, 6.28335])


def integrate_prism(wind, period, initial, times=None, *, method="DOP853", rtol=2e-12, atol=1e-13):
    """Include the divergence integral for the planar transverse multiplier."""
    def rhs(t, state):
        q, v, _ = state
        s = v / wind
        aero = s*(2.69+s*s*(-168+s*s*(6270-59900*s*s)))
        slope = 2.69+s*s*(-3*168+s*s*(5*6270-7*59900*s*s))
        return [v, -q-.04*v+.0005*wind*wind*aero, -.04+.0005*wind*slope]

    ref = solve_ivp(rhs, [0, period], [*initial, 0.], t_eval=times,
                    method=method, rtol=rtol, atol=atol)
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


def clock_comparison(cli):
    """Check all coordinates against a varying-speed analytic limit cycle."""
    source = Path(__file__).with_name("variable-clock.ode")
    grid = 384

    def verify(branch):
        phase = math.tau * np.asarray(branch["normalized_edges"][:-1])
        cosine = np.cos(phase)
        periods, nodes = [], []
        for point in branch["points"]:
            a = point["parameter"]
            assert abs(a) < 1 and point["residual"] <= 1e-11
            s = math.sqrt(1 - a*a)
            periods.append(abs(point["period"] - math.tau / s))
            exact = np.column_stack((cosine - a, s * np.sin(phase))) / (1 - a*cosine)[:, None]
            nodes.append(float(np.max(np.abs(np.asarray(point["nodes"]) - exact))))
        return max(periods), max(nodes)

    def trace(count, target=None, guard=None):
        stages, branch = [], None
        for segment in range(10):
            # Four new points per segment. A rejected trial triggers a
            # finer restart from the last accepted point. Charge both runs.
            pending, remesh = 4, None
            while pending:
                args = [cli, "mesh-branch", source, "--steps", str(pending + 1)]
                if branch is None:
                    args += ["--method", "collocation", "--segments", str(count), "--grid", str(grid),
                             "--period", repr(math.tau/.6), "--vary", "a", "--ds", ".25", "--tol", "1e-11"]
                else:
                    args += ["--checkpoint", branch["checkpoint"]]
                    if remesh:
                        args += ["--remesh", str(remesh)]
                    elif target:
                        args += ["--target-defect", str(target)]
                if guard:
                    args += ["--guard-defect", str(guard)]
                # The CLI returns nonzero with valid JSON on a partial trace.
                run = subprocess.run(args, capture_output=True, timeout=100)
                assert run.stdout and not run.stderr, run.stderr
                branch = json.loads(run.stdout)
                points = branch["points"]
                assert points and branch["checkpoint_index"] == len(points) - 1
                pending -= len(points) - 1
                assert run.returncode == int(bool(pending))
                assert branch["termination"] == ("defect_limit" if pending else "completed")
                check = branch.get("defect_guard")
                score = rejected = None
                if guard:
                    assert check["target"] == guard
                    trials = check["checks"]
                    assert [c["accepted"] for c in trials] == [True] * len(points) + [False] * bool(pending)
                    scores = [max(c["scaled_defect"], c["scaled_integrated_defect"]) for c in trials]
                    score = max(scores[:len(points)])
                    assert score <= guard
                    if pending:
                        rejected = scores[-1]
                        remesh = check["suggested_intervals"]
                        assert rejected > guard and branch["segments"] < remesh <= grid // 2
                else:
                    assert check is None and not pending
                period, node = verify(branch)
                stages.append(dict(segment=segment, intervals=branch["segments"], points=len(points),
                                   work_units=branch["work_units"], max_period_error=period,
                                   max_node_error=node, max_accepted_defect=score, rejected_defect=rejected))
        n = 1 + sum(r["points"] - 1 for r in stages)
        assert n == 41 and .84 < points[-1]["parameter"] < .841
        return dict(start_intervals=count, target=target, guard=guard, points=n,
                    final_parameter=points[-1]["parameter"], stages=stages,
                    work_units=sum(r["work_units"] for r in stages),
                    max_period_error=max(r["max_period_error"] for r in stages),
                    max_node_error=max(r["max_node_error"] for r in stages))

    fixed = trace(128)
    coarse = trace(96)
    anchor = trace(128, 1e-4)
    guarded = trace(128, 1e-4, 1e-4)
    tighter = trace(128, 5e-5, 5e-5)
    assert abs(guarded["work_units"] / fixed["work_units"] - 1) < .06
    assert sum(r["rejected_defect"] is not None for r in guarded["stages"]) == 2
    for field in ("max_period_error", "max_node_error"):
        assert fixed[field] * 2.8 < coarse[field]
        assert fixed[field] < tighter[field] < guarded[field] < anchor[field] / 2
    assert fixed["max_period_error"] < 5e-6 and fixed["max_node_error"] < 2e-6
    assert guarded["max_period_error"] < 3e-5 and guarded["max_node_error"] < 1.5e-5
    return dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), ds=.25, grid=grid,
                fixed=fixed, coarse=coarse, anchor_only=anchor, guarded=guarded, tighter=tighter)


def reference_sensitivity(turns):
    """Separate the outer root tolerance and inner IVP error estimates."""
    checks = []
    for method, rtol, atol in (("DOP853", 2e-12, 1e-13), ("DOP853", 1e-13, 1e-14),
                               ("Radau", 1e-11, 1e-12)):
        def residual(z):
            q, wind, period = z
            end = integrate_prism(wind, period, [q, 0.], method=method, rtol=rtol, atol=atol)[-1]
            return end - [q, 0., 0.]

        solved = []
        for guess, ref in zip(GUESSES, turns):
            answer = root(residual, guess, tol=1e-11)
            assert answer.success and np.max(np.abs(answer.fun)) < 1e-10
            q, wind, period = map(float, answer.x)
            assert abs(wind - ref["parameter"]) < 1e-9 and abs(period - ref["period"]) < 1e-10
            solved.append(dict(amplitude=q, parameter=wind, period=period,
                               difference=wind - ref["parameter"],
                               residual=float(np.max(np.abs(answer.fun)))))
        checks.append(dict(method=method, rtol=rtol, atol=atol, root_tolerance=1e-11, turns=solved))
    return checks


def auto_settings(turns):
    """Distinguish LP labels from sampled reversals and independently check orbits."""
    import xpplab

    def point_data(p):
        start = [p.u0["Q"], p.u0["V"]]
        ref = integrate_prism(p.value, p.period, start)[-1]
        return dict(point=abs(p.point), parameter=p.value, period=p.period,
                    closure=float(np.max(np.abs(ref[:2] - start))), log_mu=float(ref[2]),
                    auto_multiplier_magnitudes=list(map(float, np.abs(p.multipliers))))

    def orbit_data(model, label):
        nearest = min(turns, key=lambda t: abs(t["parameter"] - label.value))
        table = model.auto.orbit(label)
        # Importing the orbit stores timestamps and states as binary32.
        # Compare over a complete physical period from the binary64 u0.
        times = np.asarray(table.t, dtype=float)
        assert np.all(np.diff(times) > 0) and times[0] == 0
        assert abs(times[-1] - label.period) < 1e-5
        samples = np.column_stack((table["Q"], table["V"]))
        start = [label.u0["Q"], label.u0["V"]]
        solved = integrate_prism(label.value, label.period, start,
                                 (times / times[-1]) * label.period)
        err = float(np.max(np.abs(solved[:, :2] - samples)))
        return dict(**point_data(label), label=label.label, difference=label.value - nearest["parameter"],
                    period_error=abs(label.period - nearest["period"]), rows=len(times),
                    max_table_error=err)

    tight = dict(epss=1e-9, epsu=1e-9, epsl=1e-9, itmx=20, itnw=12)
    experiments = [{}, dict(ntst=120), dict(epss=1e-5), dict(epss=1e-6),
                   dict(epss=1e-7), dict(epss=1e-8), dict(epss=1e-9),
                   dict(epss=1e-6, epsu=1e-6, epsl=1e-6),
                   dict(epss=1e-8, epsu=1e-8, epsl=1e-8),
                   dict(tight, ntst=30), tight, dict(tight, ntst=90), dict(tight, ntst=120),
                   dict(tight, ntst=180), dict(tight, dsmax=.075, nmax=1800),
                   dict(tight, ntst=120, dsmax=.075, nmax=1800)]
    results = []
    for settings in experiments:
        with xpplab.load(SOURCE, backend="c") as model:
            hopf = model.auto.equilibria("wind").first("HB")
            branch = model.auto.continue_from(hopf, "periodic", normmax=45, **settings)
            effective = model.auto.settings
            labels = list(branch.special("LP"))
            # A local reversal of the sampled parameter is a candidate for
            # further study even when no special-point label was written.
            rows = list(branch.points)
            geometry = []
            for a, b, c in zip(rows, rows[1:], rows[2:]):
                if (b.value - a.value) * (c.value - b.value) < 0:
                    geometry.append(dict(kind="maximum" if b.value > a.value else "minimum",
                                         lp_label=b.label if b.type == "LP" else None,
                                         neighborhood=list(map(point_data, [a, b, c]))))
            reported = [orbit_data(model, label) for label in labels]
            complete = len(labels) == len(turns) and all(
                min(abs(p.value - t["parameter"]) for p in labels) < 4e-5 for t in turns)
            results.append(dict(settings=settings, effective=effective, termination=branch.termination,
                                points=len(branch), reported=reported, both_turns_matched=complete,
                                sampled_reversals=geometry))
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
    turns = [independent_turn(guess, auto) for guess, auto in zip(GUESSES, case["stock_auto"])]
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
    result["clock_comparison"] = clock_comparison(cli)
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
    data["scipy"] = scipy.__version__
    data["cli_sha256"] = hashlib.sha256(args.cli.read_bytes()).hexdigest()
    if args.auto_settings:
        if os.environ.get("XPPLAB_ENGINE"):
            engine = Path(os.environ["XPPLAB_ENGINE"])
            data["engine_sha256"] = hashlib.sha256(engine.read_bytes()).hexdigest()
        data["reference_sensitivity"] = reference_sensitivity(data["independent_turns"])
        data["auto_settings"] = auto_settings(data["independent_turns"])
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")

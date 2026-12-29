"""Qualify verified two-turn switches against exact cycles, return maps and C AUTO."""
import argparse
import hashlib
from itertools import permutations
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
import time

import numpy as np
import scipy
from scipy.integrate import solve_ivp

import xpplab


HERE = Path(__file__).resolve().parent
SUPER = HERE.parents[1] / "tools/wasm_probe/fixtures/period_doubling.ode"
SUB = HERE / "period-doubling-sub.ode"
TAU = math.tau
PERIOD = 2*TAU
TOL = 1e-11
RADIUS = .01


def spectrum_error(modes, expected):
    """Match the four multipliers without identifying them by storage order."""
    assert len(modes) == len(expected) == 4
    return min(max(abs(z-w) for z, w in zip(order, expected)) for order in permutations(modes))


def spectrum(a, daughter):
    r = math.sqrt(a)
    if daughter:
        return (1., math.exp(-2*a*PERIOD), math.exp(-2*r*PERIOD),
                math.exp(-2*(r-.4)*PERIOD))
    return (1., math.exp(-2*a*TAU), -math.exp((-r-.4)*TAU), -math.exp((r-.4)*TAU))


def returns(a, state, sign):
    """Find positive crossings of the initial ray, independently of the Rust grid."""
    def vector_field(t, v):
        x, y, u, w = v
        radial = a - x*x - y*y
        rate = -.4 - sign*(u*u+w*w)
        return (radial*x - y, radial*y + x, (rate+x)*u + (y-.5)*w,
                (y+.5)*u + (rate-x)*w)

    # The Rust phase condition is tangent to the corrected parent. A finite
    # grid can start slightly off y=0. Always compare returns to the same ray.
    x0, y0 = state[:2]

    def section(t, v):
        return x0*v[1] - y0*v[0]

    section.direction = 1
    sol = solve_ivp(vector_field, (0., 2.2*TAU), state, events=section, dense_output=True,
                    method="DOP853", rtol=3e-13, atol=2e-15, max_step=.15)
    assert sol.success
    idx = sol.t_events[0] > TAU/4
    times, points = sol.t_events[0][idx], sol.y_events[0][idx]
    assert len(times) == 2 and np.all(points[:, 0]*x0 + points[:, 1]*y0 > 0) and np.isfinite(points).all()
    return times, points, sol.sol


def return_map(a, state, sign, daughter, samples=None):
    """Measure two-return closure and a section derivative at two spacings."""
    state = np.array(state)
    times, points, solution = returns(a, state, sign)
    end = int(daughter)
    derivatives = []
    for h in (1e-4, 5e-5):
        perturbation = np.array([0., 0., h, 0.])
        plus = returns(a, state+perturbation, sign)[1][end, 2]
        minus = returns(a, state-perturbation, sign)[1][end, 2]
        derivatives.append(float((plus-minus)/(2*h)))
    slope = (4*derivatives[1] - derivatives[0])/3
    expected = spectrum(a, daughter)[-1]
    result = dict(section_times=times.tolist(), section_u=points[:, 2].tolist(),
                  closure=float(np.linalg.norm(points[end]-state)),
                  first_return_gap=float(np.linalg.norm(points[0]-state)),
                  slopes=derivatives, extrapolated_slope=slope, expected_slope=expected,
                  slope_error=abs(slope-expected))
    assert abs(times[end]-(end+1)*TAU) < 2e-11
    if daughter:
        assert points[0, 2]*state[2] < 0 and points[1, 2]*state[2] > 0
    if samples:
        t, x = samples
        result["trajectory_error"] = float(np.max(np.abs(solution(t).T - np.asarray(x))))
    return result


def benchmark(fn, trials):
    durations = []
    initial = None
    for _ in range(trials):
        started = time.perf_counter_ns()
        current = fn()
        durations.append((time.perf_counter_ns()-started)/1e6)
        if initial is None:
            initial = current
        else:
            assert current == initial
    return initial, statistics.median(durations)


def verify(model, sign, grid, amplitude, trials):
    def run(**kw):
        return model.switch_period_doubling("a", TAU, amplitude, grid=grid, tol=TOL, **kw)

    plain, plain_ms = benchmark(run, trials)
    checked, verified_ms = benchmark(lambda: run(verify_radius=RADIUS), trials)
    assert checked["termination"] == "completed", (checked["stage"], checked["message"])
    assert checked["family"] == ("supercritical_like" if sign == 1 else "subcritical_like")
    assert checked["stability"] == ("stable" if sign == 1 else "unstable")
    assert all(checked[k] == value for k, value in plain.items())
    evidence = checked["verification"]
    assert [g["daughter_grid"] for g in evidence["grids"]] == [grid//2, grid]
    parent_errors, daughter_errors = [], []
    for g in evidence["grids"]:
        assert len(g["parent"]) == 5 and len(g["daughters"]) == 3
        assert abs(g["crossing_slopes"][1] + math.pi/.4) < .001
        for p in g["parent"]:
            a = p["parameter"]
            error = spectrum_error([complex(*z) for z in p["multipliers"]], spectrum(a, False))
            assert error < 3e-6
            parent_errors.append(error)
        for d in g["daughters"]:
            p, amp = d["point"], d["amplitude"]
            a = p["parameter"]
            assert abs(a-(.4 + sign*amp**2)**2) < 4e-7
            error = spectrum_error([complex(*z) for z in p["multipliers"]], spectrum(a, True))
            assert error < 1e-5
            daughter_errors.append(error)
    a = checked["orbit_parameter"]
    exact = (.4+sign*amplitude**2)**2
    exact_at_parameter = math.sqrt(sign*(math.sqrt(a)-.4))
    t = np.array(checked["times"])
    A = math.copysign(amplitude, checked["state"][2])
    expected = np.array([math.sqrt(exact)*np.cos(t), math.sqrt(exact)*np.sin(t),
                         A*np.cos(t/2), A*np.sin(t/2)]).T
    waveform_error = float(np.max(np.abs(expected-np.array(checked["samples"]))))
    section = return_map(a, checked["state"], sign, True, (t, checked["samples"]))
    critical = evidence["grids"][1]["daughters"][0]["point"]["critical_index"]
    measured = checked["multipliers"][critical][0]
    slope_error = abs(measured-section["extrapolated_slope"])
    assert abs(a-exact) < 3e-8 and abs(checked["period"]-PERIOD) < 1e-6
    assert max(section["closure"], section["trajectory_error"], waveform_error) < 1e-6
    assert max(section["slope_error"], slope_error) < 2e-6
    assert abs(section["first_return_gap"]-2*amplitude) < 1e-6
    metrics = dict(grid=grid, amplitude=amplitude, parameter=a, parameter_error=abs(a-exact),
                   amplitude_error_at_returned_parameter=abs(amplitude-exact_at_parameter),
                   period_error=abs(checked["period"]-PERIOD), waveform_error=waveform_error,
                   parent_spectrum_max_both_grids=max(parent_errors),
                   daughter_spectrum_max_both_grids=max(daughter_errors),
                   return_map=section, slope_error_vs_rust=slope_error,
                   work_units=checked["work_units"], family=checked["family"],
                   correction_ms=plain_ms, verified_ms=verified_ms)
    if grid == 512:
        fine = evidence["grids"][1]
        parents = [return_map(p["parameter"], p["state"], sign, False) for p in fine["parent"]]
        daughters = [return_map(d["point"]["parameter"], d["point"]["state"], sign, True)
                     for d in fine["daughters"]]
        assert max(p["slope_error"] for p in parents+daughters) < 2e-7
        assert max(p["closure"] for p in parents+daughters) < 2e-8
        metrics.update(parent_returns=parents, daughter_returns=daughters,
                       minimum_shift=evidence["minimum_shift"], crossing_slopes=fine["crossing_slopes"],
                       parameter_ratios=[d["parameter_ratio"] for d in fine["daughters"]],
                       multiplier_ratios=[d["multiplier_ratio"] for d in fine["daughters"]])
    return metrics


def node_error(nodes, radius, amplitude):
    x, y, u, _ = nodes[0]
    theta = math.atan2(y, x) + PERIOD*np.arange(len(nodes))/len(nodes)
    a = math.copysign(amplitude, u)
    exact = np.array([radius*np.cos(theta), radius*np.sin(theta), a*np.cos(theta/2), a*np.sin(theta/2)]).T
    return float(np.max(np.abs(np.asarray(nodes)-exact)))


def recover_mesh(model, point, sign, radius, amplitude):
    # A small defect and gap error do not imply small radial error. Check
    # the leading Hermite-Simpson bias independently, then start a fresh
    # shooting correction at the same parameter and compare all old phases.
    nodes = point["nodes"]
    h = PERIOD/len(nodes)
    radial = np.hypot(*np.asarray(nodes).T[:2])
    prediction_error = float(np.max(np.abs(radial - radius*(1+h**4/576))))
    assert prediction_error < 1e-8
    with model.fork() as fixed:
        fixed.set(a=point["parameter"])
        shot = fixed.periodic_multiple(point["period"], segments=32, grid=512, tol=TOL,
                                       nodes=nodes[::2])
    assert shot["termination"] == "completed"
    assert shot["orbit"]["stability"] == ("stable" if sign == 1 else "unstable")
    samples = shot["orbit"]["samples"][:-1:512//len(nodes)]
    assert len(samples) == len(nodes)
    period = abs(shot["period"]-PERIOD)
    wave = node_error(samples, radius, amplitude)
    assert period < 4e-8 and wave < 5e-8
    return prediction_error, period, wave


def continue_localized(model, sign):
    """Find a flip without giving the answer, then switch, continue and restart."""
    model.set(a=.12, x=math.sqrt(.12))
    parent = model.periodic_branch("a", TAU, .007, 25, grid=128)
    flip, = parent["special_points"]
    assert parent["termination"] == "completed" and flip["status"] == "localized"
    assert flip["kind"] == "period_doubling"
    c = flip["refined"]
    assert abs(c["parameter"]-.16) < 1e-9 and abs(c["period"]-TAU) < 2e-8
    model.set(a=c["parameter"], **dict(zip(model.variables, c["state"])))
    d = model.switch_period_doubling("a", c["period"], .05, verify_radius=RADIUS, grid=512, tol=TOL)
    assert d["termination"] == "completed"
    assert d["family"] == ("supercritical_like" if sign == 1 else "subcritical_like")
    model.set(a=d["orbit_parameter"], **dict(zip(model.variables, d["state"])))
    runs = []
    for method, n, period_limit in [("multiple", 32, 4e-8), ("collocation", 64, 3e-5)]:
        def segment(count):
            return model.periodic_mesh_branch(
                "a", d["period"], sign*.005, count, tol=TOL, segments=n, grid=512,
                method=method, nodes=d["samples"][:-1:512//n], min_half_period_separation=.05)
        prefix = segment(4)
        tail = model.periodic_mesh_branch(checkpoint=prefix["checkpoint"], points=4,
                                          min_half_period_separation=.05)
        whole = segment(7)
        assert all(r["termination"] == "completed" for r in (prefix, tail, whole))
        assert prefix["points"] + tail["points"][1:] == whole["points"]
        assert tail["checkpoint"] == whole["checkpoint"]
        errors, recoveries = [], []
        checks = whole["half_period_guard"]["checks"]
        assert len(checks) == len(whole["points"]) == 7
        for p, check in zip(whole["points"], checks):
            r = math.sqrt(p["parameter"])
            amp = math.sqrt(sign*(r-.4))
            wave_error = node_error(p["nodes"], r, amp)
            if method == "collocation":
                # Keep the failed raw accuracy target explicit as a negative control.
                assert wave_error > 5e-8
                recoveries.append(recover_mesh(model, p, sign, r, amp))
            else:
                assert wave_error < 5e-8
            errors.append((abs(p["period"]-PERIOD), abs(2*amp-check["minimum"]), wave_error))
            assert check["accepted"] and sign*(p["parameter"]-c["parameter"]) > 0
        period, gap, wave = map(max, zip(*errors))
        assert period < period_limit and gap < 5e-8
        data = dict(method=method, segments=n, points=len(checks), endpoint=checks[-1]["parameter"],
                    period_error=period, gap_error=gap, node_error=wave,
                    node_target_met=wave < 5e-8, work_units=whole["work_units"])
        if recoveries:
            bias, period2, wave2 = map(max, zip(*recoveries))
            data.update(radial_bias_prediction_error=bias, reshot_period_error=period2,
                        reshot_node_error=wave2, reshot_node_target_met=wave2 < 5e-8)
        runs.append(data)
    return dict(localized_parameter=c["parameter"], grid_shift=flip["parameter_mesh_shift"],
                switch_parameter=d["orbit_parameter"], branches=runs)


def auto_comparison(source, sign, rust):
    # AUTO owns temporary restart files. Keep them out of source directories.
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "flip.ode")
        path.write_bytes(source.read_bytes())
        with xpplab.load(path) as model:
            hopf = model.auto.equilibria("a").first("HB")
            parent = model.auto.continue_from(hopf, "periodic")
            flip = parent.first("PD")
            daughter = model.auto.continue_from(flip, "doubling", nmax=10, ds=.012, dsmax=.012)
            assert len(daughter) == 10 and abs(flip.value-.16) < 1e-9
            assert abs(flip.period-TAU) < 1e-9
            # The first daughter point repeats the parent, with no spectrum.
            assert daughter[0].stability_description == "unknown"
            comparisons = []
            for index in [1, 4, 8]:
                p = daughter[index]
                amp = math.hypot(p.u0["U"], p.u0["V"])
                d = rust.switch_period_doubling("a", TAU, amp, grid=512, tol=TOL, verify_radius=RADIUS)
                assert d["termination"] == "completed"
                assert p.stability_description == d["stability"]
                exact = (.4+sign*amp**2)**2
                modes = [complex(*z) for z in d["multipliers"]]
                c_error = spectrum_error(p.multipliers, spectrum(p.value, True))
                discrepancy = spectrum_error(modes, p.multipliers)
                assert abs(p.value-exact) < 2e-8 and abs(d["orbit_parameter"]-p.value) < 2e-8
                assert abs(p.period-d["period"]) < 1e-7
                assert c_error < 5e-7 and discrepancy < 5e-7
                comparisons.append(dict(index=index, amplitude=amp, c_parameter=p.value,
                                        rust_parameter=d["orbit_parameter"], parameter_error=abs(p.value-exact),
                                        period_error=abs(p.period-d["period"]), stability=p.stability_description,
                                        c_spectrum_error=float(c_error), spectrum_disagreement=float(discrepancy)))
            return dict(parent_parameter=flip.value, parent_period=flip.period,
                        parent_stop=parent.termination, daughter_stop=daughter.termination,
                        comparisons=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--engine", type=Path, help="C reference library for AUTO comparisons")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.trials <= 30:
        parser.error("use 1 to 30 timing trials")
    if args.engine:
        os.environ["XPPLAB_ENGINE"] = str(args.engine.resolve())
    result = dict(cli_sha256=hashlib.sha256(args.cli.read_bytes()).hexdigest(),
                  scipy=scipy.__version__, numpy=np.__version__, tolerance=TOL,
                  trials=args.trials, verification_radius=RADIUS, cases=[])
    if args.engine:
        result["engine_sha256"] = hashlib.sha256(args.engine.read_bytes()).hexdigest()
    for source, sign in [(SUPER, 1), (SUB, -1)]:
        with xpplab.load(source, backend="rust", transport="cli", rust_executable=args.cli) as model:
            model.set(a=.16, x=.4)
            study = dict(source=source.name, source_sha256=model.source_sha256, sign=sign)
            runs = [verify(model, sign, n, .05, args.trials) for n in (256, 512, 1024)]
            for low, high in zip(runs, runs[1:]):
                for key in ["period_error", "parameter_error", "waveform_error"]:
                    assert high[key] < low[key]/8, (key, low[key], high[key])
            study["runs"] = runs
            with model.fork() as branch:
                study["continuation"] = continue_localized(branch, sign)
            if args.engine:
                study["auto"] = auto_comparison(source, sign, model)
            print(source.name, study.get("auto", "AUTO skipped"))
            print("Mesh checks", study["continuation"])
            for r in runs:
                print(*(r[k] for k in ["grid", "period_error", "parameter_error", "waveform_error",
                                        "slope_error_vs_rust", "work_units", "correction_ms", "verified_ms"]))
            result["cases"].append(study)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

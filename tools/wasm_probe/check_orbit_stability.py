"""Check AUTO's periodic stability against the planar Morris–Lecar equations.

Run on the directory written by compare_auto.mjs for lecar.ode, set hopf.
SciPy independently solves a periodic boundary-value problem. Neither
AUTO's multipliers nor its stability bits seed the reference solution.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_bvp, solve_ivp
from scipy.optimize import brentq


def kinetics(v):
    """Steady gate probabilities and recovery rate for the shipped hopf set."""
    m = (1 + np.tanh((v + .01) / .15)) / 2
    n = (1 + np.tanh(v / .3)) / 2
    rate = .2 * np.cosh(v / .6)
    return m, n, rate


def field(v, w, current):
    m, n, rate = kinetics(v)
    return np.array([current + .5 * (-.5 - v) + 2*w*(-.7 - v) - 1.1*m*(v - 1),
                     rate * (n - w)])


def recovery_at_speed(v, speed, current):
    """Solve the voltage equation for w at a specified voltage derivative."""
    m, _, _ = kinetics(v)
    return (speed - current - .5*(-.5 - v) + 1.1*m*(v - 1)) / (2*(-.7 - v))


def divergence(v, w):
    m, _, rate = kinetics(v)
    dm = 2*m*(1-m)/.15
    return -.5 - 2*w - 1.1*(dm*(v - 1) + m) - rate


def trace_at_reported_peak(current, vmax, vmin, period):
    """Integrate the raw sample for one reported period without imposing closure."""
    initial = [vmax, recovery_at_speed(vmax, 0, current), 0.]

    def rhs(t, state):
        v, w, _ = state
        dv, dw = field(v, w, current)
        return [dv, dw, divergence(v, w)]

    ivp = solve_ivp(rhs, (0, period), initial, method="DOP853", rtol=3e-12, atol=2e-14,
                    max_step=period/64, t_eval=np.linspace(0, period, 1025))
    if not ivp.success:
        raise ValueError(f"Reported-peak initial-value problem failed: {ivp.message}")
    excursion = vmax-vmin
    final = ivp.y[:, -1]
    minimum = float(min(ivp.y[0]))
    return {"minimum_voltage": minimum, "minimum_error_fraction": abs(minimum-vmin)/excursion,
            "closure_fraction": float(np.max(np.abs(final[:2]-initial[:2]))/excursion),
            "log_determinant": float(final[2]), "determinant": float(np.exp(final[2]))}


def orbit(current, vmax, vmin, period, *, coordinate="peak"):
    """Fix one physical coordinate and solve for the rest of the periodic orbit."""
    midpoint = (vmax + vmin)/2
    amplitude = (vmax - vmin)/2
    center = np.array([midpoint, recovery_at_speed(midpoint, 0, current)])
    phase = np.linspace(0, 1, 101)
    voltage = midpoint + amplitude * np.cos(2*np.pi*phase)
    speed = -amplitude * (2*np.pi/period) * np.sin(2*np.pi*phase)
    seed = np.array([voltage, recovery_at_speed(voltage, speed, current)])
    if amplitude > .14:
        # Relaxation cycles are far from sinusoidal. Refine a one-period IVP
        # seed with the same boundary conditions as for the near-Hopf cycles.
        starting_state = [vmax, recovery_at_speed(vmax, 0, current)]
        ivp = solve_ivp(lambda t, y: field(*y, current), [0, period], starting_state,
                        t_eval=phase*period, method="DOP853", rtol=5e-10, atol=5e-12)
        if not ivp.success:
            raise ValueError(f"Orbit seed failed: {ivp.message}")
        seed = ivp.y

    def rhs(t, y, free):
        i, T = free
        v, w = center[:, None] + amplitude*y
        return (T/amplitude)*field(v, w, i)

    def boundary(left, right, free, fixed_coordinate):
        v, w = center + amplitude*left
        i, T = free
        fixed = {"current": (i-current)/amplitude, "peak": (v-vmax)/amplitude,
                 "period": (T-period)/period}[fixed_coordinate]
        return np.r_[left-right, fixed, field(v, w, i)[0]/amplitude]

    # Scaling by the measured excursion prevents an equilibrium from meeting
    # the small-amplitude boundary conditions through an absolute tolerance.
    seed = (seed-center[:, None])/amplitude
    p = [current, period]
    if coordinate == "period":
        # A prescribed period also admits equilibria. First obtain a cycle
        # with a nonzero prescribed peak in this very sharp canard region.
        initial = solve_bvp(rhs, lambda a,b,p: boundary(a,b,p,"peak"), phase, seed,
                            p=p, tol=1e-6, max_nodes=10000)
        if not initial.success:
            raise ValueError(f"Fixed-peak orbit seed failed: {initial.message}")
        phase, seed, p = initial.x, initial.y, initial.p
    bvp = solve_bvp(rhs, lambda a,b,p: boundary(a,b,p,coordinate), phase, seed,
                    p=p, tol=3e-9, bc_tol=3e-9, max_nodes=12000)
    if not bvp.success:
        raise ValueError(f"Periodic boundary-value problem failed: {bvp.message}")
    i, T = bvp.p
    def integrate_trace(order):
        nodes, weights = np.polynomial.legendre.leggauss(order)
        half = np.diff(bvp.x)/2
        middle = bvp.x[:-1] + half
        t = (middle[:, None] + half[:, None]*nodes).ravel()
        v, w = center[:, None] + amplitude*bvp.sol(t)
        return T * np.sum(half[:, None]*weights*divergence(v,w).reshape(len(half), order))
    # In a planar autonomous system the phase multiplier is one. Liouville's
    # identity therefore gives log(mu_transverse) = integral div(f) dt.
    log_mu = integrate_trace(8)
    quad_delta = abs(log_mu - integrate_trace(4))
    v, w = center[:, None] + amplitude*bvp.sol(np.linspace(0, 1, 1201))
    new_max, new_min = max(v), min(v)
    # A shared anchor between mesh points starts from a linear interpolation
    # of their extrema, whose curvature error exceeds tabulation error.
    seed_tolerance = .10 if coordinate == "current" else .015
    if (new_max-v[0] > 1e-8 or new_max-new_min < amplitude or
            abs(i-current) > 2e-5 or abs(T-period) > seed_tolerance*period or
            max(abs(new_min-vmin), abs(new_max-vmax)) > max(seed_tolerance*amplitude, 3e-5)
            or quad_delta > 3e-8):
        raise ValueError("Reference did not resolve the candidate cycle's geometry and period")
    return {"current": float(i), "vmax": float(new_max), "vmin": float(new_min),
            "period": float(T), "log_mu": float(log_mu), "transverse": float(np.exp(log_mu)),
            "quadrature_delta": float(quad_delta)}


def read_periodic(directory, name):
    diagram = np.loadtxt(directory / f"auto-{name}.dat", ndmin=2)
    spectra = np.loadtxt(directory / f"auto-{name}.spectra", ndmin=2)
    if (diagram.shape[1] != 9 or spectra.shape[1] != 6 or
            not np.isfinite(diagram).all() or not np.array_equal(diagram[:,:2], spectra[:,:2])):
        raise ValueError(f"{name}: mismatched diagrams or spectra")
    periodic = diagram[:,0] < 0
    return diagram[periodic], spectra[periodic]


def bracket(diagram, current, low, high):
    """Locate a physical branch crossing by current and peak-to-peak voltage."""
    excursion = diagram[:,6]-diagram[:,7]
    for k in range(len(diagram)-1):
        if diagram[k,0] != diagram[k+1,0] or min(abs(diagram[k:k+2,1])) == 1:
            continue
        a,b = diagram[k:k+2,4]
        if (min(a,b) <= current <= max(a,b) and a != b and
                low < excursion[k] < high and low < excursion[k+1] < high):
            weight = (current-a)/(b-a)
            return k, (1-weight)*diagram[k] + weight*diagram[k+1]
    raise ValueError(f"No crossing of I={current} with voltage excursion in ({low}, {high})")


def lower_fold(seed):
    """Find the marginal orbit and check the turn in current on either side."""
    i, vmax, vmin = seed[[4,6,7]]

    def at_period(period):
        return orbit(i, vmax, vmin, period, coordinate="period")

    T = brentq(lambda period: at_period(period)["log_mu"], 25.68, 25.88, xtol=2e-10)
    left, fold, right = [at_period(t) for t in (T-.01, T, T+.01)]
    if not (left["transverse"] < 1 < right["transverse"] and
            min(left["current"], right["current"]) > fold["current"] and
            abs(fold["log_mu"]) < 1e-8):
        raise ValueError("Reference did not resolve the lower fold of periodic orbits")
    return {"marginal_orbit": fold, "shorter_period": left, "longer_period": right}


def check_directory(directory):
    result = {"branches": {}, "problems": []}
    for name in ("native", "wasm"):
        diagram, spectra = read_periodic(directory, name)
        checked = {}
        excluded = []
        problems = result["problems"]
        def verify(k, coordinate=None):
            if k in checked:
                return
            row = diagram[k]
            i, vmax, vmin, period = row[[4,6,7,8]]
            entry = {"row": int(k+1), "branch": int(row[0]), "signed_point": int(row[1]),
                     "type": int(row[2]), "label": int(row[3]), "parameter": float(i),
                     "vmax": float(vmax), "vmin": float(vmin), "period": float(period)}
            checked[k] = entry
            try:
                # Near Hopf, the printed current can lose the offset from
                # the bifurcation. On large cycles the sampled extremum can
                # lie below the continuous peak. Hold the better coordinate.
                coordinate = coordinate or ("current" if vmax-vmin > .2 else "peak")
                ref = orbit(i, vmax, vmin, period, coordinate=coordinate)
                ev = spectra[k,2::2] + 1j*spectra[k,3::2]
                if not np.isfinite(ev).all():
                    raise ValueError("Missing or nonfinite ordinary-cycle multipliers")
                # FLOWKM puts its deflated phase direction in slot zero.
                # Its residual sometimes exceeds the physical distance from
                # the transverse multiplier to 1; reordering would swap them.
                phase, transverse = ev
                mu = ref["transverse"]
                distance = abs(mu-1)
                # The phase and transverse eigenvalues coalesce at Hopf.
                # Near unity, assess error on the distance to the unit circle.
                # For strongly stable cycles this tests stability rather than
                # relative digits in a very small multiplier.
                tolerance = max(3e-7, .05*distance)
                if coordinate == "period" and abs(row[2]) % 10 == 5:
                    # The detected fold is a coarse collocation orbit. Its
                    # period selects a nearby exact cycle in the canard
                    # family; the exact fold itself is always marginal.
                    # Permit 1.5 percentage points on these located orbits,
                    # and require two ordinary controls outside this band.
                    tolerance = .015
                entry.update(reference=ref, reported_stable=bool(row[1]<0),
                             reported_phase=[float(phase.real), float(phase.imag)],
                             reported_transverse=[float(transverse.real), float(transverse.imag)],
                             phase_error=float(abs(phase-1)), transverse_error=float(abs(transverse-mu)))
                expected = mu
                if coordinate == "peak" and distance <= 3e-7:
                    # Near Hopf the printed current and peak can correspond
                    # to different sides of the bifurcation. Check the trace
                    # on the trajectory at the printed current and period.
                    # Keep the fixed-peak periodic solve for the physical
                    # stability resolution and record both comparisons.
                    raw = trace_at_reported_peak(i, vmax, vmin, period)
                    entry["raw_initial_value"] = raw
                    expected = raw["determinant"]
                    raw["reported_error"] = float(abs(transverse-expected))
                    if not (raw["closure_fraction"] <= .01 and raw["minimum_error_fraction"] <= .01):
                        raise ValueError("Reported-peak trajectory misses closure or minimum "
                                         "by more than 1% of the voltage excursion")
                # The phase estimate is a separate collocation diagnostic;
                # AUTO's own rejection threshold for its residual is 0.05.
                if not (abs(transverse-expected)<=tolerance and abs(phase-1)<=.001):
                    raise ValueError(f"expected {expected:.12g}, got transverse {transverse!s}, phase {phase!s}")
                resolution = tolerance if coordinate == "period" and abs(row[2]) % 10 == 5 else 3e-7
                if distance <= resolution:
                    entry["classification"] = "unresolved at the oracle comparison tolerance"
                    return
                if (row[1]<0) != (mu<1):
                    raise ValueError(f"expected transverse {mu:.12g}, got {transverse!s}, phase {phase!s}, "
                                     f"reported stable={bool(row[1]<0)}")
                entry["classification"] = "stable" if mu<1 else "unstable"
            except ValueError as exc:
                entry["error"] = str(exc)
                problems.append(f"{name} periodic row {k+1}: {exc}")

        anchors = {}
        for label,low,high in [("inner",.02,.16),("outer",.55,.75)]:
            k, seed = bracket(diagram, .26, low, high)
            # Compare at exactly the same physical current on each branch,
            # as well as against the raw plotted samples on both sides.
            ref = orbit(.26, *seed[[6,7,8]], coordinate="current")
            anchors[label] = ref
            if (ref["log_mu"]<0) != (label=="outer"):
                problems.append(f"{name} {label} reference branch has the wrong geometry or stability")
            verify(k)
            verify(k+1)

        # At a fold the same current can select two physically different
        # cycles. Period parametrizes this neighborhood without the turn.
        # Compare actual LP samples, and ordinary cycles on both sides.
        near_fold = (abs(diagram[:,4]-.2484135)<2e-5) & (abs(diagram[:,6]-.183)<.025)
        fold_samples = np.flatnonzero(near_fold & (abs(diagram[:,2]) % 10 == 5) &
                                      (abs(diagram[:,8]-25.78)<.12))
        if not len(fold_samples):
            problems.append(f"{name}: no located lower folds in the canard region")
        elif "lower_fold_reference" not in result:
            result["lower_fold_reference"] = lower_fold(diagram[fold_samples[0]])
        for k in fold_samples:
            verify(int(k), coordinate="period")
        fold_controls = {}
        for label,sign in [("stable",-1), ("unstable",1)]:
            fold_period = result.get("lower_fold_reference", {}).get("marginal_orbit", {}).get("period", 25.78)
            offsets = sign*(diagram[:,8]-fold_period)
            indices = np.flatnonzero(near_fold & (diagram[:,2]==0) & (offsets>.10) & (offsets<1.2))
            if not len(indices):
                problems.append(f"{name}: no resolved ordinary {label} lower-fold control")
                continue
            k = int(indices[np.argmin(offsets[indices])])
            verify(k, coordinate="period")
            fold_controls[label] = k+1
            if checked[k].get("classification") != label:
                problems.append(f"{name} row {k+1}: lower-fold {label} side unresolved")

        weak = []
        for k, row in enumerate(diagram):
            excursion = row[6]-row[7]
            if .2614 < row[4] < .2626 and 0 <= excursion < .04 and row[8] > 0:
                if abs(row[1]) == 1 or excursion <= 1e-9:
                    excluded.append({"row": k+1, "reason": "restart or unresolved voltage excursion at Hopf"})
                else:
                    verify(k)
                    weak.append(k)
        resolved = sum(checked[k].get("classification")=="unstable" for k in weak)
        close = sum(checked[k].get("classification") == "unstable"
                    and 3e-7 < checked[k]["reference"]["transverse"] - 1 < .01 for k in weak)
        if not close:
            problems.append(f"{name}: no resolved transverse multiplier within 0.01 above one")
        result["branches"][name] = {"at_current_0.26": anchors, "near_hopf_samples": len(weak),
                                    "resolved_weak_unstable": resolved, "resolved_within_0.01": close,
                                    "lower_fold_sample_rows": [int(k+1) for k in fold_samples],
                                    "lower_fold_ordinary_controls": fold_controls, "excluded": excluded,
                                    "rows": list(checked.values())}

    for label in ("inner","outer"):
        a,b = (result["branches"][source]["at_current_0.26"][label] for source in ("native","wasm"))
        for key in ("period","vmax","vmin","log_mu"):
            if abs(a[key]-b[key])>2e-6:
                result["problems"].append(f"Different {label} cycles at I=.26: {key}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with the native and WebAssembly diagrams and spectra")
    parser.add_argument("--output", type=Path, help="optional JSON file with all checked physical orbits")
    options = parser.parse_args()
    report = check_directory(options.directory)
    if options.output:
        options.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for source, branch in report["branches"].items():
        print(f"{source}: {len(branch['rows'])} tested rows, {branch['resolved_weak_unstable']} "
              f"resolved weakly unstable cycles, {len(branch['excluded'])} collapsed candidates")
    if report["problems"]:
        raise SystemExit("\n".join(report["problems"]))

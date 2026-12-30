"""Audit the dimensionless Wilson–Cowan teaching model with SciPy.

Run from a checkout with the native engine, NumPy and SciPy installed.
The independent equations below use a logistic response. No derivatives,
orbits, root guesses or multipliers come from XPPAUT's implementation.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import hashlib
import platform
import sys
from math import exp, log, pi, sqrt, tau
from pathlib import Path

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import root

import xpplab as xs


MODEL = Path(__file__).resolve().parents[2] / "classics" / "wilson_cowan.ode"
ACCURACY = dict(epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12, npr=500)
TOLERANCES = dict(rtol=3e-12, atol=3e-14)
START = (.27, .25)


def field(p, q=0.):
    """Use a different formula from the .ode file and integrate the divergence."""
    def f(t, state):
        u, v = state[:2]
        a = 1 / (1 + 3*exp(-12*(u-.25) + 8*(v-.25) - p))
        b = 1 / (1 + 3*exp(-8*(u-.25) + (4/3)*(v-.25) - q))
        if len(state) == 2:
            return [a-u, b-v]
        return [a-u, b-v, 12*a*(1-a) - (4/3)*b*(1-b) - 2]
    return f


def integrate(rhs, end, y=START, method="DOP853", **kw):
    sol = solve_ivp(rhs, (0., end), y, method=method, **TOLERANCES, **kw)
    if not sol.success or sol.t[-1] != end or not np.isfinite(sol.y).all():
        raise RuntimeError(f"Incomplete independent {method} integration. {sol.message}")
    return sol


def analytic_hopf(v):
    """Return (u, drive, bias, omega²) on trace zero, lower u sheet."""
    b = v*(1-v)
    a = 1/6 + b/9
    u = .5 - sqrt(.25 - a)
    p = log(3*u/(1-u)) - 12*(u-.25) + 8*(v-.25)
    q = log(3*v/(1-v)) - 8*(u-.25) + 4*(v-.25)/3
    return np.array([u, p, q, 48*a*b - 1])


def double_zero():
    b = sqrt(3)/2 - 3/4
    v = .5 - sqrt(.25 - b)
    u, p, q, w2 = analytic_hopf(v)
    a = u*(1-u)
    # After solving the equilibrium equations for p,q, differentiate the
    # reduced trace and determinant with respect to the two rates.
    transversality = a*b * (576*a + 64*b) * (1-2*u)*(1-2*v)
    return dict(u=u, v=v, drive=p, bias=q, omega_squared=w2,
                augmented_determinant=transversality)


def time_and_equilibrium():
    records = []
    for drive in (-.08, .08):
        rhs = field(drive)
        steady = root(lambda z: rhs(0, z), (.25, .25), tol=1e-12)
        if not steady.success or max(abs(steady.fun)) > 1e-12:
            raise RuntimeError("The reference equilibrium did not converge")
        u, v = steady.x
        a, b = u*(1-u), v*(1-v)
        eigenvalues = np.linalg.eigvals([[12*a-1, -8*a], [8*b, -1-4*b/3]])
        dense = integrate(rhs, 32, dense_output=True)
        reference = dense.sol(32)
        crosscheck = integrate(rhs, 32, method="Radau").y[:, -1]
        with xs.load(MODEL) as model:
            model.set(drive=drive, newt_tol=1e-11, jac_eps=1e-7)
            equilibrium = model.equilibrium({"u": .25, "v": .25})
            errors = []
            divisions = (2, 4, 8, 16, 32, 64)
            for n in divisions:
                out = model.run(dt=1/n, total=32, u=START[0], v=START[1])
                t = np.arange(32*n+1)/n
                if not np.array_equal(out.t, t):
                    raise RuntimeError("Native output is incomplete or off the requested binary grid")
                values = np.stack((out["U"], out["V"]))
                errors.append(float(np.max(np.abs(values-dense.sol(t)))))
        records.append(dict(drive=drive, equilibrium=steady.x.tolist(),
                            equilibrium_error=max(abs(steady.x - [equilibrium.values["U"], equilibrium.values["V"]])),
                            stability=equilibrium.kind,
                            spectral_abscissa=max(eigenvalues.real),
                            eigenvalue_error=max(abs(np.sort_complex(eigenvalues) -
                                                     np.sort_complex(equilibrium.eigenvalues))),
                            dop853_radau=max(abs(reference-crosscheck)),
                            steps=[1/n for n in divisions], uniform_errors=errors,
                            observed_orders=np.log2(np.array(errors[:-1])/errors[1:]).tolist()))
    return records


def reference_cycle(p):
    """Locate a return to the rising section u=.25 away from the steady state."""
    f = field(p)

    def crossing(t, y):
        return y[0] - .25

    crossing.direction = 1
    transient = integrate(f, 210., events=crossing)
    times = transient.t_events[0]
    if len(times) < 3:
        raise RuntimeError("The reference integration did not cross the chosen section repeatedly")
    guess = (transient.y_events[0][-1, 1], times[-1] - times[-2])

    def residual(z):
        initial = [.25, z[0]]
        return integrate(f, z[1], initial).y[:, -1] - initial

    closed = root(residual, guess, tol=1e-10)
    v0, period = closed.x
    start = [.25, v0, 0.]
    if (not closed.success or max(abs(closed.fun)) > 2e-11 or not 6 < period < 9
            or f(0, start)[0] < .01):
        raise RuntimeError("No nontrivial transverse return under independent shooting")

    # A planar autonomous cycle has one neutral multiplier. Liouville's
    # formula gives the other one from the trace integral around the cycle.
    orbit = integrate(f, period, start, events=lambda t, y: f(t, y)[0])
    extrema = orbit.y_events[0][:, 0]
    if len(extrema) != 2 or np.ptp(extrema) < .1:
        raise RuntimeError("Expected one resolved oscillation per return")
    endpoint = orbit.y[:, -1]
    other = integrate(f, period, start, method="Radau").y[:, -1]
    return dict(period=period, transverse=exp(endpoint[2]), u_min=min(extrema), u_max=max(extrema),
                period_residual=max(abs(closed.fun)), dop853_radau=max(abs(endpoint-other)))


def periodic(ntst, *, ncol=4, iad=None):
    with xs.load(MODEL) as model:
        model.set(drive=-.08)
        mesh = {"ntst": ntst, "ncol": ncol}
        if iad is not None:
            mesh["iad"] = iad
        d = model.auto.equilibria("drive", **mesh, **ACCURACY)
        branch = model.auto.continue_from(d.first("HB"), "periodic", nmax=100,
                                          parmax=.084, dsmax=.012, ds=.002)
        p = branch[-1]
        reference = reference_cycle(p.value)
        multipliers = sorted(p.multipliers, key=lambda x: abs(x-1))
        if len(multipliers) != 2:
            raise RuntimeError("AUTO did not supply the planar spectrum")
        # Check both the full-precision branch state and the stored trajectory.
        orbit = model.auto.orbit(p)
        initial = [p.u0["U"], p.u0["V"]]
        closed = integrate(field(p.value), p.period, initial)
        return dict(ntst=ntst, ncol=ncol, iad=iad, points=len(branch), drive=p.value,
                    stop=p.termination,
                    reported_stability=p.stability_description, reference=reference,
                    period_error=abs(p.period-reference["period"]),
                    neutral_error=abs(multipliers[0]-1),
                    transverse_error=abs(multipliers[1]-reference["transverse"]),
                    extrema_error=max(abs(p.umin["U"]-reference["u_min"]),
                                      abs(p.umax["U"]-reference["u_max"])),
                    closure=max(abs(closed.y[:, -1]-initial)),
                    stored_period_error=abs(float(orbit.t[-1])-reference["period"]))

def hopf_path(nmax, ds=-.02):
    """Audit the original curve at each stored v, including the final point."""
    with xs.load(MODEL) as model:
        model.set(drive=-.08)
        d = model.auto.equilibria("drive", **ACCURACY)
        hb = d.first("HB")
        sign = model.auto.hopf_criticality(hb)
        c = model.auto.continue_from(hb, "two-parameter", second="bias",
                                     ds=ds, dsmax=.08, parmin=-1.05, parmax=1., nmax=nmax)
        discrepancies = []
        for point in c:
            if not point.hopf_curve or point.type == "MX" or point.period <= 0:
                raise RuntimeError(f"Unresolved row at {point.index}")
            got = np.array([point.u0["U"], point.value, point.value2, (tau/point.period)**2])
            discrepancies.append(abs(got-analytic_hopf(point.u0["V"])))
        end = c[-1]
        answer = dict(ds=ds, nmax=nmax, size=len(c), stop=c.termination,
                      hopf_drive=hb.value, hopf_period_error=abs(hb.period-8*pi/sqrt(11)),
                      criticality=sign.classification,
                      max_curve_errors=np.max(discrepancies, axis=0).tolist(),
                      end_omega=tau/end.period, end_drive=end.value, end_bias=end.value2)
        if ds < 0:
            limit = double_zero()
            estimate = model.auto.double_zero(end)
            error = max(abs(limit[k.lower()] - val) for k, val in
                        {**estimate.parameters, **estimate.state}.items())
            answer.update(double_zero=asdict(estimate), max_limit_error=error)
        return answer


def failed_measures(r):
    """No missing, negative or nonfinite errors may satisfy a bound."""
    fine = r["ntst"] >= 60
    limits = {"period_error": 1e-9 if fine else 5e-8,
              "transverse_error": 1e-9 if fine else 2e-7,
              "neutral_error": 1e-8, "closure": 3e-9, "stored_period_error": 4e-7,
              "extrema_error": 4e-6 if fine else 8e-5}
    return [k for k, limit in limits.items() if not 0 <= r[k] < limit]


def periodic_study(intervals):
    """Test the original mesh, then verify every size at the highest supported order.

    AUTO reports extrema over the stored samples. Adaptive mesh placement can
    alter their error even on an already well-closed orbit. A fixed phase grid
    allows a separate order-refinement check without changing the branch step.
    """
    attempts, qualified = [], []
    for n in intervals:
        original = periodic(n)
        original["failed_measures"] = failed_measures(original)
        attempts.append(original)
        # Recompute independently, including when the original passed. Never
        # substitute a coarser successful run for a failed high-order result.
        checked = periodic(n, ncol=7, iad=0)
        checked["failed_measures"] = failed_measures(checked)
        qualified.append(checked)
    return dict(adaptive_trials=attempts, cycles=qualified)


def validate(record):
    """Raise for any failed gate, including when Python removes assert statements."""
    def require(ok, name, measured):
        if not ok:
            raise RuntimeError(f"{name} failed with {measured}")

    require(len(record["time_and_equilibrium"]) == 2, "both equilibrium tests", record["time_and_equilibrium"])
    require([(r["nmax"], r["ds"]) for r in record["hopf"]] ==
            [(60, .02), (120, -.02), (160, -.02), (240, -.02)], "full Hopf sequence", record["hopf"])
    for r, kind in zip(record["time_and_equilibrium"], ("stable focus", "unstable focus")):
        require(r["stability"] == kind and (r["spectral_abscissa"] < 0) == (kind == "stable focus")
                and r["equilibrium_error"] < 1e-10 and r["eigenvalue_error"] < 5e-7,
                "equilibrium and analytic spectrum", r)
        require(len(r["observed_orders"]) >= 2 and len(r["uniform_errors"]) >= 3
                and r["dop853_radau"] < 3e-10 and max(r["uniform_errors"][-2:]) < 4e-8
                and all(3.5 < order < 4.5 for order in r["observed_orders"][:2]),
                "RK4 before the binary32 floor", r)
    limit = record["closed_form"]
    require(limit["augmented_determinant"] > .8 and abs(limit["omega_squared"]) < 1e-14,
            "regular double zero on the analytic curve", limit)
    previous = 1.
    for r in record["hopf"]:
        require(r["criticality"] == "supercritical" and abs(r["hopf_drive"]) < 2e-9
                and r["hopf_period_error"] < 1e-8 and max(r["max_curve_errors"]) < 1e-8,
                "Hopf point and full two-parameter locus", r)
        if r["ds"] > 0:
            require(r["stop"] == "parameter_max" and r["end_drive"] > 1.,
                    "positive continuation endpoint", r)
        else:
            require(r["size"] == r["nmax"] and r["stop"] == "step_limit"
                    and 0 < r["end_omega"] < previous and r["end_drive"] > limit["drive"]
                    and r["double_zero"]["classification"] == "BT candidate"
                    and r["max_limit_error"] < 1e-9, "decreasing-frequency limit", r)
            previous = r["end_omega"]
    for key in ("adaptive_trials", "cycles"):
        require([r["ntst"] for r in record[key]] == [15, 30, 60, 120],
                "full periodic refinement sequence", key)
    for r in record["adaptive_trials"] + record["cycles"]:
        require(r["stop"] == "parameter_max" and r["drive"] > .084
                and r["reported_stability"] == "stable" and 0 < r["reference"]["transverse"] < .5
                and r["reference"]["period_residual"] < 1e-10
                and r["reference"]["dop853_radau"] < 1e-10, "independent periodic return", r)
        require(r["failed_measures"] == failed_measures(r), "flag every missed target", r)
    for original, r in zip(record["adaptive_trials"], record["cycles"]):
        require(original["ncol"] == 4 and original["iad"] is None
                and r["ncol"] == 7 and r["iad"] == 0, "mesh settings", [original, r])
        require(original["points"] == r["points"] and abs(original["drive"]-r["drive"]) < 1e-6,
                "same branch prefix at increased order", [original, r])
        require(not failed_measures(r), "periodic accuracy", r)
        for key in original["failed_measures"]:
            require(0 <= r[key] < original[key] and np.isfinite(original[key]),
                    f"unresolved after order refinement ({key})", [original, r])


def study():
    return dict(model=MODEL.name, sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
                python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                auto_settings=ACCURACY, reference_tolerances=TOLERANCES,
                initial_state=START, time_and_equilibrium=time_and_equilibrium(),
                closed_form=double_zero(),
                hopf=[hopf_path(60, .02), *(hopf_path(n) for n in (120, 160, 240))],
                **periodic_study((15, 30, 60, 120)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write the numerical record to this JSON file")
    args = parser.parse_args()
    record = study()
    rendered = json.dumps(record, indent=2, allow_nan=False, sort_keys=True) + "\n"
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    for trial in record["adaptive_trials"]:
        if trial["failed_measures"]:
            print(f"Unresolved on the initial mesh NTST={trial['ntst']} "
                  f"NCOL={trial['ncol']}: {trial['failed_measures']}", file=sys.stderr)
    validate(record)

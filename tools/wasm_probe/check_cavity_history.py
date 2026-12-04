"""Separate history, interpolation, quadrature and optical observables in fr/fp."""

import argparse
import cmath
import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from corpus_controls import ROOT, options, trace


def simulate(exe, source, h, total):
    a = trace(exe, options(source, f"@ dt={h},total={total},trans=0"), {})
    if len(a) != round(total / h) + 1 or a[-1, 0] != total:
        raise ValueError(f"Incomplete grid for h={h}, total={total}")
    return a


def power(a):
    return a[:, 4]**2 + a[:, 5]**2


def mean_power(a, start, end):
    window = a[(a[:, 0] >= start) & (a[:, 0] <= end)]
    return float(np.sum(np.diff(window[:, 0]) * (power(window)[1:] + power(window)[:-1])
                        / 2) / (end - start))


def initial_interval(a):
    # Before the first delayed return the zero optical history gives
    # F=1+i. The damped oscillator then has a constant applied force.
    q, th, xs, strength = .11, 1., 1.07, 11.459
    x0 = -xs + strength * math.sin(th)**2 / (1 - math.cos(th)**2 - 2*math.cos(th)*math.cos(xs))
    drive = 2*strength*math.sin(th)**2 - x0
    generator = np.array([[0, 1, 0], [-1, -1/q, drive], [0, 0, 0.]])
    window = a[(a[:, 0] > 0) & (a[:, 0] <= .75)]
    exact = np.array([expm(t * generator) @ [1.08, 0, 1] for t in window[:, 0]])
    np.testing.assert_array_equal(window[:, 4:], 1.)
    return float(np.max(abs(window[:, 2] - exact[:, 0])))


def ramp(exe, h):
    out = {}
    for name, shift in [("on_grid", 0), ("half_grid", .5)]:
        lag = .4 + shift*h
        data = simulate(exe, f"x'=1\naux past=delay(x,{lag})\n@ delay=2\ndone\n", h, 2)
        t, past = data[data[:, 0] > 1, :][:, [0, 2]].T
        residual = past - (t - lag)
        # get_delay's four abscissae are (-1,0,1,2), while its first two
        # ordinates both use index 0. For a linear history the erroneous
        # ordinate is -h and its Lagrange basis at the midpoint is -1/16.
        predicted = h / 16 if shift else 0
        np.testing.assert_allclose(residual, predicted, atol=3e-7, rtol=0)
        out[name] = float(residual.mean())
    return out


def histories(source, fr, fi):
    # XPPAUT's x(0)=... syntax sets the negative-time history expression.
    # The shipped init statement specifies the initial state.
    return source.replace("init tau=1,x=1.08",
                          f"tau(0)=1\nx(0)=1.08\nv(0)=0\nfr(0)={fr:.16g}\nfi(0)={fi:.16g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    exe = [str(parser.parse_args().executable.resolve())]
    source = (ROOT / "engine/xppaut/ode/fr.ode").read_text()
    twin = (ROOT / "engine/xppaut/canonical/fp.ode").read_text()
    for model, past in ((source, (0., 0.)), (histories(source, 0., 0.), (1.08, 1.))):
        marked = options(model, "aux lagx=delay(x,.4)", "aux lagtau=delay(tau,.4)")
        history = simulate(exe, marked, .025, 1)
        # At t=.1 both probes still read strictly negative times.
        np.testing.assert_allclose(history[4, -2:], past, rtol=0, atol=1e-7)
    steady = (1 + 1j) / (1 - math.cos(1)*cmath.exp(1.08j))
    frozen = histories(source, steady.real, steady.imag)
    frozen = frozen.replace("tau'=v/(c+delay(v,tau))", "tau'=0").replace("x'=v", "x'=0")
    frozen = frozen.replace("v'=-v/q-x-x0+a*(fr*fr+fi*fi)*sin(th)^2", "v'=0")
    fixed = simulate(exe, frozen, .025, 5)
    np.testing.assert_allclose(fixed[:, 4], steady.real, rtol=0, atol=2e-6)
    np.testing.assert_allclose(fixed[:, 5], steady.imag, rtol=0, atol=2e-6)
    report = {"constant_field_power": abs(steady)**2, "grids": []}
    previous = None
    for h in (.05, .025, .0125, .00625, .003125):
        a = simulate(exe, source, h, 200)
        row = {"dt": h, "delay_ramp": ramp(exe, h),
               "early_position_max_error": initial_interval(a),
               "power_at_50": float(power(a)[round(50/h)]),
               "mean_power_45_50": mean_power(a, 45, 50),
               "mean_power_150_200": mean_power(a, 150, 200)}
        explicit = simulate(exe, histories(source, 0., 0.), h, 200)
        row["explicit_history_power_50"] = float(power(explicit)[round(50/h)])
        row["explicit_history_mean_power_150_200"] = mean_power(explicit, 150, 200)
        if previous is not None:
            common = a[::2]
            difference = abs(power(common) - power(previous))
            row["max_power_change_0_5"] = float(max(difference[common[:, 0] <= 5]))
            row["max_power_change_50_200"] = float(max(difference[common[:, 0] >= 50]))
        if h == .025:
            # The dummy Volterra integral never appears in an equation.
            # Independently change both its integrand and history length.
            for control in (twin, source.replace("int{0#x}", "int{0#0}"),
                            source.replace("vmaxpts=1", "vmaxpts=16")):
                np.testing.assert_array_equal(a, simulate(exe, control, h, 200))
            perturbed = simulate(exe, source.replace("x=1.08", "x=1.0800000001"), h, 200)
            difference = abs(power(a) - power(perturbed))
            for start, end in [(0, 5), (50, 200)]:
                row[f"perturbed_max_power_change_{start}_{end}"] = float(
                    max(difference[(a[:, 0] >= start) & (a[:, 0] <= end)]))
        previous = a
        report["grids"].append(row)
    errors = [row["early_position_max_error"] for row in report["grids"]]
    if not all(new < old for old, new in zip(errors, errors[1:])):
        raise ValueError(f"Early forced oscillator failed to refine: {errors}")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

"""Verify pinned stock kernels against analytic controls, SciPy and the XPPLAB API."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
from scipy.special import lambertw
import xpplab as xs
from fhn_transverse import qualify as qualify_fhn

ROOT = Path(__file__).resolve().parents[2]


def transverse_rate(eps):
    # Exact antisymmetric variational equation of two Cartesian radial clocks
    # coupled only through x. The symmetric orbit has U=(cos 2t, sin 2t).
    def variational(t, flat):
        u = np.array([np.cos(2*t), np.sin(2*t)])
        jac = np.array([[-2*eps, -2.0], [2.0, 0]]) - .5*np.outer(u, u)
        return (jac @ flat.reshape((2, 2))).ravel()

    flow = solve_ivp(variational, (0, np.pi), np.eye(2).ravel(), method="DOP853",
                     atol=1e-13, rtol=1e-12)
    assert flow.success
    return np.log(np.max(np.abs(np.linalg.eigvals(flow.y[:, -1].reshape(2, 2)))))/np.pi


def check(path):
    groups = defaultdict(list)
    for line in path.read_text().splitlines():
        kind, *items = line.split()
        groups[kind].append(items)
    report = {}
    errors = {}
    for name, duration, interval, divergence, *rates in groups["qr"]:
        rates = np.array(rates, dtype=float)
        divergence = float(divergence)
        assert np.all(np.diff(rates) < 0)
        if name == "lorenz":
            # Chaotic finite-time exponents fluctuate. The exact trace does not.
            assert .7 < rates[0] < 1.1 and abs(rates[1]) < .12
            expected_divergence = -41/3
        else:
            expected = [.25, 0, -.5, -1, -2] if name == "linear5" else [0, -.8]
            expected_divergence = sum(expected)
            err = float(np.max(np.abs(rates-expected)))
            assert err < 5e-5
            errors[name, float(duration), float(interval)] = err
        assert abs(sum(rates)-expected_divergence) < 2e-6
        assert abs(sum(rates)-divergence) < 2e-6
    for interval in (.25, 1):
        assert errors["linear5", 160, interval] < .4*errors["linear5", 40, interval]
    assert len(groups["qr"]) == 6
    for cubic, coefficient, frequency in groups["hopf"]:
        # Unit Hermitian-norm q, <p,q>=1 gives l1=2*c/omega.
        assert abs(float(frequency)-2) < 1e-8
        assert abs(float(coefficient)-float(cubic)) < 1e-5
    assert [int(r[0]) for r in groups["hopf"]] == [-1, 0, 1]
    period, mu, kappa, zerr, transverse_err, dual_err = map(float, groups["cycle"][0])
    assert abs(period-np.pi) < 2e-7 and abs(kappa+.5) < 2e-7
    assert abs(mu-np.exp(-np.pi/2)) < 2e-7 and max(zerr, transverse_err, dual_err) < 2e-7
    curves = {}
    for both in (0, 1):
        table = np.array([r[1:] for r in groups["interaction"] if int(r[0]) == both], dtype=float)
        j, h, first, second = table.T
        np.testing.assert_array_equal(j, np.arange(101))
        angle = 2*np.pi*j/100
        np.testing.assert_allclose(h, (.5 if both else .25)*np.sin(angle), atol=1e-7)
        np.testing.assert_allclose(first, -2*h, atol=1e-7)
        if both:
            np.testing.assert_allclose(second, 0, atol=2e-6)
        else:
            curves = [np.fft.fft(v[:-1])/100 for v in (first, second)]
    slopes = [float(np.real(np.sum(np.fft.fftfreq(100, 1/100)*2j*c))) for c in curves]
    predictions = []
    for eps in (.04, .02, .01):
        actual = transverse_rate(eps)
        first = eps*slopes[0]
        second = first + eps**2*slopes[1]
        predictions.append(dict(epsilon=eps, full=actual, first=first, second=second,
                                first_error=abs(first-actual), second_error=abs(second-actual)))
    report["radial_transverse_rate"] = predictions
    for p in predictions:
        assert p["second_error"] < .05*p["first_error"]
    for name, T, section_y, iso, reason, has_b, norm_error, periodic_error in groups["oscillator"]:
        period = float(T)
        filename, var1 = ("vanderpol", "x") if name == "vdp" else ("fitzhugh_nagumo", "v")
        orbit = np.array([r[1:] for r in groups["orbit"] if r[0] == name], dtype=float)
        theta, x, y, zx, zy = orbit.T
        assert max(float(norm_error), float(periodic_error)) < 2e-5
        assert (int(iso), int(reason), int(has_b)) == ((1, 0, 1) if name == "vdp" else (0, 4, 0))
        def rhs(t, state):
            x, y = state
            if name == "vdp":
                return [y, (1-x*x)*y-x]
            return [x-x**3/3-y+.5, .08*(x+.7-.8*y)]
        def crossing(t, state):
            return state[0]
        crossing.direction = 1
        oracle = solve_ivp(rhs, (0, 500), [-1, 1], events=crossing,
                           method="DOP853", rtol=1e-11, atol=1e-13)
        assert oracle.success
        assert abs(period - np.diff(oracle.t_events[0])[-1]) < 1e-6
        assert abs(float(section_y) - oracle.y_events[0][-1, 1]) < 1e-6
        with xs.load(ROOT / "examples/classics" / (filename + ".ode")) as model:
            model.set(dt=.01)
            native_period, _ = model.limit_cycle(total=320, transient=320, align=True)
            model.adjoint(tolerance=1e-8)
            interaction = model.phase_model({var1: var1 + "'-" + var1})
        shifts = np.arange(0, len(x), max(1, len(x)//100))
        stock_h = [np.mean(zx*(np.roll(x, -s)-x)) for s in shifts]
        native_h = np.interp(theta[shifts], interaction["phase"]/interaction.period, interaction["H"], period=1)
        error = float(np.max(np.abs(stock_h-native_h)))
        assert abs(period-native_period) < .02 and error < .03
        report[name] = dict(stock_period=period, embedded_period=native_period, max_h_difference=error,
                            isostable=int(iso), skip_reason=int(reason), has_B=int(has_b))
    delay_results = {}
    for i, count, refined, j, re, im in groups["delay"]:
        i, j = int(i), int(j)
        root = complex(float(re), float(im))
        k = np.pi/2*i/10
        if i not in delay_results:
            delay_results[i] = xs.delay_spectrum([[0]], [1], [[[-k]]], count=4, mesh=40)
        computed = delay_results[i]
        assert min(abs(computed.roots-root)) < 1e-9
        assert computed.positive_candidates == int(count)
        assert np.all(computed.polished) and np.max(computed.residuals) < 1e-10
        assert np.max(computed.mesh_change) < 1e-9
        branches = [lambertw(-k, b) for b in (-2, -1, 0, 1)]
        assert min(abs(root-w) for w in branches) < 1e-8
        assert abs(root+k*np.exp(-root)) < 1e-8
        assert int(count) == (2 if i == 11 else 0) and int(refined) > 0
        if j < 2 and i == 10:
            assert abs(root.real) < 1e-8 and abs(abs(root.imag)-np.pi/2) < 1e-8
    assert len(groups["delay"]) == 12 and len(groups["oscillator"]) == 2
    report["delay_equilibrium_roots"] = {
        str(i/10): {"roots": [[z.real, z.imag] for z in result.roots],
                    "residuals": result.residuals.tolist(), "mesh_change": result.mesh_change.tolist(),
                    "positive_candidates": result.positive_candidates}
        for i, result in delay_results.items()}
    wave_errors = {}
    for mesh in (12, 24):
        points = np.array([r[1:] for r in groups["delaycycle"] if int(r[0]) == mesh], dtype=float)
        step, a, T, radius_error = points.T
        assert len(a) >= 3 and np.all(np.diff(a) > 0) and abs(a[-1]-.8) < 1e-8
        assert max(abs(T-np.pi)) < 1e-6 and max(radius_error) < 2e-5
        record, = [r for r in groups["delayfloquet"] if int(r[0]) == mesh]
        _, end, real, imag, trivial_error, stop = map(float, record)
        # In a frame rotating at omega=2 the characteristic equation is
        # lambda*(lambda+2a) + b²*(exp(-lambda*tau)-1)² = 0.
        def characteristic(lam):
            return lam*(lam+2*end) + .04*np.expm1(-lam*np.pi/4)**2
        exponent = brentq(characteristic, -2*end, -1e-8)
        multiplier = float(np.exp(np.pi*exponent))
        assert stop == 0 and abs(imag) < 1e-7 and trivial_error < 1e-7
        assert 0 < real < 1 and abs(real-multiplier) < 1e-7
        wave_errors[mesh] = dict(radius=float(max(radius_error)), expected_multiplier=multiplier,
                                 measured_multiplier=real, multiplier_error=abs(real-multiplier))
    for metric in ("radius", "multiplier_error"):
        assert wave_errors[24][metric] < .1*wave_errors[12][metric]
    report["delay_rotating_wave"] = wave_errors
    report["fhn_transverse"] = qualify_fhn(groups, path.parent / "fhn-modes")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    args = parser.parse_args()
    result = json.dumps(check(args.data), indent=2)
    args.data.with_name("science-comparison.json").write_text(result + "\n")
    print(result)

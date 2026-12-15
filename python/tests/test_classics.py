"""The classic models of examples/classics, each against something known
about it: a closed form, a conserved quantity or a textbook number. The
gallery of the documentation shows these models, so they must be right."""
import math
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs

NAMES = [p.stem for p in xs.examples.classics()]


def load(name):
    return xs.load(xs.example(f"classics/{name}"))


def upward(t, x, level=0.0, after=0.0):
    """The times at which x crosses level going up, after a time."""
    return np.array([t[i] for i in range(1, len(x))
                     if x[i - 1] < level <= x[i] and t[i] > after])


def test_the_classics_are_found():
    sources = Path(__file__).resolve().parents[2] / "examples" / "classics"
    assert sorted(NAMES) == sorted(path.stem for path in sources.glob("*.ode"))
    assert {"lorenz", "heat", "toggle_switch", "repressilator", "hindmarsh_rose",
            "selkov", "goodwin", "budworm", "wilson_cowan"} <= set(NAMES)
    assert xs.example("classics/lorenz.ode").name == "lorenz.ode"
    assert xs.example("classics/lorenz") != xs.example("lorenz.ode")  # XPPAUT's own
    with pytest.raises(FileNotFoundError, match="classics/lorenz.ode"):
        xs.example("classics/lorens")


@pytest.mark.parametrize("name", NAMES)
def test_each_classic_runs_and_says_what_it_is(name):
    text = xs.example(f"classics/{name}").read_text()
    lines = text.splitlines()
    assert lines[0].startswith("# ") and lines[1].startswith("# "), "title and description"
    with load(name) as m:
        sol = m.run()
        for v in m.variables:
            assert np.isfinite(sol[v]).all(), v


def test_lorenz_is_bounded_and_chaotic():
    with load("lorenz") as m:
        a = m.run()
        b = m.run(x=1.000001)
        assert np.abs(a["X"]).max() < 25 and a["Z"].max() < 55
        # two starts 1e-6 apart are far apart well before the end
        assert np.abs(a["X"] - b["X"])[-2000:].max() > 5
        assert (a["X"] > 5).any() and (a["X"] < -5).any()   # both wings


def test_van_der_pol_cycle():
    """mu = 1: period 6.6633 and amplitude 2.0086 (the standard values)."""
    with load("vanderpol") as m:
        sol = m.run(total=200)
        period = np.diff(upward(sol.t, sol["X"], after=100)).mean()
        assert period == pytest.approx(6.6633, abs=2e-3)
        assert sol["X"][sol.t > 100].max() == pytest.approx(2.0086, abs=1e-3)


def test_harmonic_oscillator_closed_form():
    """Period 2 pi / sqrt(k/m - (c/2m)^2); amplitude decays as exp(-c t/2m)."""
    with load("oscillator") as m:
        sol = m.run()
        x, t = sol["X"], sol.t
        peaks = [i for i in range(1, len(x) - 1) if x[i] > x[i - 1] and x[i] >= x[i + 1]]
        assert np.diff(t[peaks]).mean() == pytest.approx(2 * math.pi / math.sqrt(0.99),
                                                         abs=2e-3)
        rate = math.log(x[peaks[0]] / x[peaks[1]]) / (t[peaks[1]] - t[peaks[0]])
        assert rate == pytest.approx(0.1, abs=1e-3)


def test_pendulum_small_swings():
    with load("pendulum") as m:
        sol = m.run(c=0, th=0.05, total=40)
        assert np.diff(upward(sol.t, sol["TH"])).mean() == pytest.approx(2 * math.pi,
                                                                         abs=5e-3)


def test_pendulum_held_upside_down(tmp_path):
    # Linearised at the top, th = pi, with the torque u as input:
    # A = [[0, 1], [1, -c]], B = [0, 1]; eigenvalues (-c +- sqrt(c^2 + 4))/2.
    with load("pendulum") as m:
        lin = m.linearize(at={"th": math.pi, "w": 0}, inputs=["u"])
        np.testing.assert_allclose(lin.A, [[0, 1], [1, -0.1]], atol=1e-8)
        np.testing.assert_allclose(lin.B, [[0], [1]], atol=1e-8)
        root = math.sqrt(0.01 + 4)
        np.testing.assert_allclose(sorted(lin.eigenvalues.real),
                                   [(-0.1 - root) / 2, (-0.1 + root) / 2], atol=1e-8)
        assert lin.controllable
        # poles -1, -2: lambda^2 + (c + k2) lambda + (k1 - 1) = lambda^2 + 3 lambda + 2
        K = lin.place_poles([-1, -2])
        np.testing.assert_allclose(K, [[3, 2.9]], atol=1e-8)
        assert lin.lqr().K[0, 0] == pytest.approx(1 + math.sqrt(2), abs=1e-8)
        held = lin.closed_loop(K, tmp_path / "held.ode")
        assert held.run(th=math.pi + 0.5, w=0, total=20)["TH"][-1] == pytest.approx(math.pi, abs=1e-5)
        held.close()
        assert abs(m.run(th=math.pi + 0.01, w=0, total=20)["TH"][-1] - math.pi) > 1   # falls


def test_lotka_volterra_conserves_its_invariant():
    with load("lotka_volterra") as m:
        sol = m.run()
        h = sol["X"] - np.log(sol["X"]) + sol["Y"] - np.log(sol["Y"])
        assert h.max() - h.min() < 1e-5


def test_sir_peak_and_final_size():
    """With R0 = beta/gamma = 2.5: the infected peak when s = 1/R0, at
    i0 + s0 - 1/R0 + ln(1/(R0 s0))/R0, and the final s solves
    ln(s/s0) = R0 (s - 1)."""
    with load("sir") as m:
        sol = m.run(total=400)
        s0, i0, r0 = 0.999, 0.001, 2.5
        peak = i0 + s0 - 1 / r0 + math.log(1 / (r0 * s0)) / r0
        assert sol["I"].max() == pytest.approx(peak, abs=1e-5)
        s_end = float(sol["S"][-1])
        assert math.log(s_end / s0) == pytest.approx(r0 * (s_end - 1), abs=1e-6)
        assert (sol["S"] + sol["I"] + sol["R"]) == pytest.approx(1.0, abs=1e-6)


def test_logistic_map_two_cycle():
    """r = 3.2: the 2-cycle (r + 1 -/+ sqrt((r - 3)(r + 1))) / 2r."""
    with load("logistic_map") as m:
        sol = m.run(r=3.2, total=400)
        root = math.sqrt(0.2 * 4.2)
        want = sorted([(4.2 - root) / 6.4, (4.2 + root) / 6.4])
        assert sorted(sol["X"][-2:]) == pytest.approx(want, abs=1e-6)


def test_henon_attractor_stays_in_its_box():
    with load("henon") as m:
        sol = m.run()
        assert -1.3 < sol["X"][100:].min() and sol["X"][100:].max() < 1.3
        assert len(set(np.round(sol["X"][-1000:], 6))) > 900   # not periodic


def test_heat_equation_decay_rate():
    """The slowest mode decays at the rate of the grid's Laplacian,
    4 n^2 sin^2(pi / 2n), which is pi^2 to 0.03 % for n = 50."""
    with load("heat") as m:
        sol = m.run(total=0.5)
        late = sol.t > 0.3
        rate = -np.polyfit(sol.t[late], np.log(sol["U25"][late]), 1)[0]
        assert rate == pytest.approx(4 * 2500 * math.sin(math.pi / 100) ** 2, rel=1e-4)
        assert rate == pytest.approx(math.pi ** 2, rel=1e-3)


def test_fisher_front_speed():
    """The front travels at a speed close to 2 (it approaches 2 slowly from
    below, and the grid of step 0.5 changes it a little)."""
    with load("fisher_wave") as m:
        sol = m.run(total=40)
        u = np.array([sol[f"U{j}"] for j in range(1, 101)])
        t = sol.t
        pos = np.array([0.5 * np.argmax(u[:, i] < 0.5) for i in range(len(t))])
        k = (t > 10) & (t < 20)
        assert np.polyfit(t[k], pos[k], 1)[0] == pytest.approx(2.0, abs=0.2)


def test_kepler_conserves_energy_and_angular_momentum():
    """Energy v^2/2 - 1/r = -0.68 and angular momentum 0.8; the period is
    2 pi a^(3/2) with a = -1/(2 E)."""
    with load("kepler") as m:
        sol = m.run()
        assert sol["energy"] == pytest.approx(-0.68, abs=1e-6)
        assert sol["angmom"] == pytest.approx(0.8, abs=1e-6)
        period = np.diff(upward(sol.t, sol["Y"])).mean()
        assert period == pytest.approx(2 * math.pi * (1 / 1.36) ** 1.5, abs=2e-3)


def test_bouncing_ball_bounces():
    """First fall sqrt(2 h / g); each bounce lasts e = 0.8 of the last."""
    with load("bouncing_ball") as m:
        sol = m.run()
        h, t = sol["H"], sol.t
        hits = np.array([t[i] for i in range(1, len(h) - 1)
                         if h[i] <= h[i - 1] and h[i] < h[i + 1] and h[i] < 0.01])
        assert hits[0] == pytest.approx(math.sqrt(2 / 9.81), abs=2e-3)
        gaps = np.diff(hits)[:5]
        assert gaps[1:] / gaps[:-1] == pytest.approx(0.8, abs=5e-3)
        assert h.min() > -1e-3


def test_kuramoto_synchronises_with_enough_coupling():
    with load("kuramoto") as m:
        assert m.run()["r"][-1] > 0.9
        assert m.run(K=0.1)["r"][2000:].mean() < 0.4


def test_brusselator_and_fitzhugh_nagumo_oscillate():
    with load("brusselator") as m:
        sol = m.run(total=200)
        gaps = np.diff(upward(sol.t, sol["X"], level=1.0, after=100))
        assert gaps.std() < 1e-2 and gaps.mean() == pytest.approx(7.157, abs=5e-3)
        assert m.run(b=1.5, total=200)["X"][-1] == pytest.approx(1.0, abs=1e-3)  # b < 1 + a^2
    with load("fitzhugh_nagumo") as m:
        sol = m.run(total=400)
        assert len(upward(sol.t, sol["V"], after=100)) >= 5
        rest = m.run(I=0, total=300)
        assert rest["V"][-1] == pytest.approx(-1.1994, abs=1e-3)   # rests without current


def test_selkov_hopf_matches_the_closed_form():
    """Fixed point (b, b/(a + b^2)); the trace vanishes where
    b^2 = (1 - 2a ± sqrt(1 - 8a))/2 (two simple Hopf points when 0 < a < 1/8)."""
    a = 0.1
    hopf = math.sqrt((1 - 2 * a - math.sqrt(1 - 8 * a)) / 2)    # 0.41999
    upper = math.sqrt((1 - 2 * a + math.sqrt(1 - 8 * a)) / 2)   # 0.78969
    with load("selkov") as m:
        m.parameters["b"] = 0.2
        m.set(x=0.2, y=0.2 / (a + 0.04))
        d = m.auto.equilibria("b", parmin=0.0, parmax=1.0, ds=0.01)
        found = [p for p in d if p.type == "HB"]
        assert len(found) == 2
        for point, expected in zip(found, (hopf, upper)):
            assert point.value == pytest.approx(expected, abs=1e-4)
            assert point.u0["X"] == pytest.approx(expected, abs=1e-4)
            assert point.u0["Y"] == pytest.approx(expected / (a + expected**2), abs=1e-3)
        for b, stable in ((hopf - 0.04, True), (hopf + 0.04, False), (upper + 0.03, True)):
            m.parameters["b"] = b
            eq = m.equilibrium({"x": b, "y": b / (a + b * b)})
            assert eq.values["X"] == pytest.approx(b, abs=1e-6)
            assert eq.stable == stable
            trace = -1 + 2 * b * b / (a + b * b) - (a + b * b)
            assert eq.eigenvalues.real.sum() == pytest.approx(trace, abs=2e-3)   # finite-difference Jacobian
            late = m.run(x=b + 0.05, y=b / (a + b * b), total=1000)["X"][-2000:]
            assert (np.ptp(late) < 0.01) == stable   # settles, or keeps oscillating


def test_wilson_cowan_threshold_and_period():
    """Analytic sigmoid slopes at the equilibrium, independent of AUTO's Jacobian."""
    with load("wilson_cowan") as m:
        m.set(drive=-.08)
        d = m.auto.equilibria("drive", epsl=1e-9, epsu=1e-9, epss=1e-9)
        hb, = d.special("HB")
        u, v = hb.u0["U"], hb.u0["V"]
        np.testing.assert_allclose([u, v, hb.value], [.25, .25, 0], rtol=0, atol=1e-7)
        a, b = u*(1-u), v*(1-v)
        jac = np.array([[12*a-1, -8*a], [8*b, -1-4*b/3]])
        assert abs(np.trace(jac)) < 1e-7
        assert np.linalg.det(jac) == pytest.approx(11/16, abs=1e-7)
        omega = max(np.linalg.eigvals(jac).imag)
        assert hb.period == pytest.approx(2*math.pi/omega, abs=1e-6)
        assert hb.period == pytest.approx(8*math.pi/math.sqrt(11), abs=1e-6)
        # J dx/dp = -df/dp. At the crossing, da/du = db/dv = 1/2.
        tangent = np.linalg.solve(jac, [-a, 0])
        assert np.dot([6, -2/3], tangent) == pytest.approx(39/22, abs=1e-6)
        for side in (-1, 1):
            point = min(d, key=lambda p: abs(p.value - .04*side))
            u, v = point.u0["U"], point.u0["V"]
            trace = 12*u*(1-u) - 4*v*(1-v)/3 - 2
            assert side*trace > .03
            assert point.stability_description == ("stable" if side < 0 else "unstable")
        assert m.auto.hopf_criticality(hb).classification == "supercritical"
        branch = m.auto.continue_from(hb, "periodic", parmax=.1, nmax=80)
        assert branch.termination == "parameter_max"
        cycle = min(branch, key=lambda p: abs(p.value - .08))
        assert cycle.stability_description == "stable"
        # A long trajectory from a fresh perturbation independently checks the
        # period and the collocation extrema at the same physical drive.
        sol = m.run(drive=cycle.value, u=.27, v=.25, total=220)
        late = sol["U"][sol.t >= 160]
        period = np.diff(upward(sol.t, sol["U"], level=.25, after=160)).mean()
        assert period == pytest.approx(cycle.period, abs=.002)
        np.testing.assert_allclose([late.min(), late.max()],
                                   [cycle.umin["U"], cycle.umax["U"]], rtol=0, atol=1e-4)


def test_hodgkin_huxley_rests_and_fires():
    with load("hodgkin_huxley") as m:
        sol = m.run(total=200)
        spikes = upward(sol.t, sol["V"])
        assert len(spikes) >= 10 and sol["V"].max() > 20
        assert np.diff(spikes)[-3:].mean() == pytest.approx(14.6, abs=0.3)
        # a value given to run() stays set, so the run without current is last
        assert m.run(I=0, total=100)["V"][-1] == pytest.approx(-65.0, abs=0.1)


def test_the_chaotic_ones_visit_both_sides():
    for name, var, level in (("chua", "X", 1.0), ("duffing", "X", 0.5)):
        with load(name) as m:
            x = m.run()[var][10000:]
            assert (x > level).mean() > 0.1 and (x < -level).mean() > 0.1, name
    with load("rossler") as m:
        assert m.run()["Z"].max() > 10
    with load("mackey_glass") as m:
        x = m.run()["X"][4000:]
        assert x.max() - x.min() > 0.6
        assert m.run(tau=2)["X"][-1] == pytest.approx(1.0, abs=1e-3)   # short delay: steady


def test_ornstein_uhlenbeck():
    # dx = -theta x dt + sigma dW from x0 = 2: mean x0 exp(-theta t), variance
    # sigma^2 (1 - exp(-2 theta t)) / (2 theta), here tending to 0.125.
    with load("ornstein_uhlenbeck") as m:
        ens = m.ensemble(1000)
        t, mean, var = ens.mean.t, ens.mean["X"], ens.variance["X"]
        assert np.abs(mean - 2 * np.exp(-t)).max() < 0.04          # 1000 runs: sd 0.011
        exact = 0.125 * (1 - np.exp(-2 * t))
        assert np.abs(var - exact)[t > 1].max() < 0.2 * 0.125
        assert np.mean(var[t > 3]) == pytest.approx(0.125, rel=0.05)
        assert var[0] == 0 and mean[0] == pytest.approx(2)



def test_hindmarsh_rose_rest_hopf_and_bursts():
    """Rest at I = 0, the Hopf point of AUTO, and bursts at I = 2 (two spikes
    per burst, one burst every 128.5), against single spikes at I = 1.5."""
    with load("hindmarsh_rose") as m:
        m.set(I=0)
        eq = m.equilibrium({"x": -1.6, "y": -10, "z": 0})
        assert eq.stable
        assert eq.values["X"] == pytest.approx(-1.6045, abs=5e-4)
        assert eq.values["Y"] == pytest.approx(-11.8727, abs=5e-4)
        assert eq.values["Z"] == pytest.approx(-0.0181, abs=5e-4)

        hb = m.auto.equilibria("I", parmin=-1, parmax=5).first("HB")
        assert hb.value == pytest.approx(1.3587, abs=5e-4)

        def bursts(current, dt):
            sol = m.run(I=current, total=3000, dt=dt)
            spikes = upward(sol.t, sol["X"], after=500)
            starts = np.r_[0, np.where(np.diff(spikes) > 50)[0] + 1]
            return spikes, starts

        for dt in (0.05, 0.02):
            spikes, starts = bursts(2, dt)
            assert len(spikes) == 38 and len(starts) == 19
            assert (np.diff(starts) == 2).all()
            assert np.diff(spikes[starts]).mean() == pytest.approx(128.5, abs=0.2)
            spikes, starts = bursts(1.5, dt)
            assert len(starts) == len(spikes)       # every spike alone
            assert np.diff(spikes).mean() == pytest.approx(149.5, abs=0.2)


def test_goodwin_hopf_matches_the_closed_form():
    """Equal unit decays: the steady state x = y = z = s has s (1 + s^n) = a
    and (lambda + 1)^3 = -k with k = n s^n / (1 + s^n). A pair crosses at
    lambda = ± i sqrt(3), where k = 8: s^n = 8/(n - 8) (so n > 8) and
    a = s (1 + s^n). For n = 10 that is a = 5 * 4^0.1."""
    n = 10
    s = (8 / (n - 8)) ** (1 / n)
    a_hopf = s * (1 + s**n)
    assert a_hopf == pytest.approx(5 * 4**0.1, rel=1e-12)
    with load("goodwin") as m:
        m.parameters["a"] = 4.0
        m.set(x=s, y=s, z=s)
        d = m.auto.equilibria("a", parmin=1.0, parmax=10.0, ds=0.01)
        hb = d.first("HB")
        assert hb.value == pytest.approx(a_hopf, abs=1e-4)
        assert hb.u0["X"] == pytest.approx(s, abs=1e-4)
        for a, oscillates in ((a_hopf - 0.5, False), (a_hopf + 0.5, True)):
            late = m.run(a=a, x=s + 0.1, y=s, z=s, total=600)["X"][-5000:]
            assert (np.ptp(late) > 0.1) == oscillates


def test_budworm_threshold_and_both_folds():
    """The two LPs must be on the positive branch, in traversal order."""
    with load("budworm") as m:
        assert m.get("k") == 10 and m.get("r") == .5
        separator = m.run(u=2)
        np.testing.assert_array_equal(separator["U"], 2.)
        for sign in (-1, 1):
            sol = m.run(u=2 + sign * .01)
            assert sign * (sol["U"][1] - sol["U"][0]) > 0
            assert sol["U"][-1] == pytest.approx(4 + sign * math.sqrt(11), abs=5e-7, rel=0)
        m.set(u=.7)
        branch = m.auto.equilibria("r", ds=.01, dsmax=.04, parmin=.3, parmax=.65,
                                    nmax=400, epsl=1e-9, epsu=1e-9, epss=1e-8)
        folds = branch.special("LP")
        assert len(folds) == 2
        # Eliminating r between the positive equilibrium and its derivative
        # gives u^3 - 5u^2 + 5 = 0 for k=10. Discard the negative root.
        low, high = sorted(u for u in np.roots([1, -5, 0, 5]) if u > 1)
        for lp, u in zip(folds, (low, high)):
            assert lp.u0["U"] == pytest.approx(u, abs=1e-5, rel=0)
            assert lp.value == pytest.approx(2*u**3 / (1 + u*u)**2, abs=1e-7, rel=0)
        assert folds[0].value > .5 > folds[1].value

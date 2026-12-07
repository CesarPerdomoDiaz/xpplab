"""Independent controls on the public XPPAUT 8.4.2 QR spectrum adapter."""
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


ROOT = Path(__file__).resolve().parents[2]


def final_rates(table):
    return np.array([table[c][-1] for c in table.columns if c.startswith("lambda")])


@pytest.mark.parametrize("interval", [.25, 1])
def test_linear_five_state_convergence(interval):
    exact = np.array([.25, 0, -.5, -1, -2])
    source = "\n".join(f"v{i}'={rate}*v{i}" for i, rate in enumerate(exact)) + "\ndone"
    with xs.Model.from_text(source) as model:
        # Keep the unstable equilibrium at the origin while its tangent grows.
        model.set(**{v: 0 for v in model.variables})
        short = model.lyapunov_spectrum(40, transient=20, interval=interval)
        long = model.lyapunov_spectrum(160, transient=20, interval=interval)
        np.testing.assert_allclose(final_rates(long), exact, atol=4e-7)
        assert np.max(abs(final_rates(long) - exact)) < .3 * np.max(abs(final_rates(short) - exact))
        assert long["mean_divergence"][-1] == pytest.approx(sum(exact), abs=1e-8)
        assert sum(final_rates(long)) == pytest.approx(sum(exact), abs=1e-8)
        assert long["elapsed"][-1] == 160
        assert np.all(np.diff(np.array([long[c] for c in long.columns[1:-1]]), axis=0) <= 0)


def test_lorenz_sum_and_neutral_direction():
    with xs.load(ROOT / "examples/classics/lorenz.ode") as model:
        tab = model.lyapunov_spectrum(150, transient=20, interval=.25)
    leading, neutral, contracting = final_rates(tab)
    assert .7 < leading < 1.1 and abs(neutral) < .1 and -15 < contracting < -14
    np.testing.assert_allclose([tab["mean_divergence"][-1], sum(final_rates(tab))],
                               [-41 / 3] * 2, atol=5e-6)


def test_locked_oscillators_and_current_parameters():
    source = """p'=1+coupling*sin(q-p)
q'=1-coupling*sin(q-p)
par coupling=.4
init p=0,q=.2
@ bound=1000
done"""
    with xs.Model.from_text(source) as model:
        for coupling in (.4, .6):
            model.set(coupling=coupling)
            tab = model.lyapunov_spectrum(40, transient=35, interval=.5)
            # Common phase translates; the phase difference decays at twice the gain.
            np.testing.assert_allclose(final_rates(tab), [0, -2 * coupling], atol=2e-7)


def test_map_per_iterate_and_singular_tangent():
    with xs.Model.from_text("x(t+1)=.8*x\ny(t+1)=-1.2*y\ninit x=0,y=0\n@ meth=discrete,dt=.2\ndone") as model:
        tab = model.lyapunov_spectrum(63, transient=53, interval=4)
        assert tab.columns == ["iterations", "lambda1", "lambda2"]
        assert tab["iterations"][-1] == 63
        np.testing.assert_allclose(final_rates(tab), np.log([1.2, .8]), atol=1e-9)
        with pytest.raises(xs.EngineError, match="whole iterations"):
            model.lyapunov_spectrum(2.5)
    with xs.Model.from_text("x(t+1)=0\n@ meth=discrete\ndone") as model:
        with pytest.raises(xs.EngineError, match="collapsed"):
            model.lyapunov_spectrum(10)


def test_time_origin_transient_and_nonintegral_final_block():
    with xs.Model.from_text("x'=(-.2+.02*t)*x\ninit x=0\n@ t0=3\ndone") as model:
        for duration, transient, interval in [(7.11, 1.25, .6), (2.1, 0, .3)]:
            tab = model.lyapunov_spectrum(duration, transient=transient, interval=interval)
            analytic = -.2 + .02 * (3 + transient + tab["elapsed"] / 2)
            np.testing.assert_allclose(tab["lambda1"], analytic, atol=2e-8)
            np.testing.assert_allclose(tab["mean_divergence"], analytic, atol=1e-12)
            assert tab["elapsed"][-1] == duration


def test_output_limit_and_preserved_run():
    with xs.Model.from_text("x'=-x\ninit x=1\n@ dt=.1,total=1\ndone") as model:
        before = model.run()["X"].copy()
        tab = model.lyapunov_spectrum(100.1, transient=0, interval=.1)
        assert 1 <= len(tab) <= 1000 and tab["elapsed"][-1] == 100.1
        np.testing.assert_array_equal(model.last_run()["X"], before)
        assert model.lyapunov() == pytest.approx(-1, abs=1e-4)
        with pytest.raises(xs.EngineError, match="work limit"):
            model.lyapunov_spectrum(100 / 1e-14)
        assert model._engine.call("xppe_result_rows") == 0


@pytest.mark.parametrize("source", ["x'=ran(1)", "draw=normal(0,1)\nx'=draw",
                                   "draw(u)=poisson(u)\nx'=draw(2)", "x'=heav(x)"])
def test_refuse_nonsmooth_or_random_rhs(source):
    with xs.Model.from_text(source + "\ndone") as model:
        with pytest.raises(xs.EngineError, match="smooth deterministic"):
            model.lyapunov_spectrum(10)

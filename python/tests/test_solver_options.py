"""Solver settings and model coefficients must stay independent across operations."""

from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SOURCE = Path(__file__).resolve().parents[2] / "tests" / "models" / "solver_names.ode"


def test_solver_settings_and_coefficients_are_independent():
    with xs.load(SOURCE) as m:
        assert m.get("meth") == .4 and m.get_option("MeTh") == "rungekutta"
        assert m.get("dt") == 2 and m.options["DT"] == .125
        assert m.get("maxstor") == .1 and m.options["MAXSTOR"] == 4
        m.set(dt=3).set_options(dt=.0625, nout=1, maxstor=64, meth="rungekutta")
        before = dict(m.parameters)
        result = m.run()
        np.testing.assert_array_equal(result.t, np.arange(17) / 16)
        np.testing.assert_array_equal(result["X"], 3 * result.t)
        np.testing.assert_array_equal(result["TWICE"], 6 * result.t)
        assert before == dict(dt=3, nout=.125, meth=.4, poimap=.125, maxstor=.1)
        for column, name in enumerate(m.columns):
            m.set_options(poimap="section", poivar=name, poipln=.3, poisgn=1)
            assert m.options["POIMAP"] == 1 and m.options["POIVAR"] == column
            saved = m.options
            m.set_options(poimap="off", poivar="T")
            assert m.options["POIMAP"] == 0
            m.set_options(**saved)
            assert m.options == saved
        assert dict(m.parameters) == before


def test_solver_aliases_are_distinct_from_user_names_and_reject_duplicates():
    with xs.load(SOURCE) as m:
        m.set_options(njmp=4, toler=1e-5, atoler=2e-6, method="euler")
        assert m.get_option("method") == "euler"
        assert m.get("meth") == .4 and m.get("nout") == .125
        assert m.get_option("njmp") == m.options["NOUT"] == 4
        assert m.get_option("toler") == m.options["TOL"] == 1e-5
        assert m.get_option("atoler") == m.options["ATOL"] == 2e-6
        assert len(m.run()) == 3
        for pair in (dict(meth="discrete", method="euler"), dict(nout=1, NJMP=2),
                     dict(tol=.5, TOLER=.5), dict(atol=.5, ATOLER=.1)):
            before = m.options
            with pytest.raises(ValueError, match="repeated numerical option"):
                m.set_options(**pair)
            assert m.options == before


def test_time_and_step_do_not_overwrite_continuation_state():
    with xs.Model.from_text("par t0=2,total=3,dt=4\nx'=t0+total+dt\n"
                            "@ t0=1,total=.5,dt=.125\ndone\n") as m:
        first = m.run()
        combined = m.continue_run(first, time=.25)
        np.testing.assert_array_equal(combined.t, np.arange(8, 15) / 8)
        np.testing.assert_array_equal(combined["X"], 9 * (combined.t - 1))
        assert dict(m.parameters) == dict(t0=2, total=3, dt=4)
        assert m.get_option("T0") == 1 and m.get_option("TOTAL") == .5


def test_section_and_controls_follow_closed_loop(tmp_path):
    with xs.Model.from_text("par u=0,dt=3\nx'=v\nv'=-dt*x-v+u\n"
                            "@ dt=.01,total=5\ndone\n") as m:
        m.set_options(meth="euler", dt=.125, nout=3, poimap="section",
                      poivar="V", poipln=.25, poisgn=-1)
        lin = m.linearize(inputs=["u"])
        with lin.closed_loop(lin.place_poles([-1, -2]), tmp_path / "feedback.ode") as closed:
            assert closed.parameters["dt"] == 3
            assert closed.options == m.options


@pytest.mark.parametrize("bad", [
    {"poivar": "missing"}, {"poivar": 7}, {"poimap": "nonsense"}, {"poimap": 1.5},
    {"dt": None}, {"dt": True}, {"dt": float("inf")}, {"dt": "text"}, {"meth": "X"},
    {"nout": 1.5}, {"nout": 0}, {"nout": 1e22}, {"poipln": "not-a-number"},
    {"extra": 1}, {"x": 1},
])
def test_bad_option_does_not_change_any_setting(bad):
    with xs.load(SOURCE) as m:
        prior = (m.options, dict(m.parameters), dict(m.initial_conditions))
        with pytest.raises((xs.EngineError, ValueError)):
            m.set_options(**bad)
        assert prior == (m.options, dict(m.parameters), dict(m.initial_conditions))


def test_legacy_engine_does_not_offer_hidden_controls(monkeypatch):
    with xs.load(SOURCE) as m:
        monkeypatch.setattr(m._engine, "api_version", 35)
        assert m.get("dt") == 2 and m.get("meth") == .4
        assert "DT" not in m.options and "METH" not in m.options
        with pytest.raises(xs.EngineError, match="API 36"):
            m.get_option("dt")
        with pytest.raises(xs.EngineError, match="API 36"):
            m.set_options(dt=.5)
        m.set_options(poivar=1, total=2)
        assert m.options["TOTAL"] == 2 and m.get("dt") == 2


def test_controls_follow_the_method_and_integer_options_do_not_truncate():
    with xs.load(SOURCE) as model:
        model.set_options(dt=.0625, nout=3, meth="rungekutta")
        before = model.options
        assert before["DT"] == .0625 and before["NOUT"] == 3
        with pytest.raises(ValueError, match="repeated"):
            model.set_options(DT=.1, dt=.2)
        for kwargs in ({"poistop": 2}, {"poisgn": -.25}, {"newt_iter": 10.1}, {"nmesh": 1.5}):
            with pytest.raises(xs.EngineError, match="integer"):
                model.set_options(**kwargs)
        for stride in (0, 1.5, 1e30):
            with pytest.raises(xs.EngineError, match="NOUT"):
                model.set(njmp=stride)
        assert before == model.options
        model.set(njmp="2e0")
        assert model.options["NOUT"] == 2


def test_augmented_sensitivity_uses_current_controls_even_with_a_bound_coefficient():
    with xs.Model.from_text("par bound=3,dt=2,meth=.4,nout=.125\nx'=bound*dt\n"
                            "@ dt=.125,total=1,nout=2\ndone\n") as model:
        model.set_options(dt=.0625, nout=1)
        initial = dict(model.parameters), model.options
        s = model.sensitivity("bound")
        np.testing.assert_array_equal(s.t, np.arange(17)/16)
        np.testing.assert_array_equal(s["BOUND"][:, 0], 2*s.t)
        np.testing.assert_array_equal(s.trajectory["X"], 6*s.t)
        assert initial == (dict(model.parameters), model.options)


def test_period_search_does_not_change_shared_coefficients():
    with xs.Model.from_text("par dt=2,total=3,trans=.5,nout=.25\n"
                            "g=1-x*x-y*y\nx'=g*x-dt*y\ny'=dt*x+g*y\n"
                            "init x=1\n@ dt=.01,total=5,nout=2\ndone\n") as model:
        initial = dict(model.parameters)
        period, orbit = model.limit_cycle(period=np.pi, transient=10, align=True)
        assert period == np.pi
        assert len(orbit) == 1 + np.ceil(np.pi/.02)
        assert orbit.t[-1] == pytest.approx(np.pi, abs=1e-6)
        np.testing.assert_allclose([orbit["X"][-1], orbit["Y"][-1]],
                                   [orbit["X"][0], orbit["Y"][0]], atol=2e-6)
        assert initial == dict(model.parameters)
        assert model.get_option("TOTAL") == 5 and model.get_option("NOUT") == 2

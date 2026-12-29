import numpy as np
import pytest

import xpplab as xs
from xpplab import _engine as E


EXPONENTIAL = """x'=exp(1)*delay(x,1)
x(0)=exp(t)
init x=1
@ delay=2,total=3,dt=.05,meth=rungekutta
done
"""


def test_method_of_steps_against_exponential_history_and_legacy():
    with xs.Model.from_text(EXPONENTIAL) as m:
        assert m.get("ddehist") == 0
        legacy = m.run()
        assert np.max(abs(legacy["X"]/np.exp(legacy.t)-1)) == pytest.approx(.01593, abs=1e-5)
        errors = []
        for dt in (.2, .1, .05):
            run = m.run(ddehist=1, dt=dt)
            errors.append(np.max(abs(run["X"]/np.exp(run.t)-1)))
        assert errors[1] < errors[0]/8 and errors[2] < errors[1]/4
        assert errors[2] < 5e-7
        restored = m.run(ddehist=0, dt=.05)
        np.testing.assert_array_equal(restored["X"], legacy["X"])


@pytest.mark.parametrize("lag", [.025, .175, .35])
def test_stage_time_inside_and_at_history_boundary(lag):
    # The polynomial history remains an exact solution: x' = 3(t+t0)^2.
    # A query of x(t-lag) supplies a cubic which cancels only at stage time.
    source = f"""par tau={lag}
x'=delay(x,tau)-(t+2-tau)^3+3*(t+2)^2
x(0)=(t+2)^3
init x=8
@ ddehist=1,delay=.35,total=1,dt=.1,meth=rungekutta
done
"""
    with xs.Model.from_text(source) as model:
        assert model.get("ddehist") == 1
        sol = model.run()
        np.testing.assert_allclose(sol["X"], (sol.t+2)**3, rtol=2e-7)
        with pytest.raises(xs.EngineError, match="DDEHIST"):
            model.set(ddehist=2)
        assert model.get("ddehist") == 1


def test_unsupported_integration_and_recovery():
    with xs.Model.from_text(EXPONENTIAL) as m:
        with pytest.raises(xs.EngineError):
            m.run(ddehist=1, meth="cvode")
        restored = m.run(meth="rungekutta")
        assert restored.t[-1] == pytest.approx(3)


def test_preset_switches_history_and_preserves_previous_grid_on_rejection():
    source = EXPONENTIAL.replace("done", "set old {ddehist=0}\n"
                                 "set new {ddehist=1,dt=.1}\n"
                                 "set invalid {ddehist=0,dt=0}\n"
                                 "set badmode {dt=.2,ddehist=2}\ndone")
    with xs.Model.from_text(source) as model:
        original = model.run()["X"]
        model.apply_set("new")
        stage = model.run()
        assert model.options["DDEHIST"] == 1
        with pytest.raises(xs.EngineError, match="history"):
            model.apply_set("invalid")
        with pytest.raises(xs.EngineError, match="DDEHIST"):
            model.apply_set("badmode")
        assert model.get("DT") == .1 and model.get("DDEHIST") == 1
        np.testing.assert_array_equal(model.run()["X"], stage["X"])
        with pytest.raises(ValueError, match="history interval"):
            model.continue_run(stage, 1)
        model.apply_set("old")
        np.testing.assert_array_equal(model.run(dt=.05)["X"], original)
    with xs.Model.from_text(EXPONENTIAL) as model:
        assert model.get("DDEHIST") == 0


@pytest.mark.parametrize("changes", [("dt=.05", "dt=-.05"),
                                    ("done", "global 1 t-2 {x=1}\ndone")])
def test_stage_history_refuses_backward_or_event_stepping(changes):
    with xs.Model.from_text(EXPONENTIAL.replace(*changes)) as model:
        with pytest.raises(xs.EngineError, match="history"):
            model.run(ddehist=1)


@pytest.mark.parametrize("old_api", [28, 29, 30])
def test_legacy_library_without_history_option_can_continue(monkeypatch, old_api):
    with xs.Model.from_text("x'=1\naux history=delay(x,.5)\n@ delay=1,total=1,dt=.05\ndone") as model:
        initial = model.run()
        get = model.get

        def older_get(name):
            if name == "DDEHIST":
                raise xs.EngineError("unknown name DDEHIST", E.ERR_NAME)
            return get(name)

        # Exercise the actual pre-36 dispatch path. A modern engine reads
        # solver controls separately and never calls this legacy getter.
        monkeypatch.setattr(model._engine, "api_version", old_api)
        monkeypatch.setattr(model, "get", older_get)
        with pytest.warns(RuntimeWarning, match="older engine"):
            assert model.continue_run(initial, 1)["X"][-1] == pytest.approx(2)


def test_current_delay_history_requirement_uses_the_solver_option(monkeypatch):
    with xs.Model.from_text("x'=1\naux history=delay(x,.5)\n@ delay=1,total=1,dt=.05\ndone") as model:
        initial = model.run()
        original = model.get

        def model_value(name):
            assert name != "DDEHIST"
            return original(name)

        monkeypatch.setattr(model, "get", model_value)
        with pytest.raises(ValueError, match="complete history interval"):
            model.continue_run(initial, 1)


@pytest.mark.parametrize("lag", [.37, .8, 1.3])
def test_stage_history_refinement_with_non_grid_lag_and_instantaneous_feedback(lag):
    # Choose a so that x(t)=exp(qt) solves the entire retarded problem,
    # including the prescribed history. Compare all stored binary32 rows.
    q, b = .7, 1.1
    a = q - b * np.exp(-q * lag)
    source = f"""par tau={lag},a={a:.17g},b={b}
x'=a*x+b*delay(x,tau)
x(0)=exp(.7*t)
init x=1
@ delay=2,total=4,dt=.25,ddehist=1,meth=rungekutta
done
"""
    errors = []
    with xs.Model.from_text(source) as model:
        for dt in [.25, .125, .0625, .03125]:
            run = model.run(dt=dt)
            assert run.diagnostics["status"] == "completed" and run.t[-1] == 4
            errors.append(np.max(np.abs(run["X"] / np.exp(q * run.t) - 1)))
    assert errors[1] < errors[0]/3 and errors[2] < errors[1]/4
    assert errors[3] < 7e-8 and errors[3] < errors[2]

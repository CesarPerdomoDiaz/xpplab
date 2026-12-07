import numpy as np
import pytest

import xpplab as xs
from xpplab.verification import refinement_runs, sampled_difference


def test_refinement_compares_requested_times_and_keeps_failed_prefix(tmp_path):
    model = tmp_path / "decay.ode"
    model.write_text("x'=-x\ninit x=1\n@ meth=euler,total=1,dt=.25\ndone\n")
    with pytest.warns(RuntimeWarning, match="out of bounds"):
        runs = refinement_runs(model, {"half": {"dt": 0.125}, "bound": {"bound": 0.5},
                                       "base": {}})
    assert runs["bound"].diagnostics["status"] == "bound"
    assert runs["base"].diagnostics["dt"] == 0.25
    t = np.arange(5) / 4
    error = sampled_difference(runs["base"], runs["half"], "X", t)
    np.testing.assert_allclose(error, 0.75**(4*t) - 0.875**(8*t), atol=1e-7)
    with pytest.raises(ValueError, match="incomplete"):
        sampled_difference(runs["bound"], runs["half"], "X", [0])
    with pytest.raises(ValueError, match="exactly once"):
        sampled_difference(runs["base"], runs["half"], "X", [0, 0.125])
    with pytest.raises(ValueError, match="output precision"):
        sampled_difference(runs["half"], runs["base"], "X", [1, 1 + 1e-10])
    with pytest.raises(ValueError, match="POIMAP"):
        refinement_runs(model, {"section": {"poimap": "section"}})


def test_delay_refinement_and_changed_horizon_match_the_exact_history():
    # x(t)=t also for negative time. On-grid delay samples have no
    # interpolation error. A ring sized for the old DT wrapped too early.
    source = "x(0)=t\nx'=1\naux past=delay(x,lag)\npar lag=.75\n@ delay=1,dt=.25,total=2\ndone\n"
    with xs.Model.from_text(source) as model:
        for horizon, step, lag in [(1, 0.0625, 0.75), (2, 0.0625, 1.5),
                                   (1, 0.125, 0.75)]:
            sol = model.run(delay=horizon, dt=step, lag=lag)
            # Compare the entire history to a freshly configured native run.
            with xs.Model.from_text(source.replace("delay=1,dt=.25",
                                                   f"delay={horizon},dt={step}")) as fresh:
                np.testing.assert_array_equal(sol["PAST"], fresh.run(lag=lag)["PAST"])
            # Once the delayed state comes from the integrated ramp, the
            # exact solution applies independently of history initialization.
            positive = sol.t >= lag
            np.testing.assert_array_equal(sol["PAST"][positive], sol.t[positive] - lag)
        with pytest.raises(xs.EngineError, match="history"):
            model.set(dt=0)
        assert model.get("DT") == 0.125
        np.testing.assert_array_equal(model.run()["PAST"], sol["PAST"])


def test_delay_preset_keeps_previous_grid_on_rejection():
    source = ("x(0)=t\nx'=1\naux past=delay(x,lag)\npar lag=.75\n"
              "set refine {dt=.0625}\nset invalid {delay=2,dt=0}\n"
              "@ delay=1,dt=.25,total=2\ndone\n")
    with xs.Model.from_text(source) as model:
        model.apply_set("refine")
        original = model.run()
        assert original["PAST"][-1] == 1.25
        with pytest.raises(xs.EngineError, match="history"):
            model.apply_set("invalid")
        assert (model.get("DT"), model.get("DELAY")) == (0.0625, 1)
        # The previous solution can still seed an initial condition.
        model.ic_last()
        assert model.get("X") == 2
        np.testing.assert_array_equal(model.run(x=0)["PAST"], original["PAST"])

import numpy as np
import pytest

import xpplab as xs


OSCILLATOR = ("x'=y\ny'=-x\naux clock=t\ninit x=0,y=1\n"
              "@ total=21,dt=.01,poivar=x,poipln=0,poisgn=1\ndone\n")


@pytest.mark.parametrize("mode", ["section", "max"])
def test_stored_crossing_continues_at_its_physical_time(mode):
    with xs.Model.from_text(OSCILLATOR) as model:
        first = model.run(poimap=mode)
        extended = model.continue_run(first, 10)
        assert model.get("total") == 21 and model.get("t0") == 0
        assert model.get("x") == 0 and model.get("y") == 1
        reference = model.run(total=float(first.t[-1]) + 10)
        assert len(extended) > len(first)
        for column in reference.columns:
            np.testing.assert_array_equal(extended[column][:len(first)], first[column])
            np.testing.assert_allclose(extended[column], reference[column], atol=.011, rtol=0)
        np.testing.assert_allclose(np.diff(extended.t), 2 * np.pi, atol=.011, rtol=0)
        assert extended.diagnostics is None
        assert len(extended.segment_diagnostics) == 2
        assert extended.segment_diagnostics[-1]["start_time"] == first.t[-1]
        assert extended.segment_diagnostics[-1]["requested_end_time"] == first.t[-1] + 10


@pytest.mark.parametrize(("setting", "value", "message"),
                         [("poimap", "off", "output mode"), ("poisgn", -1, "section"),
                          ("poipln", .25, "section"), ("poivar", "y", "section")])
def test_changed_crossing_definition_preserves_prior_table(setting, value, message):
    with xs.Model.from_text(OSCILLATOR) as model:
        first = model.run(poimap="section")
        model.set(**{setting: value})
        with pytest.raises(ValueError, match=message):
            model.continue_run(first, 10)
        np.testing.assert_array_equal(model.last_run()["CLOCK"], first["CLOCK"])
        assert model.run(poimap="off").t[-1] == 21


def test_intervals_cannot_start_a_clock_after_an_option_edit():
    with xs.Model.from_text(OSCILLATOR) as model:
        intervals = model.run(poimap="period")
        np.testing.assert_allclose(intervals.t, 2 * np.pi, atol=.01)
        model.set(poimap="off")
        with pytest.raises(ValueError, match="physical clock"):
            model.continue_run(intervals, 10)
        np.testing.assert_array_equal(model.last_run().t, intervals.t)
        assert model.run().t[-1] == 21


@pytest.mark.parametrize("policy", [0, 1])
def test_history_restart_refused_and_longer_run_recovers(policy):
    with xs.Model.from_text("x'=delay(x,.5)\nx(0)=1\n@ delay=1,total=1,dt=.025\ndone") as model:
        first = model.run(ddehist=policy)
        with pytest.raises(ValueError, match="history interval"):
            model.continue_run(first, 1)
        np.testing.assert_array_equal(model.last_run()["X"], first["X"])
        # Method of steps for x'=x(t-.5) with history 1.
        exact = 1 + 2 + 1.5**2 / 2 + 1**3 / 6 + .5**4 / 24
        error = .04 if policy == 0 else .002
        assert model.run(total=2)["X"][-1] == pytest.approx(exact, abs=error)


def test_continued_bound_keeps_both_segment_outcomes():
    with xs.Model.from_text("x'=1\n@ total=2,dt=.125,bound=3\ndone") as model:
        first = model.run()
        with pytest.warns(RuntimeWarning, match="bounds"):
            short = model.continue_run(first, 2)
        assert short.failure and short.t[-1] == 3
        assert [d["status"] for d in short.segment_diagnostics] == ["completed", "bound"]
        assert short.diagnostics is None
        np.testing.assert_array_equal(short["X"], np.arange(0, 3.125, .125))
        np.testing.assert_array_equal(model.run()["X"], first["X"])


def test_map_iterations_cannot_be_joined_to_flow_time():
    with xs.Model.from_text("x'=x+1\n@ meth=discrete,total=3,dt=1\ndone") as model:
        first = model.run()
        joined = model.continue_run(first, 3)
        np.testing.assert_array_equal(joined["X"], np.arange(7))
        model.set(meth="rungekutta")
        with pytest.raises(ValueError, match="different coordinates"):
            model.continue_run(joined, 3)
        np.testing.assert_array_equal(model.last_run()["X"], np.arange(3, 7))

"""Verify completion and table ownership through independent public operations."""
import numpy as np
import pytest

import xpplab as xs


LINEAR = "par r=1\nx'=r\ny'=0\ninit x=0,y=0\n@ total=2,dt=.1\ndone\n"
SADDLE = "x'=x\ny'=-y\ninit x=0,y=0\n@ total=1,dt=.1\ndone\n"


def test_failed_ensemble_keeps_the_failed_trial_and_allows_a_fresh_run():
    with xs.Model.from_text(LINEAR) as m:
        with pytest.warns(RuntimeWarning, match="negative variances"):
            assert len(m.ensemble(3).t) == 21
        with pytest.raises(xs.EngineError, match="out of bounds"):
            m.ensemble(3, bound=.25)
        np.testing.assert_allclose(m.last_run()["X"], [0, .1, .2])
        # Same length as the previous table, different analytic solution.
        recovered = m.run(total=.2, bound=10, r=2)
        np.testing.assert_allclose(recovered["X"], [0, .2, .4])
        np.testing.assert_array_equal(m.last_run()["X"], recovered["X"])
        with pytest.warns(RuntimeWarning, match="negative variances"):
            np.testing.assert_allclose(m.ensemble(3).mean["X"], recovered["X"], rtol=np.finfo(np.float32).eps)


@pytest.mark.parametrize(("parameter", "values", "last", "failed"),
                         [("r", [1, 2], 1.5, 2), ("x", [0, 2], 1, 2)])
def test_measured_sweep_refuses_bound_prefix_and_restores_inputs(parameter, values, last, failed):
    with xs.Model.from_text(LINEAR) as model:
        model.set(dt=.125, bound=3)
        measured = []
        def endpoint(sol):
            measured.append(sol.t[-1])
            return sol["X"][-1]
        with pytest.warns(RuntimeWarning, match="bounds"), pytest.raises(xs.SweepError) as caught:
            model.sweep(parameter, values, measure=endpoint)
        error = caught.value
        assert measured == [2]
        assert error.measurements == (2,) and error.completed_coordinates == ((values[0],),)
        assert error.coordinates == {parameter: failed}
        assert error.diagnostics["status"] == "bound" and error.diagnostics["requested_end_time"] == 2
        assert [d["status"] for d in error.completed_diagnostics] == ["completed"]
        assert error.trajectory.t[-1] == last and model.last_run().t[-1] == last
        assert model.get("r") == 1 and model.get("x") == 0
        assert model.run()["X"][-1] == 2
        with pytest.warns(RuntimeWarning, match="bounds"):
            raw = model.sweep(parameter, values)
        assert [s.diagnostics["status"] for s in raw] == ["completed", "bound"]
        with pytest.raises(xs.EngineError) as direct:
            xs.sweep_observables(raw[-1], ["X"])
        assert direct.value.diagnostics["status"] == "bound"


def test_partial_measured_grid_coordinates_and_successful_generator_grid():
    with xs.Model.from_text(LINEAR) as model:
        model.set(dt=.125, bound=5)
        with pytest.warns(RuntimeWarning), pytest.raises(xs.SweepError) as caught:
            model.sweep_grid("r", iter([1, 2]), "x", iter([0, 2]), measure=lambda s: s["X"][-1])
        error = caught.value
        assert error.measurements == (2, 4, 4)
        assert error.completed_coordinates == ((1, 0), (2, 0), (1, 2))
        assert error.coordinates == {"r": 2, "x": 2}
        assert error.diagnostics["status"] == "bound"
        assert model.get("r") == 1 and model.get("x") == 0
        model.set(bound=10)
        result, diagnostics = model.sweep_grid("r", iter([1, 2]), "x", iter([0, 2]),
                                               measure=lambda s: [s["X"][0], s["X"][-1]],
                                               with_diagnostics=True)
        np.testing.assert_array_equal(result, [[[0, 2], [0, 4]], [[2, 4], [2, 6]]])
        assert [[d["status"] for d in row] for row in diagnostics] == [["completed"] * 2] * 2


def test_measured_sweep_keeps_intentional_event_coverage():
    with xs.Model.from_text("par r=1\nx'=r\nglobal 1 x-.91 {arret=1}\n@ total=2,dt=.125\ndone") as model:
        endpoints, info = model.sweep("r", [.25, 1], measure=lambda s: s["X"][-1], with_diagnostics=True)
        assert endpoints[0] == .5 and endpoints[1] == pytest.approx(.91, abs=.125)
        assert [s["status"] for s in info] == ["completed", "event"]
        assert info[1]["requested_end_time"] == 2 and info[1]["last_sample_time"] < 2


def test_solver_failure_before_first_sweep_measurement():
    with xs.Model.from_text(LINEAR) as model:
        with pytest.raises(xs.SweepError) as caught:
            model.sweep("r", [1, 2], measure=lambda s: pytest.fail("failed trial measured"),
                        meth="gear", dtmin=.2)
        assert caught.value.measurements == () and caught.value.diagnostics["status"] == "failed"
        assert caught.value.trajectory.t.tolist() == [0]
        assert model.run(meth="rungekutta")["X"][-1] == 2


@pytest.mark.parametrize(("dt", "transient", "bounds"),
                         [(-.125, 0, (-2, 0)), (-.125, .5, (-2, -.5)),
                          (.125, 0, (0, 2)), (.125, .5, (.5, 2))])
def test_sweep_window_follows_elapsed_time_and_retains_amplitude_order(dt, transient, bounds):
    with xs.Model.from_text("x'=1\naux q=t*t\n@ total=2\ndone") as model:
        trial = model.run(dt=dt)
        row = xs.sweep_observables(trial, ["Q", "X"], transient=transient)
        assert (row["X_min"], row["X_max"]) == bounds
        selected = np.arange(transient, 2.125, .125) ** 2
        half = len(selected) // 2
        assert row["first_half_amplitude"] == np.ptp(selected[:half])
        assert row["second_half_amplitude"] == np.ptp(selected[half:])


def test_empty_section_endpoint_preserves_checked_trials_and_valid_empty_reducers():
    source = ("par r=1\nx'=r\n"
              "@ total=2,dt=.125,poimap=section,poivar=x,poipln=.9,poisgn=1\ndone")
    with xs.Model.from_text(source) as model:
        with pytest.raises(xs.SweepError) as caught:
            model.sweep("r", [1, .25], measure=lambda s: s["X"][-1])
        error = caught.value
        assert error.measurements == pytest.approx((.9,))
        assert error.completed_coordinates == ((1,),) and error.coordinates == {"r": .25}
        assert len(error.trajectory) == 0 and error.diagnostics["status"] == "completed"
        assert error.diagnostics["samples"] == 0 and error.diagnostics["last_sample_time"] is None
        assert model.get("r") == 1
        counts, info = model.sweep("r", [1, .25], measure=len, with_diagnostics=True)
        assert counts.tolist() == [1, 0] and [d["samples"] for d in info] == [1, 0]
        for exc in (IndexError, ValueError, KeyError):
            def fails(_):
                raise exc("user reducer failure")
            with pytest.raises(exc, match="user reducer failure"):
                model.sweep("r", [.25], measure=fails)
        with pytest.raises(IndexError):
            model.sweep("r", [1], measure=lambda s: s["X"][1000])
        assert model.run()["X"][-1] == pytest.approx(.9)


def test_ensemble_requires_a_shared_output_grid():
    source = ("par q=0,r=.4\nx'=1\nglobal 1 x-r {r=r+.3;arret=1}\n"
              "@ total=2,dt=.1\ndone\n")
    with xs.Model.from_text(source) as m:
        with pytest.raises(xs.EngineError, match="different output time grids"):
            m.ensemble(3)


def test_manifold_failure_and_recovery():
    with xs.Model.from_text(SADDLE) as m:
        m.set(meth="gear", dtmin=.2)
        with pytest.raises(xs.EngineError, match="Integration incomplete"):
            m.manifolds()
        np.testing.assert_array_equal(m.last_run().t, [0])
        m.set(meth="rungekutta", total=4, bound=.2)
        with pytest.warns(RuntimeWarning, match="out of bounds"):
            _, short = m.manifolds()
        assert all(traj.failure and 0 < abs(traj.t[-1]) < 4 for _, traj in short)
        m.set(total=.2, bound=10)
        _, complete = m.manifolds()
        assert len(complete) == 4
        for kind, traj in complete:
            assert traj.failure is None
            assert traj.t[-1] == pytest.approx(.2 if kind == "unstable" else -.2)


def test_boundary_value_solution_requires_a_completed_final_shot():
    source = "x'=1\nb x-1\ninit x=0\n@ total=2,dt=.1,bound=1.25\ndone\n"
    with xs.Model.from_text(source) as m:
        with pytest.raises(xs.EngineError, match="out of bounds"):
            m.bvp()
        assert m.get("x") == 0
        np.testing.assert_allclose(m.last_run()["X"], [1, 1.1, 1.2])
        m.set(bound=10)
        sol = m.bvp()
        assert m.get("x") == pytest.approx(1)
        assert sol.t[-1] == 2 and sol["X"][-1] == pytest.approx(3)
        m.set(meth="gear", dtmin=.2)
        with pytest.raises(xs.EngineError):
            m.bvp()
        assert len(m.last_run()) <= 1


def test_one_failed_manifold_branch_does_not_hide_three_valid_branches():
    source = "x'=x\ny'=-y\naux q=sqrt(x+.03)\n@ total=2,dt=.1\ndone\n"
    with xs.Model.from_text(source) as m:
        with pytest.warns(RuntimeWarning, match="Manifold branch .*Q is NaN"):
            eq, branches = m.manifolds()
        assert eq.kind == "saddle" and len(branches) == 3
        assert all(abs(run.t[-1]) == 2 and run.failure is None for _, run in branches)


def test_failed_shooting_search_has_no_stored_shot():
    with xs.Model.from_text("x'=1\nb 1\n@ total=2,dt=.1\ndone\n") as m:
        assert len(m.run()) == 21
        with pytest.raises(xs.EngineError, match="shooting method did not converge"):
            m.bvp()
        assert len(m.last_run()) == 0


def test_intentional_event_is_valid_for_an_ivp_and_early_for_an_endpoint_bvp():
    source = "x'=1\nb x\nglobal 1 x-.37 {arret=1}\n@ total=2,dt=.1\ndone\n"
    with xs.Model.from_text(source) as m:
        ivp = m.run()
        assert ivp.event == 1 and ivp.failure is None
        with pytest.raises(xs.EngineError, match="before its endpoint"):
            m.bvp()
        np.testing.assert_array_equal(m.last_run().t, ivp.t)


def test_successful_derived_analyses_preserve_the_original_trajectory():
    with xs.Model.from_text(LINEAR) as m:
        original = m.run()
        m.histogram("X", bins=5, range=(0, 2))
        m.fourier("X")
        for name in original.columns:
            np.testing.assert_array_equal(m.last_run()[name], original[name])
        np.testing.assert_array_equal(m.run()["X"], original["X"])


def test_failed_before_storage_and_successful_empty_run_are_distinct():
    with xs.Model.from_text(LINEAR) as m:
        assert len(m.run()) == 21
        m.set(meth="gear", dtmin=.2, trans=5)
        with pytest.raises(xs.EngineError, match="Integration incomplete"):
            m.run()
        assert len(m.last_run()) == 0
        with pytest.raises(xs.EngineError, match="No prior solution"):
            m.ic_last(shift=True)
        empty = m.run(meth="rungekutta")
        assert len(empty) == 0 and empty.failure is None
        assert len(m.run(trans=0)) == 21

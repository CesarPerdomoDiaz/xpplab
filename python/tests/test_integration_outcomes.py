"""Verify completion and table ownership through independent public operations."""
import numpy as np
import pytest

import xpplab as xs


LINEAR = "par r=1\nx'=r\ny'=0\ninit x=0,y=0\n@ total=2,dt=.1\ndone\n"
SADDLE = "x'=x\ny'=-y\ninit x=0,y=0\n@ total=1,dt=.1\ndone\n"


def test_failed_ensemble_keeps_the_failed_trial_and_allows_a_fresh_run():
    with xs.Model.from_text(LINEAR) as m:
        assert len(m.ensemble(3).t) == 21
        with pytest.raises(xs.EngineError, match="out of bounds"):
            m.ensemble(3, bound=.25)
        np.testing.assert_allclose(m.last_run()["X"], [0, .1, .2])
        # Same length as the previous table, different analytic solution.
        recovered = m.run(total=.2, bound=10, r=2)
        np.testing.assert_allclose(recovered["X"], [0, .2, .4])
        np.testing.assert_array_equal(m.last_run()["X"], recovered["X"])
        np.testing.assert_allclose(m.ensemble(3).mean["X"], recovered["X"], rtol=np.finfo(np.float32).eps)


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

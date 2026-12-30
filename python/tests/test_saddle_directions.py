"""Right eigendirections of nonsymmetric saddles, and the direction of map time."""

from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SADDLE = "x'=x+4*y\ny'=-2*y\n@ total=.25,dt=.00390625,meth=rungekutta\ndone\n"
MAP = "x(t+1)=.5*x\ny(t+1)=-2*y\n@ total=3,dt=1,meth=discrete\ndone\n"


def check_line(run, rate, direction):
    data = run.to_numpy()
    t, y = data[:, 0], data[:, 1:]
    initial = y[0]
    assert len(t) > 2 and t[0] == 0. and np.all(np.diff(t) * rate > 0.)
    # Compare every point with the exact trajectory in the right eigenspace.
    row = np.asarray(direction, dtype=float)
    scale = (initial @ row) / (row @ row)
    assert abs(scale) > 0.
    ideal = np.exp(rate * t[:, None]) * (scale * row)
    error = np.max(np.abs(y - ideal) / np.max(np.abs(ideal), axis=1)[:, None])
    assert error < 3e-7
    return scale


def test_saddle_branches_follow_the_right_not_left_eigenvectors():
    with xs.Model.from_text(SADDLE) as m:
        root, branches = m.manifolds()
        assert root.kind == "saddle"
        assert [k for k, _ in branches] == ["unstable", "unstable", "stable", "stable"]
        for i, rate, direction in ((0, 1, [1, 0]), (2, -2, [-4, 3])):
            scale = [check_line(run, rate, direction) for _, run in branches[i:i+2]]
            assert scale[0] == pytest.approx(-scale[1])
        for kind, run in branches:
            sign = 1 if kind == "unstable" else -1
            d = run.diagnostics
            assert d["status"] == "completed" and d["manifold"] == kind
            assert d["samples"] == len(run) == 65 and d["dt"] == sign / 256
            assert d["requested_end_time"] == d["solver_time"] == d["last_sample_time"] == sign / 4
        with pytest.raises(xs.EngineError, match="completed trajectory"):
            m.auto.cycle_seed()
        assert "manifold" not in m.run().diagnostics
        runs = m.shoot(at=root, directions="all")
        assert len(runs.directions) == len(runs) == 4
        for run, (rate, _) in zip(runs, runs.directions):
            check_line(run, rate, [1, 0] if rate > 0 else [-4, 3])


@pytest.mark.parametrize("direction", [-1, 1])
def test_eigensolver_workspace_does_not_replace_the_original_diagonal(direction):
    # The other two eigenvalues are -9 and -27, or their negatives.
    source = ("par q=1\nx'=q*(-14*x+14*y-2*z)\ny'=q*(14*x-5*y-16*z)\n"
              "z'=q*(-2*x-16*y+z)\n@ total=.03125,dt=.0009765625,meth=rungekutta\ndone\n")
    with xs.Model.from_text(source) as m:
        m.set(q=direction)
        eq, branches = m.manifolds()
        assert eq.kind == "saddle"
        assert len(branches) == 2
        for kind, run in branches:
            assert kind == ("unstable" if direction > 0 else "stable")
            check_line(run, 18*direction, [1, 2, -2])


def test_a_failed_optional_direction_does_not_discard_a_root():
    # Eigenvector inverse iteration for this map used to set Newton's
    # status to failure, even though its exact initial residual is zero.
    path = Path(__file__).parents[2] / "examples/studies/spectral-boundary/map.ode"
    with xs.load(path) as m:
        values = [2.**-13, 2.**-12, 2.**-10]
        m.set(feed=2.)
        for alpha in values:
            root = m.set(alpha=alpha).equilibrium()
            assert root.evidence.residual_inf == 0.
            assert root.stable is None
            assert np.isfinite(root.eigenvalues).all()
        result = m.equilibrium_sweep("alpha", values, checked=True)
        assert result.status == ("unresolved",) * len(values)
        assert np.isfinite(result.raw.to_numpy()).all()


def test_no_inverse_iteration_of_a_map_by_reversing_the_clock():
    with xs.Model.from_text(MAP) as m:
        with pytest.warns(RuntimeWarning, match="requires an inverse map"):
            eq, branches = m.manifolds()
        assert eq.discrete and eq.unstable_count == 1
        assert [kind for kind, _ in branches] == ["unstable", "unstable"]
        shots = m.shoot(eps=.125)
        assert [sign for _, sign in shots.directions] == [1, -1]
        for rate, _ in shots.directions:
            assert rate == pytest.approx(-2.)
        for run in [t for _, t in branches] + list(shots):
            np.testing.assert_array_equal(run.t, [0., 1., 2., 3.])
            np.testing.assert_allclose(run["Y"], run["Y"][0] * np.array([1., -2., 4., -8.]),
                                       rtol=2e-7, atol=0)
            assert abs(run["Y"][0]) > .09
            assert max(abs(run["X"])) < 1e-10
        saved = dict(m.initial_conditions), m.options
        for dirs in ("stable", "all"):
            with pytest.raises(ValueError, match="requires an inverse map"):
                m.shoot(directions=dirs)
        assert saved == (dict(m.initial_conditions), m.options)


def test_matrix_and_eigenvalue_must_correspond():
    with xs.Model.from_text(SADDLE) as m:
        for bad in ([1, 2], [[1], [2]], [[]], np.zeros((2, 3)), np.zeros((0, 0))):
            with pytest.raises(ValueError, match="nonempty square"):
                m.eigenvector(bad, 1)
        for bad, rate in (([[np.nan]], 1), ([[1]], np.inf)):
            with pytest.raises(ValueError, match="finite"):
                m.eigenvector(bad, rate)
        # Inverse iteration converges to the nearest direction, but 1.01
        # is not an eigenvalue. Its residual must reject the answer.
        with pytest.raises(xs.EngineError, match="eigenvector"):
            m.eigenvector(np.diag([1., -2.]), 1.01)
        v = m.eigenvector([[1, 4], [0, -2]], -2.)
        np.testing.assert_allclose(np.array([[1., 4.], [0., -2.]]) @ v, -2.*v, atol=1e-9)


def test_no_real_direction_claim_for_a_cluster_or_a_stale_target():
    with xs.Model.from_text("par r=0\nx'=r-x\ny'=-y\ndone\n") as m:
        eq = m.equilibrium()
        assert eq.stable is True and "cluster" in eq.evidence.issues[0]
        with pytest.raises(ValueError, match="separated"):
            m.shoot(directions="stable")
        m.set(r=1)
        with pytest.raises(ValueError, match="moved"):
            m.shoot(eq)
        with pytest.raises(ValueError, match="finite positive"):
            m.shoot(eps=float("nan"))
    with xs.Model.from_text("x'=x-y\ny'=x+y\nz'=2*z\ndone\n") as m:
        eq, branches = m.manifolds()
        assert eq.unstable_count == 3 and not branches


def test_a_step_too_small_to_change_the_state_is_not_a_trajectory():
    with xs.Model.from_text("x'=x-1\ny'=2-y\ninit x=1,y=2\ndone\n") as m:
        saved = dict(m.initial_conditions), m.options
        with pytest.raises(ValueError, match="distinct finite"):
            m.shoot(eps=1.e-50, total=3.)
        assert saved == (dict(m.initial_conditions), m.options)


def test_manifold_prefix_retains_the_only_sample_and_the_attempted_time():
    with xs.Model.from_text("x'=x\ny'=-2*y\n@ total=3,dt=.125,bound=.0126\ndone\n") as m:
        with pytest.warns(RuntimeWarning, match="out of bounds"):
            eq, paths = m.manifolds()
        assert eq.kind == "saddle" and len(paths) == 4
        for kind, path in paths:
            direction = 1 if kind == "unstable" else -1
            d = path.diagnostics
            assert path.failure and d["status"] == "bound" and d["manifold"] == kind
            assert d["samples"] == len(path) == 1
            assert d["last_sample_time"] == path.t[0] == 0.
            assert d["solver_time"] == direction / 8 and d["requested_end_time"] == direction * 3


def test_old_directions_cannot_be_used_with_a_foreign_vector_field():
    with xs.Model.from_text("par r=1\nx'=r*x+4*y\ny'=-2*y\ndone\n") as m:
        engine = m._engine

        def count():
            return engine.call("xppe_manifold_count", check=False)

        assert count() == 0
        assert m.equilibrium().kind == "saddle" and count() == 4
        m.set(r=-1)
        assert count() == 0
        with pytest.raises(xs.EngineError, match="find a saddle"):
            engine.call("xppe_manifold", 0, None)
        m.set(r=1)
        assert m.equilibrium().kind == "saddle" and count() == 4
        assert m.equilibrium_sweep("r", [1., 2.], checked=True).status == ("unstable", "unstable")
        assert m.get("r") == 1 and count() == 0
        m.equilibrium()
        assert count() == 4
        m.set_options(dt=.125)
        assert count() == 0


def test_branches_distinguish_invisible_and_rounded_away_initial_offsets():
    text = ("par q=1e8\nx'=x-q\ny'=2*(q-y)\ninit x=1e8,y=1e8\n"
            "@ dt=.125,total=.25,bound=1e20,meth=rungekutta\ndone\n")
    with xs.Model.from_text(text) as m:
        with pytest.warns(RuntimeWarning, match="binary32 output precision"):
            e, paths = m.manifolds()
        assert e.kind == "saddle" and len(paths) == 4
        assert all(not run.diagnostics["pair_visible"] for kind, run in paths)
        with pytest.warns(RuntimeWarning, match="binary32 output precision"):
            small = m.shoot(eps=.01)
        np.testing.assert_array_equal(small[0].to_numpy(), small[1].to_numpy())
        shots = m.shoot(eps=32.)
        assert abs(shots[0]["X"][0] - shots[1]["X"][0]) == 64.
        m.set_options(dt=1e-18, total=2e-18)
        with pytest.warns(RuntimeWarning, match="starting offset"):
            eq, paths = m.manifolds()
        assert eq.kind == "saddle" and not paths


def test_translated_nonlinear_saddle_uses_the_local_tangent():
    # u'=-u and w'=w-w^3. A one-sided h=.1 gives exactly the correct
    # eigenvalues but tilts the horizontal incoming tangent by about 50 degrees.
    src = ("par base=100\nu=x-base\nw=y-8*u*u\nx'=-u\ny'=w-w*w*w-16*u*u\n"
           "init x=100,y=0\n@ total=.25,dt=.00390625,meth=rungekutta,bound=1e16\ndone\n")
    with xs.Model.from_text(src) as m:
        eq, paths = m.manifolds()
        assert eq.kind == "saddle" and len(paths) == 4
        for path in [p for k, p in paths if k == "stable"] + list(
                m.shoot(directions="stable", eps=1/2560)):
            assert abs(path["Y"][0]) < 1.e-12
            assert abs(abs(path["X"][0] - 100.) - 1/2560) < 4.e-6
        assert all(p.diagnostics["pair_error"] < .01 for _, p in paths)


def test_controlled_offsets_must_straddle_the_checked_root():
    with xs.Model.from_text("x'=x+x*x\ny'=-2*y\ninit x=.001,y=0\n"
                            "@ total=1e-5,dt=1e-6,meth=rungekutta\ndone\n") as m:
        eq, paths = m.manifolds()
        assert eq["X"] > 9.e-7 and abs(eq.evidence.point[0]) < 1.e-15
        np.testing.assert_allclose([p["X"][0] for k, p in paths if k == "unstable"],
                                   [1.e-7, -1.e-7], rtol=2.e-7, atol=0)
        m.set(x=1.e-5).set_options(dt=1.e-10, total=1.e-9, newt_tol=.0001)
        with pytest.warns(RuntimeWarning, match="starting offset"):
            eq, paths = m.manifolds()
        assert eq.kind == "saddle" and not paths
        with pytest.raises(ValueError, match="root correction"):
            m.shoot(eps=1.e-11)


def test_orthogonal_leakage_does_not_make_a_lost_start_visible():
    src = "x'=x-1e8\ny'=-2*y\ninit x=1e8,y=0\n@ total=.25,dt=.125,bound=1e20,meth=rungekutta\ndone\n"
    with xs.Model.from_text(src) as m:
        with pytest.warns(RuntimeWarning, match="binary32"):
            _, paths = m.manifolds()
        assert len(paths) == 4
        for kind, path in paths:
            assert path.diagnostics["pair_visible"] == (kind == "stable")
        with pytest.warns(RuntimeWarning, match="binary32"):
            shots = m.shoot(eps=.0125)
        assert len(shots) == 2

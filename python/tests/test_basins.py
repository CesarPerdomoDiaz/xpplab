import numpy as np
import pytest

from xpplab.basins import equilibrium_basins


MODEL = ("u=(x+y)/2\nv=(x-y)/2\nx'=u-u^3-v\ny'=u-u^3+v\n"
         "@ total=10,dt=.025,nout=4\ndone\n")
AXIS = np.linspace(-1, 1, 9)
ARGS = dict(axes={"x": AXIS, "y": AXIS}, guesses=[{"x": -1, "y": -1}, {"x": 1, "y": 1}],
            radii=[.02, .02], dwell=1)


def test_basins_match_separatrix_and_partial_grid_is_explicit(tmp_path):
    p = tmp_path / "bistable.ode"
    p.write_text(MODEL)
    dense = equilibrium_basins(p, **ARGS)
    symmetry = np.add.outer(AXIS, AXIS)
    exact = np.where(symmetry == 0, 0, np.where(symmetry > 0, 2, 1))
    np.testing.assert_array_equal(dense.labels, exact)
    np.testing.assert_array_equal(dense.status, "completed")
    np.testing.assert_allclose(np.sort(np.array(dense.equilibria[0]["eigenvalues"])[:, 0]), [-2, -1], atol=1e-4)
    adaptive = equilibrium_basins(p, **ARGS, refine=True)
    sampled = adaptive.labels != -1
    assert 0 < np.count_nonzero(sampled) < exact.size
    np.testing.assert_array_equal(adaptive.labels[sampled], exact[sampled])
    assert np.isnan(adaptive.final_state[~sampled]).all()
    assert np.all(adaptive.status[~sampled] == "unsampled")


def test_short_incomplete_and_neutral_outcomes(tmp_path):
    p = tmp_path / "bistable.ode"
    p.write_text(MODEL)
    tiny = dict(ARGS, axes={"x": [-1, 0], "y": [-1, 0]}, dwell=.3)
    finite = equilibrium_basins(p, **tiny, settings={"total": .5})
    assert finite.labels.tolist() == [[1, 0], [0, 0]]
    with pytest.warns(RuntimeWarning, match="bounds"):
        stopped = equilibrium_basins(p, **tiny, settings={"bound": .5})
    assert stopped.labels[0, 0] == 0
    assert stopped.status[0, 0] == "bound"
    assert stopped.failures[0]["diagnostics"]["status"] == "bound"
    # The separatrix leads to a saddle, which cannot be an attracting target.
    with pytest.raises(ValueError, match="hyperbolic sink"):
        equilibrium_basins(p, **dict(tiny, guesses=[{"x": 0, "y": 0}]))
    p.write_text("x'=-x^3\ny'=-y\ndone\n")
    with pytest.raises(ValueError, match="hyperbolic sink"):
        equilibrium_basins(p, **dict(tiny, guesses=[{"x": 0, "y": 0}]))


def test_coordinate_order_and_missing_terminal_output(tmp_path):
    p = tmp_path / "decay.ode"
    p.write_text("x'=3-x\ny'=-2*(y+4)\n@ dt=.125,total=4\ndone\n")
    settings = dict(axes={"y": [-4.25, -4], "x": [2.75, 3]}, guesses=[{"x": 3, "y": -4}],
                    radii=[.0125, .0125], dwell=.5)
    grid = equilibrium_basins(p, **settings)
    assert grid.states == ["Y", "X"]
    np.testing.assert_array_equal(grid.labels, 1)
    np.testing.assert_allclose(grid.final_state[0, 0],
                               [-4-.25*np.exp(-8), 3-.25*np.exp(-4)], atol=1e-6)
    short = equilibrium_basins(p, **settings, settings={"nout": 6})
    np.testing.assert_array_equal(short.labels, 0)
    np.testing.assert_array_equal(short.status, "incomplete_output")


@pytest.mark.parametrize("bad", ["x'=t-x", "x'=heav(x)", "x'=delay(x,1)", "x(t+1)=x", "x'=ran(1)"])
def test_source_scope_rejects_non_autonomous_or_non_polynomial_dynamics(tmp_path, bad):
    p = tmp_path / "unsupported.ode"
    p.write_text(f"{bad}\ny'=-y\ndone\n")
    with pytest.raises(ValueError, match="polynomial"):
        equilibrium_basins(p, **ARGS)

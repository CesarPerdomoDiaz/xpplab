"""Compare every contour endpoint with independent one-step displacements."""
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


MODELS = Path(__file__).resolve().parents[2] / "tests" / "models"
WINDOW = (-3.1, 3.7), (-4.2, 3.8)


def test_fixed_point_and_frozen_contours():
    with xs.load(MODELS / "affine_map.ode") as m:
        eq = m.equilibrium()
        assert eq.discrete
        assert (eq["x"], eq["y"]) == pytest.approx((2, -1))
        frozen = m.nullcline_sweep("bias", [.5, 1, -.25], "x", "y", *WINDOW, grid=63)
        for (a, b), want in zip(frozen, [1, 2, -.5], strict=True):
            assert a.shape == b.shape == (63, 4)
            assert np.max(abs(a[:, ::2] - want)) < 1e-6
            assert np.max(abs(b[:, 1::2] + 1)) < 1e-6
        assert m.get("bias") == 1
        x, y, u, v = m.vector_field("x", "y", *WINDOW, n=11)
        np.testing.assert_allclose(u, 1 - .5*x)
        np.testing.assert_allclose(v, -.75 - .75*y)


@pytest.mark.parametrize("reverse", [False, True])
def test_coupled_saddle_coordinates(reverse):
    with xs.Model.from_text("x(t+1)=.5*x+.25*y+.75\ny(t+1)=-2*y+.5*x+2\n"
                            "@ meth=discrete,dt=1,total=3\ndone\n") as m:
        if reverse:
            b, a = m.nullclines("y", "x", *WINDOW[::-1], grid=63)
        else:
            a, b = m.nullclines("x", "y", *WINDOW, grid=63)
        for segments, drift in ((a, lambda x, y: -.5*x + .25*y + .75),
                                (b, lambda x, y: -3*y + .5*x + 2)):
            assert len(segments) >= 60
            coords = segments.reshape(-1, 2).T
            assert np.max(abs(drift(*(coords[::-1] if reverse else coords)))) < 2e-6


def test_curved_contour_converges():
    residual = []
    with xs.Model.from_text("x(t+1)=.25*x+.5*y*y-.1\ny(t+1)=.3*y+.2*x\n"
                            "@ meth=discrete,total=5,dt=1\ndone\n") as m:
        for grid in (31, 62, 124):
            a, _ = m.nullclines("x", "y", (-2, 2), (-2.01, 2.1), grid=grid)
            x, y = a.reshape(-1, 2).T
            residual.append(np.max(abs(-.75*x + .5*y*y - .1)))
    # Linear interpolation of .5*y**2 is in error by at most dy**2/8,
    # apart from the binary32 grid and endpoints.
    assert residual[-1] < (4.11/124)**2/8 + 1e-6
    assert min(np.array(residual[:-1]) / residual[1:]) > 3.9


def test_refuse_truncated_or_unrepresentable_grid():
    with xs.Model.from_text("x'=sin(100*x)\ny'=y\ndone\n") as m:
        for grid in (1, 2.5, 2**31 - 1, 2**32 + 3):
            with pytest.raises(ValueError, match="grid"):
                m.nullclines("x", "y", *WINDOW, grid=grid)
        for xlim in ((1e10, 1e10 + 1), (-np.inf, 1), (1e6, 1e6 + .5)):
            with pytest.raises(xs.EngineError, match="nullcline"):
                m.nullclines("x", "y", xlim, (-1, 1))
        with pytest.raises(xs.EngineError, match="10000 segments"):
            m.nullclines("x", "y", (-2, 2), (-2.01, 2.1), grid=201)
        assert len(m.nullclines("x", "y", (-.01, .01), (-1, 1), grid=19)[0]) == 19


def test_second_coordinate_failure_restores_parameter_and_clears_error():
    with xs.Model.from_text("par bias=5\nx'=x-.1\ny'=sqrt(bias+x)-y\ndone\n") as m:
        with pytest.raises(xs.EngineError, match="nonfinite"):
            m.nullcline_sweep("bias", [4, 1], "x", "y", *WINDOW)
        assert m.get("bias") == 5
        assert all(len(s) for s in m.nullclines("x", "y", *WINDOW))


def test_small_positive_field_has_no_zero():
    with xs.Model.from_text("x'=1e-27*(x+5)\ny'=y\ndone\n") as m:
        assert not len(m.nullclines("x", "y", *WINDOW, grid=63)[0])


def test_sign_flips_are_points():
    plt = pytest.importorskip("matplotlib.pyplot")
    with xs.load(MODELS / "flip_saddle.ode") as m:
        fig, (ax, raw) = plt.subplots(1, 2)
        try:
            with pytest.warns(RuntimeWarning, match="inverse map"):
                m.phase_plane("x", "y", xlim=(-2, 2), ylim=(-2, 2), ax=ax)
            plotted = [s for s in ax.lines if len(s.get_xdata()) > 1]
            assert len(plotted) == 3
            m.run().plot("y", x="x", ax=raw)
            assert all(s.get_linestyle() == "None" and s.get_marker() == "o"
                       for s in [*plotted, *raw.lines])
        finally:
            plt.close(fig)

"""The position drift in XPPAUT's symplect3 is hardwired to its next state."""
import math

import numpy as np
import pytest

import xpplab as xs
from xpplab import _engine
from xpplab.mcp.session import Session, ToolError
from xpplab.studies import read_grid, run_grid

SCALED = "par r=1\nx'=r*y\ny'=-r*x\ninit x=.5,y=0\n@ total=2,dt=.03125\ndone\n"


@pytest.mark.parametrize("equations,reason", [
    ("q'=1", "even number"),
    ("x'=y\ny'=-x\nz'=1", "even number"),
    ("par r=1\nq'=r*v\nv'=-r*q", "position derivative"),
    ("q'=v\nr'=w\nv'=-q\nw'=-r", "position derivative"),
    ("q'=v\nv'=-q-0.1*v", "position-only force"),
    ("q'=v\nv'=sin(t)-q", "position-only force"),
    ("f(x)=v*x\nq'=v\nv'=-f(q)", "position-only force"),
    ("f(x)=x*x\nq'=v\nv'=f(v)", "position-only force"),
    ("drag=v*.1\nq'=v\nv'=-q-drag", "position-only force"),
    ("q'=v\nv'=ran(1)-q", "position-only force"),
    ("q'=v\nv'=normal(0,1)-q", "position-only force"),
    ("q'=v\nv'=w\nr'=w\nw'=-r", "position-only force"),
])
def test_preflight_refuses_invalid_or_unverifiable_pairs(equations, reason):
    with xs.Model.from_text(equations + "\n@ meth=ymp,dt=.03125,total=1\ndone\n") as model:
        with pytest.raises(xs.EngineError, match=reason) as info:
            model.run()
        assert info.value.code == _engine.ERR_RANGE
        assert model._engine.call("xppe_rows") == 0
        assert model._engine.run_diagnostics is None
        assert len(model.run(meth="rungekutta")) == 33


def test_rejection_does_not_replace_an_earlier_trajectory():
    with xs.Model.from_text(SCALED) as model:
        good = model.run(r=.5)
        assert good["X"][-1] == pytest.approx(.5 * math.cos(1), abs=4e-8)
        with pytest.raises(xs.EngineError, match="ymp"):
            model.run(meth="symplectic")
        np.testing.assert_array_equal(model.last_run()["X"], good["X"])
        with pytest.raises(xs.EngineError, match="ymp"):
            model.lyapunov()
        with pytest.raises(xs.EngineError, match="ymp"):
            model.ensemble(3)
        recovered = model.run(meth="rungekutta")
        np.testing.assert_array_equal(recovered["X"], good["X"])


def test_multiple_explicit_pairs_and_fixed_quantities():
    # The normal modes q+r and q-r have angular frequencies 1 and sqrt(3).
    source = """force(z)=-z
spring=force(q-r)
q'=v
v'=-q+spring
r'=w
w'=-r-spring
init q=1
aux energy=(v^2+w^2+q^2+r^2+(q-r)^2)/2
@ meth=ymp,total=16,dt=.015625
done
"""
    with xs.Model.from_text(source) as m:
        run = m.run()
        assert run.diagnostics["method"] == "ymp"
        np.testing.assert_allclose(run["Q"] + run["R"], np.cos(run.t), atol=1e-6, rtol=0)
        np.testing.assert_allclose(run["Q"] - run["R"], np.cos(np.sqrt(3) * run.t), atol=2e-6, rtol=0)
        np.testing.assert_allclose(run["ENERGY"], np.ones_like(run.t), atol=1e-6, rtol=0)


def test_grid_refusal_preserves_zero_accepted_cells(tmp_path):
    with pytest.raises(ToolError, match="position derivative"):
        run_grid(SCALED, ("r", .5, 1.5, 4), ("X", .5, 1., 2), "X",
                 values={"meth": "ymp"}, workdir=tmp_path)
    path, = tmp_path.glob("*-sweep_grid-*.json")
    study = read_grid(path)
    assert not study.complete and study.completed == 0
    assert np.isnan(study.values).all()


def test_mcp_refuses_wrong_drift_before_saving_a_trajectory(tmp_path):
    session = Session(tmp_path)
    try:
        with pytest.raises(ToolError, match="position derivative"):
            session.simulate(SCALED, values={"meth": "ymp", "r": 1.5})
        assert list(tmp_path.glob("*.csv")) == []
    finally:
        session.close()

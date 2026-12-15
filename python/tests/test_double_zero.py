"""Independent double-zero controls for XPPAUT's planar HB2 curves."""
from dataclasses import asdict, replace
import json
import math
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError

SETTINGS = dict(epsl=1e-9, epsu=1e-9, epss=1e-9, npr=500)
TAIL = dict(ds=-.02, dsmax=.08, parmin=-1.05, parmax=1., nmax=160)
RATES = "classics/wilson_cowan.ode"
NORMAL = """par a=-.1,b=-.2
x'=y
y'=a+x^2+b*y-x*y
init x=-.316227766,y=0
done
"""


def rate_hopf(m, **options):
    m.set(drive=-.08)
    d = m.auto.equilibria("drive", **SETTINGS)
    return m.auto.continue_from(d.first("HB"), "two-parameter", second="bias",
                                **{**TAIL, **options})


def test_limit_is_independent_of_the_curve_stop_and_saves(tmp_path):
    with xs.load(xs.example(RATES)) as m:
        curve = rate_hopf(m)
        anchor = curve[-1]
        assert curve.termination == anchor.termination == "step_limit"
        assert anchor.value > -.825 and math.tau / anchor.period > .07
        m.set(drive=.09, bias=-.01, u=.31, v=.28)
        before = m.run(total=2)
        original = tmp_path / "source.auto"
        m.auto.save(original)
        size = len(m.auto.diagram)
        result = m.auto.double_zero(anchor)
        assert result.classification == "BT candidate"
        assert result.source_rows > 6 and result.source_omega == pytest.approx(math.tau / anchor.period)
        assert result.parameters == pytest.approx({"drive": -.827253522760872, "bias": -.799085045588346},
                                                 rel=0, abs=1e-9)
        assert result.state == pytest.approx({"U": .2345915943268, "V": .1339745962156}, rel=0, abs=1e-9)
        assert result.correction < 5e-5 and result.step_spread < 5e-8
        assert max(result.equilibrium_residual, abs(result.trace), abs(result.determinant)) < 1e-9
        assert 1e-4 < result.reciprocal_condition < .1
        assert 1e-8 <= result.regularity_resolution < result.reciprocal_condition
        assert result.jacobian_norm > 1
        assert m.get("drive") == .09 and m.get("bias") == -.01
        assert m.get("u") == .31 and m.get("v") == .28
        assert len(m.auto.diagram) == size
        assert m.auto.diagram[-1].termination == "step_limit"
        for col in ("U", "V"):
            np.testing.assert_array_equal(m.last_run()[col], before[col])
        np.testing.assert_array_equal(m.run()["U"], before["U"])
        again = tmp_path / "after.auto"
        m.auto.save(again)
        assert original.read_bytes() == again.read_bytes()
        restored = m.auto.reset().load(original)
        assert m.auto.double_zero(restored[-1].label) == result
        with pytest.raises(ValueError, match="differs"):
            m.auto.double_zero(replace(anchor, period=anchor.period * 1.01))


def test_quadratic_terms_via_independent_jordan_projection():
    # Project the *analytic* sigmoid Hessian in a Jordan chain. The engine
    # instead differentiates the trace and determinant along its null vector.
    with xs.load(xs.example(RATES)) as m:
        p = m.auto.double_zero(rate_hopf(m, nmax=120)[-1])
    u, v = p.state["U"], p.state["V"]
    a, b = u * (1-u), v * (1-v)
    weights = np.array([[12., -8.], [8., -4/3]])
    J = np.diag([a, b]) @ weights - np.eye(2)
    q = np.array([1., J[0, 0]/(8*a)])
    q /= np.linalg.norm(q)
    q1 = np.array([0., -q[0]/(8*a)])
    np.testing.assert_allclose(J @ q1, q, rtol=0, atol=1e-9)
    np.testing.assert_allclose(q, p.null_vector, rtol=0, atol=1e-9)
    left0, left1 = np.linalg.inv(np.column_stack((q, q1)))

    def hessian(x, y):
        return [a*(1-2*u), b*(1-2*v)] * (weights @ x) * (weights @ y)

    quadratic = .5 * left1 @ hessian(q, q)
    mixed = left0 @ hessian(q, q) + left1 @ hessian(q, q1)
    assert abs(p.a - quadratic) < p.a_resolution < 1e-4
    assert abs(p.b - mixed) < p.b_resolution < 1e-4


@pytest.mark.parametrize("degenerate", [False, True])
def test_known_normal_form_and_vanishing_mixed_term(degenerate):
    source = NORMAL
    if degenerate:
        source = source.replace("b=-.2", "b=.04").replace("-x*y", "-x^2*y")
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", ds=.001, dsmax=.001, nmax=200, parmin=-.2, parmax=.1, **SETTINGS)
        p = d.first("HB")
        c = m.auto.continue_from(p, "two-parameter", second="b", ds=.02, dsmax=.08, nmax=120)
        result = m.auto.double_zero(c[-1])
        np.testing.assert_allclose([*result.state.values(), *result.parameters.values()],
                                   np.zeros(4), atol=1e-9, rtol=0)
        assert abs(result.a - 1) < 1e-8
        if degenerate:
            assert abs(result.b) <= result.b_resolution
            assert result.classification == "unresolved"
        else:
            assert result.classification == "BT candidate" and abs(result.b + 1) < 1e-8


def test_cubic_switch_against_codimension_two_lesson():
    source = (Path(__file__).resolve().parents[2] / "docs/manual/codim2.md").read_text(encoding="utf-8")
    fence = chr(96)*3
    with xs.Model.from_text(source.split(fence + "ode\n", 1)[1].split(fence, 1)[0]) as m:
        d = m.auto.equilibria("lam", parmin=-2., parmax=2., ds=.01, dsmax=.05, nmax=500, **SETTINGS)
        hb = d.first("HB")
        assert hb.value > 0
        c = m.auto.continue_from(hb, "two-parameter", second="b", ds=.02, nmax=160)
        result = m.auto.double_zero(c[-1])
        assert result.classification == "BT candidate"
        assert result.parameters == pytest.approx({"lam": 2*(2/3)**1.5, "b": 1.}, rel=0, abs=1e-9)
        assert result.state == pytest.approx({"X": -math.sqrt(2/3), "Y": -math.sqrt(2/3)}, abs=1e-9, rel=0)


def test_refuse_nonlocal_or_nonhopf_estimate_without_losing_the_run():
    with xs.load(xs.example(RATES)) as m:
        c = rate_hopf(m, nmax=12)
        with pytest.raises(xs.EngineError, match="decreasing frequency"):
            m.auto.double_zero(c[-1])
        with pytest.raises(xs.EngineError, match="two-parameter"):
            m.auto.double_zero(2)
        with pytest.raises(ValueError, match="labelled"):
            m.auto.double_zero(c[2])
        for bad in (-1, 0, False, 2.9):
            with pytest.raises(ValueError):
                m.auto.double_zero(bad)
        assert m.auto.diagram[-1].termination == "step_limit"
        assert m.auto.hopf_criticality(2).classification == "supercritical"


def test_receding_frequency_is_not_a_zero():
    with xs.load(xs.example(RATES)) as m:
        c = rate_hopf(m, ds=.02, nmax=60)
        assert c[-1].period < c[0].period
        with pytest.raises(xs.EngineError, match="decreasing frequency"):
            m.auto.double_zero(c[-1])


def test_mcp_two_parameter_chain_and_read_only_inspection(tmp_path):
    session = Session(tmp_path)
    try:
        assert RATES in [v["name"] for v in session.find_examples("Wilson Cowan")["examples"]]
        one = session.continuation(RATES, parameter="drive", values={"drive": -.08}, settings=SETTINGS)
        start = next(p["label"] for p in one["special_points"] if p["type"] == "HB")
        two = session.continuation(RATES, from_label=start, second_parameter="bias",
                                   action="two-parameter", settings=TAIL)
        last = two["ends"][-1]
        assert last["bias"] < -.7 and last["period"] > 70
        assert any("double-zero" in advice for advice in two["next"])
        with pytest.raises(ToolError, match="only from_label"):
            session.continuation(RATES, action="double-zero", from_label=last["label"], reset=True)
        result = session.continuation(RATES, action="double-zero", from_label=last["label"])
        assert result["source_termination"] == "step_limit" and result["classification"] == "BT candidate"
        json.dumps(result, allow_nan=False)
        namespace = {}
        exec(result["python"], namespace)
        try:
            for field, value in asdict(namespace["estimate"]).items():
                assert value == result[field]
        finally:
            namespace["m"].close()
    finally:
        session.close()

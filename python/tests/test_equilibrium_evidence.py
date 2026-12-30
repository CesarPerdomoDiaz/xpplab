"""Independent fixed-point controls including failures and ambiguous spectra."""
from __future__ import annotations

import ctypes as C
import json
import math

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError


def model(equations):
    return xs.Model.from_text(equations + "\ndone\n", "equilibrium.ode")


@pytest.mark.parametrize("flow, stable, counts", [
    ("x'=-2*x", True, (1, 0)),
    ("x'=2*x", False, (0, 1)),
    ("x'=x-3*y\ny'=x-4*y", False, (1, 1)),
    ("x'=y\ny'=-x-.2*y", True, (2, 0)),
    ("x(t+1)=.3*x\n@ meth=discrete", True, (1, 0)),
    ("x(t+1)=-2*x\n@ meth=discrete", False, (0, 1)),
])
def test_separated_linear_spectra(flow, stable, counts):
    with model(flow) as m:
        e = m.equilibrium()
        q = e.evidence
        assert e.stable is stable
        assert (q.stable_count, q.unstable_count) == counts
        assert q.flags == q.raw_flags == 0
        assert q.scaled_correction == q.drift == q.residual_inf == 0
        assert q.margin > q.neutral_band
        assert q.eigenvalues == pytest.approx(e.eigenvalues, abs=1e-10)
        if "3*y" in flow:
            matrix = np.array([[1., -3.], [1., -4.]])
            assert q.rcond == pytest.approx(1/np.linalg.cond(matrix, np.inf))
            assert q.margin == pytest.approx((math.sqrt(13)-3)/2)
        if e.discrete:
            assert q.margin == pytest.approx(abs(abs(e.eigenvalues[0])-1))


@pytest.mark.parametrize("flow,issue", [
    ("x'=y\ny'=-x", "near_neutral"),
    ("x'=-x^3", "ill_conditioned"),
    ("x'=-1e-11*x", "near_neutral"),
    ("x'=-x+1e10*y\ny'=-y", "ill_conditioned"),
    ("x(t+1)=-x\n@ meth=discrete", "near_neutral"),
    ("x'=sin(t)-x", "unsupported_model"),
    ("x'=-x\nglobal 1 x {arret=1}", "unsupported_model"),
    ("x'=-x\nglobal 1 x-.00007 {arret=1}", "unsupported_model"),
    ("x'=-x\nglobal 1 x-1 {x=2}", "unsupported_model"),
    ("x'=-x\nglobal 1 t-1 {arret=1}", "unsupported_model"),
    ("x'=-x\nglobal 1 abs(x)-1 {arret=1}", "unsupported_model"),
    ("x'=-2*x+delay(x,1)\nx(0)=0\n@ delay=2", "unsupported_model"),
    ("d=delay(x,1)\nx'=-2*x+d\nx(0)=0\n@ delay=2", "unsupported_model"),
    ("x'=abs(x)-2*x", "unsupported_model"),
    ("x'=sqrt(x)-x", "numeric_failure"),
])
def test_unresolved_spectra_do_not_become_sinks(flow, issue):
    with model(flow) as m:
        e, branches = m.manifolds()
        q = e.evidence
        assert issue in q.issues and q.flags == q.raw_flags and q.drift == 0
        assert e.stable is None and e.kind == "unresolved" and not branches
        assert q.stable_count is q.unstable_count is None
        assert "unresolved" in e._repr_html_()
        if issue == "unsupported_model":
            assert q.eigenvalues is q.rcond is q.residual_inf is None


def test_stopping_surface_keeps_local_flow_and_event_history():
    with model("z=x-1\nx'=-x\nglobal -1 z {arret=1}\ninit x=2\n@ dt=.01,total=2") as m:
        before = m.run()
        assert before.event == 1
        e = m.equilibrium({"x": 0.})
        assert e.stable and e.evidence.flags == 0
        assert e.evidence.eigenvalues == pytest.approx([-1])
        after = m.run()
        assert after.event == 1 and np.array_equal(after["x"], before["x"])


def test_repeated_type_with_same_stability():
    with model("x'=y\ny'=-x-2*y") as m:
        e = m.equilibrium()
        assert e.evidence.issues == ("clustered_spectrum",)
        assert e.evidence.separation < 1e-6
        assert e.stable is True and e.kind == "stable (type unresolved)"
        assert e.evidence.stable_count == 2


def test_wilson_cowan_hopf_has_zero_residual_without_a_stability_claim():
    with xs.load(xs.example("classics/wilson_cowan.ode")) as m:
        m.set(drive=0, bias=0, u=.25, v=.25)
        before = m.run()
        e = m.equilibrium()
        q = e.evidence
        assert e.stable is None and "near_neutral" in q.issues
        assert q.neutral_band > q.margin and q.margin < 1e-10
        assert q.residual_inf < 1e-14 and q.drift == 0
        assert q.raw_difference > 1e-4 and q.repeat_difference < 1e-6
        assert max(abs(z.real) for z in e.eigenvalues) > 1e-4
        for z in q.eigenvalues:
            assert abs(z.imag) == pytest.approx(math.sqrt(11)/4, abs=1e-10)
        assert m.get("U") == m.get("V") == .25 and m.get("drive") == 0
        assert np.array_equal(before["U"], m.run()["U"])


def test_separate_check_keeps_original_root_and_thresholds():
    with xs.load(xs.example("lecar.ode")) as m:
        before = dict(m.initial_conditions)
        vtype = C.c_double * 2
        x, re, im = vtype(*before.values()), vtype(), vtype()
        m._engine.call("xppe_equilibrium", x, re, im)
        a, b, raw = vtype(), vtype(), (C.c_double * 12)()
        m._engine.call("xppe_equilibrium_check", x, re, im, a, b, raw, len(raw))
        e = m.equilibrium()
        q = e.evidence
        assert e.values == dict(zip(m.variables, x))
        assert np.array_equal(e.eigenvalues, np.array(re) + 1j*np.array(im))
        assert q.raw_flags == raw[0] and q.raw_residual_inf == raw[1]
        assert q.raw_scaled_correction == raw[3] and q.raw_rcond == raw[4]
        assert q.flags == 0 and q.raw_flags & 6
        assert q.point != tuple(x) and 0 < q.drift <= np.cbrt(np.finfo(float).eps)
        assert q.scaled_correction < math.sqrt(np.finfo(float).eps) < q.raw_scaled_correction
        assert q.residual_inf < q.raw_residual_inf
        assert max(abs(m.rhs(dict(zip(m.variables, q.point))))) == pytest.approx(q.residual_inf)
        assert dict(m.initial_conditions) == before


def test_small_residual_far_from_cubic_root_stays_unresolved():
    with model("x'=-x^3\ninit x=.002") as m:
        e = m.equilibrium()
        q = e.evidence
        assert 0 < q.residual_inf < 1e-8 and q.scaled_correction > 1e-4
        assert q.drift == 0 and e.stable is None and "large_correction" in q.issues


def test_map_residual_uses_map_minus_state():
    with model("x(t+1)=.5*x+1\n@ meth=discrete") as m:
        e = m.equilibrium()
        assert abs(e["x"]-2) < 1e-10
        assert e.evidence.residual_inf < 1e-10 and e.stable is True


def test_nonfinite_guesses_and_failed_sweeps_recover():
    with model("par a=1\nx'=a*x-1\ninit x=1") as m:
        with pytest.raises(xs.EngineError, match="finite guess"):
            m.equilibrium({"x": float("nan")})
        with pytest.raises(xs.EngineError, match="finite"):
            m.equilibrium_sweep("a", [1., np.nan])
        curve = m.equilibrium_sweep("a", [0., 1., 0., -1.])
        for column in ("X", "stable", "unstable"):
            assert np.array_equal(np.isnan(curve[column]), [True, False, True, False])
        assert curve["X"][[1, 3]] == pytest.approx([1., -1.])
        assert m.get("a") == 1 and m.equilibrium().stable is False


def test_mcp_keeps_failed_attempts_and_close_but_distinct_roots(tmp_path):
    session = Session(tmp_path)
    try:
        # The default forward Jacobian uses a 1e-6 increment at zero.
        # This polynomial has equal values on both sides of that increment.
        source = "x'=(x-.0000005)^2-.00000000000225\ninit x=0\ndone\n"
        result = session.equilibria(source, guesses=[{"x": -1e-6}, {"x": 2e-6}, {"x": 2e-6}])
        assert len(result["failed"]) == 1 and result["attempts"][0]["code"] < 0
        assert [x["index"] for x in result["attempts"][1:]] == [0, 1, 1]
        assert "grouped" in result["attempts"][-1]
        assert len(result["equilibria"]) == 2
        assert [r["values"]["X"] for r in result["equilibria"]] == pytest.approx([-1e-6, 2e-6])
        assert [r["stable"] for r in result["equilibria"]] == [True, False]
        assert all(r["evidence"]["margin"] > r["evidence"]["neutral_band"]
                   for r in result["equilibria"])
        json.dumps(result, allow_nan=False)
        replay = {}
        exec(result["python"], replay)
        try:
            assert replay["observed"] == replay["expected"]
            assert replay["attempts"][0] is None
            assert replay["eq"].values == result["equilibria"][0]["values"]
        finally:
            replay["m"].close()
        with pytest.raises(ToolError, match="finite"):
            session.equilibria(source, guesses=[{"x": np.inf}])
    finally:
        session.close()


def test_mcp_cubic_preserves_missing_fields(tmp_path):
    session = Session(tmp_path)
    try:
        result = session.equilibria("x'=-x^3\ndone\n")
        row = result["equilibria"][0]
        assert row["stable"] is None and row["evidence"]["rcond"] == 0
        assert row["evidence"]["unstable_count"] is None
        assert row["evidence"]["scaled_correction"] is None
        json.dumps(result, allow_nan=False)
    finally:
        session.close()


def test_regular_stable_cluster_retains_warning_after_separate_newton_solve():
    # Hindmarsh-Rose at rest. The fast mode dominates the global band.
    # The two slow modes still clear the stability boundary.
    with model("x'=y-x^3+3*x^2-z\ny'=1-5*x^2-y\nz'=.006*(4*(x+1.6)-z)") as m:
        e = m.equilibrium({"x": -1.6, "y": -10, "z": 0})
    q = e.evidence
    assert e.stable and "type unresolved" in e.kind
    assert q.raw_flags & 64 and q.raw_flags & 6
    assert q.issues == ("clustered_spectrum",)
    assert q.scaled_correction < q.raw_scaled_correction
    assert q.scaled_residual < q.raw_scaled_residual
    assert 0 < q.drift <= np.cbrt(np.finfo(float).eps)
    x = q.point[0]
    analytic = np.linalg.eigvals([[-3*x*x+6*x, 1, -1], [-10*x, -1, 0],
                                  [.024, 0, -.006]])
    assert max(analytic.real) < -q.neutral_band
    np.testing.assert_allclose(np.sort_complex(q.eigenvalues), np.sort_complex(analytic),
                               rtol=0, atol=1e-8)

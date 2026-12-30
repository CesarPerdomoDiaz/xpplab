"""Independent derivatives for features missed by all finite-difference probes."""
from contextlib import closing
from math import log, pi, sin, sinh, sqrt
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.equilibria import read_equilibria
from xpplab.mcp import Session


NARROW = "x'=x*(s*s-x*x)/(s*s+x*x)"
NESTED = "mix(a,b)=2*b*tanh(a/b)\ncombo(c,d)=mix(c,d)-c\nr=x\nz=combo(r,s)\nx'=z"


@pytest.mark.parametrize("equations, derivative, wide", [
    (NARROW, 1, "unstable"),
    ("x'=x*(s^2-x^2)/(s^2+x^2)", 1, "unstable"),
    ("x'=-x+2*s*tanh(x/s)", 1, "unstable"),
    (NESTED, 1, "unstable"),
    ("x'=-x+2*s*atan2(x,s)", 1, "unstable"),
    ("x'=x-2*s*tanh(x/s)", -1, "stable"),
    ("x'=-x*x*x/(s*s+x*x)", 0, "unresolved"),
    ("x(t+1)=2*x*s*s/(s*s+x*x)\n@ meth=discrete", 2, "unstable"),
    ("x(t+1)=-2*x*s*s/(s*s+x*x)\n@ meth=discrete", -2, "unstable"),
    ("x(t+1)=2*x*x*x/(s*s+x*x)\n@ meth=discrete", 0, "stable"),
])
def test_local_derivative_veto_preserves_raw_search(equations, derivative, wide):
    # At zero the derivative (multiplier for maps) is independent of s.
    # Probes with h >> s see the outer dynamics on both sides of the root.
    scales = [1., 1e-8, 1e-14, 1e-45, 1e-80, 1.]
    with xs.Model.from_text(f"par s=1\n{equations}\ninit x=0\ndone\n") as model:
        raw = model.equilibrium_sweep("s", scales)
        path = model.equilibrium_sweep("s", scales, checked=True)
        assert path.raw.to_numpy().tobytes() == raw.to_numpy().tobytes()
        assert path.status == (wide,) + ("unresolved",)*4 + (wide,)
        assert model.get("s") == 1.
        for i, s in enumerate(scales[1:-1], 1):
            model.set(s=s)
            # Independent, scale-aware secant. The rational expressions
            # differ from their exact derivative by at most 2*(h/s)^2.
            h = s/1000
            d = (model.rhs({"x": h})[0] - model.rhs({"x": -h})[0])/(2*h)
            assert d == pytest.approx(derivative, abs=2e-6)
            eq = model.equilibrium()
            q = eq.evidence
            assert eq["x"] == 0. and eq.stable is None
            assert q.issues == path.issues[i] == ("near_neutral",)
            assert q.stable_count is q.unstable_count is None
            assert q.neutral_band == path["eq_band"][i] >= q.margin
            assert abs(q.eigenvalues[0].real - derivative) > .9
            assert q.repeat_difference < q.margin/10
            assert np.isnan(path["eq_unstable"][i]) and np.isnan(path["eq_stable"][i])


def test_adjacent_sinks_and_unresolved_center_survive_search_and_replay(tmp_path):
    # Roots -s, 0, s have derivatives -1, +1, -1. Only the neighboring
    # sinks agree with the broad probes. Keep all three distinct.
    source = f"par s=1e-8\n{NARROW}\ninit x=0\ndone\n"
    with closing(Session(workdir=tmp_path)) as session:
        named = session.equilibria(source, guesses=[{"x": -1e-8}, {"x": 1e-8}])
        sampled = session.find_equilibria(source, guesses=10, box={"x": [0., 0.]}, seed=27)
        path = session.equilibrium_sweep(source, "s", [1., 1e-8, 1.])
        assert [r["status"] for r in path["preview"]] == ["unstable", "unresolved", "unstable"]
        assert [r["stable"] for r in named["equilibria"]] == [None, True, True]
        assert [r["stable"] for r in sampled["equilibria"]] == [None]
        for result in (named, sampled):
            archive = Path(result["study"])
            original = archive.read_bytes()
            data = read_equilibria(archive)
            assert data.counts["unresolved"] == 1 and data.counts["unstable"] == 0
            center = next(e for e in data.roots if e["x"] == 0.)
            assert center.eigenvalues[0].real < -.99
            assert center.evidence.issues == ("near_neutral",)
            assert center.stable is None
            replayed = data.replay()
            assert data.compare(replayed)["same_results"]
            assert archive.read_bytes() == original


@pytest.mark.parametrize("rhs, stable", [
    ("(1e8+x)-1e8", False),
    ("1e8-(1e8+x)", True),
])
def test_cancellation_at_smaller_steps_does_not_veto_a_sound_derivative(rhs, stable):
    with xs.Model.from_text(f"x'={rhs}\ndone\n") as model:
        assert model.rhs({"x": 1e-12})[0] == model.rhs({"x": -1e-12})[0] == 0.
        eq = model.equilibrium()
        assert eq.stable is stable
        assert eq.evidence.issues == ()
        assert eq.evidence.eigenvalues[0].real == pytest.approx(-1 if stable else 1)


@pytest.mark.parametrize("rhs, issue", [
    ("1e20*x-(1e20*x-2*x)-x", "near_neutral"),
    ("(1e20-(1e20-2))*x-x", "numeric_failure"),
    ("(1e20-(1e20-2))^2*x-x", "numeric_failure"),
    ("(1e-220*1e-220)*x*1e220*2e220-x", "numeric_failure"),
    ("1e-200*x*1e-200*1e200*2e200-x", "numeric_failure"),
    ("2e160*(atan(1e160*(x+1))-atan(1e160))-x", "numeric_failure"),
])
def test_lost_derivative_or_coefficient_is_inconclusive(rhs, issue):
    # Each real derivative at zero is positive. Both the tangent and
    # the finite differences can lose a term before a later rescaling.
    # An untrustworthy intermediate value vetoes the check even before
    # a derivative comparison. Cancellation of slopes widens the band.
    with xs.Model.from_text(f"x'={rhs}\ndone\n") as model:
        eq = model.equilibrium()
        assert eq.eigenvalues[0].real < 0 and eq.stable is None
        assert issue in eq.evidence.issues
        if issue == "near_neutral":
            assert eq.evidence.neutral_band >= eq.evidence.margin


@pytest.mark.parametrize("discrete, a, b, c, d, unstable", [
    (False, -1., 2., 1., -1., 1),      # -1 +/- sqrt(2)
    (False, -1., 1., 1., -1., None),   # 0, -2
    (False, -.2, -3., 2., -.2, 0),     # -.2 +/- sqrt(6) i
    (False, .2, -2., 1., -.2, None),   # +/- 1.4 i
    (True, .25, 2., .5, .25, 1),       # 1.25, -.75
    (True, .25, .75, .75, .25, None),  # 1, -.5
    (True, -.25, .75, .75, -.25, None),  # -1, .5
    (True, .25, -.5, .5, .25, 0),      # .25 +/- .5 i
])
def test_coupled_spectra_across_units_and_feature_widths(discrete, a, b, c, d, unstable):
    # At (0,0), J = [[a,b/u],[c*u,d]] is similar to [[a,b],[c,d]].
    # Neither the units u of y nor the width s changes the exact spectrum.
    # The broad secants can miss the off-diagonal b/u almost entirely.
    op = "(t+1)" if discrete else "'"
    source = (f"par a={a},b={b},c={c},d={d},s=1,u=1\n"
              f"x{op}=a*x+b*s*tanh(y/(s*u))\n"
              f"y{op}=c*u*x+d*y\ninit x=0,y=0\n"
              + ("@ meth=discrete\n" if discrete else "") + "done\n")
    widths = [1., 1e-2, 1e-5, 1e-8, 1e-16, 1e-40, 1e-80, 1.]
    with xs.Model.from_text(source) as model:
        for unit in (1e-10, 1e-5, 1e-3, 1., 1e3, 1e5, 1e10):
            model.set(u=unit)
            raw = model.equilibrium_sweep("s", widths)
            path = model.equilibrium_sweep("s", widths, checked=True)
            assert path.raw.to_numpy().tobytes() == raw.to_numpy().tobytes()
            assert model.get("u") == unit and model.get("s") == 1.
            for i, status in enumerate(path.status):
                if status in ("unresolved", "failed"):
                    assert np.isnan(path["eq_unstable"][i]) and np.isnan(path["eq_stable"][i])
                    continue
                assert unstable is not None, (unit, widths[i], status)
                assert path["eq_unstable"][i] == unstable
                assert path["eq_stable"][i] == 2-unstable
                assert status == ("unstable" if unstable else "stable")
            if unit == 1. and unstable is not None:
                assert path.status[0] == path.status[-1] == ("unstable" if unstable else "stable")
                assert path.status[-2] == "unresolved"


@pytest.mark.parametrize("rhs, derivative", [
    ("sin(x)", 1.), ("cos(x+1)-cos(1)", -sin(1)), ("tan(x)", 1.),
    ("asin(x)", 1.), ("acos(x)-acos(0)", -1.), ("atan(x)", 1.),
    ("sinh(x)", 1.), ("cosh(x+1)-cosh(1)", sinh(1)), ("tanh(x)", 1.),
    ("exp(x)-1", 1.), ("ln(x+1)", 1.), ("log10(x+1)", 1./log(10)),
    ("sqrt(x+1)-1", .5), ("-x", -1.), ("erf(x)", 2./sqrt(pi)),
    ("erfc(x)-1", -2./sqrt(pi)), ("atan2(x,2)", .5),
    ("atan2(1,x)-atan2(1,0)", -1.), ("2^x-1", log(2)),
    ("(x-2)^3+8", 12.), ("lgamma(2)-x", -1.),
    ("1e-200*x*1e-20*1e200*2e20-x", 1.),
])
def test_smooth_operations_keep_resolved_spectra(rhs, derivative):
    with xs.Model.from_text(f"x'={rhs}\ndone\n") as model:
        eq = model.equilibrium()
        assert eq.stable is (derivative < 0) and eq.evidence.issues == ()
        assert eq.evidence.eigenvalues[0].real == pytest.approx(derivative, abs=1e-10)


@pytest.mark.parametrize("rhs, issue", [
    ("lgamma(x+1)", "unsupported_model"),
    ("sqrt(x*x)-4*x", "numeric_failure"),
    ("((x*x)^.5)-4*x", "numeric_failure"),
    ("(x*x)/x-2*x", "numeric_failure"),
    ("-2*x+atan2(x,-1)-atan2(0,-1)", "numeric_failure"),
])
def test_missing_or_singular_derivative_withholds_verdict(rhs, issue):
    with xs.Model.from_text(f"x'={rhs}\ndone\n") as model:
        eq = model.equilibrium()
        assert issue in eq.evidence.issues
        assert eq.stable is eq.evidence.stable_count is eq.evidence.unstable_count is None

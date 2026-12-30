"""Independent linear crossing oracles. AUTO's original rows remain intact."""
from dataclasses import asdict, replace
import json
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SHEAR = Path(__file__).resolve().parents[2] / "examples/studies/sheared-floquet/sheared.ode"
TIGHT = dict(epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)
SETTINGS = dict(TIGHT, ds=.013, dsmax=.013, iads=0, nmax=17, npr=6,
                parmin=-.3, parmax=.3)


def linear(rate="a", w="1", x="x", extra="", parameters=""):
    return (f"par a=-.1{parameters}\nq={rate}\nx'=q*{x}-{w}*y\ny'={w}*{x}+q*y\n"
            f"{extra}done\n")


def check_moving(result):
    assert result.value == pytest.approx(.008, abs=1e-10)
    assert result.frequency == pytest.approx(1., abs=1e-10)
    assert result.slope == pytest.approx(1., abs=1e-9)
    assert result.state == pytest.approx(dict(X=.008, Y=0.), abs=1e-10)
    assert result.companion_gap is None and not result.unstable_others
    assert abs(result.rate) < result.band and result.evaluations >= 7


def test_missed_unlabelled_crossing_is_separate_and_reproducible(tmp_path):
    with xs.load(SHEAR) as m:
        m.set(sense=-.03)
        d = m.auto.equilibria("a", **SETTINGS)
        b, = d.hopf_brackets()
        assert d[b.last].hopf_bracket == b and not d[b.last].label
        assert b.label is None and b.native_value is None
        assert all(not p.stable for p in (d[b.first], d[b.last]))
        assert b.values[0] < 0 < b.values[1] and b.rates == pytest.approx(b.values, abs=1e-10)
        assert b.phases == pytest.approx((1., 1.), abs=1e-10)
        assert b.companion_gap == pytest.approx(.0075, abs=1e-10)
        assert d[b.first:b.last+1].hopf_brackets() == [b]
        assert not d[b.first+1:].hopf_brackets() and not d[::-1].hopf_brackets()
        path = tmp_path / "before.auto"
        m.auto.save(path)
        # Reconstruct the historical slots from the point, then put the live
        # model back even though its parameter values have changed.
        m.set(sense=1., a=.2, shear=2., x=.55)
        before = m.auto.settings.copy()
        result = m.auto.refine_hopf(b)
        assert m.auto.refine_hopf(d[b.last]) == result
        assert m.get("sense") == 1. and m.get("a") == .2 and m.get("shear") == 2.
        assert m.get("x") == .55 and before == m.auto.settings
        assert result.unstable_others == 2
        assert result.companion_gap == pytest.approx(.0075, abs=1e-12)
        assert abs(result.value) < 1e-10 and abs(result.rate) < 1e-10
        assert result.frequency == pytest.approx(1., abs=1e-10)
        assert result.slope == pytest.approx(1., abs=1e-9)
        assert result.residual == 0 and result.state == dict(X=0., Y=0., U=0., V=0.)
        json.dumps(asdict(result), allow_nan=False)
        after = tmp_path / "after.auto"
        m.auto.save(after)
        assert path.read_bytes() == after.read_bytes()
        with pytest.raises(ValueError, match="ending row"):
            m.auto.refine_hopf(d[b.first])
        with pytest.raises(TypeError, match="HopfBracket"):
            m.auto.refine_hopf(b.last)
        with pytest.raises(ValueError, match="differs"):
            m.auto.refine_hopf(replace(b, first=0))
        with pytest.raises(ValueError, match="differs"):
            m.auto.refine_hopf(replace(d[b.last], value=10.))
        with pytest.raises(ValueError, match="labelled"):
            m.auto.continue_from(d[b.last])
        assert len(m.auto.diagram) == len(d)
        m.auto.reset()
        with pytest.raises(ValueError, match="differs"):
            m.auto.refine_hopf(b)
    with xs.load(SHEAR) as fresh:
        fresh.auto.load(path)
        restored, = fresh.auto.diagram.hopf_brackets()
        assert restored == b
        assert fresh.auto.refine_hopf(restored) == result


@pytest.mark.parametrize("direction", [1, -1])
def test_moving_equilibrium_and_native_label_in_either_direction(direction):
    with xs.Model.from_text(linear("a-.008", x="(x-a)")) as m:
        if direction < 0:
            m.set(a=.1)
        d = m.auto.equilibria("a", **dict(SETTINGS, ds=direction*.013, nmax=22))
        b, = d.hopf_brackets()
        assert (b.values[1] - b.values[0]) * direction > 0
        assert b.native_value == d.first("HB").value and b.label == d.first("HB").label
        assert b.last > b.first + 1
        assert not d[b.first:b.last+1:b.last-b.first].hopf_brackets()
        check_moving(m.auto.refine_hopf(b))
        assert not m.auto.continue_from(b.label, "periodic", nmax=3).hopf_brackets()


@pytest.mark.parametrize("source,steps,reason", [
    (linear(w="4"), SETTINGS, "folded"),
    (linear("a*a*a"), dict(SETTINGS, ds=.04, dsmax=.04), "transverse"),
    (linear(extra="u'=a*u-1.5*v\nv'=1.5*u+a*v\n"), SETTINGS, "more than one pair"),
    (linear(extra="u'=-1e-9*u-v*.4\nv'=.4*u-1e-9*v\n"), SETTINGS, "another mode"),
    (linear(extra="u'=-v*.4\nv'=.4*u\n"), SETTINGS, "another mode"),
])
def test_uncertain_crossing_keeps_the_original_diagram(source, steps, reason):
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **steps)
        b, = d.hopf_brackets()
        m.set(a=.2)
        with pytest.raises(xs.EngineError, match=reason):
            m.auto.refine_hopf(b)
        assert m.get("a") == .2
        assert m.auto.diagram.hopf_brackets() == [b]


@pytest.mark.parametrize("source", [
    linear(extra="u'=a*u-v\nv'=u+a*v\n"),
    "par a=-.1\nx(t+1)=(1+a)*y\ny(t+1)=-(1+a)*x\n@ meth=discrete\ndone\n",
    linear("a*a"),
])
def test_no_pair_identity_or_no_flow_sign_crossing(source):
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **SETTINGS)
        assert min(p.value for p in d) < 0 < max(p.value for p in d)
        assert not d.hopf_brackets()


def test_restore_recorded_fixed_parameter_before_checking():
    with xs.Model.from_text(linear("a-bias", x="(x-a)",
                                  parameters=",b=1,c=2,d=3,e=4,f=5,g=6,h=7,bias=.008")) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, nmax=22))
        b, = d.hopf_brackets()
        m.set(bias=.04)
        with pytest.raises(xs.EngineError, match="bias"):
            m.auto.refine_hopf(b)
        m.set(bias=.008)
        check_moving(m.auto.refine_hopf(b))


def test_wilson_cowan_trace_slope_and_morris_lecar_scalar_roots():
    with xs.load(xs.example("classics/wilson_cowan")).set(drive=-.08) as m:
        d = m.auto.equilibria("drive", **TIGHT)
        h = m.auto.refine_hopf(d.hopf_brackets()[0])
        assert abs(h.value) < 1e-9 and 0 < h.scale < 1e-5
        assert h.frequency == pytest.approx(sqrt(11.)/4., abs=1e-9)
        assert h.state == pytest.approx(dict(U=.25, V=.25), abs=1e-9)
        assert h.slope == pytest.approx(39./44., abs=1e-6)
        assert h.coarse_slope == pytest.approx(39./44., abs=1e-6)
        assert h.rcond > 0 and h.residual <= 1e-10
        assert h.bracket.label == d.first("HB").label
        assert not m.auto.continue_from(h.bracket.label, "two-parameter", second="bias",
                                        nmax=12).hopf_brackets()
    with xs.load(xs.example("lecar.ode")).apply_set("hopf") as m:
        d = m.auto.equilibria("iapp", **TIGHT)
        lo, hi = [m.auto.refine_hopf(b) for b in d.hopf_brackets()]
        # Scalar trace roots independently derived in test_checked_range.py.
        np.testing.assert_allclose([lo.value, hi.value],
                                   [.2624534452082198, .45683917807152863],
                                   atol=1e-9, rtol=0.)
        assert lo.slope > 0 > hi.slope and not lo.unstable_others and not hi.unstable_others


@pytest.mark.parametrize("rate", [
    "a*tanh(a/d)^2",
    "a^3/(a*a+d*d)",
    "a*(1-2*exp(-a*a/(d*d)))",
    "a*(2*tanh(a/d)^2-1)",
])
def test_coarse_agreement_cannot_promote_a_flat_or_reversed_tangent(rate):
    # The central pair has derivative zero or -1. Two broad symmetric
    # differences previously agreed on +1 for d=1e-5.
    with xs.Model.from_text(linear(rate, parameters=",d=1e-5")) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, ds=.04, dsmax=.04, nmax=8))
        b, = d.hopf_brackets()
        assert b.rates[0] < 0 < b.rates[1]
        with pytest.raises(xs.EngineError, match="transverse"):
            m.auto.refine_hopf(b)


@pytest.mark.parametrize("rate,expected", [
    ("gain(x,a)", 1.2),
    ("sin(x)+a", 3.),
    ("x+atan(x)+tanh(x)+sinh(x)", 8.),
    ("cos(x)+cosh(x)-2+exp(a)-1", 1.),
    ("(1+x)^3-1+a^2", 6.),
    ("0-x", -2.),
    ("erf(x)-erfc(x)+1", 8./sqrt(np.pi)),
])
def test_directional_derivative_follows_the_moving_parent(rate, expected):
    # Equilibrium (x,y,z)=(2a,0,0). Omitting the parent velocity gives
    # the partial derivative at fixed x, which is wrong in most cases.
    source = f"""par a=-.1
gain(v,b)=v/(2+a)+.2*b
q={rate}
x'=2*a-x
y'=q*y-z
z'=y+q*z
init x=-.2
done
"""
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, nmax=48))
        b, = d.hopf_brackets()
        h = m.auto.refine_hopf(b)
        assert abs(h.value) < 1e-9 and h.scales >= 4
        assert h.local_slope == pytest.approx(expected, rel=1e-7)
        assert h.slope == pytest.approx(expected, rel=1e-6)
        assert h.coarse_slope == pytest.approx(expected, rel=1e-6)
        assert h.scale < h.spacing <= 4*h.scale
        assert h.companion_gap == pytest.approx(1., abs=1e-10)


def test_ambiguous_denominator_in_function_requires_a_supported_expression():
    # The smooth-flow screen treats every user function argument as a
    # possible state. The same parameter written directly is checked above.
    source = """par a=-.1
gain(v,b)=v/(2+b)+.2*b
q=gain(x,a)
x'=2*a-x
y'=q*y-z
z'=y+q*z
init x=-.2
done
"""
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, nmax=48))
        with pytest.raises(xs.EngineError, match="smooth autonomous"):
            m.auto.refine_hopf(d.hopf_brackets()[0])


@pytest.mark.parametrize("top", [.4, 2.5])
def test_pair_cannot_change_identity_inside_the_step(top):
    # The measured pair at frequency 1 has growth a-.007*g. At zero
    # another pair crosses with frequency 1.25, and the original pair
    # is still damped. Matching the closest frequency alone chose it.
    source = f"""par a=-.1,w=.01
g=exp(-((a/w)^4))
r=a-.007*g
s=a*g-.001*(1-g)
nu=1+{top}*g
x'=r*x-nu*y
y'=nu*x+r*y
u'=s*u-1.25*v
v'=1.25*u+s*v
done
"""
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, ds=.04, dsmax=.04, nmax=8))
        b, = d.hopf_brackets()
        assert b.pairs == 1 and max(b.phases) < 1.00001
        with pytest.raises(xs.EngineError, match="frequency|another mode"):
            m.auto.refine_hopf(b)


def test_same_signed_endpoints_do_not_prove_branch_identity_between_them():
    # The upper sheet z=b(a) has growth a. A broad step misses its hump,
    # and a local Newton solve at a=.0005 lands on z=b(a)-.05 instead.
    source = """par a=-.1,w=.015,dist=.05,offs=.0005
b=dist*exp(-((a/w)^32))
q=a+offs*(z-b)/dist
x'=q*x-y
y'=x+q*y
z'=-(z-b)*(z-b+.5*dist)*(z-b+dist)/(dist*dist)
done
"""
    with xs.Model.from_text(source) as m:
        d = m.auto.equilibria("a", **dict(SETTINGS, ds=.04, dsmax=.04, nmax=8))
        b, = d.hopf_brackets()
        with pytest.raises(xs.EngineError, match="local branch|correction failed|another mode"):
            m.auto.refine_hopf(b)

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

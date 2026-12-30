"""Known spectra whose equilibrium residuals and repeated Jacobians agree."""
import numpy as np
import pytest

import xpplab as xs


# S = I + e_(last,first) changes coordinates in an upper triangular chain
# with unit superdiagonal. Its eigenvalues are still the diagonal entries.
# The flow has rates alpha+j*beta +/- 2i. The maps have multipliers
# -(1+alpha+j*beta) or +/- i*(1+alpha+j*beta). Only the first block
# is unstable in each case below.
FLOW = """par alpha=.001,beta=-.001
v0'=-2*v1+v2+alpha*v0
v1'=2*v0+v3+alpha*v1
v2'=-2*v3+v4+(alpha+beta)*v2
v3'=2*v2+v5+(alpha+beta)*v3
v4'=-v0-2*v5+v6+(alpha+2*beta)*v4
v5'=-v1+2*v4+v7+(alpha+2*beta)*v5
v6'=v2-2*v7+(alpha+3*beta)*v6-3*beta*v0
v7'=v3+2*v6+(alpha+3*beta)*v7-3*beta*v1
done
"""
MAP = """par alpha=.001,beta=-.001
v0(t+1)=v1-(1+alpha)*v0
v1(t+1)=v2-(1+alpha+beta)*v1
v2(t+1)=v3-(1+alpha+2*beta)*v2
v3(t+1)=v4-(1+alpha+3*beta)*v3
v4(t+1)=-v0+v5-(1+alpha+4*beta)*v4
v5(t+1)=v1-(1+alpha+5*beta)*v5+5*beta*v0
@ meth=discrete
done
"""
ROTATION = """par alpha=.001,beta=-.001
v0(t+1)=v2-(1+alpha)*v1
v1(t+1)=v3+(1+alpha)*v0
v2(t+1)=v4-(1+alpha+beta)*v3
v3(t+1)=v5+(1+alpha+beta)*v2
v4(t+1)=v6-v0-(1+alpha+2*beta)*v5
v5(t+1)=v7-v1+(1+alpha+2*beta)*v4
v6(t+1)=v2-(1+alpha+3*beta)*v7+3*beta*v1
v7(t+1)=v3+(1+alpha+3*beta)*v6-3*beta*v0
@ meth=discrete
done
"""


@pytest.mark.parametrize(("source", "alpha", "beta"), [
    (FLOW, 2.**-17, -2.**-12),
    (MAP, 2.**-12, -2.**-9),
    (ROTATION, 2.**-21, -2.**-15),
])
def test_well_conditioned_root_can_have_unreliable_stability(source, alpha, beta):
    with xs.Model.from_text(source) as m:
        m.set(alpha=alpha, beta=beta)

        def rhs(v):
            return m.rhs(dict(zip(m.variables, v)))

        # Directly verify the unstable eigenspace in the parsed equations.
        if source != MAP:
            u = np.array([1., 0., 0., 0., 0., 0., 1., 0.])
            v = np.roll(u, 1)
            rate, omega = (alpha, 2.) if source == FLOW else (0., 1.+alpha)
            np.testing.assert_array_equal(rhs(u), rate*u + omega*v)
            np.testing.assert_array_equal(rhs(v), -omega*u + rate*v)
        else:
            u = np.array([1., 0., 0., 0., 0., 1.])
            np.testing.assert_array_equal(rhs(u), -(1+alpha)*u)

        eq = m.equilibrium()
        e = eq.evidence
        assert e.residual_inf == 0. and e.rcond > .05
        assert "ill_conditioned" in e.issues
        assert eq.stable is None and eq.kind == "unresolved"
        assert e.stable_count is e.unstable_count is None
        assert len(eq.eigenvalues) == len(e.eigenvalues) == len(u)
        assert np.isfinite(eq.eigenvalues).all() and np.isfinite(e.eigenvalues).all()

        # Preserve the legacy sweep while withholding the checked counts.
        checked = m.equilibrium_sweep("alpha", [alpha], checked=True)
        raw = m.equilibrium_sweep("alpha", [alpha])
        np.testing.assert_array_equal(checked.raw.to_numpy(), raw.to_numpy())
        assert checked.status == ("unresolved",)
        assert "ill_conditioned" in checked.issues[0]
        assert np.isnan(checked["eq_stable"][0]) and np.isnan(checked["eq_unstable"][0])

        m.set(beta=-2.**-5)
        path = m.equilibrium_sweep("alpha", [-.25, .25], checked=True)
        assert path.status == ("stable", "unstable")
        np.testing.assert_array_equal(path["eq_unstable"], [0, len(u)])


def companion_chain(n, alpha, beta):
    # Same similarity, now with a separate primary pair a +/- i.
    s = np.eye(n)
    s[-1, 0] = 1.
    inverse = np.eye(n)
    inverse[-1, 0] = -1.
    rates = np.diag(alpha + beta*np.arange(n)) + np.diag(np.ones(n-1), 1)
    a = (np.kron(s @ rates @ inverse, np.eye(2))
         + np.kron(np.eye(n), [[0., -2.], [2., 0.]]))
    src = "par a=-.1\nx'=a*x-y\ny'=x+a*y\n"
    for j, row in enumerate(a):
        expr = "".join(f"{r:+.17g}*v{k}" for k, r in enumerate(row) if r)
        src += f"v{j}'=" + expr.removeprefix("+") + "\n"
    return src + "done\n"


@pytest.mark.parametrize(("n", "rate"), [(4, 0.), (6, -2.**-11)])
def test_undetermined_companion_count_prevents_crossing_estimate(n, rate):
    # All the companions are neutral (n=4) or strictly stable (n=6).
    # Identical local spectra previously reported four or two unstable.
    with xs.Model.from_text(companion_chain(n, rate, rate)) as m:
        d = m.auto.equilibria("a", ds=.04, dsmax=.04, iads=0, parmin=-.3, parmax=.3,
                              nmax=8, npr=6, epsl=1e-9, epsu=1e-9, epss=1e-9,
                              itmx=20, itnw=12, mxbf=0)
        b, = d.hopf_brackets()
        with pytest.raises(xs.EngineError, match="unresolved"):
            m.auto.refine_hopf(b)
        assert m.auto.diagram.hopf_brackets() == [b]


def test_full_size_oscillator_chain_keeps_resolved_counts():
    # The matrix is block triangular with 16 separated conjugate pairs.
    # Strong feedforward coupling rules out the cheap row dominance bound.
    src = "par a=-.25,c=0\n"
    for j in range(16):
        w = (j+1)/8
        drive = f"+c*u{j-1}" if j else ""
        src += f"u{j}'=a*u{j}-{w}*v{j}{drive}\nv{j}'={w}*u{j}+a*v{j}\n"
    with xs.Model.from_text(src + "done\n") as model:
        for c in (0., .5):
            model.set(c=c)
            path = model.equilibrium_sweep("a", [-.25, .25], checked=True)
            assert path.status == ("stable", "unstable")
            np.testing.assert_array_equal(path["eq_unstable"], [0, 32])


@pytest.mark.parametrize(("discrete", "q", "r"), [
    (False, 2**36, 1.),
    (False, 2**20, 2.**-20),
    (True, 2**36, 1.),
])
def test_unit_changes_cannot_turn_an_unstable_equilibrium_into_a_sink(discrete, q, r):
    # In centered coordinates (x/q - c, y - c), the Jacobian is
    # [-r, 1; 4r, -2] for the flow (det = -2r) or
    # [-.5, 1; 4, -.25] for the map (both multipliers outside the circle).
    # In unscaled units the legacy QR iteration can drop the small lower
    # entry and return the two negative diagonal entries as eigenvalues.
    if discrete:
        equations = ("x(t+1)=c*q-.5*(x-c*q)+q*(y-c)",
                     "y(t+1)=c+4*(x-c*q)/q-.25*(y-c)")
    else:
        equations = ("x'=-r*(x-c*q)+q*(y-c)",
                     "y'=4*r*(x-c*q)/q-2*(y-c)")

    for units, c, reverse in [(1, 1, False), (q, 1, False), (q, 0, False), (q, 1, True)]:
        src = f"par q={units},r={r:.17g},c={c}\n"
        src += "\n".join(equations[::-1] if reverse else equations) + "\n"
        if discrete:
            src += "@ meth=discrete\n"
        src += f"init x={c*units},y={c}\ndone\n"
        with xs.Model.from_text(src) as m:
            eq = m.equilibrium()
            e = eq.evidence
            assert e.residual_inf == 0.
            if units == 1 or reverse:
                assert eq.stable is False
                assert e.unstable_count == (2 if discrete else 1)
            else:
                assert eq.stable is None and "ill_conditioned" in e.issues
                assert e.stable_count is e.unstable_count is None
                if c:
                    assert e.rcond > np.sqrt(np.finfo(float).eps)
            path = m.equilibrium_sweep("c", [c], checked=True)
            status = "unresolved" if eq.stable is None else "unstable"
            assert path.status == (status,)
            raw = m.equilibrium_sweep("c", [c])
            np.testing.assert_array_equal(path.raw.to_numpy(), raw.to_numpy())


@pytest.mark.parametrize("factor", [1, 2])
def test_small_subdiagonal_can_reverse_stability_even_at_the_origin(factor):
    # The state scale is the identity. With b=4a^2, det(A+I)=(factor-4)*a^2
    # is negative, so one multiplier lies below -1. Discarding b gives
    # two multipliers strictly inside the circle, distinct when factor=2.
    source = f"""par a=.001,b=.001
x(t+1)=(a-1)*x+y
y(t+1)=b*x+({factor}*a-1)*y
@ meth=discrete
done
"""
    with xs.Model.from_text(source) as m:
        a = 2.**-18
        eq = m.set(a=a, b=4*a*a).equilibrium()
        assert eq["x"] == eq["y"] == 0.
        assert eq.evidence.rcond > .4
        assert eq.stable is None and "ill_conditioned" in eq.evidence.issues
        # A larger separation resolves the same analytic instability.
        a = 2.**-10
        eq = m.set(a=a, b=4*a*a).equilibrium()
        assert eq.stable is False and eq.evidence.unstable_count == 1
        eq = m.set(b=a*a/4).equilibrium()
        assert eq.stable is True and eq.evidence.unstable_count == 0

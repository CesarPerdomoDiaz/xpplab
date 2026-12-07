from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


MODEL = Path(__file__).resolve().parents[2] / "examples/studies/hopf-criticality/bautin.ode"


@pytest.mark.parametrize("c,expected", [(-1, "supercritical"), (1, "subcritical"),
                                         (0, "unresolved"), (1e-8, "unresolved")])
def test_planar_hopf_against_normal_form_and_orbits(c, expected):
    with xs.load(MODEL) as model:
        model.set(c=c)
        branch = model.auto.equilibria("a")
        hb = branch.first("HB")
        # Inspect the saved point after the user edits its live parameters.
        model.set(c=17, w=6, x=.21, y=-.12)
        before = model.run(total=.02, dt=.01)
        result = model.auto.hopf_criticality(hb)
        assert model.get("c") == 17 and model.get("w") == 6
        assert model.get("x") == .21 and model.get("y") == -.12
        np.testing.assert_array_equal(model.last_run()["X"], before["X"])
        assert result.omega == pytest.approx(2, abs=1e-6)
        assert result.l1 == pytest.approx(c, abs=3e-6)
        assert result.classification == expected
        assert abs(result.coefficients[-1] - c) <= result.resolution
        assert result.equilibrium_residual < 1e-9
        assert abs(result.real_part) < 1e-6
        A = np.array([[0, -2], [2, 0]])
        np.testing.assert_allclose(A @ result.q, 2j * result.q, atol=1e-6)
        np.testing.assert_allclose(A.T @ result.p, -2j * result.p, atol=1e-6)
        assert np.linalg.norm(result.q) == pytest.approx(1, abs=1e-12)
        assert np.vdot(result.p, result.q) == pytest.approx(1, abs=1e-12)
        if abs(c) == 1:
            orbit = model.auto.continue_from(hb, "periodic", ds=.025, dsmax=.025,
                                             nmax=15, ntst=30, ncol=4, parmin=-1, parmax=1)
            for p in orbit[4::4]:
                r = np.hypot(p.u0["X"], p.u0["Y"])
                assert p.period == pytest.approx(np.pi, rel=1e-6)
                assert p.value == pytest.approx(r**4 - c*r*r, abs=1e-5)
                assert p.stable == (expected == "supercritical")


def test_projection_in_nonlinear_coordinates_and_refusals():
    # y = v + 0.6*x^2 conjugates a radial clock to a system with quadratic
    # derivatives. The derivative of the transformation at the origin is I.
    source = """par a=-.1
v=y-.6*x*x
g=a-x*x-v*v
dx=g*x-v
x'=dx
y'=x+g*v+1.2*x*dx
done
"""
    with xs.Model.from_text(source) as model:
        branch = model.auto.equilibria("a", ds=.02, dsmax=.025, nmax=18, parmin=-.2, parmax=.2)
        r = model.auto.hopf_criticality(branch.first("HB").label)
        assert r.l1 == pytest.approx(-2, abs=2e-5)
        with pytest.raises(xs.EngineError, match="labelled Hopf"):
            model.auto.hopf_criticality(branch.label(1))

    with xs.Model.from_text(source.replace("done", "z'=-z\ndone")) as model:
        branch = model.auto.equilibria("a", ds=.02, dsmax=.025, nmax=18, parmin=-.2, parmax=.2)
        with pytest.raises(xs.EngineError, match="planar"):
            model.auto.hopf_criticality(branch.first("HB"))


def test_left_right_normalization_for_stretched_coordinates():
    # x=3*u, y=v stretches a unit-norm circular eigenvector by sqrt(5).
    # Renormalizing q divides the radial normal-form coefficient by five.
    source = MODEL.read_text().replace("x*x+y*y", "x*x/9+y*y")
    source = source.replace("g*x-w*y", "g*x-3*w*y").replace("w*x+g*y", "w*x/3+g*y")
    with xs.Model.from_text(source) as model:
        r = model.auto.hopf_criticality(model.auto.equilibria("a").first("HB"))
        A = np.array([[0, -6], [2/3, 0]])
        assert r.l1 == pytest.approx(-.2, abs=1e-6)
        assert np.vdot(r.p, r.q) == pytest.approx(1, abs=1e-12)
        np.testing.assert_allclose(A @ r.q, 2j*r.q, atol=1e-6)
        np.testing.assert_allclose(A.T @ r.p, -2j*r.p, atol=1e-6)


def test_sign_change_brackets_bautin_on_actual_two_parameter_curve():
    with xs.load(MODEL) as model:
        model.set(c=-.2)
        hb = model.auto.equilibria("a").first("HB")
        curve = model.auto.continue_from(hb, "two-parameter", second="c", ds=-.04,
                                         dsmax=.05, nmax=15, npr=2, parmin=-1, parmax=1)
        labels = curve.labelled()
        estimates = [model.auto.hopf_criticality(p) for p in labels]
        for p, r in zip(labels, estimates):
            assert abs(p.value) < 1e-6
            assert r.l1 == pytest.approx(p.value2, abs=3e-6)
            assert r.omega == pytest.approx(2, abs=1e-6)
        brackets = [(a.value2, b.value2) for a, b, ra, rb in
                    zip(labels, labels[1:], estimates, estimates[1:])
                    if ra.classification == "supercritical" and rb.classification == "subcritical"]
        assert len(brackets) == 1 and brackets[0][0] < 0 < brackets[0][1]

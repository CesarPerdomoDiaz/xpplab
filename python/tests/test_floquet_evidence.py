"""Independent analytical controls for the nontrivial Floquet multipliers."""

import math
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs

SOURCE = Path(__file__).resolve().parents[2] / "examples/studies/sheared-floquet/sheared.ode"


def run(model, sense):
    model.set(a=.25, crit=.2, sense=sense)
    model.run(x=.5, y=0, u=0, v=0, dt=math.tau / 512, total=math.tau, nout=1)
    return model.auto.start("periodic", "crit", ds=.013, ntst=16, nmax=12,
                            ncol=4, npr=3, dsmax=.013, iads=0, epsl=1e-9,
                            epsu=1e-9, epss=1e-9, itmx=20, itnw=12)


@pytest.mark.parametrize("sense", [1., -1., 0., 1e-9, -1e-9])
def test_shear_screen_preserves_raw_measures_and_withholds_ambiguous_signs(tmp_path, sense):
    path = tmp_path / "sheared.auto"
    with xs.load(SOURCE) as model:
        points = run(model, sense)
        assert len(points) == 12
        model.auto.save(path)
        assert points[0].floquet.issues == ("missing_spectrum",)
        assert points[0].floquet.gap is None
        assert points[0].stability_description == "unknown"
        certain = set()
        for point in points[1:]:
            evidence = point.floquet
            mu = point.multipliers
            assert len(mu) == 4 and point.stable == (point.point < 0)
            assert evidence.phase_error == pytest.approx(abs(mu[0] - 1), abs=1e-15)
            assert evidence.band == 8 * max(math.sqrt(np.finfo(float).eps), evidence.phase_error)
            assert evidence.nearest in (1, 2, 3)
            assert evidence.gap == pytest.approx(abs(abs(mu[evidence.nearest]) - 1), abs=1e-15)
            assert evidence.gap == pytest.approx(min(abs(abs(z)-1) for z in mu[1:]), abs=1e-15)
            assert evidence.radius == pytest.approx(max(abs(z) for z in mu[1:]), abs=1e-15)
            # Known log moduli are -pi and twice 2*pi*sense*(a-crit).
            log_modulus = math.tau * sense * (.25 - point.value)
            assert evidence.radius == pytest.approx(math.exp(log_modulus), abs=2e-8)
            if point.type == "TR":
                assert "critical_point" in evidence.issues
            if abs(sense) < 1 or point.type == "TR":
                assert "near_unit_circle" in evidence.issues
                assert point.stability_description == "unknown"
            else:
                assert evidence.issues == () and evidence.flags == 0
                expected = "stable" if log_modulus < 0 else "unstable"
                assert point.stability_description == expected
                assert evidence.outside == (0 if expected == "stable" else 2)
                certain.add(expected)
        assert certain == ({"stable", "unstable"} if abs(sense) == 1 else set())
        if sense == 0:
            with pytest.raises(xs.EngineError, match="unresolved Floquet"):
                model.auto.prepare_cycle(points[-1])
            assert len(model.auto.diagram) == len(points)

    with xs.load(SOURCE) as reopened:
        again = reopened.auto.load(path)
        for p, q in zip(points, again, strict=True):
            np.testing.assert_array_equal(p.multipliers, q.multipliers)
            assert p.floquet == q.floquet and p.stability_description == q.stability_description


@pytest.mark.parametrize("term", ["abs(u)", "sin(t)"])
def test_nonsmooth_or_forced_extension_has_no_autonomous_verdict(term):
    text = SOURCE.read_text().replace("nu=sqrt(2)/4", "nu=sqrt(2)/4+0*" + term)
    with xs.Model.from_text(text) as model:
        branch = run(model, 1)
        assert all("unsupported_cycle" in p.floquet.issues for p in branch)
        assert all(p.stability_description == "unknown" for p in branch)
        assert branch[-1].floquet.phase_error is not None


def test_steady_branches_have_no_phase_slot():
    with xs.load(SOURCE) as model:
        points = model.auto.equilibria("a", nmax=6)
        assert all(p.floquet is None for p in points)

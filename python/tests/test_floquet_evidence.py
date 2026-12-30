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


PULSES = SOURCE.parent.parent / "floquet-cancellation/pulses.ode"


def pulse_branch(m, ntst, settings):
    m.set(**settings)
    m.run(dt=math.tau / 512, total=math.tau, nout=1)
    return m.auto.start("periodic", "gain", ntst=ntst, ncol=4, nmax=4,
                        ds=.01, dsmax=.01, iads=0, npr=2,
                        epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12)


@pytest.mark.parametrize("settings", [
    {}, {"angle": .37, "twist": 1},
    {"rate": -.01, "bias": .02, "mirror": 0, "gain": 12.},
])
def test_mode_wise_check_when_contraction_and_expansion_cancel(tmp_path, settings):
    path = tmp_path / "vary.auto"
    with xs.load(PULSES) as model:
        # x=.5*cos(t), y=.5*sin(t). Rotation is periodic and the pulse
        # has zero integral. Neither changes the exact multiplier pair.
        rate = settings.get("rate", -1e-6)
        bias = settings.get("bias", 2e-6)
        exact = math.exp(math.tau * (rate + bias))
        assert exact > 1
        coarse = pulse_branch(model, 32, settings)
        p = coarse[-1]
        f = p.floquet
        v = f.variation
        assert p.stability_description == "unknown"
        assert "disputed_variation" in f.issues
        assert v.clearance <= v.band and v.outside == 1
        assert abs(v.radius - exact) < 1e-5
        if not settings.get("gain"):
            assert v.determinant < 1e-8
            assert v.difference > 1e-6  # determinant alone misses the error
        else:
            assert v.determinant > .01
        if p.stable:
            with pytest.raises(xs.EngineError, match="unresolved Floquet"):
                model.auto.prepare_cycle(p)
        model.auto.save(path)
        # Tightening the collocation resolution recovers the true sign.
        model.auto.reset()
        resolved = pulse_branch(model, 128, settings)[-1]
        g = resolved.floquet
        assert g.flags == 0 and resolved.stability_description == "unstable"
        assert g.variation.clearance > g.variation.band
        assert abs(g.radius - exact) < 2e-6
        assert g.variation.difference < v.difference
        # An archived check must survive a change of active parameter,
        # without evaluating it on the new equations or current settings.
        model.set(gain=2.)
        again = model.auto.load(path)
        assert [p.floquet for p in coarse] == [p.floquet for p in again]
        assert again[-1].stability_description == "unknown"
        assert "matched spectrum error" in again[-1]._repr_html_()


def test_stored_variational_evidence_is_part_of_the_diagram(tmp_path):
    with xs.load(PULSES) as m:
        original = pulse_branch(m, 32, {})
        path = tmp_path / "cycle.auto"
        m.auto.save(path)
        lines = path.read_text().splitlines()
        records = [i for i, line in enumerate(lines) if line.startswith("# XPP Lab variational:")]
        assert len(records) == len(original) - 1
        saved = lines[records[0]]
        fields = saved.split()
        fields[5] = "0.001"
        for replacement in (" ".join(fields), "", saved + "\n" + saved):
            lines[records[0]] = replacement
            path.write_text("\n".join(lines) + "\n")
            with pytest.raises(xs.EngineError, match="diagram|variational"):
                m.auto.load(path)
            assert m.auto.diagram[-1].floquet == original[-1].floquet

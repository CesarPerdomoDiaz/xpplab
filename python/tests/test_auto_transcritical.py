"""Both physical equilibrium families exchange stability at a transcritical point."""
import numpy as np
import pytest

import xpplab as xs


@pytest.mark.parametrize("step", [.03, .052])
def test_transcritical_families_and_stability(step):
    with xs.Model.from_text("par a=-1\nx'=x*(a-x)\ninit x=0\ndone\n") as m:
        diagram = m.auto.equilibria("a", ds=step, dsmax=.08, parmin=-1.05, parmax=1, nmax=100)
    points = diagram.special("BP")
    assert len(points) == 1
    crossing = points[0]
    assert [crossing.value, crossing.u0["X"]] == pytest.approx([0, 0], abs=2e-6)
    assert not diagram.special("LP")

    branches = {p.branch for p in diagram}
    assert len(branches) == 2
    families = set()
    for branch in branches:
        # Exclude labels and the unresolved neighborhood of the crossing.
        ordinary = [p for p in diagram if p.branch == branch and not p.label and abs(p.value) > .02]
        a = np.array([p.value for p in ordinary])
        x = np.array([p.u0["X"] for p in ordinary])
        assert a.min() < -.8 and a.max() > .8
        if np.max(abs(x)) < 1e-8:
            families.add("trivial")
        else:
            np.testing.assert_allclose(x, a, rtol=0, atol=1e-7)
            families.add("crossing")
        derivative = a - 2*x
        eigenvalues = np.array([p.eigenvalues[0].real for p in ordinary])
        measured = np.isfinite(eigenvalues)
        assert np.any(measured & (a < -.8)) and np.any(measured & (a > .8))
        np.testing.assert_array_equal(np.array([p.stable for p in ordinary])[measured],
                                      derivative[measured] < 0)
        np.testing.assert_allclose(eigenvalues[measured], derivative[measured], atol=3e-6)
        if np.max(abs(x)) > .8:
            # The first daughter point in each direction lacks a spectrum.
            unresolved = [p for p, ok in zip(ordinary, measured) if not ok]
            assert {np.sign(p.value) for p in unresolved} == {-1, 1}
            for p in unresolved:
                assert p.stability_description == "unknown"
                assert "unknown" in repr(p) and "unknown" in p._repr_html_()
    assert families == {"trivial", "crossing"}

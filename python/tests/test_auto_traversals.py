"""Ranges of original rows, axis semantics, and stop reasons across branch switches."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SWITCH = "par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n"
WC = Path(__file__).resolve().parents[2] / "examples/classics/wilson_cowan.ode"


def test_same_number_opposite_traversals_and_exact_checkpoint(tmp_path):
    with xs.Model.from_text(SWITCH) as m:
        d = m.auto.equilibria("a", ds=.031, dsmax=.05, parmin=-.6, parmax=.6, nmax=140)
        m.auto.save(tmp_path / "curves.auto")
    with xs.Model.from_text(SWITCH) as m:
        restored = m.auto.load(tmp_path / "curves.auto")
    for diagram in (d, restored):
        assert len(diagram.branches()) == 2
        runs = diagram.traversals()
        assert len(runs) == 3
        assert [p.index for run in runs for p in run] == [p.index for p in diagram]
        parent, left, right = runs
        assert parent[0].branch != left[0].branch == right[0].branch
        assert left[-1].u0["X"] * right[-1].u0["X"] < -.6
        for arm in (left, right):
            assert abs(arm[0].point) == 1
            assert arm.termination == arm[-1].termination == "parameter_max"
            assert arm[0].stability_description == "unknown"
            assert abs(arm[-1].value - arm[-1].u0["X"]**2) < 1e-6
            assert len(arm[:-1].traversals()) == 1
            assert arm[:-1].traversals()[0].termination is None
            assert len(arm[::2].traversals()) == len(arm[::2])
    assert not diagram[:0].traversals() and not diagram[:0].planes()


def test_parameter_pairs_have_separate_axes_and_no_false_connections():
    plt = pytest.importorskip("matplotlib.pyplot")
    with xs.load(WC) as m:
        m.set(drive=-.08)
        d = m.auto.equilibria("drive", epsu=1e-9, epsl=1e-9, epss=1e-9,
                              ds=.02, dsmax=.08, parmin=-1.05, parmax=1., nmax=100)
        hs = m.auto.continue_from(d.first("HB"), "two-parameter", second="bias", ds=-.02, nmax=40)
        diagram = m.auto.diagram
    first = d[0].parameter
    second = hs[-1].parameter2
    assert (first.lower(), second.lower()) == ("drive", "bias")
    groups = diagram.planes()
    assert list(groups) == [(first, None), (first, second)]
    assert [len(g) for g in groups.values()] == [len(d), len(hs)]
    ax = diagram.plot(labels=False)
    try:
        assert len(ax.figure.axes) == 2
        a, b = ax.figure.axes
        assert a.get_xlabel() == b.get_xlabel() == first
        assert a.get_ylabel() == "U (max/min)"
        assert b.get_ylabel() == second
        assert all(np.min(line.get_ydata()) >= 0 for line in a.lines)
        assert np.min(np.concatenate([line.get_ydata() for line in b.lines])) < 0
        with pytest.raises(ValueError, match="planes"):
            diagram.plot(ax=a)
        groups[first, second].plot(ax=b)
    finally:
        plt.close(ax.figure)

    # Changing the axes or filtering away an intervening record must break a line.
    p, q = hs[1], hs[2]
    for difference in (dict(parameter="other"), dict(parameter2="other"),
                       dict(hopf_curve=False), dict(index=q.index + 1)):
        altered = xs.Diagram([p, replace(q, **difference)], diagram.variables)
        assert len(altered.traversals()) == 2

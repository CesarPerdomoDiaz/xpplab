"""Ranges of original rows, axis semantics, and stop reasons across branch switches."""
from dataclasses import replace
from math import pi, sin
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


def test_full_branch_queue_keeps_both_arms_in_order():
    # NBIFX=20. The zero branch has a pitchfork at every multiple of pi.
    with xs.Model.from_text("par a=-1.25\nx'=x*(sin(a)-x*x)\ndone\n") as m:
        d = m.auto.equilibria("a", ds=.5, dsmax=.5, iads=0, mxbf=20, nmax=200,
                              parmin=-2., parmax=19*pi+.1, normmax=.25, npr=0,
                              epsl=1.e-10, epsu=1.e-10, epss=1.e-10, itmx=20, itnw=10)
    trunk, *arms = d.traversals()
    assert len(trunk.special("BP")) == 20 and len(arms) == 40
    for i, arm in enumerate(arms):
        assert len(arm) == 2 and arm.termination == "norm_max"
        assert abs(arm[0].value - (i//2)*pi) < 1.e-8
        assert abs(sin(arm[1].value) - arm[1].u0["X"]**2) < 1.e-8
        if i % 2:
            assert arm[1].u0["X"] * arms[i-1][1].u0["X"] < 0.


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


def test_csv_keeps_original_row_indices_and_explicit_stops(tmp_path):
    import csv
    from xpplab.figure import diagram_xy
    with xs.Model.from_text(SWITCH) as m:
        d = m.auto.equilibria("a", ds=.031, dsmax=.05, parmin=-.6, parmax=.6, nmax=140)
    runs = d.traversals()
    assert len(runs) == 3
    d.to_csv(tmp_path / "legacy.csv")
    d.to_csv(tmp_path / "all.csv", evidence=True)
    with (tmp_path / "legacy.csv").open(newline="") as stream:
        old = list(csv.reader(stream))
    with (tmp_path / "all.csv").open(newline="") as stream:
        rows = list(csv.reader(stream))
    assert [r[:-4] for r in rows] == old
    assert rows[0][-4:] == ["auto_row", "auto_traversal", "auto_stability", "auto_termination"]
    i = 0
    for j, run in enumerate(runs, 1):
        for p in run:
            i += 1
            assert rows[i][-4:] == [str(i), str(j), p.stability_description, p.termination or ""]
    left = runs[1]
    left.to_csv(tmp_path / "left.csv", evidence=True)
    with (tmp_path / "left.csv").open(newline="") as stream:
        arm = list(csv.DictReader(stream))
    assert int(arm[0]["auto_row"]) == len(runs[0]) + 1
    assert {r["auto_traversal"] for r in arm} == {"1"}
    assert arm[0]["auto_stability"] == "unknown"
    assert arm[-1]["auto_termination"] == "parameter_max"
    x, y = diagram_xy(left, "x", stable="unknown")
    assert len(x) and x[0] == left[0].value and y[0] == left[0].umax["X"]
    with pytest.raises(ValueError, match="stable"):
        diagram_xy(left, "x", stable="unresolved")
    # Sampling removes the rows between these endpoints.
    x, y = diagram_xy(left[::2], "x")
    assert np.isnan(x).sum() == np.isnan(y).sum() == len(left[::2]) - 1


AXES = "par a=0,b=1\nx'=a+b-x\ninit x=1\ndone\n"


def test_continue_from_old_axes_after_a_new_run():
    with xs.Model.from_text(AXES) as m:
        au = m.auto
        a = au.equilibria("a", nmax=6, parmin=-5, parmax=5)
        b = au.equilibria("b", nmax=6)
        assert [p.parameter for p in au.diagram] == ["a"] * 6 + ["b"] * 6
        assert list(au.diagram.planes()) == [("a", None), ("b", None)]
        assert a[-1].label and b[-1].label
        c = au.continue_from(a[-1], "extend", nmax=5)
        assert len(c) == 5 and all(p.parameter == "a" for p in c)
        assert c[0].value == pytest.approx(a[-1].value, abs=1e-6)
        for p in c:
            assert p.u0["X"] == pytest.approx(1 + p.value, abs=1e-6)
        d = au.continue_from(a[-1].label, "extend", parameter="b", nmax=5)
        assert len(d) == 5 and all(p.parameter == "b" for p in d)
        for p in d:
            assert p.u0["X"] == pytest.approx(p.value + a[-1].value, abs=1e-6)


def test_never_grab_a_recycled_label_or_bad_request():
    with xs.load(WC) as m:
        au = m.auto
        m.set(drive=-.08)
        first = au.equilibria("drive").first("HB")
        before = (dict(m.parameters), dict(m.ics), au.settings, len(au.diagram))
        with pytest.raises(ValueError, match="distinct"):
            au.continue_from(first, "two-parameter", second="DRIVE")
        with pytest.raises(ValueError, match="integer"):
            au.continue_from(first, "periodic", nmax=4.5)
        with pytest.raises(ValueError, match="finite"):
            au.equilibria("bias", ds=float("nan"))
        for bad in (True, 0, -1, 2.7):
            with pytest.raises(LookupError):
                au.diagram.label(bad)
            with pytest.raises(ValueError, match="labelled"):
                au.continue_from(bad)
        assert (dict(m.parameters), dict(m.ics), au.settings, len(au.diagram)) == before
        au.reset()
        m.set(drive=-.08, bias=.01)
        current = au.equilibria("drive").first("HB")
        assert current.label == first.label and current.u0 != first.u0
        before = (dict(m.parameters), dict(m.ics), au.settings, len(au.diagram))
        for operation in (au.continue_from, au.hopf_criticality, au.double_zero,
                          au.orbit, au.prepare_cycle):
            with pytest.raises(ValueError, match="differs from the current diagram"):
                operation(first)
        assert (dict(m.parameters), dict(m.ics), au.settings, len(au.diagram)) == before

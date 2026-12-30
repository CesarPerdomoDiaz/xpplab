"""Restart the same AUTO equations, including after a file round trip."""
import os
from math import log, pi, sqrt, tau
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError


FOLD = """par a=.25,b=0
x'=a-b*x-x*x
init x=.5
@ ds=-.02,dsmax=.04,parmin=-.8,parmax=.6
done
"""
BAUTIN = Path(__file__).resolve().parents[2] / "examples/studies/hopf-criticality/bautin.ode"
RATES = "classics/wilson_cowan.ode"
CHECK = dict(epsl=1.e-9, epsu=1.e-9, epss=1.e-9, itmx=20, itnw=12, npr=7)
RATES_CHECK = dict(CHECK, npr=500)
CURVE = dict(ds=-.02, dsmax=.08, parmin=-1.05, parmax=1., nmax=36)
RESTART = dict(CHECK, nmax=12, ds=.008, dsmax=.02, parmax=1.5, parmin=-.8)


def model(kind):
    if kind == "fold-curve":
        return xs.Model.from_text(FOLD)
    return xs.load(BAUTIN)


def start(m, kind):
    if kind == "fold-curve":
        p = m.auto.equilibria("a", nmax=70, **CHECK).first("LP")
        return m.auto.continue_from(p, "two-parameter", second="b", nmax=23, ds=.02)
    if kind == "cycle-fold-curve":
        m.set(c=1)
    p = m.auto.equilibria("a", nmax=36, **CHECK).first("HB")
    if kind == "hopf-curve":
        return m.auto.continue_from(p, "two-parameter", second="c", nmax=23, ds=.02)
    q = m.auto.continue_from(p, "periodic", nmax=85, ntst=30, ncol=4,
                             parmin=-.5, parmax=.5, ds=.02, dsmax=.05)
    if kind == "fixed-period":
        return m.auto.continue_from(q.labelled()[1], "fixed-period", second="w",
                                    nmax=16, ds=.006, dsmax=.012, parmax=1.5)
    return m.auto.continue_from(q.first("LP"), "two-parameter", second="c", nmax=23, ds=.02)


def check_run(auto, p, kind, action):
    assert p.curve_restart == kind
    assert (p.type, p.termination) in (("EP", "step_limit"), ("", None))
    n = len(auto.diagram)
    # A pending pair of axes may come from an unrelated traversal.
    auto.parameters(p.parameter2, p.parameter)
    rows = auto.continue_from(p, action, **RESTART)
    assert rows.termination == "step_limit" and len(rows) == 12
    assert len(auto.diagram) == n + 12 and rows[0].index == n
    assert rows[-1].curve_restart == kind
    assert all(t.two_parameter and (t.parameter, t.parameter2) == (p.parameter, p.parameter2)
               and t.stability_description == "unknown" for t in rows)
    # The first row is the restart read back in AUTO's own file precision.
    assert abs(rows[0].value - p.value) < 1e-8
    assert abs(rows[0].value2 - p.value2) < 1e-8
    assert max(abs(rows[-1].value - p.value), abs(rows[-1].value2 - p.value2)) > .01
    if kind == "fold-curve":
        # f = f_x = 0 => x = -b/2, a = -b^2/4.
        assert max(abs(t.u0["X"] + t.value2/2) for t in rows) < 1e-7
        assert max(abs(t.value + t.value2**2/4) for t in rows) < 1e-8
    else:
        # r' = r(a+c*r^2-r^4), theta' = w.
        assert max(abs(t.period - pi) for t in rows) < 1e-8
        if kind == "cycle-fold-curve":
            assert all(t.value2 > 0 for t in rows)
            assert max(abs(t.value + t.value2**2/4) for t in rows) < 1e-8
        elif kind == "fixed-period":
            assert max(abs(t.value2 - 2) for t in rows) < 1e-8
        else:
            assert max(abs(t.value) for t in rows) < 1e-8
    return np.array([(t.value, t.value2, t.period) for t in rows])


@pytest.mark.parametrize("kind", ["fold-curve", "hopf-curve", "cycle-fold-curve", "fixed-period"])
def test_endpoint_regular_label_and_saved_restart(tmp_path, kind):
    path = tmp_path / "curves.auto"
    with model(kind) as m:
        curve = start(m, kind)
        end = curve[-1]
        m.auto.save(path)
        first = check_run(m.auto, end, kind, "resume")
        regular = next(t for t in curve if t.label and not t.type)
        check_run(m.auto, regular, kind, None)
    with model(kind) as m:
        m.auto.load(path)
        reopened = m.auto.diagram.label(end.label)
        second = check_run(m.auto, reopened, kind, "extend")
        np.testing.assert_allclose(first, second, rtol=0, atol=1e-8)


def test_mesh_record_layout_is_checked_even_in_legacy_files(tmp_path):
    saved, bad = tmp_path / "periodic.auto", tmp_path / "changed.auto"
    with model("fixed-period") as m:
        curve = start(m, "fixed-period")
        m.auto.save(saved)
        lines = saved.read_bytes().split(b"# XPP Lab restart:")[0].splitlines()
        # Two variables, four physical lines per diagram row. The first
        # fort.8 block has 30*4+1 mesh samples, including both endpoints.
        header = 16 + 4*(1+int(lines[15]))
        count = int(lines[header].split()[6])
        assert count == 121
        icp = header + 1 + count
        assert len(lines[icp].split()) == 2
        for change in ("shift", "index", "nan", "end"):
            data = list(lines)
            if change == "shift":
                pair = lines[header+1].split() + lines[header+2].split()
                data[header+1] = b" ".join(pair[:2])
                data[header+2] = b" ".join(pair[2:])
            elif change == "index":
                data[icp] = b" 0 36"
            elif change == "nan":
                data[header+1] = b" 0 nan 1"
            else:
                data = data[:icp+1]
            bad.write_bytes(b"\n".join(data))
            with pytest.raises(xs.EngineError, match="restart data"):
                m.auto.load(bad)
            assert m.auto.diagram[-1].label == curve[-1].label
        check_run(m.auto, curve[-1], "fixed-period", "resume")


def test_import_must_fit_and_must_read_the_requested_label(tmp_path):
    source = BAUTIN.read_text().replace("@ ds=", "@ maxstor=120,ds=")
    with xs.Model.from_text(source) as m:
        end = start(m, "fixed-period")[-1]
        earlier = m.run(x=.2, y=.1, dt=.01, total=.1)

        def unchanged():
            current = m.last_run()
            for field in ("T", "X", "Y"):
                np.testing.assert_array_equal(current[field], earlier[field])

        assert m.get("MAXSTOR") == 120
        with pytest.raises(xs.EngineError, match="MAXSTOR.*121"):
            m.auto.orbit(end)
        unchanged()
        m.set(maxstor=121)
        eng = m.auto._eng
        empty = tmp_path / "empty"
        empty.mkdir()
        eng.call("xppe_auto_set_workdir", os.fsencode(empty))
        with pytest.raises(xs.EngineError, match="no complete orbit"):
            m.auto.orbit(end)
        unchanged()
        eng.call("xppe_auto_set_workdir", os.fsencode(eng.workdir))
        restart, = Path(eng.workdir).glob("*.s")
        stream = restart.read_bytes()
        try:
            # Cut within this orbit or omit its whole record, after
            # leaving at least one other complete orbit in the file.
            rows = stream.splitlines(keepends=True)
            index = 0
            while int(rows[index].split()[3]) != end.label:
                index += 1 + int(rows[index].split()[8])
            assert index > 0
            for cut in (index, index + 8):
                restart.write_bytes(b"".join(rows[:cut]))
                with pytest.raises(xs.EngineError, match="no complete orbit"):
                    m.auto.orbit(end)
                unchanged()
        finally:
            restart.write_bytes(stream)
        orbit = m.auto.orbit(end)
        assert len(orbit) == 121
        assert orbit.t[-1] == pytest.approx(pi, rel=1e-6)
        np.testing.assert_array_equal(m.last_run()["X"], orbit["X"])
        assert orbit.diagnostics is None


def test_preparing_a_cycle_keeps_user_symbols_separate_from_controls():
    # Earlier versions read MAXSTOR/POIMAP from the model and could return
    # a successful cycle after replacing a scientific parameter named NOUT.
    names = ("maxstor", "poimap", "dt", "t0", "total", "trans", "nout")
    source = "par " + ",".join(k + "=.125" for k in names) + "\n"
    source += BAUTIN.read_text().replace("@ ds=", "@ dt=.01,total=.4,nout=2,ds=")
    with xs.Model.from_text(source) as m:
        steady = m.auto.equilibria("a", nmax=36, **CHECK)
        branch = m.auto.continue_from(steady.first("HB"), "periodic", nmax=23,
                                      ntst=30, ncol=4, parmin=-.5, parmax=.5,
                                      ds=.02, dsmax=.05)
        p = next(q for q in branch.labelled() if q.stability_description == "stable")
        # A conflicting explicit user edit still acts on the model parameter.
        m.set(poimap=.25, nout=.25)
        assert m.get("poimap") == m.get("nout") == .25
        orbit = m.auto.prepare_cycle(p, intervals=400)
        assert len(orbit) == 401
        assert orbit.t[0] == 0 and orbit.t[-1] == pytest.approx(pi, rel=1e-6)
        assert all(m.get(k) == .125 for k in names)
        assert all(orbit.params[k] == .125 for k in names)


def test_wrong_problem_or_axes_preserve_the_label_and_last_stop():
    with model("hopf-curve") as m:
        p = start(m, "hopf-curve")[-1]
        before = m.auto.diagram
        for options in (dict(parameter="w"), dict(second="w"),
                        dict(parameter="c", second="a")):
            with pytest.raises(ValueError, match="recorded axes"):
                m.auto.continue_from(p, "resume", nmax=12, **options)
        with pytest.raises(ValueError, match="use resume"):
            m.auto.continue_from(p, "periodic")
        with pytest.raises(ValueError, match="you can"):
            m.auto.continue_from(before.first("HB"), "resume")
        assert m.auto.get("nmax") == 23
        assert m.auto.diagram[-1].index == p.index
        # A caller bypassing the Python validation still cannot dispatch
        # another problem through the native action.
        m.auto._eng.call("xppe_auto_grab", p.label)
        m.auto.parameters("c", "a")
        with pytest.raises(xs.EngineError, match="recorded axes"):
            m.auto._eng.call("xppe_auto_run", b"resume")
        assert m.auto._eng.call("xppe_auto_termination") == b"step_limit"
        assert m.auto.diagram[-1].index == p.index
        check_run(m.auto, p, "hopf-curve", "two-parameter")


def rate_errors(row):
    # Equilibrium sigmoid inverses at trace zero on the lower u sheet.
    v = row.u0["V"]
    b = v*(1-v)
    a = 1/6 + b/9
    u = .5 - sqrt(.25-a)
    return (u-row.u0["U"], log(3*u/(1-u))-12*(u-.25)+8*(v-.25)-row.value,
            log(3*v/(1-v))-8*(u-.25)+4*(v-.25)/3-row.value2,
            48*a*b-1-(tau/row.period)**2)


def test_mcp_keeps_both_axes_and_replays_the_same_problem(tmp_path):
    session = Session(tmp_path)
    try:
        one = session.continuation(RATES, parameter="drive", values={"drive": -.08},
                                   settings=RATES_CHECK)
        hb = next(t["label"] for t in one["special_points"] if t["type"] == "HB")
        two = session.continuation(RATES, from_label=hb, second_parameter="bias",
                                   action="two-parameter", settings=CURVE)
        end = two["ends"][-1]
        assert end["curve_restart"] == "hopf-curve"
        assert end["continue_with"] == ["resume"]
        assert any("resume" in hint for hint in two["next"])
        for bad in (dict(parameter="bias"), dict(second_parameter="drive"), dict(action="periodic")):
            with pytest.raises(ToolError, match="resume"):
                session.continuation(RATES, from_label=end["label"], **bad)
        three = session.continuation(RATES, from_label=end["label"], settings={"nmax": 12})
        assert three["termination"] == "step_limit"
        assert three["ends"][-1]["bias"] < end["bias"]
        assert three["ends"][-1]["period"] > end["period"]
        assert "'resume'" in three["python"]
        scope = {}
        exec(three["python"], scope)
        try:
            rows = scope["d3"]
            assert len(rows) == 12 and all(t.hopf_curve for t in rows)
            assert max(abs(x) for t in rows for x in rate_errors(t)) < 1e-8
            assert rows[-1].value == pytest.approx(three["ends"][-1]["drive"], abs=1e-8)
            assert rows[-1].value2 == pytest.approx(three["ends"][-1]["bias"], abs=1e-8)
        finally:
            scope["m"].close()
    finally:
        session.close()


def test_cycle_fold_start_has_no_false_second_parameter():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    with model("cycle-fold-curve") as m:
        start(m, "cycle-fold-curve")
        points = m.auto.diagram
        auxiliary = [p for p in points if p.two_parameter and p.parameter2 is None]
        assert auxiliary and all(p.value2 is None and not p.curve_restart for p in auxiliary)
        planes = points.planes()
        assert list(planes) == [("a", None), ("a", "c")]
        assert auxiliary[0] in planes["a", None].points
        for (_, y), panel in planes.items():
            ax = panel.plot()
            try:
                assert all(np.isfinite(np.array(line.get_ydata(), dtype=float)).all()
                           for line in ax.lines)
                if y:
                    assert ax.get_ylabel() == "c"
                    assert all(p.parameter2 == "c" for p in panel)
            finally:
                plt.close(ax.figure)

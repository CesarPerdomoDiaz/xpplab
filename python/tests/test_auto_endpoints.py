"""The label EP is ambiguous. A signed point alone is not stability evidence."""
import csv
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SOURCE = "par a=-1\nx'=x*(a-x)\ninit x=0\ndone\n"
SETTINGS = dict(ds=.03, dsmax=.08, parmin=-1.05, parmax=1., nmax=100)


def signature(d):
    return [(p.index, p.branch, p.point, p.label, p.termination) for p in d.endpoints]


def check_exchange(d):
    # The parent runs from -1 to the upper bound. AUTO then traverses
    # both arms of the line x=a. The arms have the same branch number.
    assert len(d.endpoints) == 3
    parent, *arms = d.endpoints
    assert arms[0].branch == arms[1].branch != parent.branch
    assert parent.termination == "parameter_max"
    assert parent.value > 1 and abs(parent.u0["X"]) < 1e-8
    assert {p.termination for p in arms} == {"parameter_min", "parameter_max"}
    for p in arms:
        assert p.u0["X"] == pytest.approx(p.value, abs=1e-7)
        if p.termination == "parameter_max":
            assert p.value > 1
        else:
            assert p.value < -1.05
    assert d[0].type == "EP" and d[0].termination is None
    assert all(p.label and p.type == "EP" for p in d.endpoints)


def test_native_stops_survive_new_runs_and_slices():
    with xs.Model.from_text(SOURCE) as model:
        a = model.auto
        d = a.equilibria("a", **SETTINGS)
        check_exchange(d)
        assert d.termination == d.endpoints[-1].termination
        assert signature(d[1:]) == signature(d)
        assert d[1:].termination is None
        capped = a.equilibria("a", nmax=5)
        assert len(capped.endpoints) == 1
        assert capped.endpoints[0].termination == "step_limit"
        assert signature(a.diagram) == signature(d) + signature(capped)
        assert a._eng.call("xppe_auto_point_termination", -1) is None
        assert a._eng.call("xppe_auto_point_stability", len(a.diagram)) is None
        assert a._eng.call("xppe_auto_termination") == b"step_limit"
        a.reset()
        assert a.diagram.endpoints == []
        assert a._eng.call("xppe_auto_point_termination", 0) is None


def test_plot_never_connects_the_two_arms_across_a_numbering_reset():
    from xpplab.plotting import _segments

    with xs.Model.from_text(SOURCE) as model:
        d = model.auto.equilibria("a", **SETTINGS)
    segments = _segments(d)
    assert any(key[2] is None for key, _ in segments)
    for _, run in segments:
        for previous, point in zip(run, run[1:]):
            assert previous.branch == point.branch
            assert abs(point.point) == abs(previous.point) + 1
            assert previous.termination is None


def test_endpoint_annotations_round_trip_and_old_files_stay_unknown(tmp_path):
    path = tmp_path / "exchange.auto"
    with xs.Model.from_text(SOURCE) as m:
        original = m.auto.equilibria("a", **SETTINGS)
        m.auto.save(path)
    with xs.Model.from_text(SOURCE) as m:
        restored = m.auto.load(path)
        assert restored.termination is None
        check_exchange(restored)
        assert signature(restored) == signature(original)
        # A re-save must not copy annotations from the AUTO restart file.
        copy = tmp_path / "copy.auto"
        m.auto.save(copy)
        assert copy.read_bytes().count(b"# XPP Lab stop:") == 3
        assert signature(m.auto.load(copy)) == signature(original)
        # XPPAUT and earlier XPP Lab versions used the same diagram rows.
        lines = [line for line in path.read_bytes().splitlines(keepends=True)
                 if not line.startswith(b"# XPP Lab stop:")]
        legacy = tmp_path / "legacy.auto"
        legacy.write_bytes(b"".join(lines))
        older = m.auto.load(legacy)
        assert len(older) == len(original) and not older.endpoints
        assert all(p.termination is None for p in older)
        assert m.auto.equilibria("a", nmax=5).termination == "step_limit"
        assert len(m.auto.diagram.endpoints) == 1


def test_an_unknown_annotation_cannot_invent_a_reason(tmp_path):
    path = tmp_path / "exchange.auto"
    with xs.Model.from_text(SOURCE) as m:
        d = m.auto.equilibria("a", **SETTINGS)
        m.auto.save(path)
        data = path.read_bytes().replace(b"parameter_max", b"unrecognized", 1)
        path.write_bytes(data)
        restored = m.auto.load(path)
        assert signature(restored) == signature(d)[1:]
        assert restored[d.endpoints[0].index].termination is None


def test_mx_is_not_a_measured_solution():
    with xs.load(xs.example("coaster2D.ode")) as m:
        d = m.auto.equilibria("drag")
        marker = d.first("MX")
        assert marker.termination == "corrector_failure"
        assert marker.stability_description == "unknown"
        assert "unknown" in marker._repr_html_()
        assert np.isfinite(m.parameters["drag"])


def test_mcp_keeps_both_directions_and_unknown_spectra(tmp_path):
    from xpplab.mcp.session import Session

    session = Session(tmp_path)
    try:
        answer = session.continuation(SOURCE, parameter="a", settings=SETTINGS)
        assert len(answer["ends"]) == 3
        assert answer["stability"][0]["stable"] is None
        ns = {}
        exec(answer["python"], ns)
        try:
            d = ns["d1"]
            check_exchange(d)
            assert answer["traversal_count"] == 3
            assert [(t["first_index"], t["last_index"], t["termination"], t["unclassified"])
                    for t in answer["traversals"]] == [
                (run[0].index, run[-1].index, run.termination,
                 sum(p.stability_description == "unknown" for p in run))
                for run in d.traversals()]
            assert [(e["branch"], e["point"], e["label"], e["termination"])
                    for e in answer["ends"]] == [row[1:] for row in signature(d)]
            with Path(answer["csv"]).open(newline="") as file:
                rows = list(csv.DictReader(file))
            assert [r["auto_termination"] or None for r in rows] == [p.termination for p in d]
            assert [r["auto_stability"] for r in rows] == [p.stability_description for p in d]
        finally:
            ns["m"].close()
    finally:
        session.close()


def test_reloading_after_two_parameter_run_keeps_the_first_row_on_its_plane(tmp_path):
    source = "par a=.25,b=0\nx'=a-b*x-x*x\ninit x=.5\ndone\n"
    path, copy = tmp_path / "mix.auto", tmp_path / "again.auto"
    with xs.Model.from_text(source) as model:
        au = model.auto
        eq = au.equilibria("a", nmax=70, ds=-.02, dsmax=.04, parmin=-.8, parmax=.6)
        au.continue_from(eq.first("LP"), "two-parameter", second="b", nmax=23, ds=.02)
        before = au.diagram
        assert not before[0].two_parameter and before[-1].two_parameter
        au.save(path)
        # Reopen in this engine. A fresh process hides the stale curve flag.
        after = au.load(path)
        assert not after[0].two_parameter
        assert [(p.type_code, p.two_parameter, p.termination) for p in after] == [
            (p.type_code, p.two_parameter, p.termination) for p in before]
        assert list(map(len, after.traversals())) == list(map(len, before.traversals()))
        au.save(copy)
        # Each version of the mixed diagram has the same AUTO row headers.
        def headers(file):
            lines = file.read_text().splitlines()
            return [lines[16+3*j].split() for j in range(len(before))]
        assert headers(path) == headers(copy)

"""AUTO restart slots are part of every point's scientific meaning."""

import numpy as np
import pytest

import xpplab as xs


TEN = ("par a=-1,b=1,c=2,d=3,e=4,f=5,g=6,h=7,j=8,k=9\n"
       "x'=a+j-k-x\ninit x=-2\ndone\n")


def slots(au):
    e = au._eng
    names = tuple(e.call("xppe_auto_parameter_name", i).decode()
                  for i in range(e.call("xppe_auto_parameter_count")))
    return names, tuple(e.call("xppe_auto_main_slot", j, check=False) for j in (0, 1))


def signature(diagram):
    return [(p.index, p.parameter, p.value, p.u0, p.parameters) for p in diagram]


def test_parameter_selection_never_changes_an_existing_slot(tmp_path):
    with xs.Model.from_text(TEN) as model:
        au = model.auto
        before = slots(au)
        with pytest.raises(xs.EngineError, match="no parameter named"):
            au.parameters("j", "badname")
        assert slots(au) == before
        # The second parameter already occupies the last slot. Keep it.
        au.parameters("j", "h")
        names, (x, y) = slots(au)
        assert names[x] == "j" and names[y] == "h"
        assert names.count("h") == 1
        d = au.equilibria("j", nmax=15, ds=.05, dsmax=.1, parmin=7, parmax=9)
        assert abs(d[-1].u0["X"] - (d[-1].value-10)) < 1e-6
        before = slots(au)
        rows = signature(d)
        for args in (("k",), ("j", "k"), ("k", "a")):
            with pytest.raises(xs.EngineError, match="reset"):
                au.parameters(*args)
            assert slots(au) == before
            assert signature(au.diagram) == rows
        # Selecting a different active parameter already in the diagram is safe.
        au.parameters("a", "j")
        assert signature(au.diagram) == rows
        au.save(tmp_path / "slots.auto")
        au.reset()
        au.parameters("k", "h")
        next_names, (x, y) = slots(au)
        assert (next_names[x], next_names[y]) == ("k", "h")
        assert len(au.diagram) == 0
    with xs.Model.from_text(TEN) as model:
        au = model.auto
        d = au.load(tmp_path / "slots.auto")
        assert d[-1].parameter == "j" and d[-1].parameters["h"] == 7
        assert np.allclose([p.value for p in d], [r[2] for r in rows], rtol=2e-6)
        with pytest.raises(xs.EngineError, match="reset"):
            au.parameters("k")
        assert slots(au)[0] == before[0]


def test_changing_either_name_on_a_rejected_request_is_atomic():
    with xs.Model.from_text(TEN) as model:
        au = model.auto
        au.parameters("j", "k")
        state = slots(au)
        for a, b in [("a", "missing"), ("missing", "b"), ("g", "missing"),
                     ("h", "missing"), ("missing", "missing")]:
            with pytest.raises(xs.EngineError, match="no parameter named"):
                au.parameters(a, b)
            assert slots(au) == state
        au.parameters("k", "j")
        assert slots(au) == (state[0], state[1][::-1])


def test_non_slot_parameters_follow_the_diagram_not_the_open_model(tmp_path):
    p = tmp_path / "ten.auto"
    opts = dict(nmax=15, ds=.05, dsmax=.1, parmin=-5, parmax=5)
    with xs.Model.from_text(TEN) as model:
        # Keep all eight original slots. j and k still enter the equation.
        au = model.auto
        d = au.equilibria("a", **opts)
        assert not {"j", "k"}.intersection(d[-1].parameters)
        assert abs(d[-1].u0["X"] - (d[-1].value - 1)) < 1e-8
        model.set(k=10)
        before = (signature(d), model.get("a"), model.get("k"))
        with pytest.raises(xs.EngineError, match="requires k=9"):
            au.continue_from(d[-1], nmax=8, ds=.02)
        assert (signature(au.diagram), model.get("a"), model.get("k")) == before
        # The diagram and the live edit can coexist.
        au.save(p)
        original = p.read_bytes()
        fixed = [row for row in original.splitlines(keepends=True)
                 if row.startswith(b"# XPP Lab fixed:")]
        assert [row.split()[-2:] for row in fixed] == [[b"j", b"8"], [b"k", b"9"]]
        model.set(k=9)
        more = au.continue_from(d[-1], nmax=8, ds=.02)
        assert len(more) == 8 and more.termination == "step_limit"

    with xs.Model.from_text(TEN) as model:
        au = model.auto
        model.set(k=10)
        current = au.equilibria("a", **opts)
        # A file is always inspectable with the original model source,
        # even when different runs require distinct parameter values.
        restored = au.load(p)
        assert restored[-1].fixed_parameters == {"j": 8, "k": 9}
        assert current[-1].fixed_parameters == {"j": 8, "k": 10}
        assert model.get("k") == 10
        with pytest.raises(xs.EngineError, match="requires k=9"):
            au.continue_from(restored[-1], nmax=5)
        model.set(**restored[-1].fixed_parameters)
        bad = tmp_path / "missing.auto"
        for changed in (b"", fixed[0], fixed[1]*2, fixed[1].replace(b"k", b"b"),
                        fixed[1].replace(b"k 9", b"k 8")):
            bad.write_bytes(original.replace(fixed[1], changed))
            with pytest.raises(xs.EngineError, match="fixed parameters"):
                au.load(bad)
        restored = au.load(p)
        assert signature(restored) == signature(d)
        # a belongs to the diagram and is restored from the labelled point.
        model.set(a=4)
        after = au.continue_from(restored[-1], nmax=8, ds=.02)
        assert after.termination == "step_limit"
        np.testing.assert_array_equal([r.value for r in after], [r.value for r in more])
        assert max(abs(r.u0["X"] - r.value + 1) for r in after) < 1e-8


def test_new_starts_can_change_fixed_parameters_and_keep_each_history(tmp_path):
    p = tmp_path / "starts.auto"
    opts = dict(nmax=15, ds=.05, dsmax=.1, parmin=-5, parmax=5)
    with xs.Model.from_text(TEN) as model:
        au = model.auto
        first = au.equilibria("a", **opts)
        model.set(k=10, j=9)
        second = au.equilibria("a", **opts)
        assert len(au.diagram) == len(first) + len(second)
        au.save(p)
    with xs.Model.from_text(TEN) as model:
        au = model.auto
        restored = au.load(p)
        for group, params in [(first, {"j": 8, "k": 9}), (second, {"j": 9, "k": 10})]:
            assert all(restored[q.index].fixed_parameters == params for q in group)
        # Both have exactly the same equilibria, but the settings differ.
        with pytest.raises(xs.EngineError, match="requires j=9"):
            au.continue_from(restored[-1], nmax=6)
        for q in (second[-1], first[-1]):
            model.set(**q.fixed_parameters)
            assert len(au.continue_from(q, nmax=6)) == 6
        au.save(p)
        again = au.load(p)
        assert again[-1].fixed_parameters == first[-1].fixed_parameters
        assert again[-7].fixed_parameters == second[-1].fixed_parameters
        # A reset can recycle identical numerical rows, but a stale point
        # with different hidden values cannot drive that new calculation.
        au.reset()
        model.set(j=9, k=10, a=-1)
        fresh = au.equilibria("a", **opts)
        assert first[-1].index == fresh[-1].index
        with pytest.raises(ValueError, match="differs"):
            au.continue_from(first[-1], nmax=5)

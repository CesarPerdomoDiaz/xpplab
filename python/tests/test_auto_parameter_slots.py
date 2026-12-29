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

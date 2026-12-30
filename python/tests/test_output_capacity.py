"""Storage policy must not change the retained trajectory or status."""
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


SIMPLE = """x'=-x
init x=1
@ total=.25,dt=.015625,maxstor={rows}
done
"""


def test_one_initial_slot_grows_instead_of_silently_truncating():
    with xs.Model.from_text(SIMPLE.format(rows=32)) as reference:
        expected = reference.run()
    for rows in (1, 2, 4):
        with xs.Model.from_text(SIMPLE.format(rows=rows)) as m:
            actual = m.run()
            assert actual.diagnostics["status"] == "completed"
            assert len(actual) == actual.diagnostics["samples"] == 17
            assert actual.t[-1] == actual.diagnostics["requested_end_time"] == .25
            np.testing.assert_array_equal(actual.t, expected.t)
            np.testing.assert_array_equal(actual["X"], expected["X"])


def test_preset_grows_capacity_and_preserves_every_previous_sample():
    path = Path(__file__).resolve().parents[2] / "tests/models/output_capacity.ode"
    with xs.load(path) as m:
        original = m.run()
        assert len(original) == 33 and original.t[-1] == 1
        for rows in (2, 7, 1, 14):
            m.set(maxstor=rows)
            assert m.get("MAXSTOR") == rows
            np.testing.assert_array_equal(m.last_run()["X"], original.t)
        with pytest.raises(xs.EngineError, match="MAXSTOR"):
            m.apply_set("invalid")
        assert m.get("maxstor") == 14
        m.apply_set("longer")
        assert m.get("maxstor") == 256
        np.testing.assert_array_equal(m.last_run()["X"], original.t)
        longer = m.run()
        np.testing.assert_array_equal(longer.t, np.arange(129) / 32)
        np.testing.assert_array_equal(longer["X"], longer.t)


@pytest.mark.parametrize("value", [0, -1, 4.5, 2**31, "two"])
def test_invalid_size_is_refused_when_loading_and_editing(value):
    with pytest.raises(xs.EngineError, match="MAXSTOR"):
        xs.Model.from_text(SIMPLE.format(rows=value))
    with xs.Model.from_text(SIMPLE.format(rows=32)) as m:
        with pytest.raises(xs.EngineError, match="(?i)maxstor"):
            m.set(maxstor=value)
        assert m.get("maxstor") == 32
        assert m.run().t[-1] == .25


@pytest.mark.parametrize("source", [
    "par maxstor=2\nx'=maxstor\n",
    "maxstor'=0\nx'=maxstor\ninit maxstor=2\n",
])
def test_model_names_take_precedence_over_the_output_option(source):
    with xs.Model.from_text(source + "@ maxstor=2,dt=.03125,total=1\ndone\n") as m:
        m.set(maxstor=5.5)
        assert m.get("maxstor") == 5.5
        assert m.run()["X"][-1] == 5.5
        assert m.get("maxstor") == 5.5


def test_solver_method_and_section_names_can_be_user_parameters():
    source = ("par meth=.5,poimap=.4\nx'=meth+poimap\n"
              "@ meth=rungekutta,dt=.03125,total=1\ndone\n")
    with xs.Model.from_text(source) as m:
        assert m.get("meth") == .5
        m.set(meth=".25", poimap=.125)
        assert m.get("meth") == .25 and m.get("poimap") == .125
        assert m.run()["X"][-1] == .375
        for bad in ("not-a-number", "1.25junk", np.nan):
            with pytest.raises(xs.EngineError, match="number"):
                m.set(meth=bad)
            assert m.get("meth") == .25
        with pytest.raises(xs.EngineError, match="too long"):
            m.set(**{"unknown_setting_longer_than_nineteen": 12})
        assert m.run()["X"][-1] == .375

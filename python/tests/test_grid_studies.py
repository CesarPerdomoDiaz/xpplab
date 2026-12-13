"""Engine-independent checks for measurement, provenance and failed-cell display."""
import json

import numpy as np
import pytest

from xpplab import Trajectory
from xpplab.studies import _write_grid, grid_measure, read_grid


@pytest.mark.parametrize("direction", [1, -1])
def test_grid_measures_use_the_stored_window(direction):
    t = direction * np.linspace(0, 7, 701)
    x = np.cos(2 * np.pi * t)
    x[0] = 100
    run = Trajectory({"T": t, "X": x})
    for measure, target in [("min", -1), ("max", 1), ("peak_to_peak", 2),
                            ("period", 1), ("final", 1)]:
        assert grid_measure(run, "X", measure, transient=.25) == pytest.approx(target)
    assert np.isnan(grid_measure(run, "X", "period", transient=6))


@pytest.fixture
def partial(tmp_path):
    path = tmp_path / "study.json"
    settings = dict(model="a.ode", parameters={"a": 1.}, initial_conditions={"X": 1.},
                    backend="c", engine="test", api=30, options={"DT": .1},
                    parameter_set=None, overrides={})
    axes = [dict(name="a", values=[3, 2, 1]), dict(name="X", values=[0, 1])]
    failure = dict(index=4, values={"a": 3, "X": 1}, message="Stopped")
    _write_grid(path, "# é\r\nx'=0\r\ndone", settings, axes, "X", "period", .25,
                [1, None, 2], [{}] * 3, failure)
    return path


def test_partial_grid_round_trip_and_uninterpolated_plot(partial):
    study = read_grid(partial)
    assert study.source == b"# \xe9\r\nx'=0\r\ndone"
    assert study.status.tolist() == [["measured", "unresolved", "measured"], ["failed", "unrun", "unrun"]]
    np.testing.assert_array_equal(np.isfinite(study.values), study.status == "measured")
    pytest.importorskip("matplotlib")
    from matplotlib.figure import Figure
    ax = study.plot(Figure().subplots())
    assert ax.images[0].get_interpolation() == "none"
    np.testing.assert_array_equal(ax.images[0].get_array().mask, study.status != "measured")
    assert len(ax.patches) == 4 and len({p.get_hatch() for p in ax.patches}) == 3
    assert [t.get_text() for t in ax.get_xticklabels()] == ["3", "2", "1"]


@pytest.mark.parametrize("change", [{"format": "future"}, {"source_latin1": "changed"},
                                    {"failed_trial": None}, {"diagnostics": []},
                                    {"values": [1, 2, float("inf")]},
                                    {"failed_trial": {"index": 4, "values": {"a": 2, "X": 1}}}])
def test_reject_inconsistent_study(partial, change):
    partial.write_text(json.dumps({**json.loads(partial.read_text()), **change}))
    with pytest.raises(ValueError):
        read_grid(partial)

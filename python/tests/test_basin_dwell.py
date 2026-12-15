"""Independent checks for sampled dwell intervals, including legacy archives."""

import csv
from copy import deepcopy

import numpy as np
import pytest

from xpplab.basins import read_basins, run_basins
from xpplab.mcp import Session
from xpplab.studies import _save_grid


MODEL = "x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n"
AXES = {"x": [-1, 0, 1], "y": [-1, 0, 1]}
OPTIONS = dict(starts=1, seed=17, radii=[.03, .03], dwell=1)


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    return run_basins(MODEL, AXES, workdir=tmp_path_factory.mktemp("observed"), **OPTIONS)


def test_integrated_tail_can_be_unresolved_with_an_endpoint_inside_the_box(observed):
    saved = read_basins(observed.path)
    assert saved.dwell_evidence == {"checked": 27, "unavailable": 0}
    assert saved.counts["consistent"] == 1 and saved.counts["unresolved"] == 8
    for stage, dt, duration in zip(saved.record["stages"], [.125, .0625, .0625], [4, 4, 8]):
        assert stage["dwell_evidence"] == 1
        # Apply the scalar RK4 stability polynomial directly for x'=-x.
        factor = 1 - dt + dt**2 / 2 - dt**3 / 6 + dt**4 / 24
        stop = float(np.float32(factor**int(duration / dt)))
        start = float(np.float32(factor**int((duration - 1) / dt)))
        cell = stage["cells"][2]  # x(0)=1, y(0)=-1
        assert cell["status"] == "completed" and cell["final"] == [stop, -stop]
        assert stop < .03
        assert cell["dwell"] == {
            "samples": 9, "first_time": duration - 1, "next_time": duration - 1 + .125,
            "minimum": [stop, -start], "maximum": [start, -stop]}
        assert cell["label"] == int(start <= .03)
    assert saved.status[0, 2] == "unresolved" and saved.horizon_changed[0, 2]
    with observed.path.with_suffix(".csv").open(newline="") as stream:
        row = list(csv.DictReader(stream))[2]
        bounds = saved.record["stages"][0]["cells"][2]["dwell"]
        assert row["baseline_dwell_samples"] == "9"
        assert float(row["baseline_dwell_minimum_X"]) == bounds["minimum"][0]
        assert float(row["baseline_dwell_maximum_Y"]) == bounds["maximum"][1]


def test_refined_or_incomplete_trajectories_do_not_claim_missing_windows(tmp_path):
    settings = dict(OPTIONS, radii=[.1, .1])
    sampled = run_basins(MODEL, AXES, workdir=tmp_path, refine=True, **settings)
    assert sampled.dwell_evidence == {"checked": 12, "unavailable": 0}
    assert sampled.counts["unsampled"] == 5
    for stage in sampled.record["stages"]:
        assert all(cell["dwell"] is None for cell in stage["cells"] if cell["status"] == "unsampled")
    incomplete = run_basins(MODEL, AXES, values={"nout": 3}, workdir=tmp_path, **settings)
    assert incomplete.dwell_evidence == {"checked": 0, "unavailable": 0}
    assert incomplete.counts["incomplete_output"] == 9
    for stage in incomplete.record["stages"]:
        assert all(cell["dwell"] is None for cell in stage["cells"])


def test_unaligned_dwell_start_uses_the_two_bracketing_times(tmp_path):
    partial = run_basins(MODEL, AXES, workdir=tmp_path, max_stages=1, **dict(OPTIONS, dwell=.99))
    window = partial.record["stages"][0]["cells"][0]["dwell"]
    assert window["samples"] == 9 and window["first_time"] == 3. and window["next_time"] == 3.125
    assert window["first_time"] < 4 - .99 < window["next_time"]


@pytest.mark.parametrize("change", ["marker", "missing", "label", "fractional", "early", "late",
                                    "absent", "outside", "count", "invented"])
def test_digest_alone_cannot_validate_a_dwell_window(observed, tmp_path, change):
    record = deepcopy(observed.record)
    stage = record["stages"][0]
    cell = stage["cells"][2]
    window = cell["dwell"]
    if change == "marker":
        del stage["dwell_evidence"]
    elif change == "missing":
        del cell["dwell"]
    elif change == "label":
        cell["label"] = 1  # terminal point alone is in the box
    elif change == "fractional":
        window["samples"] = 8.5
    elif change == "early":
        window["first_time"] = 2.
    elif change == "late":
        window["next_time"] = 3.5
    elif change == "absent":
        cell["dwell"] = None
    elif change == "outside":
        window["minimum"][0] = .025
    elif change == "count":
        window["samples"] = 8
    else:
        # Keep a credible endpoint, but omit the earlier excursions.
        window["maximum"][0] = .02
        window["minimum"][1] = -.02
    path = tmp_path / "altered.json"
    _save_grid(path, record)
    with pytest.raises(ValueError, match="dwell|Dwell"):
        read_basins(path)


def test_resume_old_stages_and_replay_their_outcomes_without_inventing_evidence(observed, tmp_path):
    partial = run_basins(MODEL, AXES, max_stages=1, workdir=tmp_path, **OPTIONS)
    record = partial.record
    stage = record["stages"][0]
    del stage["dwell_evidence"]
    for cell in stage["cells"]:
        del cell["dwell"]
    old_path = tmp_path / "earlier.json"
    _save_grid(old_path, record)
    saved_bytes = old_path.read_bytes()
    earlier = read_basins(old_path)
    assert earlier.dwell_evidence == {"checked": 0, "unavailable": 9}
    mixed = earlier.resume()
    assert mixed.dwell_evidence == {"checked": 18, "unavailable": 9}
    assert mixed.compare(observed)["same_results"]
    assert old_path.read_bytes() == saved_bytes

    with mixed.path.with_suffix(".csv").open(newline="") as stream:
        first = next(csv.DictReader(stream))
        assert first["baseline_dwell_samples"] == "" and first["longer_dwell_samples"] == "9"

    session = Session(cwd=tmp_path, workdir=tmp_path)
    try:
        inspection = session.basin_study(old_path.name)
        assert inspection["dwell_evidence"] == earlier.dwell_evidence
        result = session.basin_study(str(mixed.path), "replay")
        assert result["comparison"]["same_results"]
        assert result["comparison"]["dwell_evidence"] == [mixed.dwell_evidence, observed.dwell_evidence]
        assert result["dwell_evidence"] == {"checked": 27, "unavailable": 0}
        assert old_path.read_bytes() == saved_bytes
    finally:
        session.close()

"""Independent checks for finite saddle launches, stored samples and replay."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import runpy

import numpy as np
import pytest

import xpplab as xs
from xpplab.basins import read_basins
from xpplab.mcp import Session


HERE = Path(__file__).resolve().parents[2] / "examples/studies/saddle-boundary"


def test_both_finite_stable_launches_reach_the_lower_sink_forward():
    # The tangent starts are exactly 2*delta**2 below the invariant curve.
    # Reflecting them vertically across the curve reverses the outcome.
    delta = 1/32
    with xs.load(HERE / "boundary.ode") as m:
        paths = m.shoot(directions="stable", eps=np.hypot(delta, delta/2), total=.25)
        starts = sorted((p["X"][0], p["Y"][0]) for p in paths)
        np.testing.assert_array_equal(starts, [(-delta, -delta/2), (delta, delta/2)])
        for x, y in starts:
            for target in (-1, 1):
                run = m.run(x=x, y=y + (target+1)*2*delta**2, total=12.)
                assert not run.failure and run.t[-1] == 12.
                assert abs(run["X"][-1]) < 1e-6
                assert run["Y"][-1] == pytest.approx(target, abs=1e-5)


def test_tangent_and_basin_archives(tmp_path):
    study = runpy.run_path(str(HERE / "study.py"))
    folder = tmp_path / "study"
    study["investigate"](folder)
    data = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    for name in ("study.py", "boundary.ode", "flip.ode"):
        assert (folder / name).read_bytes() == (HERE / name).read_bytes()
    for name, digest in data["sha256"].items():
        assert sha256((folder / name).read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError):
        study["investigate"](folder)

    # Check each orientation and its measured departure from the invariant
    # curve from saved values only, without invoking the script's exact().
    scans = data["branches"]
    assert {(r["unit"], r["delta"]) for r in scans} == {
        (u, d) for u in (.25, 1., 4.) for d in (1/512, 1/1024, 1/2048)}
    with np.load(folder / "branches.npz") as archive:
        assert len(scans) == len(archive.files) == 9
        for row in scans:
            array = archive[row["table"]]
            assert array.shape == (4, row["samples_per_branch"], 7)
            np.testing.assert_array_equal(array[:, -1, 0], [-6.25, -6.25, 6.25, 6.25])
            np.testing.assert_allclose(array[:, :, 1:3], array[:, :, 3:5], rtol=0., atol=1e-6)
            for xcol in (1, 3):
                x, y = array[:, 0, xcol:xcol+2].T
                np.testing.assert_allclose(x[:2], [-row["delta"], row["delta"]], rtol=1e-6)
                np.testing.assert_allclose(y[:2] - .5*x[:2] - 2*x[:2]**2,
                                           -2*row["delta"]**2, rtol=1e-5)
                np.testing.assert_allclose(y[2:], np.array([-1., 1.])*row["dt"]/10, rtol=1e-6)
            np.testing.assert_allclose(row["section_y"], [0., -1/32, 0., 3/32, 1/4],
                                       rtol=0., atol=1/3200)

    basin = data["basins"]
    a, b = [read_basins(folder / basin[k]) for k in ("study", "replay")]
    assert a.path != b.path and a.compare(b)["same_results"]
    assert a.counts["consistent"] == 45 and a.counts["unresolved"] == 5
    assert a.dwell_evidence == {"checked": 150, "unavailable": 0}
    assert np.argwhere(a.labels == 0).tolist() == [[1, 1], [2, 0], [2, 2], [5, 3], [8, 4]]
    assert data["flip"]["maximum_error"] < 3e-7
    assert data["flip"]["forward"] == 2 and not data["flip"]["inverse_available"]


def test_replay_translated_saddle_from_generated_python(tmp_path):
    source = tmp_path / "translated.ode"
    source.write_bytes((HERE / "boundary.ode").read_bytes())
    with closing(Session(workdir=tmp_path)) as session:
        record = session.saddle_manifolds(str(source), values=dict(base=100., tilt=0., bend=8., x=100.),
                                          options=dict(dt=10/256, total=.625))
    assert record["status"] == "completed"
    namespace = {}
    try:
        exec(record["python"], namespace)
        paths = namespace["branches"]
        starts = sorted((r["X"][0]-100, r["Y"][0]) for k, r in paths if k == "stable")
        np.testing.assert_allclose(starts, [[-1/256, 0.], [1/256, 0.]], rtol=0., atol=1e-9)
    finally:
        if "m" in namespace:
            namespace["m"].close()

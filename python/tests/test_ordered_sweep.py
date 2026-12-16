"""Independent polynomial and finite-relaxation controls on the published path study."""
import hashlib
import json
import math
from pathlib import Path
import runpy

import numpy as np
import pytest

from xpplab.sweeps import read_sweep


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/ordered-sweep/study.py"


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    study = runpy.run_path(str(SCRIPT))["study"]
    report = study(tmp_path_factory.mktemp("runs"))
    folder = report.parent
    data = json.loads(report.read_bytes())
    for name, digest in data["sha256"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    assert (folder / "study.py").read_bytes() == SCRIPT.read_bytes()
    assert len(data["results"]) == 12
    return folder, data


def test_cubic_switches_and_static_roots(published):
    folder, data = published
    summaries = data["results"]
    assert summaries["short"]["switches"][0] == [.45, .475]
    assert summaries["intermediate"]["switches"][0] == [.4, .425]
    assert summaries["held"]["switches"][0] == [.375, .4]
    assert summaries["denser"]["switches"][0] == [.375, .3875]
    assert .375 < 2/(3*math.sqrt(3)) < .3875
    assert summaries["held"]["center_return_gap"] == 2.
    assert summaries["descending"]["center_return_gap"] == -2.
    assert summaries["reset"]["largest_abs_gap"] == 0.
    for name in ("coarse", "held", "longer", "denser", "descending", "reset"):
        s = read_sweep(folder / summaries[name]["study"])
        assert s.complete
        for a, leg, trial in zip(s.coordinates, s.legs, s.record["trials"]):
            roots = np.roots([1., 0., -1., -a])
            stable = sorted(z.real for z in roots if z.imag == 0. and 1-3*z.real**2 < 0.)
            upper = (leg == "return" and name != "reset") != (name == "descending")
            assert abs(trial["end"]["X"] - stable[-1 if upper else 0]) < 1e-9
    assert read_sweep(folder / data["checkpoint"]).completed == 43
    held = read_sweep(folder / summaries["held"]["study"])
    assert held.record["verified"] == held.record["restored"] == 43


def test_lag_gap_decays_despite_unique_attractor(published):
    folder, data = published
    gaps = []
    for hold in (.125, 1, 8, 32):
        row = data["results"][f"lag-{hold}"]
        study = read_sweep(folder / row["study"])
        # Exact solution with piecewise constant forcing, summed from
        # the initial state over all earlier parameter intervals.
        x0 = study.record["settings"]["initial_conditions"]["X"]
        flow = []
        path = study.coordinates
        for j in range(len(path)):
            weights = np.exp(-hold*np.arange(j, -1, -1))
            flow.append(x0*math.exp(-hold*(j+1)) - math.expm1(-hold)*(path[:j+1] @ weights))
        np.testing.assert_allclose(study.values, flow, rtol=0, atol=row["endpoint_allowance"] + 1.2e-7)
        assert row["max_endpoint_error"] <= row["endpoint_allowance"] < 2e-8
        gaps.append(row["center_return_gap"])
    assert gaps[0] > .3 > gaps[1] > .01 > gaps[2] > 1e-6 > gaps[3] >= 0

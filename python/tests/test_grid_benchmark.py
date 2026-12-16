"""Check the executable timing report without setting a speed requirement."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import xpplab
from xpplab.studies import read_grid


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/recoverable-grid/study.py"


def test_recoverable_grid_reports_time_to_first_observation_and_worker_readiness(tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(xpplab.__file__).resolve().parents[1]) + os.pathsep + env.get("PYTHONPATH", "")
    target = tmp_path / "report.json"
    subprocess.run([sys.executable, str(SCRIPT), "--case", "short", "--repeats", "1",
                    "--workers", "2", "--probe-startup", "--output", str(tmp_path),
                    "--report", str(target)], env=env, check=True, timeout=300)
    record = json.loads(target.read_bytes())
    assert record["script_sha256"] == hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    assert record["serial_replay_verified"] and not record["warmups"]
    assert record["psutil"] is None
    assert record["worker_ready_s"]["median"] == record["worker_probes"][0]["ready_s"] > 0
    assert record["worker_shutdown_s"]["median"] >= 0
    case = record["timings"]["short"]
    assert case["verified_observations"] == 70 and case["max_error"] <= case["error_limit"]
    assert [sample["workers"] for sample in case["runs"]] == [1, 2]
    for sample in case["runs"]:
        mode = str(sample["workers"])
        elapsed = sample["seconds"]
        assert sample["first_cell_s"] > 0 and sample["drain_s"] >= 0
        assert elapsed == pytest.approx(sample["first_cell_s"] + sample["between_cells_s"] + sample["drain_s"])
        assert case["first_cell_s"][mode]["median"] == sample["first_cell_s"]
        assert case["distribution_s"][mode]["median"] == elapsed
        assert case["distribution_s"][mode]["median_absolute_deviation"] == 0
        assert case["distribution_s"][mode]["sample_standard_deviation"] is None
        study = read_grid(tmp_path / sample["study"])
        assert study.record["record_sha256"] == sample["record_sha256"]
        payload = dict(axes=study.record["axes"], statuses=study.status.tolist(),
                       values=study.values.tolist(), diagnostics=study.record["diagnostics"])
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(serialized.encode("ascii")).hexdigest()
        assert digest == case["outcomes_sha256"] == sample["outcomes_sha256"]

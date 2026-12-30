"""The delay coverage example must reproduce its measurements offline."""
from hashlib import sha256
import json
from pathlib import Path
import runpy

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/delay-coverage/study.py"


def test_delay_study_preserves_root_and_set_diagnostics(tmp_path):
    pytest.importorskip("scipy.special")
    output = runpy.run_path(str(SCRIPT))["study"](tmp_path)
    original = output.read_bytes()
    record = json.loads(original)
    code = output.with_name("study.py")
    assert code.read_bytes() == SCRIPT.read_bytes()
    assert record["script_sha256"] == sha256(code.read_bytes()).hexdigest()
    assert len(record["rows"]) == 15
    assert record["missed_pair_rows"]
    for row in record["rows"]:
        check = row["coverage"]
        if row["shear"] == 1.:
            assert check["status"] == "counted" and check["positive_roots"] == 2
        else:
            assert check["positive_roots"] is None and check["status"] == "axis_unresolved"
    for index in record["missed_pair_rows"]:
        row = record["rows"][index]
        assert row["positive_candidates"] == 0
        assert "more_modes_than_candidates" in row["coverage"]["issues"]
        for candidate in row["candidates"]:
            assert candidate["polished"] and candidate["resolution"] == "resolved"
            assert candidate["real_part_sign"] == "negative" and candidate["nearest_mode"] == "slow"
            assert candidate["residual"] < 1e-8 and candidate["dimensionless_error"] < 1e-8
            assert -candidate["root"][0] > candidate["sign_margin"]
    repeated = runpy.run_path(str(code))["study"](tmp_path)
    assert repeated != output and repeated.read_bytes() == output.read_bytes() == original

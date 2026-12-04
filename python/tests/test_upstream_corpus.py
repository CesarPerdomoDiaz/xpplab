"""Verify that qualifying historical partial trajectories still rejects failures and changed data."""

from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "upstream"))
import compare_corpus as corpus


@pytest.mark.parametrize("code,diagnostic,registered,status", [
    (3, "Integration incomplete at t=5.3: V out of bounds", True, "partial"),
    (3, "Integration incomplete at t=5.3: V out of bounds", False, "exit"),
    (3, "", True, "unexpected-termination"),
    (3, "Integration incomplete at t=5.35: V out of bounds", True, "unexpected-termination"),
    (3, "Integration incomplete at t=5.3: solver or delay evaluation failed", True, "unexpected-termination"),
    (1, "Integration incomplete at t=5.3: V out of bounds", True, "unexpected-termination"),
    (0, "", True, "unexpected-termination"),
    (0, "", False, "ok"),
])
def test_partial_capture(tmp_path, monkeypatch, code, diagnostic, registered, status):
    models = tmp_path / "models"
    models.mkdir()
    model = models / "cable.ode"
    model.write_text("x'=1\ndone\n")

    def run(args, cwd, **kwargs):
        (cwd / "qualification.dat").write_text("0 1\n")
        return subprocess.CompletedProcess(args, code, diagnostic.encode("ascii"))

    monkeypatch.setattr(subprocess, "run", run)
    stop = corpus.EMBEDDED_STOPS["ode/cable"] if registered else None
    result, rows = corpus.capture("headless", model, tmp_path / "raw", stop)
    assert result["status"] == status and result["exit_code"] == code
    if status != "partial":
        assert (rows is None) == (status != "ok")
        return
    assert result["termination"] == {"solver_time": 5.3, "reason": "V out of bounds"}
    assert rows == [[0, 1]]
    for stock_rows, expected in ((rows, "identical-values"), ([[0., 2.]], "different")):
        stock = dict(status="ok", rows=1, columns=2, numeric_sha256=corpus.golden.digest(stock_rows))
        compared = corpus.compare("ode/cable", (stock, stock_rows), (result, rows), 1e-6)
        assert compared["result"] == expected

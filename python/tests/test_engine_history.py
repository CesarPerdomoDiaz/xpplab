"""The offline compatibility gate must reject omissions and mismatches.

These fast checks exercise the report logic only. Building all historical
libraries remains opt-in via tests/engine_history.py.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.fixture
def history(monkeypatch, tmp_path):
    path = Path(__file__).resolve().parents[2] / "tests/engine_history.py"
    spec = importlib.util.spec_from_file_location("engine_history", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "BUILD", tmp_path)
    return module


@pytest.mark.parametrize("issue", ["missing_version", "same_revision", "same_capability"])
def test_history_requires_all_pins(history, tmp_path, monkeypatch, issue):
    output = tmp_path / "report.json"
    pins = list(history.PINS)
    before, after = pins[:2]
    assert before[0] == after[0] == 28 and before[2] is False and after[2] is True
    if issue == "missing_version":
        pins.pop()
    elif issue == "same_revision":
        pins[1] = (28, before[1], True)
    else:
        pins[1] = (28, after[1], False)
    monkeypatch.setattr(history, "PINS", pins)
    assert history.main(["--loader", sys.executable, "--output", str(output)]) == 1
    report = json.loads(output.read_bytes())
    assert report["status"] == "failed" and report["results"] == []
    assert "pins" in report["error"] and tmp_path.name not in output.read_text()


@pytest.mark.parametrize("issue", [None, "silent_loader", "wrong_version", "wrong_library",
                                    "skipped_python", "changed_row", "wrong_history",
                                    "warning_missing", "unexpected_restart", "client_crash"])
def test_history_needs_both_clients_and_every_sample(history, tmp_path, monkeypatch, issue):
    api, revision, modern = history.PINS[1 if issue == "unexpected_restart" else 0]
    library = tmp_path / "engine"
    library.write_bytes(b"fixture")
    loader = tmp_path / "loader"
    monkeypatch.setattr(history, "build", lambda *_: library)
    observations = history.expected(api, modern, history.digest(library))
    if issue == "wrong_version":
        observations["api"] += 1
    if issue == "wrong_library":
        observations["library_sha256"] = "0" * 64
    if issue == "changed_row":
        observations["continued"]["y"][6] += .125
    if issue == "wrong_history":
        observations["uninterrupted"]["history"] = 0
    if issue == "warning_missing":
        observations["legacy_warnings"] = []
    if issue == "unexpected_restart":
        observations["delay_end"] = [41, 2, 2]

    def run(command, **kwargs):
        if command[0] == loader:
            stdout = "" if issue == "silent_loader" else f"Loaded native engine ABI {api}\n"
        else:
            stdout = "" if issue == "skipped_python" else json.dumps(observations)
        exit_code = 7 if command[0] != loader and issue == "client_crash" else 0
        return subprocess.CompletedProcess(command, exit_code, stdout.encode(), b'private child log')

    monkeypatch.setattr(subprocess, "run", run)
    row = history.check_revision(api, revision, modern, loader, 1)
    assert row["case"] == ("api-28-with-ddehist" if modern else "api-28-without-ddehist")
    assert row["status"] == ("passed" if issue is None else "failed")
    assert tmp_path.name not in json.dumps(row) and "private child log" not in json.dumps(row)


def test_history_with_checkout_spaces_uses_a_private_temporary_build(history, monkeypatch, tmp_path):
    monkeypatch.setattr(history, "BUILD", tmp_path / "input path")
    base = Path.cwd().anchor
    simple = Path(base) / "staging"
    monkeypatch.setattr(history.tempfile, "gettempdir", lambda: str(simple))
    assert history.build_parent() == simple.resolve()
    monkeypatch.setattr(history.tempfile, "gettempdir", lambda: str(tmp_path / "temporary path"))
    with pytest.raises(ValueError, match="TMPDIR"):
        history.build_parent()

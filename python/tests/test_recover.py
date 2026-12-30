"""Data-only inspection, explicit trusted actions and recovery after a real process exit."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import xpplab as xs
from xpplab import _engine, recover
from xpplab.basins import read_basins, run_basins
from xpplab.recurrence import read_returns, run_returns
from xpplab.studies import _digest, read_grid, run_grid
from xpplab.sweeps import read_sweep, run_sweep


SOURCE = "par k=0\nx'=k\ninit x=.125\n@ total=2,dt=.125\ndone\n"
X, Y = ("k", 0, .75, 4), ("X", .125, .375, 2)


def cli(capsys, *args, status="ok"):
    code = recover.main(list(map(str, args)))
    captured = capsys.readouterr()
    report = json.loads(captured.out, parse_constant=pytest.fail)
    assert report["status"] == status, report
    expected = {"ok": 0, "unrecoverable": 1, "usage": 2, "unsupported": 3, "unavailable": 3,
                "invalid": 3, "read_limit": 3, "changed": 4, "execution_error": 4, "interrupted": 130}
    assert code == expected[status]
    if "output" in report:
        started = json.loads(captured.err)
        assert started["output"] == report["output"]
        assert started["fingerprint"] == report["original"]["fingerprint"]
    return report


def write(path, record):
    record["record_sha256"] = _digest(record)
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def grid(folder, **kwargs):
    return run_grid(SOURCE, X, Y, "X", workdir=folder, **kwargs)


# os._exit bypasses cleanup and the finally block that normally saves
# the most recent prefix, even after an exception or KeyboardInterrupt.
INTERRUPT = r"""
import json, os, sys
from xpplab.studies import run_grid
from xpplab.sweeps import run_sweep

kind, model, directory = sys.argv[1:]
def stop(event):
    if event.index == 5:
        print(json.dumps([str(event.path), event.index]), flush=True)
        os._exit(73)

options = dict(workdir=directory, checkpoint_every=3, progress=stop)
if kind == "grid":
    run_grid(model, ("k", 0, .75, 4), ("X", .125, .375, 2), "X", **options)
else:
    run_sweep(model, "k", [0, .25, .5, .75], "X",
              continue_runs=True, round_trip=True, **options)
"""


@pytest.mark.parametrize("kind", ["grid", "path"])
def test_crash_between_two_writes_recovers_only_the_published_prefix(tmp_path, kind, capsys):
    child = tmp_path / "child"
    child.mkdir()
    # Confine any engine or model files abandoned by the killed process.
    env = dict(os.environ, TMP=str(child), TEMP=str(child), TMPDIR=str(child),
               XPPLAB_ENGINE=str(xs.find_engine_library().resolve()),
               PYTHONPATH=str(Path(xs.__file__).resolve().parents[1]))

    def run(*args, code=0):
        proc = subprocess.run([sys.executable, *map(str, args)], cwd=child, env=env,
                              capture_output=True, timeout=120)
        assert proc.returncode == code, (proc.stdout, proc.stderr)
        return json.loads(proc.stdout, parse_constant=pytest.fail)

    checkpoint, observed = run("-c", INTERRUPT, kind, SOURCE, child, code=73)
    parent = tmp_path / "relocated.json"
    before = Path(checkpoint).read_bytes()
    parent.write_bytes(before)
    assert observed == 5
    info = run("-m", "xpplab.recover", parent)
    assert info["stop"] == "checkpoint" and info["stored"]["completed"] == 3
    assert info["stored"]["unrecorded"] is None
    assert info["actions"] == {"resume": "candidate", "replay": "candidate"}
    assert info["integrity"] == "checked"
    assert info["source_sha256"] == hashlib.sha256(SOURCE.encode()).hexdigest()
    for count in (2, 9):
        cli(capsys, parent, "--observed", count, status="usage")
    destination = tmp_path / "new results"
    report = run("-m", "xpplab.recover", "--resume", parent, "--trust-model",
                 "--observed", observed, "--expect", info["fingerprint"], "--output", destination)
    assert report["action"] == "resume" and report["status"] == "ok"
    assert report["original"]["stored"]["observed_not_saved"] == 2
    assert report["restored"] == report["result"]["stored"]["restored"] == 3
    assert report["comparison"]["measured_pairs"] == 3
    assert report["comparison"]["max_abs_difference"] == 0
    assert report["result"]["stop"] == "completed"
    assert Path(report["result"]["path"]).parent.parent == destination.resolve()

    # x'=k gives x(T) = x(0) + 2k exactly for these binary fractions.
    ks = np.array([0, .25, .5, .75])
    if kind == "grid":
        recovered = read_grid(report["result"]["path"])
        fresh = grid(tmp_path)
        expected = np.array([[.125], [.375]]) + 2 * ks
        assert recovered.record["execution"]["accepted"] == 5
        assert info["submitted_without_outcome"] == 0
    else:
        recovered = read_sweep(report["result"]["path"])
        fresh = run_sweep(SOURCE, "k", ks, "X", continue_runs=True, round_trip=True, workdir=tmp_path)
        expected = .125 + 2 * np.cumsum(np.r_[ks, ks[-2::-1]])
        assert report["result"]["verified"] == 3
    np.testing.assert_array_equal(recovered.values, expected)
    assert recovered.compare(fresh)["same_results"]
    replay = cli(capsys, "--replay", parent, "--trust-model", "--output", destination)
    assert replay["restored"] == 0 and replay["comparison"]["same_results"]
    assert replay["result"]["stop"] == "checkpoint" and replay["result"]["stored"]["completed"] == 3
    assert replay["output"] != report["output"]
    assert parent.read_bytes() == before == Path(checkpoint).read_bytes()


def test_directory_is_passive_bounded_and_nonrecursive(tmp_path, capsys, monkeypatch):
    partial = grid(tmp_path, max_trials=2)
    ordered = run_sweep(SOURCE, "k", [0, 1], "X", workdir=tmp_path)
    renamed = write(tmp_path / "renamed.json", dict(partial.record, python="raise RuntimeError('ignored')"))
    nested = tmp_path / "another project"
    nested.mkdir()
    (nested / "sweep-path-other.json").write_text("invalid")
    (tmp_path / "other.json").write_text("invalid")
    (tmp_path / "tmp-active").write_text("partial")
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir() if path.is_file()}

    def forbidden(*args, **kw):
        pytest.fail("inspection tried to load an engine, execute a model or write a file")

    monkeypatch.setattr(_engine, "Engine", forbidden)
    monkeypatch.setattr(xs.Model, "__init__", forbidden)
    monkeypatch.setattr(recover.tempfile, "mkdtemp", forbidden)
    monkeypatch.setattr(recover, "READERS", dict.fromkeys(recover.READERS, forbidden))
    listing = cli(capsys, tmp_path)
    assert not listing["truncated"]
    assert listing["bytes_read"] == sum(s.path.stat().st_size for s in (partial, ordered))
    assert {r["fingerprint"] for r in listing["records"]} == {partial.fingerprint, ordered.fingerprint}
    single = cli(capsys, renamed)
    assert "python" not in single and "source_latin1" not in single
    assert single["counts"]["unrun"] == 6 and single["actions"]["resume"] == "candidate"
    for args in (("--resume", renamed), ("--replay", renamed), ("--trust-model", renamed),
                 ("--output", nested, renamed), ("--limit", 1, renamed),
                 ("--resume", "--replay", "--trust-model", renamed),
                 ("--replay", "--trust-model", "--limit", 1, renamed),
                 ("--resume", "--trust-model", tmp_path), ("--observed", 2, tmp_path),
                 ("--resume", "--trust-model", "--expect", "wrong", renamed)):
        cli(capsys, *args, status="usage")
    cli(capsys, "--resume", "--trust-model", "--expect", "f"*64, renamed, status="changed")
    cli(capsys, "--resume", "--trust-model", ordered.path, status="unrecoverable")
    assert before == {path.name: path.read_bytes() for path in tmp_path.iterdir() if path.is_file()}

    for key, limit in (("MAX_ENTRIES", 1), ("MAX_FILES", 1), ("MAX_TOTAL", listing["bytes_read"]-1)):
        with monkeypatch.context() as patch:
            patch.setattr(recover, key, limit)
            short = cli(capsys, tmp_path, status="read_limit")
            assert short["truncated"] and len([r for r in short["records"] if r["status"] == "ok"]) <= 1
            assert short["bytes_read"] <= recover.MAX_TOTAL
    monkeypatch.setattr(recover, "MAX_FILE", renamed.stat().st_size - 1)
    cli(capsys, renamed, status="read_limit")


def test_validate_before_trusting_or_creating_outputs(tmp_path, capsys, monkeypatch):
    partial = grid(tmp_path, max_trials=1)
    target = tmp_path / "output"
    archive = tmp_path / "sweep-path-bad.json"

    def refuse(path, status):
        cli(capsys, "--resume", path, "--trust-model", "--output", target, status=status)
        assert not target.exists()

    for raw in (b"{", b'{"a":1,"a":2}', b"\xff", b'{"format":"xpplab.sweep-grid/1"}'):
        archive.write_bytes(raw)
        refuse(archive, "invalid")
    for record in (dict(partial.record, values=[42]), dict(partial.record, source_latin1="changed"),
                   dict(partial.record, record_sha256=None)):
        archive.write_text(json.dumps(record))
        refuse(archive, "invalid")
    # Even a new digest cannot make inconsistent trial accounting valid.
    wrong = deepcopy(partial.record)
    wrong["execution"]["accepted"] = 0
    refuse(write(archive, wrong), "invalid")
    archive.write_text('{"format": "xpplab.sweep-grid/999"}')
    refuse(archive, "unsupported")
    listing = cli(capsys, tmp_path, status="unsupported")
    assert {r["status"] for r in listing["records"]} == {"unsupported", "ok"}
    table = tmp_path / "measurements.csv"
    partial.to_csv(table)
    refuse(table, "unsupported")
    refuse(tmp_path / "absent.json", "unavailable")
    newer = deepcopy(partial.record)
    newer["numpy"] = "other"
    refuse(write(archive, newer), "unrecoverable")
    assert cli(capsys, archive)["actions"] == {"resume": "different_software", "replay": "candidate"}
    unsupported = deepcopy(partial.record)
    unsupported["settings"]["options"]["DELAY"] = 1
    refuse(write(archive, unsupported), "unsupported")
    assert cli(capsys, archive)["actions"]["replay"] == "unsupported_model"

    # A matching directory is never descended into, even with a JSON suffix.
    directory = tmp_path / "basins-other.json"
    directory.mkdir()
    (directory / "basins-hidden.json").write_text("not a study")
    records = cli(capsys, tmp_path, status="unsupported")["records"]
    assert {Path(item["path"]).name for item in records} == {partial.path.name, archive.name, directory.name}
    if os.name == "posix":
        link = tmp_path / "symlink.json"
        link.symlink_to(partial.path)
        refuse(link, "unsupported")
        fifo = tmp_path / "pipe.json"
        os.mkfifo(fifo)
        refuse(fifo, "unsupported")

    # A replacement detected after lstat cannot pass the execution gate.
    monkeypatch.setattr(os.path, "samestat", lambda *_: False)
    refuse(partial.path, "changed")


def test_failed_unresolved_unrun_and_legacy_evidence_are_distinct(tmp_path, capsys):
    with pytest.warns(RuntimeWarning, match="bound"):
        failed = grid(tmp_path, measure="period", values={"bound": .75})
    info = cli(capsys, failed.path, status="unrecoverable")
    assert info["actions"] == {"resume": "terminal", "replay": "candidate"}
    assert info["stop"] == "failed" and info["failed_trial"] == 3
    assert info["counts"] == dict(measured=0, unresolved=2, failed=1, unrun=5)
    assert info["stored"]["completed"] == 2 and info["stored"]["unrun"] == 5
    cli(capsys, "--resume", failed.path, "--trust-model", status="unrecoverable")
    with pytest.warns(RuntimeWarning, match="bound"):
        result = cli(capsys, "--replay", failed.path, "--trust-model", status="unrecoverable")
    assert result["comparison"]["same_results"] and result["result"]["counts"] == info["counts"]
    earlier = deepcopy(failed.record)
    for key in ("record_sha256", "stop", "execution"):
        del earlier[key]
    del earlier["settings"]["engine_sha256"]
    path = tmp_path / "old.json"
    path.write_text(json.dumps(earlier))
    legacy = cli(capsys, path, status="unrecoverable")
    assert legacy["integrity"] == "legacy_source_only"
    assert legacy["stored"]["restored"] is None and legacy["counts"] == info["counts"]


def test_basin_stage_and_followup_cell_recovery(tmp_path, capsys):
    source = "x'=-x\ny'=-y\n@ total=4,dt=.125\ndone\n"
    options = dict(axes={"x": [0, 1], "y": [0, 1]}, starts=1, radii=[.03, .03],
                   dwell=1, workdir=tmp_path)
    first = run_basins(source, max_stages=1, **options)
    before = first.path.read_bytes()
    cli(capsys, "--resume", first.path, "--trust-model", "--limit", 4, status="usage")
    second = cli(capsys, "--resume", first.path, "--trust-model", "--limit", 1)
    assert second["original"]["stored"]["unit"] == "stage"
    assert second["restored"] == 1 and second["result"]["stored"]["unrun"] == 1
    assert second["result"]["counts"]["pending"] == 4
    third = cli(capsys, "--resume", second["result"]["path"], "--trust-model")
    basin = read_basins(third["result"]["path"])
    assert first.path.read_bytes() == before and basin.compare(run_basins(source, **options))["same_results"]
    assert third["result"]["dwell_evidence"] == {"checked": 12, "unavailable": 0}
    assert third["result"]["counts"]["consistent"] == 1 and third["result"]["counts"]["unresolved"] == 3
    assert cli(capsys, "--replay", basin.path, "--trust-model")["comparison"]["same_results"]

    visits = run_returns(basin, "x", min_speed=.1, min_excursion=.1, max_cells=1,
                         state_tolerance={"x": .01, "y": .01}, time_tolerance=.01, workdir=tmp_path)
    before = visits.path.read_bytes()
    assert cli(capsys, visits.path)["parent_fingerprint"] == basin.fingerprint
    continued = cli(capsys, "--resume", visits.path, "--trust-model", "--limit", 1)
    assert continued["restored"] == 1 and continued["result"]["stored"]["unit"] == "cell"
    assert continued["result"]["counts"] == dict(excluded=1, failed=0, repeatable=0, unresolved=2, unrun=1)
    end = cli(capsys, "--resume", continued["result"]["path"], "--trust-model")
    assert end["restored"] == 2 and end["result"]["counts"]["unresolved"] == 3
    assert read_returns(end["result"]["path"]).record["basins"] == basin.record
    assert cli(capsys, "--replay", end["result"]["path"], "--trust-model")["comparison"]["same_results"]
    assert visits.path.read_bytes() == before
    stale = deepcopy(visits.record)
    stale["basins"]["stages"][0]["cells"][0]["label"] = 0
    cli(capsys, write(tmp_path / "stale.json", stale), status="invalid")

    no_sink = run_basins("x'=x\ny'=-y\n@ total=4,dt=.125\ndone\n", **options)
    info = cli(capsys, no_sink.path, status="unrecoverable")
    assert info["stop"] == "no_targets" and info["counts"]["no_targets"] == 4
    assert info["stored"]["total"] == 0 and info["actions"]["resume"] == "terminal"


def test_execution_uses_checked_bytes_and_never_overwrites_a_parent(tmp_path, capsys, monkeypatch):
    part = grid(tmp_path, max_trials=2)
    advanced = grid(tmp_path, max_trials=4)
    output = tmp_path / "results"
    output.mkdir()
    existing = output / part.path.name
    existing.write_bytes(b"already here")
    source = part.path
    original = recover.READERS[part.record["format"]]

    def concurrent_change(snapshot):
        assert snapshot != source and snapshot.read_bytes() == source.read_bytes()
        source.write_bytes(advanced.path.read_bytes())
        return original(snapshot)

    monkeypatch.setitem(recover.READERS, part.record["format"], concurrent_change)
    args = ("--resume", source, "--trust-model", "--output", output, "--limit", 1)
    earlier = cli(capsys, *args, "--expect", part.fingerprint)
    assert earlier["restored"] == 2 and earlier["result"]["stored"]["completed"] == 3
    cli(capsys, *args, "--expect", part.fingerprint, status="changed")
    later = cli(capsys, *args, "--expect", advanced.fingerprint)
    assert later["restored"] == 4 and later["result"]["stored"]["completed"] == 5
    assert later["output"] != earlier["output"]
    assert existing.read_bytes() == b"already here" and source.read_bytes() == advanced.path.read_bytes()


def test_runtime_refusal_and_interruption_leave_actionable_reports(tmp_path, capsys, monkeypatch):
    part = grid(tmp_path, max_trials=1)
    changed = deepcopy(part.record)
    changed["settings"]["engine_sha256"] = "0"*64
    other = write(tmp_path / "engine.json", changed)
    refused = cli(capsys, "--resume", other, "--trust-model", status="unrecoverable")
    assert "same engine" in refused["message"] and not list(Path(refused["output"]).iterdir())

    resume = type(part).resume

    def stop_after_trial(event):
        raise KeyboardInterrupt

    def interrupt(study, **kwargs):
        return resume(study, progress=stop_after_trial, **kwargs)

    def engine_error(study, **kwargs):
        raise xs.EngineError("engine unavailable")

    monkeypatch.setattr(type(part), "resume", engine_error)
    failure = cli(capsys, "--resume", part.path, "--trust-model", status="execution_error")
    assert failure["error"] == "EngineError"
    monkeypatch.setattr(type(part), "resume", interrupt)
    report = cli(capsys, "--resume", part.path, "--trust-model", status="interrupted")
    assert Path(report["output"]).is_dir() and "checkpoint" in report["message"]
    saved, = cli(capsys, report["output"])["records"]
    assert saved["stop"] == "checkpoint" and saved["stored"]["completed"] == 2
    assert saved["stored"]["restored"] == 1
    assert read_grid(part.path).completed == 1

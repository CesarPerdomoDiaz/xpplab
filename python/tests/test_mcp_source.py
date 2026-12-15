"""Defensive checks for inline MCP model snapshots and generated replay code."""

import hashlib
import json
from pathlib import Path

import pytest

from xpplab.mcp import Session, ToolError
from xpplab.studies import read_grid


RAMP = "x'=k\npar k=0\n@ dt=.125,total=1\ndone\n"
REQUEST = dict(model=RAMP, parameter="k", start=1, stop=2, parameter2="x", start2=0, stop2=1,
               variable="x", steps=2, steps2=2, measure="final")


@pytest.fixture
def session(tmp_path):
    instance = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        yield instance
    finally:
        instance.close()


def test_preserve_edited_cached_source_and_refuse_changed_replays(session, monkeypatch):
    first = session.sweep_grid(**REQUEST)
    good = session.check_model(RAMP)
    cached = Path(good["path"])
    changed = RAMP.replace("x'=k", "x'=-k").encode()
    cached.write_bytes(changed)

    second = session.sweep_grid(**REQUEST)
    replacement = Path(session.check_model(RAMP)["path"])
    assert cached != replacement and cached.read_bytes() == changed
    assert replacement.read_bytes() == RAMP.encode()
    assert first["source_sha256"] == second["source_sha256"]
    assert second["table"]["rows"] == [[1., 0., 1.], [2., 0., 2.], [1., 1., 2.], [2., 1., 3.]]
    assert Path(session.describe_model(RAMP)["path"]) == replacement

    # A caller's original path is still usable deliberately.
    edited = session.sweep_grid(**dict(REQUEST, model=str(cached)))
    assert edited["table"]["rows"][0][-1] == -1.
    assert edited["source_sha256"] == hashlib.sha256(changed).hexdigest()
    import xpplab
    monkeypatch.setattr(xpplab, "load", lambda *a, **k: pytest.fail("changed model was loaded"))
    for result in (first, good):
        with pytest.raises(ValueError, match="source has changed"):
            exec(result["python"], {})
    replacement.write_bytes(changed)
    with pytest.raises(ToolError, match="preserved"):
        session.check_model(RAMP)
    assert cached.read_bytes() == replacement.read_bytes() == changed


@pytest.mark.parametrize("backend,prefix", [("c", "model"), ("rust", "rust-model")])
@pytest.mark.parametrize("windows", [False, True])
def test_existing_exact_and_windows_translated_inline_files(session, backend, prefix, windows):
    text = "# caf\u00e9\n" + RAMP
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    path = session.workdir / "models" / f"{prefix}-{digest}.ode"
    path.parent.mkdir()
    raw = text.encode("latin-1" if backend == "c" else "utf-8")
    if windows:
        raw = raw.replace(b"\n", b"\r\n")
    path.write_bytes(raw)
    resolved, origin = session._resolve(text, backend)
    assert resolved == path and origin == "text" and path.read_bytes() == raw
    if backend == "c":
        result = session.sweep_grid(**dict(REQUEST, model=text))
        assert read_grid(result["study"]).source == raw


def test_unrepresentable_text_and_null_bytes_cannot_be_substituted(session):
    greek = "# \u03b1\n" + RAMP
    for call in (lambda: session.check_model(greek),
                 lambda: session.sweep_grid(**dict(REQUEST, model=greek)),
                 lambda: session.estimate_parameters(greek, [], {}, [])):
        with pytest.raises(ToolError, match="Latin-1"):
            call()
    with pytest.raises(ToolError, match="null bytes"):
        session.check_model("# before\x00after\n" + RAMP)
    assert not list(session.workdir.rglob("*.ode"))
    path, _ = session._resolve(greek, "rust")
    assert path.read_bytes() == greek.encode("utf-8")


def test_legacy_replay_code_pins_every_loaded_value(session):
    first = session.sweep_grid(**REQUEST)
    study = read_grid(first["study"])
    record = study.record
    for key in ("record_sha256", "stop", "execution"):
        record.pop(key)
    record["settings"].pop("engine_sha256")
    study.path.write_text(json.dumps(record))
    result = session.grid_study(str(study.path))
    assert result["record_sha256"] is None and len(result["fingerprint"]) == 64
    scope = {}
    exec(result["python"], scope)
    assert scope["study"].values[0, 0] == 1.
    record["values"][0] = 123.75
    study.path.write_text(json.dumps(record))
    assert result["fingerprint"] != session.grid_study(str(study.path))["fingerprint"]
    with pytest.raises(ValueError, match="archive has changed"):
        exec(result["python"], {})

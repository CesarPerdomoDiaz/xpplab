"""Portable project checks, including validation without loading a model."""
import hashlib
import json
from pathlib import Path
import stat
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np
import pytest

import xpplab as xs
from xpplab import project, _project_archive as archive


DECAY = b"par dt=2\nx'=-dt*x\ninit x=1\naux large=100*x\n@ dt=.25,total=1,meth=euler,bound=1000\ndone\n"


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    directory = tmp_path_factory.mktemp("desktop")
    model = directory / "decay.ode"
    model.write_bytes(DECAY)
    with xs.Model(model) as m:
        m.parameters["dt"] = 1
        m.initial_conditions["x"] = 2
        run = m.run()
        settings = {"parameters": {"dt": 1}, "initial_conditions": {"X": 2},
                    "options": dict(m.options, METH=1.0)}
        sha = hashlib.sha256(DECAY).hexdigest()
        project.save_run(directory / "saved.xpplab", model, settings, run, sha256=sha)
        return dict(model=str(model), sha256=sha, settings=settings, names=run.columns,
                    columns=run.to_numpy().T.tolist(), diagnostics=run.diagnostics)


@pytest.fixture
def saved(original):
    return Path(original["model"]).parent / "saved.xpplab"


@pytest.fixture
def no_engine(monkeypatch, original):
    from xpplab import _engine
    monkeypatch.setattr(_engine, "Engine", lambda *a, **k: pytest.fail("unexpected native execution"))


def test_replay_reproduces_overrides_shared_name_and_all_samples(original, saved):
    p = project.read_project(saved)
    m = p.manifest
    assert m["settings"]["options"]["DT"] == .25
    assert m["settings"]["parameters"]["dt"] == 1
    assert m["settings"]["options"]["METH"] == "euler"
    assert m["settings"]["initial_conditions"]["X"] == 2
    assert m["versions"]["xpplab"] == xs.__version__
    assert m["versions"]["api"] >= 36
    assert len(m["versions"]["engine_sha256"]) == 64
    assert m["sha256"]["model/model.ode"] == original["sha256"]
    assert m["sha256"]["trajectory.csv"] == hashlib.sha256(p.csv).hexdigest()
    assert m["diagnostics"] == original["diagnostics"]
    assert str(saved.parent).encode() not in saved.read_bytes()
    # Edited copies cannot influence a replay.
    m["settings"]["parameters"]["dt"] = 7
    p.trajectory["X"][1] = -1
    actual = p.replay(trusted=True)
    np.testing.assert_array_equal(actual.to_numpy().T, original["columns"])
    assert p.verify(original["model"], original["settings"], actual) is p
    # Same values but different controls should not pass verification.
    with pytest.raises(ValueError, match="settings"):
        p.verify(original["model"], {**original["settings"], "options": {"BOUND": 9900}}, actual)


def test_refine_all_samples_only_states(saved, original):
    run = project.read_project(saved).trajectory
    result = project.check_run(original["model"], original["settings"], run)
    # Euler amplification factors for x'=-x, using 4 steps vs 8 half-steps.
    assert result == dict(samples=5, states=1, max_abs=2 * (.875 ** 8 - .75 ** 4),
                          dt=.25, half_dt=.125, nout=1, column="X", time=1.0)


def test_refinement_refuses_even_one_misaligned_time(saved, original, monkeypatch):
    simulate = project._simulate

    def shift_fine_grid(directory, settings, library):
        run, used, versions = simulate(directory, settings, library)
        if used["options"]["DT"] == .125:
            run.t[1] = .125
        return run, used, versions

    monkeypatch.setattr(project, "_simulate", shift_fine_grid)
    with pytest.raises(ValueError, match="output grid"):
        project.check_run(original["model"], original["settings"], project.read_project(saved).trajectory)


def test_trusted_replay_catches_changed_result_even_if_hashes_updated(saved, tmp_path):
    record, files = archive.unpack(saved)
    files[archive.CSV] = files[archive.CSV].replace(b"0.25,1.5,", b"0.25,1.6,")
    path = tmp_path / "edited.xpplab"
    archive.pack(path, record, files)
    project_data = project.read_project(path)
    assert project_data.trajectory["X"][1] == 1.6
    with pytest.raises(ValueError, match="Replay differs"):
        project_data.replay(trusted=True)


def test_zero_difference_still_compares_every_sample(tmp_path):
    model = tmp_path / "linear.ode"
    model.write_bytes(b"x'=1\n@ dt=.25,total=1\ndone\n")
    with xs.Model(model) as m:
        run = m.run(meth="modified-euler")
    check = project.check_run(model, {"method": "modified-euler"}, run)
    assert check["samples"] == 5 and check["max_abs"] == 0
    assert check["column"] == "X" and check["time"] == 0


def test_portable_include_table_and_no_original_directory(tmp_path):
    source = tmp_path / "drive.ode"
    source.write_bytes(b"# model\n#include rates.inc\ntable drive drive.tab\n"
                       b"x'=rate*drive(t)\n@ dt=.125,total=2\ndone\n")
    rates = tmp_path / "rates.inc"
    rates.write_bytes(b"par rate=1\n#done\n")
    table = tmp_path / "drive.tab"
    table.write_bytes(b"3\n0\n2\n1\n3\n5\n")
    path = tmp_path / "portable.xpplab"
    with xs.Model(source) as model:
        run = model.run(rate=2)
        p = project.save_run(path, source, {"rate": 2}, run)
    assert set(p.manifest["sha256"]) == {"model/model.ode", "model/rates.inc", "model/drive.tab",
                                        "trajectory.csv"}
    rates.write_bytes(b"par rate=9\n#done\n")
    with pytest.raises(ValueError, match="inputs"):
        p.verify(source, {"rate": 2}, run)
    table.unlink()
    source.unlink()
    run = project.read_project(path).replay(trusted=True)
    np.testing.assert_array_equal(run["X"], 2 * (run.t + run.t**2))


def test_live_model_and_state_unmodified(tmp_path):
    with xs.Model.from_text("x'=y\ny'=-x\ninit x=1\n@ total=2,dt=.125,nout=2\ndone\n") as model:
        model.set(x=.5)
        run = model.run()
        before = run.to_numpy().copy()
        p = project.save_run(tmp_path / "circle.xpplab", model, None, run)
        result = project.check_run(model, None, run)
        assert result["samples"] == 9 and result["states"] == 2
        assert model.options["DT"] == .125 and model.options["NOUT"] == 2
        assert model.initial_conditions["X"] == .5
        np.testing.assert_array_equal(run.to_numpy(), before)
    np.testing.assert_array_equal(p.replay(trusted=True).to_numpy(), before)


def test_inspect_export_and_trust_gate(no_engine, tmp_path, saved, capsys):
    p = project.read_project(saved)
    assert p.trajectory.columns == ["T", "X", "LARGE"]
    for trust in (False, 1, "yes", None):
        with pytest.raises(ValueError, match="trusted"):
            p.replay(trusted=trust)
    assert project.main(["replay", str(saved)]) != 0
    assert project.main(["inspect", str(saved)]) == 0
    assert "No model executed" in capsys.readouterr().out
    new = tmp_path / "new"
    assert project.main(["export", str(saved), str(new)]) == 0
    assert (new / "trajectory.csv").read_bytes() == p.csv
    assert (new / "model/model.ode").read_bytes() == DECAY
    assert json.loads((new / "manifest.json").read_bytes()) == p.manifest
    with pytest.raises(FileExistsError):
        p.export(new)
    with pytest.raises(FileExistsError):
        project.save_run(saved, "missing.ode", {}, None)


def test_desktop_commands(tmp_path, original, saved, capsys):
    request = tmp_path / "request.json"
    request.write_text(json.dumps(original), encoding="utf-8")
    new = tmp_path / "example run.xpplab"
    assert project.main(["desktop-save", str(request), str(new)]) == 0
    assert project.read_project(new).manifest == project.read_project(saved).manifest
    assert project.main(["desktop-check", str(request)]) == 0
    text = capsys.readouterr().out
    assert "Exact replay" in text and "Half-step" in text and "5 identical stored times" in text
    assert len(text.encode("ascii")) < 3000
    assert project.main(["desktop-save", str(request), str(new)]) != 0
    assert project.main(["replay", str(new), "--trusted"]) == 0


@pytest.mark.parametrize("bad", [
    {"sha256": "0"*64}, {"sha256": "A"*64}, {"names": ["T", "X", "x"]},
    {"names": ["T", "X", "+formula"]}, {"columns": [[0], [1], [True]]},
    {"columns": [[0], [1, 2], [3]]}, {"columns": [[0], [1], [float("inf")]]},
    {"model": "relative.ode"},
])
def test_bad_request_no_execution(original, no_engine, tmp_path, bad):
    request = tmp_path / "bad.json"
    request.write_text(json.dumps(dict(original, **bad)), encoding="utf-8")
    new = tmp_path / "bad.xpplab"
    assert project.main(["desktop-save", str(request), str(new)]) != 0
    assert not new.exists()


@pytest.mark.parametrize("change", ["samples", "stale", "partial", "nan", "continued"])
def test_save_requires_exact_replay(change, saved, original, tmp_path):
    new = tmp_path / "bad.xpplab"
    run = project.read_project(saved).trajectory
    if change == "samples":
        run.diagnostics["samples"] -= 1
    elif change == "stale":
        run["LARGE"][1] += 1
    elif change == "partial":
        run.diagnostics["status"] = "bound"
    elif change == "nan":
        run["X"][0] = np.nan
    elif change == "continued":
        run.segment_diagnostics *= 2
    with pytest.raises(ValueError):
        project.save_run(new, original["model"], original["settings"], run)
    assert not new.exists()


@pytest.mark.parametrize("controls", ["meth=discrete", "meth=5dp", "poimap=section", "total=1.1"])
def test_reject_ineligible_methods_and_unaligned_endpoint(controls):
    with xs.Model.from_text(f"x'=-x\ninit x=1\n@ dt=.25,total=1,{controls}\ndone\n") as model:
        with pytest.raises(ValueError):
            project.check_run(model, None, model.run())


@pytest.mark.parametrize("statement", [
    b"#include ../outside.ode", b"#include /root/example.ode", b"#include dir\\foo.ode",
    b"#include dir/CON.ode", b"#include dir/../data.inc", b"#include model.ode",
    b"table f C:/outside.dat", b"table f table.exe", b"wiener w", b"markov m 2",
    b"x'=ran(1)", b"x'=normal(0,1)", b"x'=delay(x,1)", b"global 1 x {x=2}",
    b"ta f ../outside.tab", b"ex {x} {y}", b"x(t+1)=x", b"0=x+1", b"x'=poisson",
    b"1\nm x 2",
])
def test_unsupported_dependencies_and_stochastic_models(statement, no_engine, tmp_path, saved):
    source = tmp_path / "unsupported.ode"
    source.write_bytes(statement + b"\n" + DECAY)
    with pytest.raises(ValueError):
        project.check_run(source, {}, project.read_project(saved).trajectory)


@pytest.mark.parametrize("data", [
    b'{"value":1e309}', b'{"value":null,"value":null}', b'{"value":' + b"9"*2048 + b"}",
    b"["*5000 + b"]"*5000, b"null",
])
def test_bounded_complete_json(data):
    with pytest.raises(ValueError):
        archive.decode(data)


def test_bound_the_dependency_closure():
    with pytest.raises(ValueError, match="Repeated"):
        archive.inputs(b"#include nested.inc\n", lambda name: b"#include nested.inc\n")
    many = b"".join(f"#include sub/input{i}.inc\n".encode() for i in range(archive.MAX_SOURCES))
    with pytest.raises(ValueError, match="too many"):
        archive.inputs(many, lambda name: b"#done\n")
    with pytest.raises(ValueError, match="conflicting"):
        archive.inputs(b"#include folder.inc/file.inc\n#include folder.inc\n", lambda name: b"#done\n")


@pytest.mark.parametrize("change", [
    "hash", "fingerprint", "duplicate", "link", "compressed", "trailing", "traversal",
    "extra", "missing", "empty", "large", "bad_header", "bad_row", "nan", "nonmonotone",
    "wrong_status", "wrong_settings", "wrong_end", "history", "duplicate_name",
])
def test_untrusted_project_rejected_even_with_new_hashes(change, no_engine, saved, tmp_path):
    path = tmp_path / "edited.xpplab"
    metadata, files = archive.unpack(saved)
    if change == "hash":
        files[archive.MODEL] += b"\n"
    elif change == "fingerprint":
        metadata["diagnostics"]["samples"] = 10
    elif change == "traversal":
        files["../outside.ode"] = b"outside"
    elif change == "extra":
        files["model/unused.tab"] = b"unused"
    elif change == "missing":
        files[archive.MODEL] = b"#include missing.inc\n" + DECAY
    elif change == "empty":
        files[archive.MODEL] = b""
    elif change == "large":
        files[archive.MODEL] = b"a" * (archive.MIB + 1)
    elif change == "bad_header":
        files[archive.CSV] = files[archive.CSV].replace(b"T,X", b"Y,X")
    elif change == "bad_row":
        files[archive.CSV] += b"1,2,3\n"
    elif change == "nan":
        files[archive.CSV] = files[archive.CSV].replace(b"0.25,", b"nan,")
    elif change == "nonmonotone":
        files[archive.CSV] = files[archive.CSV].replace(b"0.25,", b"0.0,")
    elif change == "wrong_status":
        metadata["diagnostics"]["status"] = "event"
    elif change == "wrong_settings":
        metadata["settings"]["options"]["DT"] /= 2
    elif change == "wrong_end":
        metadata["diagnostics"]["solver_time"] = .9
    elif change == "history":
        metadata["diagnostics"]["history_required"] = True
    elif change == "duplicate_name":
        metadata["columns"][2] = "X"
    if change not in ("hash", "fingerprint"):
        metadata["sha256"] = {name: archive.digest(v) for name, v in files.items()}
        del metadata["fingerprint"]
        metadata["fingerprint"] = archive.digest(archive.canonical(metadata))
    with ZipFile(path, "x") as z:
        z.writestr(archive.MANIFEST, archive.canonical(metadata))
        for name, body in files.items():
            entry = ZipInfo(name)
            if change == "link":
                entry.external_attr = stat.S_IFLNK << 16
            if change == "compressed":
                entry.compress_type = ZIP_DEFLATED
            z.writestr(entry, body)
        if change == "duplicate":
            with pytest.warns(UserWarning):
                z.writestr(archive.CSV, files[archive.CSV])
    if change == "trailing":
        path.write_bytes(path.read_bytes() + b"bad")
    with pytest.raises(ValueError):
        project.read_project(path)
    assert not (tmp_path / "outside.ode").exists()

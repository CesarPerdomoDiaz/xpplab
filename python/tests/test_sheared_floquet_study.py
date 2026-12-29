"""Independent four-mode reference, archive and signed-restart checks."""

import cmath
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy
import shutil

import numpy as np
import pytest

import xpplab as xs


SCRIPT = Path(__file__).resolve().parents[2] / "examples/studies/sheared-floquet/study.py"


def test_whole_spectrum_required_and_unmeasured_is_distinct():
    compare = runpy.run_path(str(SCRIPT))["spectrum"]
    z = cmath.exp(math.tau * complex(.05, 1/math.sqrt(8)))
    modes = np.array([z.conjugate(), math.exp(-math.pi), z, 1.])
    measured = compare(modes, 1., .2)
    assert measured["diagnosis"] == "repelling"
    assert max(measured["mode_error"]) < 1e-14
    modes[0] = z  # A duplicate with the right modulus hides the missing conjugate.
    with pytest.raises(AssertionError, match="pencil"):
        compare(modes, 1., .2)
    modes[0] = np.nan
    with pytest.raises(AssertionError, match="Incomplete"):
        compare(modes, 1., .2)
    assert compare(np.full(4, np.nan), 1., .2)["diagnosis"] == "unmeasured"


def test_sheared_cycle_and_restarted_labels(tmp_path):
    result = runpy.run_path(str(SCRIPT))["study"](tmp_path)
    data = json.loads(result.read_text(encoding="utf-8"))
    folder = result.parent
    for name, key in (("sheared.ode", "model_sha256"), ("study.py", "script_sha256")):
        content = (folder / name).read_bytes()
        assert content == SCRIPT.with_name(name).read_bytes()
        assert data[key] == sha256(content).hexdigest()

    assert len(data["returns"]) == 20
    for run in data["returns"]:
        assert run["max_error"] < (1e-6 if run["steps"] == 128 else 2e-7)
        # Independent check of the change in basis at the two initial phases.
        matrix = np.array(run["measured"])
        assert matrix[0, 1] / matrix[1, 0] == pytest.approx(-(1 + 9*run["x"]**2), abs=3e-6)

    scans = {(r["sense"], r["ntst"]): r for r in data["scans"]}
    assert set(scans) == {(s, n) for s in (1, -1, 0, 1e-9, -1e-9) for n in (16, 32)}
    for (sense, n), scan in scans.items():
        for segment in [scan, *scan["extensions"]]:
            path = folder / segment["archive"]
            assert sha256(path.read_bytes()).hexdigest() == segment["sha256"]
            rows = segment["rows"]
            assert rows[0]["diagnosis"] == "unmeasured"
            assert any(row["label"] for row in rows)
            for row in rows:
                assert row["raw_stable"] == (row["point"] < 0)
                if row["label"]:
                    orbit = row["orbit"]
                    assert orbit["samples"] == segment["ntst"]*4 + 1
                    assert orbit["max_orbit_error"] < 2e-6
                    assert orbit["max_transverse"] < 1e-12
            for row in rows[1:]:
                assert len(row["matched"]) == 4
                if abs(sense) < 1 or row["type"] == "TR":
                    assert row["diagnosis"] == "unresolved"
                else:
                    stable = sense * (.25 - row["crit"]) < 0.
                    assert row["diagnosis"] == ("attracting" if stable else "repelling")
                    assert row["raw_stable"] == stable
        if abs(sense) < 1:
            assert not scan["extensions"]
            continue
        assert scan["termination"] == "step_limit"
        assert {p["diagnosis"] for p in scan["rows"]} >= {"attracting", "repelling"}
        tr, = (p for p in scan["rows"] if p["type"] == "TR")
        assert abs(tr["crit"] - .25) < 1e-7
        assert {e["ds"] for e in scan["extensions"]} == {-.013, .013}
        for e in scan["extensions"]:
            assert e["from_label"] == tr["label"] and e["ntst"] == n*2
            assert e["termination"] == "step_limit" and e["rows"][-1]["label"]

    # A renamed, relocated archive and source should still reopen. A different
    # transverse frequency leaves the whole primary cycle unchanged.
    path = shutil.copyfile(folder / scans[-1, 32]["archive"], tmp_path / "copy.auto")
    model = shutil.copyfile(folder / "sheared.ode", tmp_path / "copy.ode")
    with xs.load(model) as m:
        assert m.auto.load(path).first("TR").parameters["sense"] == -1.
    model.write_bytes(model.read_bytes().replace(b"sqrt(2)/4", b"sqrt(3)/4"))
    with xs.load(model) as m:
        with pytest.raises(xs.EngineError, match="model source"):
            m.auto.load(path)


def test_hopf_bracket_is_independent_of_reported_labels(tmp_path):
    pilot = SCRIPT.with_name("hopf.py")
    output = runpy.run_path(str(pilot))["study"](tmp_path)
    data = json.loads(output.read_text(encoding="utf-8"))
    assert output.with_name("hopf.py").read_bytes() == pilot.read_bytes()
    assert data["script_sha256"] == sha256(pilot.read_bytes()).hexdigest()
    assert len(data["scans"]) == 45
    for ds in (.02, .013, .005):
        cases = {r["sense"]: r for r in data["scans"] if r["ds"] == ds}
        assert len(cases) == 15
        for sense, case in cases.items():
            diagram = output.with_name(case["archive"])
            assert sha256(diagram.read_bytes()).hexdigest() == case["sha256"]
            rows = case["rows"]
            i, j = case["bracket"]
            assert i < j and rows[i]["a"] < 0 < rows[j]["a"]
            for row in (rows[i], rows[j]):
                expected = [complex(row["a"], 1), complex(row["a"], -1),
                            complex(-sense/4, 1/math.sqrt(8)), complex(-sense/4, -1/math.sqrt(8))]
                assert [complex(*v) for v in row["matched"]] == pytest.approx(expected, abs=1e-9)
            # Later engines may recover any or all of the currently missed labels.
            labels = [r["a"] for r in rows if r["type"] == "HB"]
            assert labels == case["hb_a"]
            if sense == 0:
                assert case["status"] == "degenerate"
            else:
                assert case["status"] == ("labelled" if labels else "missed")
            if abs(sense) == 1:
                assert labels == pytest.approx([0.], abs=1e-7)
        assert set(cases) >= {-1, 1, -.03, .03, -1e-9, 0, 1e-9}

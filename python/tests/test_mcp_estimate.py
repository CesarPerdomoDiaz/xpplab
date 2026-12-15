"""Verify the optional MCP least-squares tool, portable files and transport."""

import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError


SOURCE = "# measured displacement\nx'=a+b\ny'=a-b\npar a=1,b=1\n@ total=2,dt=.125\ndone\n"
REQUEST = dict(
    model=SOURCE,
    observations=[dict(times=[.5, 1.], values={"x": [1., 2.], "y": [.5, 1.]},
                       sigma={"y": [.25, .5]}),
                  dict(times=[.25], values={"x": [3.5]}, initial={"x": 3.})],
    bounds={"b": [0., 2.], "a": [0., 3.]},
    starts=[{"a": 1.5, "b": .5}, {"a": 1., "b": 1.}],
    held_out=[dict(times=[.75, 1.5], values={"y": [2.75, 5.]}, initial={"y": 2.},
                   sigma={"y": .5})],
)


@pytest.fixture
def session(tmp_path):
    instance = Session(workdir=tmp_path / "out", cwd=tmp_path)
    try:
        yield instance
    finally:
        instance.close()


def test_calibration_archives_all_rows_and_replays_after_source_change(session, tmp_path):
    pytest.importorskip("scipy")
    original = tmp_path / "source.ode"
    source = b"# \xe9\r\n" + SOURCE.encode("ascii")
    original.write_bytes(source)
    result = session.estimate_parameters(**dict(REQUEST, model="source.ode"))
    json.dumps(result, allow_nan=False)
    assert result["parameters"] == {"b": .5, "a": 1.5}
    assert result["training"] == {"records": 2, "measurements": 5, "standardized_rms": 0.}
    assert result["held_out"]["measurements"] == 2
    assert result["held_out"]["standardized_rms"] == pytest.approx(np.sqrt(4.5))
    assert result["identifiability"]["parameter_order"] == ["b", "a"]
    assert result["identifiability"]["resolved_rank"] == 2
    assert result["identifiability"]["measurement_count"] == 5
    assert result["provenance"]["source_sha256"] == hashlib.sha256(source).hexdigest()
    assert len(result["provenance"]["engine_sha256"]) == 64
    study, table, script = [Path(result[key]) for key in ("study", "csv", "script")]
    assert study.parent == table.parent == script.parent == session.workdir
    record = json.loads(study.read_bytes())
    assert record["format"] == "xpplab-estimate-v1"
    assert record["source_latin1"].encode("latin-1") == source
    assert record["csv_sha256"] == hashlib.sha256(table.read_bytes()).hexdigest()
    assert record["result"]["attempts"] == result["attempts"]
    with table.open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["set"] for row in rows] == ["training"] * 5 + ["held_out"] * 2
    assert [row["state"] for row in rows] == ["x", "x", "y", "y", "x", "y", "y"]
    assert rows[-1]["weighted_d_a"] == rows[-1]["weighted_d_b"] == ""
    assert float(rows[-1]["standardized_residual"]) == -3.
    jac = np.array([[.5, .5], [1., 1.], [-2., 2.], [-2., 2.], [.25, .25]])
    np.testing.assert_array_equal(
        [[float(row["weighted_d_b"]), float(row["weighted_d_a"])] for row in rows[:5]], jac)
    covariance = np.linalg.inv(jac.T @ jac)
    scale = np.sqrt(np.diag(covariance))
    np.testing.assert_allclose(result["correlation"], covariance / np.outer(scale, scale))

    original.write_text("x'=0\ndone\n")
    moved = tmp_path / "moved"
    moved.mkdir()
    shutil.copyfile(study, moved / study.name)
    copied = shutil.copyfile(script, moved / script.name)
    portable = runpy.run_path(str(copied))
    inline = {}
    exec(result["python"], inline)
    for replay in (portable, inline):
        assert replay["comparison"] == {
            "same_provenance": True, "same_start_outcomes": True,
            "parameter_change": {"b": 0., "a": 0.}, "resolved_rank": [2, 2]}
        np.testing.assert_array_equal(replay["fit"].weighted_jacobian, jac)
        np.testing.assert_array_equal(replay["fit"].held_out[0]["y"], [2.75, 3.5])
    # Even changing only dictionary order can change Jacobian interpretation.
    study.write_text(json.dumps(record, sort_keys=True))
    with pytest.raises(ValueError, match="record has changed"):
        exec(result["python"], {})


def test_calibration_does_not_change_live_session_or_overwrite_outputs(session):
    pytest.importorskip("scipy")
    before = session.describe_model(SOURCE)
    first, second = [session.estimate_parameters(**REQUEST) for _ in range(2)]
    assert first["study"] != second["study"]
    assert Path(first["csv"]).read_bytes() == Path(second["csv"]).read_bytes()
    assert session.describe_model(SOURCE)["parameters"] == before["parameters"]


def test_scipy_is_an_optional_estimation_dependency(session, monkeypatch):
    monkeypatch.setitem(sys.modules, "scipy", None)
    with pytest.raises(ToolError, match="requires SciPy"):
        session.estimate_parameters(**REQUEST)
    assert session.describe_model(SOURCE)["parameters"] == {"a": 1, "b": 1}


@pytest.mark.parametrize("changes", [
    {"observations": [{"values": {"x": [0]}}]},
    {"observations": [{"times": [.5], "values": {"x": [1]}, "weight": 20}]},
    {"held_out": [{"times": [.5], "values": None}]},
    {"bounds": []}, {"starts": [{}, None]}, {"settings": []},
    {"perturbation": -.2}, {"model": "#include missing\n" + SOURCE},
    {"observations": [{"times": [5], "values": {"x": [1]}}]},
])
def test_bad_calls_raise_tool_errors_without_publishing_a_success(session, changes):
    pytest.importorskip("scipy")
    with pytest.raises(ToolError):
        session.estimate_parameters(**{**REQUEST, **changes})
    assert not list(session.workdir.iterdir())


def test_calibration_via_real_stdio_client(tmp_path):
    pytest.importorskip("scipy")
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(xs.__file__).resolve().parents[1]) + os.pathsep + env.get("PYTHONPATH", "")
    params = StdioServerParameters(command=sys.executable, cwd=str(tmp_path), env=env,
                                   args=["-m", "xpplab.mcp", "--workdir", str(tmp_path / "out")])

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                result = await client.call_tool("estimate_parameters", dict(REQUEST, perturbation=1.))
                assert not getattr(result, "is_error", None) and not getattr(result, "isError", None)
                out = json.loads(result.content[0].text)
                assert out["parameters"] == {"b": .5, "a": 1.5}
                assert out["identifiability"]["numerical_rank"] == 2
                assert out["identifiability"]["resolved_rank"] == 0
                assert out["correlation"] is None
                assert Path(out["script"]).is_file()
                timed = dict(REQUEST["observations"][0], sigma={"x": [.01, .01], "y": .01})
                known = dict(REQUEST, observations=[timed], known_noise=True)
                reply = await client.call_tool("estimate_parameters", known)
                assert not getattr(reply, "is_error", None) and not getattr(reply, "isError", None)
                report = json.loads(reply.content[0].text)["uncertainty"]
                assert not report["withheld"]
                np.testing.assert_allclose(report["covariance"], .00004 * np.eye(2), atol=1e-14)
                invalid = dict(timed, sigma={"x": True, "y": .01})
                for request in (dict(REQUEST, known_noise=True), dict(known, observations=[invalid]),
                                dict(known, known_noise="yes")):
                    refusal = await client.call_tool("estimate_parameters", request)
                    assert getattr(refusal, "is_error", None) or getattr(refusal, "isError", None)
                bad = dict(times=[1.], values={"x": [2.]}, sigam={"x": .1})
                refusal = await client.call_tool("estimate_parameters", dict(REQUEST, observations=[bad]))
                assert getattr(refusal, "is_error", None) or getattr(refusal, "isError", None)

    asyncio.run(asyncio.wait_for(run(), 120))

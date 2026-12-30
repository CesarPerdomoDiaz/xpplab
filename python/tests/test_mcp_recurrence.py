"""Read-only inspection, reproducible execution and both MCP transports for basin returns."""

import asyncio
import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest

import xpplab
from xpplab import _returns
from xpplab.basins import run_basins
from xpplab.mcp import Session, ToolError
from xpplab.recurrence import read_returns


MODEL = """# Two radius scales and a rotating field
r2=x*x+y*y
g=(r2-.25)*(1-r2)
x'=g*x-y
y'=g*y+x
init x=.1,y=0
@ total=64,dt=.03125,nout=1,maxstor=10000
done
"""
PROTOCOL = dict(axis="y", level=0, direction="rising", intervals=4, min_speed=.2,
                min_excursion=.1, state_tolerance={"x": .001, "y": .001}, time_tolerance=.001)


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    return run_basins(MODEL, {"x": [0., 1.], "y": [0., .125]},
                      guesses=[{"x": 0., "y": 0.}], radii=[.005, .005], dwell=1.,
                      workdir=tmp_path_factory.mktemp("source"))


@pytest.fixture
def session(original, tmp_path):
    instance = Session(cwd=original.path.parent, workdir=tmp_path / "out")
    try:
        yield instance
    finally:
        instance.close()


def test_explicit_run_resume_and_python_replay_preserve_parent_files(session, original):
    previous = original.path.read_bytes()
    first = session.basin_returns(original.path.name, "run", section=PROTOCOL, max_cells=1)
    assert first["stop"] == "budget" and not first["complete"]
    assert first["basin_sha256"] == original.record["record_sha256"]
    assert first["counts"] == {"repeatable": 1, "failed": 0, "unresolved": 0,
                               "unrun": 1, "excluded": 2}
    assert Path(first["csv"]).is_file() and Path(first["study"]).parent == session.workdir
    assert first["table"]["rows"][0][2] == "repeatable"
    assert first["table"]["rows"][0][3] == pytest.approx(2*np.pi, abs=2e-6)
    saved = Path(first["study"]).read_bytes()
    done = session.basin_returns(first["study"], "resume")
    assert done["complete"] and done["counts"]["repeatable"] == 2
    assert not done["comparison"]["same_results"]
    result = session.basin_returns(done["study"], "replay")
    assert result["comparison"]["same_results"] and result["study"] != done["study"]
    for response in (first, done, result):
        data = {}
        exec(response["python"], data)
        assert data["study"].compare(response["study"])["same_results"]
    assert Path(first["study"]).read_bytes() == saved and original.path.read_bytes() == previous


def test_inspection_is_read_only_and_snippets_pin_the_return_record(session, original, monkeypatch):
    first = session.basin_returns(original.path.name, "run", section=PROTOCOL, max_cells=1)
    second = session.basin_returns(first["study"], "resume")
    path = Path(first["study"])
    before = {p.name: p.read_bytes() for p in session.workdir.iterdir()}
    monkeypatch.setattr(_returns, "Model", lambda *a, **k: pytest.fail("unexpected engine load"))
    inspected = session.basin_returns(first["study"])
    assert "csv" not in inspected and inspected["counts"] == first["counts"]
    checked = session.basin_returns(first["study"], "compare", other=second["study"])
    assert checked["comparison"]["same_basins"] and not checked["comparison"]["same_results"]
    for item in (inspected, checked):
        data = {}
        exec(item["python"], data)
        assert data["study"].counts == first["counts"]
    assert {p.name: p.read_bytes() for p in session.workdir.iterdir()} == before
    path.write_bytes(Path(second["study"]).read_bytes())
    for item in (first, inspected, checked):
        with pytest.raises(ValueError, match="archive has changed"):
            exec(item["python"], {})


@pytest.mark.parametrize("changes", [
    {"action": "inspect"}, {"action": "run", "section": None}, {"action": "other", "section": None},
    {"section": dict(PROTOCOL, workdir=".")}, {"section": dict(PROTOCOL, min_speed=0)},
    {"section": dict(PROTOCOL, axis="z")}, {"max_cells": -1}, {"other": "another.json"},
])
def test_bad_calls_publish_no_measurements(session, original, changes):
    options = dict(action="run", section=PROTOCOL)
    options.update(changes)
    with pytest.raises(ToolError):
        session.basin_returns(original.path.name, **options)
    assert not list(session.workdir.iterdir())


def test_complete_workflow_over_stdio(original, tmp_path):
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(xpplab.__file__).resolve().parents[1]) + os.pathsep + env.get("PYTHONPATH", "")
    params = StdioServerParameters(command=sys.executable, cwd=str(tmp_path), env=env,
                                   args=["-m", "xpplab.mcp", "--workdir", str(tmp_path / "out")])

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()

                async def invoke(request, error=False):
                    response = await client.call_tool("basin_returns", request)
                    failed = bool(getattr(response, "is_error", None) or getattr(response, "isError", None))
                    assert failed == error, response
                    if not failed:
                        return json.loads(response.content[0].text)

                begin = dict(path=str(original.path), action="run", section=PROTOCOL, max_cells=1)
                first = await invoke(begin)
                assert first["stop"] == "budget" and first["counts"]["unrun"] == 1
                checked = await invoke(dict(path=first["study"]))
                assert checked["action"] == "inspect" and "csv" not in checked
                complete = await invoke(dict(path=first["study"], action="resume"))
                assert complete["counts"]["repeatable"] == 2
                report = await invoke(dict(path=complete["study"], action="replay"))
                assert report["comparison"]["same_results"] and Path(report["csv"]).is_file()
                assert read_returns(report["study"]).counts["excluded"] == 2
                await invoke(dict(begin, section=dict(PROTOCOL, intervals=True)), error=True)
                await invoke(dict(begin, section=dict(PROTOCOL, minimum=.1)), error=True)
                await invoke(dict(begin, max_cells=0), error=True)
                await invoke(dict(path=first["study"], action="resume", section=PROTOCOL), error=True)

    asyncio.run(asyncio.wait_for(run(), 120))

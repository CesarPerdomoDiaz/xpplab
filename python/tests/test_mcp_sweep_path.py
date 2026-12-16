"""MCP path studies preserve the exact replay record across SDK transports."""

import asyncio
import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest

import xpplab
from xpplab.mcp import Session, ToolError
from xpplab.sweeps import read_sweep


MODEL = "par k=0\nx'=k\n@ total=1,dt=.125\ndone\n"
REQUEST = dict(model=MODEL, parameter="k", at=[0., 1., 2.], variable="x",
               round_trip=True, continue_runs=True, max_trials=2)


@pytest.fixture
def session(tmp_path):
    instance = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        yield instance
    finally:
        instance.close()


def test_explicit_run_resume_and_python_replay(session):
    first = session.sweep_path(**REQUEST)
    assert first["stop"] == "budget" and not first["complete"]
    assert first["requested_pairs"] == 2 and first["measured_pairs"] == 0
    assert first["max_abs_return_gap"] is None
    assert first["table"]["rows"][-1] == [5, "return", 0., "unrun", None]
    assert len(Path(first["csv"]).read_text().splitlines()) == 6
    archived = Path(first["study"]).read_bytes()
    second = session.sweep_study(first["study"], "resume", max_trials=1)
    final = session.sweep_study(second["study"], "resume")
    assert final["verified"] == final["restored"] == 3 and final["complete"]
    assert final["measured_pairs"] == 2 and final["max_abs_return_gap"] == 4.
    for report in [first, second, final, session.sweep_study(final["study"], "replay")]:
        namespace = {}
        exec(report["python"], namespace)
        assert namespace["study"].compare(read_sweep(report["study"]))["same_results"]
    assert archived == Path(first["study"]).read_bytes()
    np.testing.assert_array_equal(read_sweep(final["study"]).return_gaps, [4., 3.])


def test_inspection_is_passive_and_pins_content(session, monkeypatch):
    first = session.sweep_path(**REQUEST)
    second = session.sweep_study(first["study"], "resume")
    prior = list(session.workdir.iterdir())
    monkeypatch.setattr(session, "_entry", None)
    inspected = session.sweep_study(first["study"])
    report = session.sweep_study(first["study"], "compare", other=second["study"])
    assert "csv" not in inspected and "csv" not in report
    ns = {}
    exec(report["python"], ns)
    assert ns["comparison"] == report["comparison"] and ns["comparison"]["measured_pairs"] == 2
    assert list(session.workdir.iterdir()) == prior
    Path(first["study"]).write_bytes(Path(second["study"]).read_bytes())
    for item in (first, inspected, report):
        with pytest.raises(ValueError, match="archive has changed"):
            exec(item["python"], {})


def test_compact_preview_contains_return_tail_and_failed_diagnostics(session):
    report = session.sweep_path(**dict(REQUEST, at=np.linspace(-1, 1, 25), max_trials=None,
                                       continue_runs=False))
    assert report["table"]["truncated"] and len(report["table"]["rows"]) == 30
    assert report["table"]["rows"][-1] == [49, "return", -1., "measured", -1.]
    result = session.sweep_path(**dict(REQUEST, values={"nout": 3}))
    assert result["counts"]["failed"] == 1 and result["counts"]["unrun"] == 4
    assert result["failed_trial"]["diagnostics"]["solver_time"] == 1.125
    assert result["table"]["rows"][0][-2:] == ["failed", None]
    with pytest.raises(ToolError, match="cannot be skipped"):
        session.sweep_study(result["study"], "resume")


@pytest.mark.parametrize("kw", [{"action": "compare"}, {"action": "resume", "other": "no.json"},
                                {"action": "inspect", "max_trials": 2}, {"action": "delete"}])
def test_bad_actions_rejected_before_opening(session, kw):
    with pytest.raises(ToolError):
        session.sweep_study("absent.json", **kw)


def test_full_path_over_stdio(tmp_path):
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

                async def invoke(name, request, error=False):
                    response = await client.call_tool(name, request)
                    failed = bool(getattr(response, "is_error", None) or getattr(response, "isError", None))
                    assert failed == error, response
                    if not failed:
                        return json.loads(response.content[0].text)

                first = await invoke("sweep_path", REQUEST)
                assert first["stop"] == "budget" and first["counts"]["unrun"] == 3
                checked = await invoke("sweep_study", dict(path=first["study"]))
                assert checked["action"] == "inspect" and "csv" not in checked
                complete = await invoke("sweep_study", dict(path=first["study"], action="resume"))
                assert complete["verified"] == 2 and complete["max_abs_return_gap"] == 4.
                report = await invoke("sweep_study", dict(path=complete["study"], action="replay"))
                assert report["comparison"]["same_results"] and Path(report["csv"]).is_file()
                ordered = read_sweep(report["study"])
                assert ordered.coordinates.tolist() == [0., 1., 2., 1., 0.]
                assert ordered.values.tolist() == [0., 1., 3., 4., 4.]
                await invoke("sweep_path", dict(REQUEST, at=[0., True]), error=True)
                await invoke("sweep_path", dict(REQUEST, continue_runs=1), error=True)
                await invoke("sweep_path", dict(REQUEST, max_trials=0), error=True)

    asyncio.run(asyncio.wait_for(run(), 120))

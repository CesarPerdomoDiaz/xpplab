"""MCP checkpointing uses the public calibration archive, including failed starts."""

import asyncio
import csv
import json
import math
import os
from pathlib import Path
import sys

import pytest

import xpplab
from xpplab.calibration import read_calibration
from xpplab.mcp import Session, ToolError

pytest.importorskip("scipy")

MODEL = "x'=rate\npar rate=1\n@ total=1,dt=.125\ndone\n"
REQUEST = dict(
    model=MODEL, observations=[dict(times=[.5, 1], values={"x": [.75, 1.5]}, sigma={"x": .01})],
    held_out=[dict(times=[.5, 1], values={"x": [2.75, 4]}, initial={"x": 2}, sigma={"x": .25})],
    starts=[{"rate": 1.5}, {"rate": .25}, {"rate": 2.5}], bounds={"rate": [0., 3.]},
    known_noise=True, max_starts=1,
)


@pytest.fixture
def session(tmp_path):
    instance = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        yield instance
    finally:
        instance.close()


def check_fit(report):
    """The two times contribute 1.25 / sigma². Only the last validation point is off."""
    assert report["complete"] and report["stop"] == "completed" and not report["can_resume"]
    assert report["parameters"] == {"rate": 1.5}
    assert report["identifiability"]["best_start_index"] == 0
    assert report["identifiability"]["measurement_count"] == 2
    assert report["training"] == {"records": 1, "measurements": 2, "standardized_rms": 0.}
    assert report["held_out"]["standardized_rms"] == pytest.approx(math.sqrt(2.))
    assert report["uncertainty"]["covariance"][0][0] == pytest.approx(.01**2/1.25)
    assert report["record_sha256"] == read_calibration(report["study"]).fingerprint
    assert report["source_sha256"] == report["provenance"]["source_sha256"]


def test_batches_and_pinned_python_do_not_need_the_source(session, tmp_path):
    p = tmp_path / "data.ode"
    p.write_text(MODEL)
    first = session.calibrate(**dict(REQUEST, model="data.ode"))
    parent = Path(first["study"])
    payload = parent.read_bytes()
    assert first["counts"] == {"converged": 1, "failed": 0, "unrun": 2}
    assert first["can_resume"] and not first["complete"] and first["requested_starts"] == 3
    assert not ({"csv", "parameters", "uncertainty", "identifiability"} & first.keys())
    assert first["attempts"][0]["index"] == 0 and not first["attempts_truncated"]
    p.write_text("changed model")
    second = session.calibration_study(first["study"], "resume", max_starts=1)
    assert second["restored"] == 1 and second["counts"]["unrun"] == 1
    assert second["comparison"]["same_inputs"] and not second["comparison"]["same_results"]
    final = session.calibration_study(second["study"], "resume")
    assert final["restored"] == 2
    check_fit(final)
    with Path(final["csv"]).open(encoding="utf-8", newline="") as stream:
        measured = list(csv.DictReader(stream))
    assert len(measured) == 4 and float(measured[1]["weighted_d_rate"]) == 100.
    assert measured[-1]["set"] == "held_out" and measured[-1]["weighted_d_rate"] == ""
    assert float(measured[-1]["standardized_residual"]) == -2.
    replay = session.calibration_study(final["study"], "replay")
    assert replay["restored"] == 0 and replay["comparison"]["same_results"]
    for result in (first, second, final, replay):
        namespace = {}
        exec(result["python"], namespace)
        assert namespace["study"].compare(result["study"])["same_results"]
        assert str(namespace["study"].path) != result["study"]
    assert payload == parent.read_bytes()
    with pytest.raises(ToolError, match="paused"):
        session.calibration_study(final["study"], "resume")


def test_inspect_compare_and_snippets_are_passive(session, monkeypatch):
    partial = session.calibrate(**REQUEST)
    final = session.calibration_study(partial["study"], "resume")
    Path(final["csv"]).unlink()
    files = set(session.workdir.iterdir())
    monkeypatch.setattr(xpplab.Model, "_from_source_bytes", lambda *a, **k: pytest.fail("opened model"))
    monkeypatch.setitem(sys.modules, "scipy", None)
    inspected = session.calibration_study(final["study"])
    check_fit(inspected)
    compared = session.calibration_study(partial["study"], "compare", other=final["study"])
    for report in (inspected, compared):
        assert "csv" not in report
        namespace = {}
        exec(report["python"], namespace)
    assert namespace["comparison"] == compared["comparison"]
    assert compared["comparison"]["stop"] == ["budget", "completed"]
    assert compared["comparison"]["same_validation_residuals"] is None
    assert compared["comparison"]["validation_standardized_rms"] == [None, pytest.approx(math.sqrt(2.))]
    assert set(session.workdir.iterdir()) == files
    Path(final["study"]).write_bytes(Path(partial["study"]).read_bytes())
    for item in (inspected, compared):
        with pytest.raises(ValueError, match="archive has changed"):
            exec(item["python"], {})


def test_failed_starts_and_nonpublishable_validation(session):
    options = dict(model="x'=a\npar a=1\n@ total=1,dt=.125,bound=3\ndone\n",
                   observations=[dict(times=[1], values={"x": [1.]})], bounds={"a": [0, 10]})
    with pytest.warns(RuntimeWarning, match="bounds"):
        paused = session.calibrate(**options, starts=[{"a": 9}, {"a": 1}], max_starts=1)
        failed = session.calibrate(**options, starts=[{"a": 9}])
        held = session.calibrate(**options, starts=[{"a": 1}], held_out=[
            dict(times=[1], values={"x": [3.5]}, initial={"x": 2.5})])
    assert paused["failed_start_indices"] == [0] and paused["counts"]["unrun"] == 1
    done = session.calibration_study(paused["study"], "resume")
    assert done["identifiability"]["best_start_index"] == 1 and done["counts"]["failed"] == 1
    assert held["counts"]["converged"] == 1
    for report, stage in [(failed, "selection"), (held, "assessment")]:
        assert report["stop"] == "failed" and report["failure"]["stage"] == stage
        assert not report["complete"] and not report["can_resume"]
        assert "parameters" not in report and "csv" not in report
        assert session.calibration_study(report["study"])["failure"] == report["failure"]


def test_preview_preserves_indices_and_full_archive(session):
    report = session.calibrate(**dict(REQUEST, starts=[{"rate": 1.5}]*32, max_starts=None))
    check_fit(report)
    assert report["attempts_truncated"] and len(report["attempts"]) == 30
    assert report["attempts"][14]["index"] == 14 and report["attempts"][15]["index"] == 17
    assert len(read_calibration(report["study"]).record["attempts"]) == 32


@pytest.mark.parametrize("changes", [dict(max_starts=0), dict(max_starts=True), dict(known_noise=1),
                                     dict(starts={}), dict(observations=[{"unknown": 1}])])
def test_bad_calls_do_not_create_studies(session, changes):
    with pytest.raises(ToolError):
        session.calibrate(**{**REQUEST, **changes})
    assert not list(session.workdir.iterdir())


@pytest.mark.parametrize("changes", [dict(max_starts=1), dict(action="replay", max_starts=2),
                                     dict(action="compare"), dict(action="resume", other="a.json")])
def test_action_controls_checked_before_read(session, changes):
    with pytest.raises(ToolError, match="resume|comparing"):
        session.calibration_study("missing.json", **changes)


def test_real_stdio_checkpoint_inspect_resume_and_replay(tmp_path):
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

                listing = {t.name: t.description for t in (await client.list_tools()).tools}
                assert "checkpoint" in listing["calibrate"] and "calibrate" in listing["estimate_parameters"]
                first = await invoke("calibrate", REQUEST)
                assert first["stop"] == "budget" and first["counts"]["unrun"] == 2
                details = await invoke("calibration_study", dict(path=first["study"]))
                assert details["action"] == "inspect" and details["attempts"] == first["attempts"]
                done = await invoke("calibration_study", dict(path=first["study"], action="resume"))
                check_fit(done)
                assert done["restored"] == 1 and Path(done["csv"]).is_file()
                replay = await invoke("calibration_study", dict(path=done["study"], action="replay"))
                assert replay["comparison"]["same_results"] and replay["study"] != done["study"]
                compared = await invoke("calibration_study", dict(path=done["study"], action="compare",
                                                                   other=replay["study"]))
                assert compared["comparison"]["same_results"] and "csv" not in compared
                assert compared["comparison"]["same_validation_residuals"] is True
                assert compared["comparison"]["validation_standardized_rms"] == pytest.approx([math.sqrt(2.)]*2)
                for changes in (dict(max_starts=0), dict(max_starts=True), dict(known_noise=1),
                                dict(starts=[{"rate": True}]), dict(f_scale=True),
                                dict(observations=[dict(times=[True], values={"x": [1.]})])):
                    await invoke("calibrate", {**REQUEST, **changes}, error=True)
                await invoke("calibration_study", dict(path=first["study"], max_starts=1), error=True)
                await invoke("calibration_study", dict(path=done["study"], action="resume"), error=True)

    asyncio.run(asyncio.wait_for(run(), 120))

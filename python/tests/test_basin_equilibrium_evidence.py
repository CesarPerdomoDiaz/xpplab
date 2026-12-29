"""Keep API 33 stability checks with the exact Newton attempt and stage."""

import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest

import xpplab
from xpplab import recover
from xpplab.basins import equilibrium_basins, read_basins, run_basins
from xpplab.mcp import Session
from xpplab.studies import _save_grid


QUAD = "x'=x-x^3\ny'=1.5*(y-y^3)\n@ total=8,dt=.0625,nout=2,meth=rungekutta\ndone\n"
AXIS = [-1.25, -.25, 0., .25, 1.25]
REQUEST = dict(model=QUAD, axes={"y": AXIS, "x": AXIS}, radii={"x": .03, "y": .03},
               dwell=1, starts=64, seed=17, max_stages=1)


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    return run_basins(**REQUEST, workdir=tmp_path_factory.mktemp("multistable"))


def counts(resolved, unresolved=0, unavailable=0):
    return dict(resolved=resolved, unresolved=unresolved, unavailable=unavailable)


def check_spectrum(state, check):
    # The model declares x then y. Saved states and checked points
    # both follow plot order y then x, even after sorting JSON keys.
    y, x = check["point"]
    np.testing.assert_allclose(state, [y, x], rtol=0, atol=1e-8)
    np.testing.assert_allclose([y, x], np.rint([y, x]), rtol=0, atol=1e-8)
    values = np.sort([1.5*(1-3*y*y), 1-3*x*x])
    np.testing.assert_allclose(sorted(z[0] for z in check["eigenvalues"]), values, atol=1e-8)
    assert check["margin"] > check["neutral_band"]
    assert check["unstable_count"] == sum(values > 0) and check["stable_count"] == sum(values < 0)
    assert check["raw_residual_inf"] < 1e-10 and len(check["raw_eigenvalues"]) == 2


def test_four_sinks_and_invariant_axes_survive_resume_and_replay(observed, tmp_path, capsys):
    assert observed.equilibrium_evidence == dict(search=counts(64), stages=counts(4))
    moved = tmp_path / "basins-quadrants.json"
    moved.write_text(json.dumps(observed.record, sort_keys=True))
    saved = moved.read_bytes()
    resumed = read_basins(moved).resume()
    assert resumed.complete and resumed.equilibrium_evidence == dict(search=counts(64), stages=counts(12))
    assert resumed.record["search"] == observed.record["search"]
    for row in resumed.record["search"]:
        check_spectrum(row["state"], row["evidence"])
    for stage in resumed.record["stages"]:
        for target in stage["targets"]:
            check_spectrum(target["state"], target["evidence"])
    labels = {row["label"]: tuple(np.rint(row["state"])) for row in resumed.record["search"]
              if row["status"] == "sink"}
    assert len(labels) == 4 and resumed.counts["consistent"] == 16
    for j, x in enumerate(AXIS):
        for i, y in enumerate(AXIS):
            if x*y:
                assert labels[resumed.labels[j, i]] == (np.sign(y), np.sign(x))
            else:
                assert resumed.status[j, i] == "unresolved"
    report = resumed.compare(resumed.replay())
    assert report["same_results"] and report["same_search"] and report["changed_labels"] == 0
    assert recover.main([str(resumed.path)]) == 0
    assert json.loads(capsys.readouterr().out)["equilibrium_evidence"] == resumed.equilibrium_evidence
    assert moved.read_bytes() == saved


@pytest.mark.parametrize("flow,tol", [("x'=-x+1e10*y", 1e-6), ("x'=-1e-11*x", 1e-12)])
def test_weak_or_ill_conditioned_candidate_cannot_be_a_target(tmp_path, flow, tol):
    path = tmp_path / "uncertain.ode"
    path.write_text(flow+"\ny'=-y\n@ total=2,dt=.125\ndone\n")
    settings = dict(axes={"x": [-.01, 0., .01], "y": [-1e-12, 0., 1e-12]},
                    radii=[.03, .03], dwell=1, guesses=[{"x": 0., "y": 0.}], stability_tol=tol)
    with pytest.raises(ValueError, match="Native stability unresolved"):
        equilibrium_basins(path, **settings)
    study = run_basins(path, **settings, workdir=tmp_path)
    assert study.stop == "no_targets" and not study.complete
    assert study.counts["no_targets"] == 9 and not study.record["stages"]
    assert study.equilibrium_evidence == dict(search=counts(0, 1), stages=counts(0))
    row, = study.record["search"]
    assert row["status"] == "unresolved" and row["label"] is None
    assert "near_neutral" in row["evidence"]["issues"] and "ill_conditioned" in row["message"]
    assert row["evidence"]["unstable_count"] is None
    assert study.compare(study.replay())["same_results"]


def test_unresolved_spectral_type_can_still_verify_stability(tmp_path):
    study = run_basins("x'=-x\ny'=-y\n@ total=2,dt=.125\ndone\n", {"x": [0., .01], "y": [0., .01]},
                       guesses=[{"x": 0, "y": 0}], radii=[.03, .03], dwell=1, workdir=tmp_path)
    check = study.record["search"][0]["evidence"]
    assert check["issues"] == ["clustered_spectrum"] and check["stable_count"] == 2
    assert study.counts["consistent"] == 4
    assert all(s["targets"][0]["evidence"] == check for s in study.record["stages"])


def test_legacy_and_mixed_records_keep_coverage_explicit(observed, tmp_path):
    record = deepcopy(observed.record)
    del record["equilibrium_evidence"]
    for row in record["search"]:
        del row["evidence"]
    stage = record["stages"][0]
    del stage["equilibrium_evidence"], stage["dwell_evidence"]
    for target in stage["targets"]:
        del target["evidence"]
    for cell in stage["cells"]:
        del cell["dwell"]
    older = tmp_path / "legacy.json"
    _save_grid(older, record)
    original = older.read_bytes()
    prior = read_basins(older)
    assert prior.equilibrium_evidence == dict(search=counts(0, 0, 64), stages=counts(0, 0, 4))
    assert prior.compare(observed)["same_results"]
    mixed = prior.resume()
    assert mixed.equilibrium_evidence == dict(search=counts(0, 0, 64), stages=counts(8, 0, 4))
    replay = mixed.replay()
    comparison = mixed.compare(replay)
    assert comparison["same_search"] and comparison["same_results"]
    assert comparison["equilibrium_evidence"] == [mixed.equilibrium_evidence, replay.equilibrium_evidence]
    assert replay.equilibrium_evidence == dict(search=counts(64), stages=counts(12))
    assert older.read_bytes() == original


def test_invalid_or_contradictory_evidence_is_rejected_without_running_a_model(observed, tmp_path, monkeypatch):
    monkeypatch.setattr(xpplab.Model, "__init__", lambda *a, **k: pytest.fail("opened model"))
    path = tmp_path / "edited.json"
    seed = deepcopy(observed.record)
    sink = next(i for i, row in enumerate(seed["search"]) if row["status"] == "sink")
    for key, value in [("flags", 16), ("raw_flags", True), ("unstable_count", 1), ("stable_count", 1),
                       ("issues", ["near_neutral"]), ("raw_eigenvalues", [[0, 0], [1, 0]]),
                       ("eigenvalues", None), ("margin", 0), ("neutral_band", 1e-12),
                       ("drift", .1), ("scaled_residual", -1.), ("point", [0., 0.]),
                       ("raw_scaled_correction", 1), ("rcond", 0.)]:
        for where in ("search", "stage"):
            record = deepcopy(seed)
            row = record["search"][sink] if where == "search" else record["stages"][0]["targets"][0]
            row["evidence"][key] = value
            _save_grid(path, record)
            with pytest.raises(ValueError):
                read_basins(path)
    for index in ("search", "stage"):
        record = deepcopy(seed)
        section = record if index == "search" else record["stages"][0]
        del section["equilibrium_evidence"]
        _save_grid(path, record)
        with pytest.raises(ValueError, match="coverage"):
            read_basins(path)
    record = deepcopy(seed)
    record["stages"][0]["targets"][0]["status"] = "unresolved"
    _save_grid(path, record)
    with pytest.raises(ValueError, match="accepted sink"):
        read_basins(path)
    # A structurally possible different check is still a changed result.
    for index in ("search", "stage"):
        record = deepcopy(seed)
        row = record["search"][sink] if index == "search" else record["stages"][0]["targets"][0]
        row["evidence"]["repeat_difference"] *= .5
        _save_grid(path, record)
        assert not observed.compare(path)["same_results"]


def test_evidence_support_and_runtime_identity_are_separate(observed, tmp_path):
    record = deepcopy(observed.record)
    path = tmp_path / "other.json"
    record["settings"]["api"] += 1
    _save_grid(path, record)
    newer = read_basins(path)
    assert newer.equilibrium_evidence == observed.equilibrium_evidence
    assert not observed.compare(newer)["same_software"]
    with pytest.raises(ValueError, match="same engine"):
        newer.resume()
    replayed = newer.replay()
    assert newer.compare(replayed)["same_results"]
    record["settings"]["api"] = 32
    _save_grid(path, record)
    with pytest.raises(ValueError, match="Unsupported basin equilibrium"):
        read_basins(path)


def test_native_monte_carlo_finds_nine_checked_roots_and_keeps_raw_values(tmp_path):
    session = Session(cwd=tmp_path, workdir=tmp_path)
    try:
        result = session.find_equilibria(QUAD, guesses=200, box={"x": [-1.25, 1.25], "y": [-1.25, 1.25]},
                                         seed=17)
        rows = result["equilibria"]
        assert result["roots_found"] == 9
        assert sum(r["stable"] for r in rows) == 4
        assert sum(r["kind"] == "saddle" for r in rows) == 4
        assert sum(r["kind"] == "unstable node" for r in rows) == 1
        assert any(row["evidence"]["drift"] > 0 for row in rows)
        namespace = {}
        exec(result["python"], namespace)
        try:
            assert len(namespace["result"]) == len(rows)
            for saved, root in zip(rows, namespace["result"]):
                assert saved["values"] == root.values
                check = saved["evidence"]
                assert check["margin"] > check["neutral_band"]
                assert check["point"] == list(root.evidence.point)
                assert check["raw_eigenvalues"] == [[z.real, z.imag] for z in root.eigenvalues]
                assert check["eigenvalues"] == [[z.real, z.imag] for z in root.evidence.eigenvalues]
        finally:
            namespace["m"].close()
    finally:
        session.close()


def test_real_stdio_saves_evidence_and_explains_inconclusive_search(tmp_path):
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

                first = await invoke("equilibrium_basins", REQUEST)
                assert first["equilibrium_evidence"] == dict(search=counts(64), stages=counts(4))
                assert len(first["targets"]) == 4 and not first["inconclusive_candidates"]
                for row in first["targets"]:
                    check_spectrum(row["state"], row["evidence"])
                resumed = await invoke("basin_study", dict(path=first["study"], action="resume"))
                assert resumed["equilibrium_evidence"]["stages"] == counts(12)
                inspected = await invoke("basin_study", dict(path=resumed["study"]))
                assert inspected["targets"] == first["targets"] and "csv" not in inspected
                replay = await invoke("basin_study", dict(path=resumed["study"], action="replay"))
                assert replay["comparison"]["same_results"]
                assert replay["comparison"]["equilibrium_evidence"] == [inspected["equilibrium_evidence"]]*2
                weak = "x'=-1e-11*x\ny'=-y\n@ total=2,dt=.125\ndone\n"
                live = await invoke("equilibria", dict(model=weak))
                result = await invoke("equilibrium_basins", dict(
                    model=weak, axes={"x": [0., .01], "y": [0., .01]}, radii={"x": .03, "y": .03},
                    dwell=1, guesses=[{"x": 0., "y": 0.}]*10, stability_tol=1e-12))
                assert result["stop"] == "no_targets" and result["inconclusive_truncated"]
                assert result["search_counts"]["unresolved"] == 10
                assert len(result["inconclusive_candidates"]) == 8
                candidate = result["inconclusive_candidates"][0]
                assert candidate["evidence"] == live["equilibria"][0]["evidence"]
                assert "near_neutral" in candidate["message"]
                read = await invoke("basin_study", dict(path=result["study"]))
                assert read["inconclusive_candidates"] == result["inconclusive_candidates"]

    asyncio.run(asyncio.wait_for(run(), 120))

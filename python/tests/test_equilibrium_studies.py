"""Replay C searches from their complete measured outcomes, including inconclusive ones."""

import asyncio
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest

import xpplab
from xpplab import recover
from xpplab.equilibria import read_equilibria
from xpplab.mcp import Session, ToolError
from xpplab.studies import _save_grid


QUAD = "x'=x-x^3\ny'=1.5*(y-y^3)\ndone\n"
SEARCH = dict(model=QUAD, guesses=200, box={"y": [-1.5, 1.5], "x": [-1.5, 1.5]}, seed=17)
NARROW = dict(model="x'=(x-.0000005)^2-.00000000000225\ninit x=0\ndone\n",
              guesses=[{"x": -1e-6}, {"x": 2e-6}, {"x": 2e-6}])


@pytest.fixture
def session(tmp_path):
    instance = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        yield instance
    finally:
        instance.close()


def test_monte_carlo_four_attractors_without_unavailable_claims(session, tmp_path):
    source = tmp_path / "two wells.ode"
    original = b"# \xe9\r\n" + QUAD.replace("\n", "\r\n").encode("ascii")
    source.write_bytes(original)
    first = session.find_equilibria(**dict(SEARCH, model=source.name))
    assert source.read_bytes() == original
    assert first["source_sha256"] == sha256(original).hexdigest()
    assert first["replay_issue"] is None
    data = read_equilibria(first["study"])
    assert data.fingerprint == first["record_sha256"]
    assert data.record["coverage"] == first["coverage"] == "distinct_roots_only"
    assert data.record["attempts"] is None
    assert data.counts == dict(requested_starts=200, recorded_attempts=None, failed=None,
                               grouped=None, roots=9, stable=4, unstable=5, unresolved=0)
    csv = Path(first["csv"]).read_bytes()
    assert sha256(csv).hexdigest() == data.record["csv_sha256"]
    assert csv.startswith(b"X,Y,unstable,re1,im1,re2,im2\n")
    regenerated = tmp_path / "copy.csv"
    data.roots.to_csv(regenerated)
    assert regenerated.read_bytes() == csv
    assert [r["evidence"] for r in data.record["roots"]] == [
        e["evidence"] for e in first["equilibria"]]
    coords = set()
    for eq, row in zip(data.roots, data.record["roots"]):
        q = eq.evidence
        x, y = q.point
        rounded = tuple(np.rint(q.point))
        coords.add(rounded)
        np.testing.assert_allclose(q.point, rounded, atol=1e-8)
        analytic = sorted([1 - 3*x*x, 1.5*(1 - 3*y*y)])
        np.testing.assert_allclose(sorted(z.real for z in q.eigenvalues), analytic, atol=1e-8)
        assert q.unstable_count == sum(z > 0 for z in analytic)
        assert q.raw_residual_inf == row["residual_inf_at_t0"]
        assert q.margin > q.neutral_band
    assert coords == {(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)}
    # Moving only the study, even with sorted JSON keys, preserves every
    # input, the raw XPPAUT table and the independent stability measurements.
    moved = tmp_path / "study.json"
    moved.write_text(json.dumps(data.record, sort_keys=True))
    saved = moved.read_bytes()
    source.write_text("x'=1\ndone\n")
    Path(first["csv"]).unlink()
    replayed = read_equilibria(moved).replay()
    assert replayed.path not in (moved, data.path) and moved.read_bytes() == saved
    assert replayed.csv.read_bytes() == csv
    assert data.compare(replayed)["same_inputs"] and data.compare(replayed.path)["same_results"]
    assert data.compare(replayed)["changed_software"] == []
    assert data.compare(replayed)["first_result_difference"] is None
    assert source.read_text() == "x'=1\ndone\n"


def test_named_attempts_keep_failures_adjacent_roots_and_grouping(session):
    live = session.equilibria(**NARROW)
    study = read_equilibria(live["study"])
    assert study.record["coverage"] == live["coverage"] == "all_attempts"
    assert study.counts == dict(requested_starts=4, recorded_attempts=4, failed=1,
                                grouped=1, roots=2, stable=1, unstable=1, unresolved=0)
    assert study.record["request"]["guesses"] == [None] + [list(map(list, g.items())) for g in NARROW["guesses"]]
    rows = study.record["attempts"]
    assert [r["status"] for r in rows] == ["failed", "found", "found", "grouped"]
    assert rows[0]["code"] == live["failed"][0]["code"] < 0
    assert rows[3]["index"] == 1
    assert rows[3]["candidate"]["evidence"] == live["attempts"][3]["grouped"]["evidence"]
    assert [e["X"] for e in study.roots] == pytest.approx([-1e-6, 2e-6])
    saved = study.path.read_bytes()
    repeated = session.equilibrium_study(live["study"], "replay")
    assert repeated["comparison"]["same_results"] and repeated["comparison"]["same_inputs"]
    assert "csv" not in repeated and study.path.read_bytes() == saved
    scope = {}
    exec(repeated["python"], scope)
    assert scope["comparison"]["same_results"] and scope["study"].record["attempts"] == rows


@pytest.mark.parametrize("flow, stable, issue", [
    ("x'=-x+1e10*y\ny'=-y", None, "ill_conditioned"),
    ("x'=-x^3", None, "ill_conditioned"),
    ("x'=sin(t)-x", None, "unsupported_model"),
    ("x'=sqrt(x)-x", None, "numeric_failure"),
    ("x'=-1e-11*x", None, "near_neutral"),
    ("x'=-x\ny'=-y", True, "clustered_spectrum"),
    ("x(t+1)=-x\n@ meth=discrete", None, "near_neutral"),
    ("x(t+1)=.5*x+1\n@ meth=discrete", True, None),
    ("x(t+1)=2*x+1\n@ meth=discrete", False, None),
])
def test_unresolved_and_map_classifications_persist(session, flow, stable, issue):
    output = session.equilibria(flow + "\ndone\n")
    study = read_equilibria(output["study"])
    root, = study.roots
    assert root.stable is stable
    assert list(root.evidence.issues) == output["equilibria"][0]["evidence"]["issues"]
    if issue is None:
        assert not root.evidence.issues
    else:
        assert issue in root.evidence.issues
    assert study.counts["unresolved"] == (stable is None)
    if root.discrete and stable is not None:
        assert root["X"] == pytest.approx(2 if stable else -1)
        assert root.evidence.margin == pytest.approx(.5 if stable else 1)
    assert study.compare(study.replay())["same_results"]


def test_retains_untruncated_spectrum_and_explicit_input_order(session):
    model = "par z=2,a=1\n" + "".join(f"x{i}'=-{i}*x{i}\n" for i in range(1, 11)) + "done\n"
    live = session.equilibria(model, values={"z": 1.5, "a": 3.5}, guesses=[{"x9": 1, "x1": 0}])
    assert len(live["equilibria"][0]["eigenvalues"]) == 8
    study = read_equilibria(live["study"])
    assert len(study.roots[0].eigenvalues) == len(study.roots[0].evidence.eigenvalues) == 10
    assert study.record["request"]["override_order"] == ["z", "a"]
    assert study.record["request"]["guesses"][-1] == [["x9", 1.], ["x1", 0.]]
    assert study.compare(study.replay())["same_results"]


@pytest.mark.parametrize("method, options", [
    ("equilibria", dict(guesses=[{"x": .1}, {"x": .5}])),
    ("find_equilibria", dict(guesses=20, seed=17, box={"x": [0., 1.]})),
])
def test_candidates_are_not_certified_roots_past_harvest_fold(session, capsys, method, options):
    # f(x) = 1/4 - h - (x - 1/2)^2 is strictly negative. XPPAUT can still
    # accept points close to the maximum at its default Newton tolerance.
    h = .25000001
    model = "par h=.1\nx'=x*(1-x)-h\ninit x=.9\ndone\n"
    live = getattr(session, method)(model, values={"h": h}, **options)
    study = read_equilibria(live["study"])
    n = len(study.roots)
    assert 0 < n == len(live["equilibria"]) == study.counts["roots"] == study.counts["unresolved"]
    assert study.counts["stable"] == study.counts["unstable"] == 0
    assert f"unresolved for {n} of {n}" in study.candidate_note
    assert "even when no real equilibrium exists" in study.candidate_note
    if method == "find_equilibria":
        assert live["roots_found"] == n and study.counts["recorded_attempts"] is None
        assert "merge tolerance" in study.candidate_note
    else:
        assert study.counts["recorded_attempts"] == 3 and "grouping attempts" in study.candidate_note
    for root in study.roots:
        assert root.stable is None and root.evidence.raw_residual_inf >= h-.25
        assert {"large_residual", "large_correction"}.intersection(root.evidence.issues)
    inspected = session.equilibrium_study(live["study"])
    assert inspected["candidate_note"] == live["candidate_note"] == study.candidate_note
    assert all(row["stable"] is None and row["scaled_correction"] is not None
               for row in inspected["roots"])
    assert recover.main([live["study"]]) == 0
    assert json.loads(capsys.readouterr().out)["candidate_note"] == study.candidate_note
    replayed = session.equilibrium_study(live["study"], "replay")
    assert replayed["comparison"]["same_results"] and replayed["candidate_note"] == study.candidate_note


def test_empty_search_distinguishes_failed_newton_from_no_returned_root(session):
    source = "x'=1\ndone\n"
    named = read_equilibria(session.equilibria(source)["study"])
    random = read_equilibria(session.find_equilibria(source, guesses=4, seed=7)["study"])
    assert named.counts["failed"] == 1 and random.counts["failed"] is None
    assert named.counts["roots"] == random.counts["roots"] == 0
    assert "cannot rule out" in named.candidate_note == random.candidate_note
    delta = named.compare(random)
    assert delta["same_source"] and not delta["same_inputs"] and not delta["same_results"]
    assert named.replay().counts == named.counts and random.replay().counts == random.counts


def test_inspection_compare_are_passive_checksum_pinned_and_leave_files_untouched(
        session, monkeypatch, capsys):
    from xpplab import _equilibria
    first = session.equilibria(**NARROW)
    second = session.find_equilibria(**SEARCH)
    before = {p: p.read_bytes() for p in session.workdir.rglob("*") if p.is_file()}

    def refuse(*args, **kwargs):
        pytest.fail("Passive equilibrium inspection must not parse, load or execute archived source")

    monkeypatch.setattr(_equilibria, "replay_issue", refuse)
    monkeypatch.setattr(Session, "_entry", refuse)
    monkeypatch.setattr(xpplab.Model, "__init__", refuse)
    result = session.equilibrium_study(first["study"])
    compare = session.equilibrium_study(first["study"], "compare", other=second["study"])
    assert "csv" not in result and "csv" not in compare
    assert result["counts"]["failed"] == 1
    assert result["attempts"][0]["code"] == first["failed"][0]["code"]
    assert result["attempts"][3] == {"status": "grouped", "index": 1}
    assert result["roots"][0]["values"] == first["equilibria"][0]["values"]
    assert compare["comparison"]["coverage"] == ["all_attempts", "distinct_roots_only"]
    namespace = {}
    exec(compare["python"], namespace)
    assert namespace["comparison"] == compare["comparison"]
    assert namespace["study"].roots[0].stable
    assert recover.main([str(session.workdir)]) == 0
    reports = json.loads(capsys.readouterr().out)["records"]
    assert {r["coverage"] for r in reports} == {"all_attempts", "distinct_roots_only"}
    assert {r["stored"]["unit"]: r["stored"]["completed"] for r in reports} == {"root": 9, "start": 4}
    assert all(r["actions"] == {"resume": "terminal", "replay": "candidate"} for r in reports)
    assert {p: p.read_bytes() for p in session.workdir.rglob("*") if p.is_file()} == before
    Path(first["study"]).write_bytes(Path(second["study"]).read_bytes())
    with pytest.raises(ValueError, match="changed"):
        exec(result["python"], {})
    with pytest.raises(ValueError, match="changed"):
        namespace["study"].replay()


def test_completed_study_cli_replays_only_on_explicit_trust(session, capsys):
    result = session.find_equilibria(**SEARCH)
    parent = Path(result["study"])
    before = parent.read_bytes()
    assert recover.main(["--resume", str(parent), "--trust-model"]) == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "terminal"
    assert recover.main(["--replay", str(parent)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "usage"
    assert recover.main(["--replay", str(parent), "--trust-model", "--expect", result["record_sha256"]]) == 0
    run = json.loads(capsys.readouterr().out)
    assert run["comparison"]["same_results"] and run["result"]["counts"]["stable"] == 4
    assert Path(run["result"]["path"]).parent == Path(run["output"]) != parent.parent
    assert parent.read_bytes() == before
    with pytest.raises(ToolError, match="no checkpoint"):
        session.equilibrium_study(str(parent), action="resume")


def test_external_input_is_inspectable_but_refused_even_after_relabel(session, tmp_path, capsys):
    (tmp_path / "part.inc").write_text("par a=2\n")
    model = tmp_path / "external.ode"
    model.write_text("#include part.inc\nx'=-a*x\ndone\n")
    result = session.equilibria(model.name)
    assert result["replay_issue"] and session.equilibrium_study(result["study"])["counts"]["stable"] == 1
    assert recover.main(["--replay", result["study"], "--trust-model"]) == 3
    assert json.loads(capsys.readouterr().out)["reason"] == "unsupported_model"
    renamed = tmp_path / "renamed.json"
    edited = dict(read_equilibria(result["study"]).record, replay_issue=None)
    _save_grid(renamed, edited)
    with pytest.raises(ValueError, match="Cannot replay"):
        read_equilibria(renamed).replay()


@pytest.mark.parametrize("change", ["coverage", "model", "flags", "spectrum", "offset", "label", "group"])
def test_resigned_contradictions_are_refused(session, tmp_path, change):
    data = read_equilibria(session.equilibria(**NARROW)["study"])
    record = deepcopy(data.record)
    first = record["roots"][0]
    if change == "coverage":
        record["coverage"] = "distinct_roots_only"
    elif change == "model":
        record["source_latin1"] += "\n"
    elif change == "flags":
        first["evidence"]["flags"] ^= 1
    elif change == "spectrum":
        first["eigenvalues"][0][0] += 1
    elif change == "offset":
        first["evidence"]["point"][0] += 1
    elif change == "label":
        first["stable"] = not first["stable"]
    elif change == "group":
        record["attempts"][3]["index"] = 0
    path = tmp_path / "changed.json"
    _save_grid(path, record)
    with pytest.raises(ValueError):
        read_equilibria(path)


@pytest.mark.parametrize("change", ["failure", "checked", "grouped", "csv"])
def test_replay_checks_all_evidence_even_when_kinds_and_counts_agree(session, tmp_path, change):
    result = session.find_equilibria(**SEARCH) if change == "csv" else session.equilibria(**NARROW)
    original = read_equilibria(result["study"])
    record = deepcopy(original.record)
    if change == "failure":
        record["attempts"][0]["message"] += " altered"
    elif change == "csv":
        record["csv_sha256"] = "0"*64
    else:
        row = record["roots"][0] if change == "checked" else record["attempts"][3]["candidate"]
        row["evidence"]["repeat_difference"] += 1e-14
    path = tmp_path / "changed.json"
    _save_grid(path, record)
    altered = read_equilibria(path)
    assert original.counts == altered.counts and original.compare(altered)["same_inputs"]
    expected = {"failure": "attempts[0].message", "checked": "roots[0].evidence.repeat_difference",
                "grouped": "attempts[3].candidate.evidence.repeat_difference", "csv": "csv_sha256"}
    assert not original.compare(altered)["same_results"]
    assert original.compare(altered)["first_result_difference"] == expected[change]
    with pytest.raises(ValueError, match="replay differs"):
        altered.replay()
    assert read_equilibria(path).fingerprint == altered.fingerprint


def test_separate_check_software_and_pinned_snapshot(session, tmp_path):
    result = session.equilibria("lecar.ode")
    saved = read_equilibria(result["study"])
    root, = saved.roots
    assert root.evidence.drift > 0
    assert root.evidence.residual_inf < root.evidence.raw_residual_inf
    assert list(root.evidence.point) != list(root.values.values())
    modified = deepcopy(saved.record)
    path = tmp_path / "next.json"
    modified["settings"]["api"] += 1
    _save_grid(path, modified)
    newer = read_equilibria(path)
    assert saved.compare(newer)["changed_software"] == ["api"]
    assert newer.compare(newer.replay())["same_results"]
    other = read_equilibria(session.equilibria("lecar.ode", parameter_set="hopf")["study"])
    assert not saved.compare(other)["same_inputs"]
    assert other.compare(other.replay())["same_results"]
    mutable, = saved.roots
    mutable.values["V"] = -42.0
    assert saved.roots[0]["V"] == root["V"]
    saved.record["roots"][0]["state"][0] = -42.0
    with pytest.raises(ValueError, match="changed in memory"):
        saved.replay()


@pytest.mark.parametrize("flow, field, value", [
    ("x'=-x^3", "rcond", .5),
    ("x'=-1e-11*x", "margin", .5),
    ("x'=-x+1e10*y\ny'=-y", "separation", .5),
    ("x'=sin(t)-x", "eigenvalues", [[-1., 0.]]),
])
def test_unresolved_evidence_still_needs_consistent_measurements(session, tmp_path, flow, field, value):
    study = read_equilibria(session.equilibria(flow + "\ndone\n")["study"])
    edited = deepcopy(study.record)
    ev = edited["roots"][0]["evidence"]
    ev[field] = value
    if "raw_"+field in ev and field != "eigenvalues":
        ev["raw_"+field] = value
    path = tmp_path / "inconsistent.json"
    _save_grid(path, edited)
    with pytest.raises(ValueError):
        read_equilibria(path)


def test_limits_mcp_summary_only_and_keeps_archived_measurements(session):
    source = "".join(f"x{i}'=-{i}*x{i}\n" for i in range(1, 18)) + "done\n"
    result = session.equilibria(source, guesses=[{"x1": 0.}]*31)
    summary = session.equilibrium_study(result["study"])
    assert summary["variables_truncated"] and len(summary["roots"][0]["values"]) == 16
    assert summary["attempts_truncated"] and len(summary["attempts"]) == 30
    study = read_equilibria(result["study"])
    assert len(study.roots[0].values) == 17 and len(study.record["attempts"]) == 32
    assert len(study.record["attempts"][-1]["candidate"]["eigenvalues"]) == 17


def test_rejects_ambiguous_overrides_and_never_replaces_existing_study(session, monkeypatch):
    from xpplab import _equilibria
    for invoke in (session.equilibria, session.find_equilibria):
        with pytest.raises(ToolError, match="distinct"):
            invoke(QUAD, values={"X": .2, "x": .3})
    token = _equilibria.uuid4()
    monkeypatch.setattr(_equilibria, "uuid4", lambda: token)
    path = Path(session.equilibria(QUAD)["study"])
    previous = path.read_bytes()
    with pytest.raises(FileExistsError):
        session.equilibria(**NARROW)
    assert path.read_bytes() == previous


def test_stdio_distinguishes_named_and_monte_carlo_evidence(tmp_path):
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

                for name, request, coverage in [("equilibria", NARROW, "all_attempts"),
                                                ("find_equilibria", SEARCH, "distinct_roots_only")]:
                    live = await invoke(name, request)
                    original = read_equilibria(live["study"])
                    seen = await invoke("equilibrium_study", dict(path=live["study"]))
                    assert seen["coverage"] == coverage and seen["counts"] == original.counts
                    assert seen["record_sha256"] == live["record_sha256"]
                    assert seen["candidate_note"] == live["candidate_note"] == original.candidate_note
                    assert "csv" not in seen and seen["software"]["api"] >= 33
                    assert (seen["attempts"] is None) == (coverage == "distinct_roots_only")
                    new = await invoke("equilibrium_study", dict(path=live["study"], action="replay"))
                    assert new["comparison"]["same_results"] and ("csv" in new) == ("csv" in live)
                    check = await invoke("equilibrium_study", dict(path=live["study"], action="compare",
                                                                    other=new["study"]))
                    assert check["comparison"] == new["comparison"]
                    await invoke("equilibrium_study", dict(path=live["study"], action="resume"), error=True)

    asyncio.run(asyncio.wait_for(run(), 120))

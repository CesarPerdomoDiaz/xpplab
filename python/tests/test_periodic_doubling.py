"""Correct a distinct two-turn orbit and check that its mesh stays separated."""
import json
import math
import os
from pathlib import Path
import subprocess

import pytest
import xpplab as xs


FIXTURE = Path(__file__).resolve().parents[2] / "tools/wasm_probe/fixtures/period_doubling.ode"


@pytest.mark.parametrize("first,second", [("native", "cli"), ("cli", "native")])
def test_half_period_guard_checks_the_anchor_and_restarted_prefix(first, second):
    for variable in ("XPPLAB_RUST_CLI", "XPPLAB_RUST_LIBRARY"):
        if not os.environ.get(variable):
            pytest.skip(f"requires {variable}")
    amplitude = .00025
    with xs.load(FIXTURE, backend="rust", transport=first) as model:
        model.set(a=.16, x=.4)
        switch = model.switch_period_doubling("a", math.tau, amplitude, grid=512, tol=1e-12)
        seed = dict(a=switch["orbit_parameter"], **dict(zip(model.variables, switch["state"])))
        model.set(**seed)

        def trace(n, **kwargs):
            return model.periodic_mesh_branch(
                "a", switch["period"], -amplitude / 5, 8, segments=n, grid=512,
                tol=1e-12, nodes=switch["samples"][:-1:512//n], **kwargs,
            )

        unguarded = trace(32)
        assert unguarded["termination"] == "completed"
        assert "half_period_guard" not in unguarded
        nodes = unguarded["points"][0]["nodes"]
        gap = math.dist(nodes[0], nodes[16])
        assert gap < amplitude
        refused = trace(32, min_half_period_separation=amplitude)
        assert refused["termination"] == refused["trace_termination"] == "half_period_limit"
        assert not refused["points"] and refused["checkpoint"] is None
        check, = refused["half_period_guard"]["checks"]
        assert not check["accepted"] and abs(check["at_section"] - gap) < 1e-16
        assert refused["defect_guard"]["checks"][0]["accepted"]
        assert refused["work_units"] < unguarded["work_units"]
        fine = trace(64, min_half_period_separation=amplitude, turn_tol=1e-6)
        assert fine["termination"] == "half_period_limit" and fine["turn_localization"] is None
        assert len(fine["points"]) == 3 and fine["checkpoint_index"] == 2
        checks = fine["half_period_guard"]["checks"]
        assert [c["accepted"] for c in checks] == [True, True, True, False]
        assert abs(checks[0]["minimum"] - 2*amplitude) < 1e-6
        for p, check in zip(fine["points"], checks):
            gaps = [math.dist(x, y) for x, y in zip(p["nodes"][:32], p["nodes"][32:])]
            assert check["minimum"] == pytest.approx(min(gaps), abs=1e-16)
            assert check["maximum"] == pytest.approx(max(gaps), abs=1e-16)
            assert check["parameter"] == p["parameter"]
        saved = fine["checkpoint"]
        uniform = [k/64 for k in range(65)]
        uneven = [s + .01*math.sin(math.tau*s) for s in uniform]
        for extra in [dict(knots=uneven), dict(redistributions=1)]:
            with pytest.raises(xs.EngineError, match="even uniform"):
                trace(64, min_half_period_separation=amplitude, **extra)
        regular = trace(64, min_half_period_separation=amplitude, knots=uniform)
        assert regular["points"] == fine["points"]
        with pytest.raises(xs.EngineError, match="positive"):
            trace(64, min_half_period_separation=0.)

    with xs.load(FIXTURE, backend="rust", transport=second) as model:
        model.set(**seed)
        retry = model.periodic_mesh_branch(checkpoint=saved, points=2, min_half_period_separation=amplitude)
        assert retry["termination"] == "half_period_limit"
        assert retry["points"] == [fine["points"][-1]] and retry["checkpoint"] == saved
        assert retry["half_period_guard"]["checks"] == checks[-2:]
        refused = model.periodic_mesh_branch(checkpoint=saved, points=2, min_half_period_separation=2*amplitude)
        assert refused["termination"] == "half_period_limit"
        assert refused["checkpoint"] is None and not refused["points"]
        assert not refused["half_period_guard"]["checks"][0]["accepted"]
        # The checkpoint does not silently carry any previous segment guard.
        original = model.periodic_mesh_branch(checkpoint=saved, points=2)
        assert original["termination"] == "completed" and "half_period_guard" not in original
        assert original["points"][1]["parameter"] == checks[-1]["parameter"]


@pytest.mark.parametrize("transport,requirement", [("native", "XPPLAB_RUST_LIBRARY"), ("cli", "XPPLAB_RUST_CLI")])
@pytest.mark.parametrize("sign", [1, -1])
def test_verified_doubling_preserves_parent_and_default_reports(transport, requirement, sign):
    if not os.environ.get(requirement):
        pytest.skip(f"requires {requirement}")
    source = FIXTURE if sign == 1 else FIXTURE.parents[3] / "rust/qualification/period-doubling-sub.ode"
    with xs.load(source, backend="rust", transport=transport) as model:
        model.set(a=.16)
        options = dict(at={"x": .4}, grid=512, tol=1e-10)
        default = model.switch_period_doubling("a", math.tau, .05, **options)
        checked = model.switch_period_doubling("a", math.tau, .05, verify_radius=.01, **options)
        assert "verification" not in default and all(checked[k] == v for k, v in default.items())
        assert checked["termination"] == "completed" and checked["stage"] == "verified"
        assert checked["transport"] == transport and checked["source_sha256"] == model.source_sha256
        assert checked["family"] == ("supercritical_like" if sign == 1 else "subcritical_like")
        assert checked["stability"] == ("stable" if sign == 1 else "unstable")
        assert abs(checked["orbit_parameter"] - (.4 + sign*.05**2)**2) < 1e-9
        assert abs(checked["period"] - 2*math.tau) < 4e-8
        assert model.get("a") == .16 and model.get("x") == 0.
        assert len(checked["samples"]) == len(checked["times"]) == 513
        detail = checked["verification"]
        assert detail["radius"] == .01 and detail["parent_parameter"] == .16
        assert [g["parent_grid"] for g in detail["grids"]] == [128, 256]
        for g in detail["grids"]:
            assert len(g["parent"]) == 5 and len(g["daughters"]) == 3
            assert g["crossing_slopes"][1] == pytest.approx(-math.pi/.4, abs=.001)
            for d in g["daughters"]:
                assert d["minimum_separation"] == pytest.approx(2*d["amplitude"], abs=1e-8)
                assert d["multiplier_ratio"] == pytest.approx(1., abs=.01)
        model.set(a=.1601)
        offset = model.switch_period_doubling("a", math.tau, .05, verify_radius=.01, **options)
        assert offset["termination"] == "unresolved" and offset["stage"] == "crossing"
        assert offset["state"] is offset["period"] is offset["orbit_parameter"] is offset["family"] is None
        assert offset["stability"] == "unresolved" and "offset" in offset["message"]
        assert not offset["samples"] and not offset["multipliers"]
        assert all(g["parent"] and not g["daughters"] for g in offset["verification"]["grids"])
        assert model.get("a") == .1601 and model.get("x") == 0.
        with pytest.raises(xs.EngineError, match="positive parameter radius"):
            model.switch_period_doubling("a", math.tau, .05, verify_radius=0, **options)
        with pytest.raises(ValueError, match="finite"):
            model.switch_period_doubling("a", math.tau, .05, verify_radius=math.inf, **options)


def test_tiny_daughter_is_unresolved_on_both_transports():
    if not all(os.environ.get(var) for var in ["XPPLAB_RUST_CLI", "XPPLAB_RUST_LIBRARY"]):
        pytest.skip("requires native Rust and CLI")
    reports = []
    for transport in ["native", "cli"]:
        with xs.load(FIXTURE, backend="rust", evaluator="register", transport=transport) as model:
            model.set(a=.16, x=.4)
            r = model.switch_period_doubling("a", math.tau, .00025, grid=512, tol=1e-12, verify_radius=.01)
            assert r.pop("transport") == transport and r["rhs_evaluator"] == "register"
            assert r["stage"] == "scaling" and r["termination"] == "unresolved"
            assert r["family"] is None and not r["samples"]
            assert all(len(g["daughters"]) == 3 for g in r["verification"]["grids"])
            reports.append(r)
    assert reports[0] == reports[1]


def test_verified_doubling_cancel_file_yields_a_structured_stop(tmp_path):
    cli = os.environ.get("XPPLAB_RUST_CLI")
    if not cli:
        pytest.skip("requires XPPLAB_RUST_CLI")
    cancel = tmp_path / "cancel"
    cancel.touch()
    proc = subprocess.run(
        [cli, "periodic-double", str(FIXTURE), "--param", "a=.16", "--initial", "x=.4",
         "--period", str(math.tau), "--vary", "a", "--amplitude", ".05",
         "--verify-radius", ".01", "--cancel-file", str(cancel)],
        capture_output=True, timeout=30, check=False,
    )
    assert proc.returncode != 0
    report = json.loads(proc.stdout)
    assert report["termination"] == "cancelled" and report["work_units"] == 0
    assert report["family"] is report["state"] is report["period"] is None
    assert not report["samples"] and not report["multipliers"]

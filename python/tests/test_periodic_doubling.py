"""A closing two-turn mesh can still converge to a repeated parent."""
import math
import os
from pathlib import Path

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

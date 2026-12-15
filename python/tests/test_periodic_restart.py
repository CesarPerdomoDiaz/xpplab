"""Persist, reopen and extend an oriented native branch across a fold."""
import copy
import hashlib
import json
import math
import os

import pytest
import xpplab as xs


SOURCE = "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ndone"


@pytest.mark.parametrize("transport,variable", [("native","XPPLAB_RUST_LIBRARY"), ("cli","XPPLAB_RUST_CLI")])
def test_saved_periodic_branch_resumes_exactly(tmp_path, transport, variable):
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    seed = {"x":((1+.2**.5)/2)**.5, "y":0}
    path=tmp_path/"branch.json"
    with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as m:
        whole=m.periodic_branch("a",6.28,-.02,18,at=seed,grid=128,tol=1e-10)
        before=m.periodic_branch("a",6.28,-.02,6,at=seed,grid=128,tol=1e-10)
        envelope=m.periodic_session(before,path=path)
    with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as reopened:
        rest=reopened.resume_periodic_session(path,12)
        assert rest["termination"]=="completed"
        assert rest["points"]==whole["points"]
        assert rest["fold_brackets"]==whole["fold_brackets"] and whole["fold_brackets"]
        assert [x["kind"] for x in rest["special_points"]]==[x["kind"] for x in whole["special_points"]]
        tampered=copy.deepcopy(envelope)
        tampered["branch"]["points"][-1]["period"]+=0.1
        with pytest.raises(ValueError,match="checksum"):
            reopened.resume_periodic_session(tampered,4)
        reopened.set(a=-.19)
        with pytest.raises(ValueError,match="changed"):
            reopened.resume_periodic_session(path,4)


@pytest.mark.parametrize("first,second", [("native", "cli"), ("cli", "native")])
def test_full_mesh_crosses_process_boundary_and_checks_its_provenance(tmp_path, first, second):
    for variable in ("XPPLAB_RUST_CLI", "XPPLAB_RUST_LIBRARY"):
        if not os.environ.get(variable):
            pytest.skip(f"requires {variable}")
    path = tmp_path / "mesh.json"
    seed = {"x": ((1 + .2**.5) / 2)**.5, "y": 0}
    with xs.Model.from_text(SOURCE, backend="rust", transport=first) as m:
        opts = dict(segments=16, redistributions=2, at=seed, tol=1e-10)
        whole = m.periodic_mesh_branch("a", math.tau, -.025, 12, **opts)
        index, _ = whole["fold_brackets"][0]
        prefix = m.periodic_mesh_branch("a", math.tau, -.025, index + 1, **opts)
        assert prefix["checkpoint_index"] == index
        path.write_text(json.dumps(prefix, allow_nan=False), encoding="utf-8")

    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["checkpoint_format"] == "XPPMSH01-hex"
    saved = record["checkpoint"]
    with xs.Model.from_text(SOURCE, backend="rust", transport=second) as m:
        opts = dict(points=12 - index, checkpoint=saved, at=seed)
        resumed = m.periodic_mesh_branch(**opts)
        assert resumed["termination"] == "completed"
        assert resumed["points"] == whole["points"][index:]
        assert resumed["normalized_edges"] == whole["normalized_edges"]
        assert resumed["fold_brackets"] == [[0, 1]]
        assert resumed["checkpoint"] == whole["checkpoint"]
        assert resumed["turn_localization"] is None
        assert resumed["restart_sha256"] == hashlib.sha256(bytes.fromhex(saved)).hexdigest()
        refined = m.periodic_mesh_branch(**opts, target_defect=1e-6, turn_tol=1e-6)
        assert refined["termination"] == "completed"
        assert refined["trace_termination"] == "completed"
        localization = refined["turn_localization"]
        assert localization["unresolved_bracket"] is None
        assert localization["requested_width"] == 1e-6
        assert 0 < localization["work_units"] < refined["work_units"]
        turn, = localization["turns"]
        assert turn["bracket"] == [0, 1] and turn["kind"] == "minimum"
        assert turn["width"] <= 1e-6 and turn["bisections"] > 10
        assert turn["endpoint_slopes"][0] < 0 < turn["endpoint_slopes"][1]
        assert abs(turn["point"]["parameter"] + .25) < 1e-6
        assert abs(turn["point"]["period"] - math.tau) < 1e-6
        assert abs(turn["point"]["parameter_tangent"]) < 1e-6
        assert len(turn["point"]["nodes"]) == 64
        with pytest.raises(xs.EngineError, match="turn width"):
            m.periodic_mesh_branch(**opts, turn_tol=1e-13)
        assert [c["intervals"] for c in refined["mesh_checks"]] == [16, 32, 64]
        assert refined["fold_brackets"] == [[0, 1]]
        assert refined["anchor_defect_target"] == 1e-6
        assert refined["work_units"] > resumed["work_units"]
        assert refined["mesh_checks"][-1]["scaled_defect"] < 1e-6
        reduced = m.periodic_mesh_branch(points=3, checkpoint=refined["checkpoint"], remesh=32, at=seed)
        assert reduced["termination"] == "completed"
        assert reduced["segments"] == 32 and not reduced["fold_brackets"]
        assert all(p["parameter_tangent"] > 0 for p in reduced["points"])
        for branch in [refined, reduced]:
            for p in branch["points"]:
                assert abs(p["period"] - math.tau) < 3e-5
                assert p["residual"] <= 1e-10
                for x, y in p["nodes"]:
                    s = x*x + y*y
                    assert abs(s*s - s - p["parameter"]) < 2e-5
        with pytest.raises(ValueError, match="own continuation settings"):
            m.periodic_mesh_branch(**opts, grid=512)
        with pytest.raises(ValueError, match="either"):
            m.periodic_mesh_branch(**opts, remesh=64, target_defect=1e-6)
        for invalid in ("0" * (22 * 1024 + 2), "00", "x" * len(saved), {"bad": 1}):
            with pytest.raises(ValueError, match="hexadecimal"):
                m.periodic_mesh_branch(points=2, checkpoint=invalid, at=seed)
        damaged = saved[:-1] + ("1" if saved[-1] != "1" else "0")
        with pytest.raises(xs.EngineError, match="checksum"):
            m.periodic_mesh_branch(points=2, checkpoint=damaged, at=seed)
        with pytest.raises(xs.EngineError, match="initial"):
            m.periodic_mesh_branch(points=2, checkpoint=saved)
        with pytest.raises(xs.EngineError, match="exceeds target"):
            m.periodic_mesh_branch(**opts, target_defect=1e-20)
        m.set(a=-.19)
        with pytest.raises(xs.EngineError, match="parameters"):
            m.periodic_mesh_branch(**opts)
    with xs.Model.from_text("# changed\n" + SOURCE, backend="rust", transport=second) as m:
        with pytest.raises(xs.EngineError, match="source"):
            m.periodic_mesh_branch(**opts)


@pytest.mark.parametrize("transport,variable", [("native", "XPPLAB_RUST_LIBRARY"), ("cli", "XPPLAB_RUST_CLI")])
def test_segment_defect_screen_reports_rejection_and_preserves_a_reusable_prefix(transport, variable):
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    clock = "par a=0\ng=.3*(1-x*x-y*y)\nw=1+a*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone\n"
    with xs.Model.from_text(clock, backend="rust", transport=transport) as model:
        for grid, finer in [(64, None), (96, 48), (256, 64)]:
            seed = dict(parameter="a", period=math.tau, ds=.25, grid=grid, segments=32, tol=1e-11)
            partial = model.periodic_mesh_branch(**seed, points=8, guard_defect=1e-4, turn_tol=1e-6)
            assert partial["trace_termination"] == partial["termination"] == "defect_limit"
            assert partial["checkpoint_index"] == 2 and partial["turn_localization"] is None
            checks = partial["defect_guard"]["checks"]
            assert len(checks) == 4 and [c["accepted"] for c in checks] == [True] * 3 + [False]
            assert all(max(c["scaled_defect"], c["scaled_integrated_defect"]) <= 1e-4 for c in checks[:-1])
            assert checks[-1]["scaled_defect"] > 1e-4
            assert partial["defect_guard"]["suggested_intervals"] == finer
            prefix = model.periodic_mesh_branch(**seed, points=3)
            assert "defect_guard" not in prefix
            assert prefix["points"] == partial["points"]
            assert prefix["checkpoint"] == partial["checkpoint"]
            assert prefix["work_units"] < partial["work_units"]
            saved = partial["checkpoint"]
            refused = model.periodic_mesh_branch(points=3, checkpoint=saved, guard_defect=1e-20)
            assert refused["termination"] == "defect_limit" and refused["points"] == []
            assert refused["checkpoint"] is None and refused["checkpoint_index"] is None
            if finer:
                resumed = model.periodic_mesh_branch(points=3, checkpoint=saved,
                                                     remesh=finer, guard_defect=1e-4)
                assert resumed["termination"] == "completed" and resumed["segments"] == finer
                assert all(c["accepted"] for c in resumed["defect_guard"]["checks"])
                assert resumed["points"][1]["parameter"] > resumed["points"][0]["parameter"]
                for p in resumed["points"]:
                    assert abs(p["period"] - math.tau / math.sqrt(1 - p["parameter"]**2)) < 2e-5
            else:
                assert "no finer mesh" in partial["message"]
                retry = model.periodic_mesh_branch(points=2, checkpoint=saved, guard_defect=1e-4)
                assert retry["termination"] == "defect_limit" and retry["checkpoint"] == saved
        with pytest.raises(xs.EngineError, match="positive"):
            model.periodic_mesh_branch(**seed, points=2, guard_defect=0.)
        with pytest.raises(xs.EngineError, match="collocation"):
            model.periodic_mesh_branch(**seed, points=2, guard_defect=1e-4, method="multiple")


@pytest.mark.parametrize("transport,variable", [("native", "XPPLAB_RUST_LIBRARY"), ("cli", "XPPLAB_RUST_CLI")])
def test_corrected_turn_must_pass_the_segment_screen(transport, variable):
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    source = ("par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nw=1+.55*x*exp(-12*(s-.5)^2-1.6*(s-.5))\n"
              "x'=g*x-w*y\ny'=w*x+g*y\ninit x=.85065080835204,y=0\ndone")
    with xs.Model.from_text(source, backend="rust", transport=transport) as model:
        settings = dict(parameter="a", period=math.tau, ds=-.055, points=12, grid=128,
                        segments=32, tol=1e-11, turn_tol=1e-6)
        limited = model.periodic_mesh_branch(**settings, guard_defect=8.4e-5)
        assert limited["trace_termination"] == "completed" and limited["termination"] == "turn_unresolved"
        assert limited["checkpoint_index"] == 11 and "corrected turn" in limited["message"]
        assert all(c["accepted"] for c in limited["defect_guard"]["checks"])
        result = limited["turn_localization"]
        assert not result["turns"] and result["unresolved_bracket"] == [8, 9]
        failed, = result["defect_checks"]
        assert not failed["accepted"] and failed["scaled_defect"] > 8.4e-5
        full = model.periodic_mesh_branch(**settings, guard_defect=9e-5)
        assert full["termination"] == "completed"
        assert full["checkpoint"] == limited["checkpoint"] and full["points"] == limited["points"]
        check, = full["turn_localization"]["defect_checks"]
        turn, = full["turn_localization"]["turns"]
        assert check["accepted"] and check["parameter"] == turn["point"]["parameter"]
        assert check["scaled_defect"] == failed["scaled_defect"] < 9e-5
        assert abs(check["parameter"] + .25) < 2e-5

        # On the radial fold, r^2=1/2 and theta'=1+.55*r*cos(theta).
        # Check the re-corrected turns against the exact nonuniform clock,
        # then recover the tighter limit by increasing the interval count.
        radius = math.sqrt(.5)
        c = .55 * radius
        s = math.sqrt(1 - c*c)
        previous = None
        for intervals in (32, 64, 128):
            if intervals == 32:
                branch = full
            else:
                fine = dict(settings, segments=intervals, grid=max(128, 2 * intervals))
                branch = model.periodic_mesh_branch(**fine, guard_defect=8.4e-5)
                assert branch["termination"] == "completed"
            result = branch["turn_localization"]
            point = result["turns"][0]["point"]
            defect = result["defect_checks"][0]["scaled_defect"]
            assert len(point["nodes"]) == intervals
            period_error = abs(point["period"] - math.tau / s)
            node_error = 0.
            for u, (x, y) in zip(branch["normalized_edges"], point["nodes"]):
                phase = math.tau * u
                factor = radius / (1 - c * math.cos(phase))
                node_error = max(node_error, abs(x - factor * (math.cos(phase) - c)),
                                 abs(y - factor * s * math.sin(phase)))
            errors = (defect, period_error, node_error)
            if previous:
                assert all(10 * error < old for error, old in zip(errors, previous))
            previous = errors
        assert node_error < 3e-8 and period_error < 3e-9

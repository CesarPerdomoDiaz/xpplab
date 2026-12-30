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
        assert reopened.periodic_session(rest)["branch"] == rest
        tampered=copy.deepcopy(envelope)
        tampered["branch"]["points"][-1]["period"]+=0.1
        with pytest.raises(ValueError,match="checksum"):
            reopened.resume_periodic_session(tampered,4)
        reopened.set(a=-.19)
        with pytest.raises(ValueError,match="changed"):
            reopened.resume_periodic_session(path,4)


RADIAL = "par a=1,w=1\ng=a-(x*x+y*y)\nx'=g*x-w*y\ny'=w*x+g*y\ninit x=1,y=0\ndone"


@pytest.mark.parametrize("first,second", [("native", "cli"), ("cli", "native")])
def test_periodic_session_reproduces_the_entire_oriented_prefix(tmp_path, first, second):
    if not all(os.environ.get(k) for k in ("XPPLAB_RUST_CLI", "XPPLAB_RUST_LIBRARY")):
        pytest.skip("requires both Rust transports")
    path = tmp_path / "periodic.json"
    with xs.Model.from_text(RADIAL, backend="rust", transport=first) as m:
        whole = m.periodic_branch("a", math.tau, .05, 7, tol=1e-10)
        before = m.periodic_branch("a", math.tau, .05, 4, tol=1e-10)
        saved = m.periodic_session(before, path=path)
        assert before["points"][-1]["stability"] == "stable"
        assert math.isclose(before["points"][-1]["state"][0]**2,
                            before["points"][-1]["parameter"], abs_tol=1e-7)
        # Editing the in-memory report before saving used to make the
        # session writer endorse an arbitrary history with its own checksum.
        edited = copy.deepcopy(before)
        edited["points"][1]["state"] = [900, 300]
        with pytest.raises(ValueError, match="prefix"):
            m.periodic_session(edited, path=path)
        assert json.loads(path.read_bytes()) == saved

    with xs.Model.from_text(RADIAL, backend="rust", transport=second) as m:
        resumed = m.resume_periodic_session(path, 3)
        assert resumed == dict(whole, transport=second)
        # These envelopes have valid checksums. The stored trajectory,
        # stability, orientation, predictor and events still need verification.
        for change in ("history", "stability", "multipliers", "reverse", "step", "fold", "event", "grid"):
            altered = copy.deepcopy(saved)
            b = altered["branch"]
            last = b["points"][-1]
            if change == "history":
                b["points"][1]["state"][0] += .01
            elif change == "stability":
                last["stability"] = "unstable"
            elif change == "multipliers":
                b["points"][0]["multipliers"] = [[1, 0], [2, 0]]
            elif change == "reverse":
                last["tangent"] = [-v for v in last["tangent"]]
            elif change == "step":
                last["next_step"] = 1e-50
            elif change == "fold":
                b["fold_brackets"] = [[0, 1]]
            elif change == "event":
                b["special_points"] = [{"kind": "fold", "bracket": [0, 1], "status": "localized"}]
            else:
                b["grid"] *= 2
            data = json.dumps(b, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            altered["sha256"] = hashlib.sha256(data).hexdigest()
            with pytest.raises(ValueError, match="changed"):
                m.resume_periodic_session(altered, 3)
        assert m.resume_periodic_session(saved, 3) == resumed
        m.set(w=1.5)
        with pytest.raises(ValueError, match="parameters"):
            m.resume_periodic_session(saved, 3)
    with xs.Model.from_text(RADIAL.replace("x-w*y", "x-2*w*y"), backend="rust", transport=second) as m:
        with pytest.raises(ValueError, match="source"):
            m.resume_periodic_session(saved, 3)


def test_periodic_session_longer_than_one_solver_call():
    if not os.environ.get("XPPLAB_RUST_LIBRARY"):
        pytest.skip("requires the native Rust library")
    with xs.Model.from_text(RADIAL, backend="rust", transport="native") as m:
        start = m.periodic_branch("w", math.tau, .001, 508, grid=32, tol=1e-10)
        saved = m.periodic_session(start)
        first = m.resume_periodic_session(saved, 9)
        assert len(first["points"]) == 517
        result = m.resume_periodic_session(m.periodic_session(first), 3)
        assert len(result["points"]) == 520
        assert result == m.resume_periodic_session(saved, 12)
        first["points"][514]["residual"] = 1.
        with pytest.raises(ValueError, match="prefix"):
            m.periodic_session(first)


@pytest.mark.parametrize("first,second", [("native", "cli"), ("cli", "native")])
def test_supplied_node_guesses_and_nonuniform_time_meshes(first, second):
    for variable in ("XPPLAB_RUST_CLI", "XPPLAB_RUST_LIBRARY"):
        if not os.environ.get(variable):
            pytest.skip(f"requires {variable}")
    source = "par a=2.5\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone"
    base = dict(parameter="a", period=6.24, ds=.02, grid=1024, segments=32, tol=1e-10)
    with xs.Model.from_text(source, backend="rust", transport=first) as model:
        with pytest.raises(xs.EngineError, match="nonfinite"):
            model.periodic_mesh_branch(**base, points=2)
        uniform = [k/32 for k in range(33)]
        times = [t+.05*math.sin(math.tau*t) for t in uniform]

        def guesses(t):
            return [[1.001*math.cos(math.tau*u), 1.001*math.sin(math.tau*u)] for u in t[:-1]]

        nodes = guesses(times)
        start = model.periodic_mesh_branch(**base, points=2, nodes=iter(nodes), knots=iter(times))
        assert start["termination"] == "completed"
        assert start["defect_guard"]["target"] == 1e-3
        assert start["mesh_seed"] == dict(phase_anchor="initial_values", nodes=nodes, knots=times)
        assert start["normalized_edges"] == times
        whole = model.periodic_mesh_branch(**base, points=5, nodes=nodes, knots=times)
        assert abs(whole["points"][0]["period"]-math.tau) < 2e-5
        coarse = model.periodic_mesh_branch(**{**base, "segments": 8}, points=2, nodes=guesses(uniform[::4]))
        assert coarse["termination"] == "defect_limit"
        assert not coarse["points"] and coarse["checkpoint"] is None
        assert coarse["defect_guard"]["checks"][0]["scaled_integrated_defect"] > .01
        strict = model.periodic_mesh_branch(**base, points=2, nodes=nodes, knots=times, guard_defect=1e-12)
        assert strict["termination"] == "defect_limit"
        assert strict["defect_guard"]["target"] == 1e-12
        for bad in [nodes[:-1], [1]*32, ["12"]*32, [[1, False]]*32,
                    [[1, float("inf")]]*32, [["1", "2"]]*32, nodes*2, "nodes.csv"]:
            with pytest.raises(ValueError):
                model.periodic_mesh_branch(**base, points=1, nodes=bad)
        for bad in [times[:-1], "phases.csv", [True]+times[1:], times+[1.]]:
            with pytest.raises(ValueError):
                model.periodic_mesh_branch(**base, points=1, nodes=nodes, knots=bad)
        with pytest.raises(xs.EngineError, match="knots"):
            model.periodic_mesh_branch(**base, points=1, nodes=nodes, knots=[0., 0.]+times[2:])
        for extras in [dict(nodes=nodes, method="multiple"), {}]:
            with pytest.raises(ValueError, match="knots"):
                model.periodic_mesh_branch(**base, points=1, knots=times, **extras)
        for extras in [dict(nodes=nodes), dict(knots=times)]:
            with pytest.raises(ValueError, match="checkpoint"):
                model.periodic_mesh_branch(checkpoint=start["checkpoint"], points=1, **extras)
        shot = model.periodic_mesh_branch(**base, points=3, nodes=guesses(uniform),
                                          method="multiple", stability_grid=2048)
        assert shot["mesh_seed"]["knots"] is None
        assert "defect_guard" not in shot
        for p, d in zip(shot["points"], shot["planar_stability"]["points"]):
            assert abs(p["period"]-math.tau) < 2e-9
            assert d["stability"] == "unstable"
            assert abs(d["fine"]["log_multiplier"]-2*math.tau*p["parameter"]) < 2e-7
    with xs.Model.from_text(source, backend="rust", transport=second) as model:
        tail = model.periodic_mesh_branch(checkpoint=start["checkpoint"], points=4)
        assert "mesh_seed" not in tail
        assert tail["points"] == whole["points"][1:]
        assert tail["normalized_edges"] == times
        assert tail["checkpoint"] == whole["checkpoint"]
        with pytest.raises(xs.EngineError, match="initial"):
            model.periodic_mesh_branch(checkpoint=start["checkpoint"], points=2, at={"x": 1.})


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


@pytest.mark.parametrize("transport,variable", [("native", "XPPLAB_RUST_LIBRARY"), ("cli", "XPPLAB_RUST_CLI")])
def test_two_grid_planar_stability_is_optional_and_bounded(transport, variable):
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    seed = {"x": ((1 + .2**.5) / 2)**.5, "y": 0}
    with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as model:
        settings = dict(parameter="a", period=math.tau, ds=-.025, points=10, segments=32,
                        grid=256, tol=1e-11, turn_tol=1e-6, at=seed)
        original = model.periodic_mesh_branch(**settings)
        assert "planar_stability" not in original
        tested = model.periodic_mesh_branch(**settings, stability_grid=512)
        data = tested["planar_stability"]
        assert "blocks_per_interval" not in data
        assert model.periodic_mesh_branch(**settings, stability_grid=512, stability_blocks=1) == tested
        split = model.periodic_mesh_branch(**settings, stability_grid=512, stability_blocks=4)
        assert split["checkpoint"] == tested["checkpoint"] and split["points"] == tested["points"]
        diagnostic = split["planar_stability"]
        assert diagnostic["blocks_per_interval"] == 4 and diagnostic["work_units"] > data["work_units"]
        assert diagnostic["turns"][0]["stability"] == "unresolved"
        assert diagnostic["turns"][0]["transverse_multiplier"] is None
        assert tested["termination"] == data["termination"] == "completed"
        assert data["coarse_grid"] == 256 and data["fine_grid"] == 512
        assert tested["points"] == original["points"] and tested["checkpoint"] == original["checkpoint"]
        assert tested["work_units"] == original["work_units"] + data["work_units"]
        assert 0 < data["work_units"] and len(data["points"]) == 10
        assert [p["stability"] for p in data["points"]] == ["stable"]*7 + ["unstable"]*3
        turn, = data["turns"]
        assert turn["stability"] == "unresolved" and turn["transverse_multiplier"] is None
        assert abs(turn["fine"]["log_multiplier"]) < turn["log_resolution_margin"]
        tail = model.periodic_mesh_branch(points=3, checkpoint=tested["checkpoint"], at=seed, stability_grid=512)
        assert tail["planar_stability"]["points"][0] == data["points"][-1]
        split_tail = model.periodic_mesh_branch(points=3, checkpoint=tested["checkpoint"], at=seed,
                                                stability_grid=512, stability_blocks=4)
        assert split_tail["planar_stability"]["points"][0] == diagnostic["points"][-1]
        with pytest.raises(ValueError, match="stability_grid"):
            model.periodic_mesh_branch(**settings, stability_blocks=2)
        for grid, blocks in [(16384, 1), (1024, 3), (1024, 0), (512, 16), (32768, 4), (512, 32)]:
            with pytest.raises(xs.EngineError, match="planar stability"):
                model.periodic_mesh_branch(**settings, stability_grid=grid, stability_blocks=blocks)
        for invalid in [32, 127, 160, 8194]:
            with pytest.raises(xs.EngineError, match="planar stability"):
                model.periodic_mesh_branch(points=2, checkpoint=tested["checkpoint"], at=seed, stability_grid=invalid)

    source = "par w=1,k=.1\ng=k*(1-x*x-y*y)\nx'=g*x-w*y\ny'=w*x+g*y\ninit x=1,y=0\ndone"
    with xs.Model.from_text(source, backend="rust", transport=transport) as model:
        stopped = model.periodic_mesh_branch("w", math.tau, .01, 40, grid=128, segments=32, stability_grid=8192)
        assert stopped["trace_termination"] == "completed" and stopped["checkpoint_index"] == 39
        partial = stopped["planar_stability"]
        assert stopped["termination"] == partial["termination"] == "work_limit"
        assert 0 < len(partial["points"]) < 40 == len(stopped["points"])
        assert "budget" in partial["message"]
        split = model.periodic_mesh_branch("w", math.tau, .01, 40, grid=128, segments=32,
                                           stability_grid=16384, stability_blocks=4)
        assert split["termination"] == "work_limit" and split["checkpoint"] == stopped["checkpoint"]
        assert split["points"] == stopped["points"]
        fewer = split["planar_stability"]
        assert 0 < len(fewer["points"]) < len(partial["points"])
        assert fewer["blocks_per_interval"] == 4 and "budget" in fewer["message"]
        tail = model.periodic_mesh_branch(points=2, checkpoint=stopped["checkpoint"], stability_grid=512)
        assert tail["termination"] == "completed"
        assert tail["points"][0] == stopped["points"][-1]
        model.set(k=30)
        stiff = model.periodic_mesh_branch("w", math.tau, .025, 2, segments=32, stability_grid=128)
        first = stiff["planar_stability"]["points"][0]
        assert first["stability"] == "unresolved" and first["message"]
        assert first["fine"]["log_multiplier"] < -300 < 0 < first["fine"]["projected_log_multiplier"]
        assert first["transverse_multiplier"] is None
    for excluded in [source.replace("done", "global 1 y {x=2}\ndone"),
                     source.replace("g*x-w*y", "g*x-w*y+t"),
                     source.replace("done", "z'=-z\ndone"),
                     source.replace("g*x-w*y", "abs(x)-w*y")]:
        with xs.Model.from_text(excluded, backend="rust", transport=transport) as model:
            with pytest.raises(xs.EngineError, match="smooth"):
                model.periodic_mesh_branch("w", math.tau, .025, 2, segments=32, stability_grid=256)

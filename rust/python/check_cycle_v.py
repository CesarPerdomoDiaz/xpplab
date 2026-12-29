"""Verify the installed scientific APIs, both transports, resources and executable MCP replay."""
import asyncio
import hashlib
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import xpplab as xs
from xpplab.mcp import Session, create_server


CYCLE = "par mu=1\nx'=mu*x-y-(x*x+y*y)*x\ny'=x+mu*y-(x*x+y*y)*y\ninit x=1,y=0\n@ dt=.01,total=20\ndone\n"


def reports(model):
    results = [
        model.lyapunov_spectrum(10, 1, dt=.01),
        model.phase_response(6.28),
        model.phase_interaction(6.28, [[1, 0], [0, 1]], strength=-2),
        model.phase_drift([0, 1, 0, -1], 6.28, times=[0, 1, 2]),
        model.poincare_section("x"),
        model.mimo_response(["mu"], ["x", "y"], omega=[.1, 1]),
        model.periodic_multiple(6.28), model.periodic_collocation(6.28),
    ]
    assert abs(sum(results[0]["rows"][-1]["rates"]) + 2) < 1e-6
    assert results[1]["normalization_error"] < 1e-7
    assert results[2]["strength"] == -2 and results[2]["locks"]
    assert [r["stability"] for r in results[3]["locks"]] == [1, -1]
    assert abs(results[4]["mean_period"] - 2*math.pi) < 1e-5
    assert len(results[5]["frequency_response"]) == 2
    assert abs(results[6]["period"] - 2*math.pi) < 1e-6
    assert abs(results[7]["period"] - 2*math.pi) < 1e-3
    moved = model.periodic_collocation(6.28, segments=16, refinements=0, redistributions=2)
    assert len(moved["normalized_edges"]) == 17 and len(moved["refinement"]) == 3
    assert abs(moved["period"] - 2*math.pi) < 3e-4
    results.append(moved)
    prefix = model.periodic_mesh_branch("mu", math.tau, .025, 3)
    resumed = model.periodic_mesh_branch(checkpoint=prefix["checkpoint"], points=3,
                                         remesh=32, guard_defect=1e-4, stability_grid=512)
    assert resumed["segments"] == 32 and resumed["checkpoint_index"] == 2
    assert all(c["accepted"] for c in resumed["defect_guard"]["checks"])
    assert all(c["stability"] == "stable" for c in resumed["planar_stability"]["points"])
    assert resumed["restart_sha256"] == hashlib.sha256(bytes.fromhex(prefix["checkpoint"])).hexdigest()
    for p in resumed["points"]:
        assert abs(p["period"] - math.tau) < 3e-5
        assert all(abs(x*x + y*y - p["parameter"]) < 2e-5 for x, y in p["nodes"])
    results.extend([prefix, resumed])
    with model.fork() as equilibrium:
        equilibrium.set(mu=0, x=0, y=0)
        results += [equilibrium.hopf_criticality("mu"), equilibrium.hopf_orbit("mu", .05)]
        assert results[-2]["classification"] == "supercritical" and results[-1]["residual"] < 1e-8
    for report in results:
        assert report.pop("transport") == model.transport
        assert report["source_sha256"] == model.source_sha256 and report["backend"] == "rust"
        assert report["termination"] == "completed" and report["dependencies"] == {}
    return results


async def check_equilibrium_switch(temp):
    path = Path(temp, "switch.ode")
    path.write_text("par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n", encoding="utf-8")
    server = create_server(Session(workdir=temp))

    async def invoke(operation, **options):
        request = dict(model=str(path), operation=operation, options=options)
        response = await server.call_tool("scientific_report", request)
        content = response[0] if isinstance(response, tuple) else response
        blocks = content if isinstance(content, list) else content.content
        saved = json.loads(blocks[0].text)
        namespace = {}
        exec(saved["python"], namespace)
        try:
            assert namespace["report"] == saved["report"] == json.loads(Path(saved["file"]).read_text())
        finally:
            namespace["m"].close()
        return saved["report"]

    prefix = await invoke("switch_equilibrium", parameter="a", candidate=0, points=3)
    assert prefix["family"] == "pitchfork_like"
    whole = await invoke("extend_equilibrium_switch", report=prefix, additional_points=3)
    assert whole["termination"] == "completed" and whole["points_per_arm"] == 6
    assert [arm["sign"] for arm in whole["arms"]] == [-1, 1]
    assert [arm["parameter_direction"] for arm in whole["arms"]] == [1, 1]
    with xs.load(path, backend="rust", transport="cli") as model:
        assert model.switch_equilibrium("a", 0, points=6) == dict(whole, transport="cli")


async def check_doubling(temp):
    path = Path(temp, "flip.ode")
    path.write_text(
        "par a=.16,sat=1\nrad=a-x*x-y*y\ndec=-.4-sat*(u*u+v*v)\n"
        "x'=rad*x-y\ny'=x+rad*y\nu'=dec*u-.5*v+x*u+y*v\nv'=.5*u+dec*v+y*u-x*v\n"
        "init x=.4,y=0,u=0,v=0\ndone\n", encoding="utf-8")
    server = create_server(Session(workdir=temp))
    options = dict(parameter="a", period=math.tau, amplitude=.05, verify_radius=.01, grid=512, tol=1e-10)
    for saturation, family in [(1, "supercritical_like"), (-1, "subcritical_like"), (0, None)]:
        request = dict(model=str(path), operation="switch_period_doubling", options=options,
                       values={"sat": saturation})
        response = await server.call_tool("scientific_report", request)
        content = response[0] if isinstance(response, tuple) else response
        blocks = content if isinstance(content, list) else content.content
        saved = json.loads(blocks[0].text)
        namespace = {}
        exec(saved["python"], namespace)
        try:
            assert namespace["report"] == saved["report"] == json.loads(Path(saved["file"]).read_text())
        finally:
            namespace["m"].close()
        report = saved["report"]
        assert report["family"] == family and report["verification"]["radius"] == .01
        if family:
            assert report["termination"] == "completed" and len(report["samples"]) == 513
        else:
            assert report["termination"] == "unresolved" and report["stage"] == "scaling"
            assert report["state"] is None and not report["samples"]


async def check_mesh_restart(invoke):
    knots = [t/16+.03*math.sin(math.tau*t/16) for t in range(17)]
    nodes = [[math.cos(math.tau*t), math.sin(math.tau*t)] for t in knots[:-1]]
    mesh = await invoke("scientific_report", operation="periodic_mesh_branch",
                        options=dict(parameter="mu", period=math.tau, ds=.025, points=3, nodes=nodes, knots=knots))
    assert mesh["report"]["mesh_seed"]["nodes"] == nodes
    assert mesh["report"]["normalized_edges"] == knots
    assert mesh["report"]["defect_guard"]["target"] == 1e-3
    tail = await invoke("scientific_report", operation="periodic_mesh_branch",
                        options=dict(checkpoint=mesh["report"]["checkpoint"], points=3,
                                     remesh=32, guard_defect=1e-4, stability_grid=512, stability_blocks=4))
    assert tail["report"]["segments"] == 32 and tail["report"]["termination"] == "completed"
    assert len(tail["report"]["defect_guard"]["checks"]) == 3
    assert tail["report"]["planar_stability"]["points"][0]["stability"] == "stable"
    assert tail["report"]["planar_stability"]["blocks_per_interval"] == 4
    stopped = await invoke("scientific_report", operation="periodic_mesh_branch",
                           options=dict(parameter="mu", period=math.tau, ds=-.1, points=4,
                                        min_half_period_separation=1.94))
    assert stopped["report"]["termination"] == "half_period_limit"
    assert stopped["report"]["checkpoint_index"] == 0
    repeat = await invoke("scientific_report", operation="periodic_mesh_branch",
                          options=dict(checkpoint=stopped["report"]["checkpoint"], points=2,
                                       min_half_period_separation=1.94))
    assert repeat["report"]["termination"] == "half_period_limit"
    assert repeat["report"]["half_period_guard"] == stopped["report"]["half_period_guard"]
    for saved in (mesh, tail, stopped, repeat):
        namespace = {}
        exec(saved["python"], namespace)
        try:
            assert namespace["report"] == saved["report"] == json.loads(Path(saved["file"]).read_text())
        finally:
            namespace["m"].close()


def main():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "cycle.ode")
        path.write_text(CYCLE, encoding="utf-8")
        asyncio.run(check_equilibrium_switch(temp))
        asyncio.run(check_doubling(temp))
        with xs.load(path, backend="rust") as native, xs.load(path, backend="rust", transport="cli") as cli:
            assert reports(native) == reports(cli)
        with xs.load(path, backend="rust", evaluator="register") as registers:
            with registers.fork() as child:
                assert child.run().diagnostics["evaluator"] == "register"
                assert child.phase_response(6.28)["rhs_evaluator"] == "register"
                assert child.source_sha256 == registers.source_sha256
        for backend_transport in ("native","cli"):
            with xs.Model.from_text("x'=v\nv'=0\nbndry x-2\nbndry x'-5\ninit x=0,v=0\n@ dt=.1,total=1\ndone",
                                    backend="rust",transport=backend_transport) as bvp:
                boundary=bvp.bvp_report(grid=32,tolerance=1e-9)
                assert boundary["status"]=="converged" and abs(boundary["states"][0][1]-3)<1e-8
                trajectory=bvp.bvp()
                assert bvp.last_run() is trajectory
                assert abs(trajectory["X"][-1]-5)<1e-7 and abs(bvp.get("v")-3)<1e-7
        named = "par rate=-.5\n"
        with xs.Model.from_text("#include rates.inc\nx'=rate*x\ninit x=1\ndone",
                                backend="rust", resources={"rates.inc": named}) as resource:
            r = resource.lyapunov_spectrum(1, .2, dt=.01)
            assert r["dependencies"] == {"rates.inc": hashlib.sha256(named.encode()).hexdigest()}
            assert abs(r["rows"][-1]["rates"][0] + .5) < 1e-9
        server = create_server(Session(workdir=temp))
        async def invoke(name, **kwargs):
            if name != "grid_study":
                kwargs["model"] = str(path)
            response = await server.call_tool(name, kwargs)
            content = response[0] if isinstance(response, tuple) else response
            blocks = content if isinstance(content, list) else content.content
            return json.loads(blocks[0].text)

        async def mixed_session():
            await check_mesh_restart(invoke)
            opts = dict(operation="poincare_section", options={"axis": "x", "total": 20})
            first = await invoke("scientific_report", **opts)
            grid = await invoke("sweep_grid", parameter="mu", start=.25, stop=.5,
                                parameter2="x", start2=1, stop2=2, steps=3, steps2=2,
                                variable="x", values={"total": .125, "dt": .015625})
            paused = await invoke("sweep_grid", parameter="mu", start=.25, stop=.5,
                                  parameter2="x", start2=1, stop2=2, steps=3, steps2=2,
                                  variable="x", values={"total": .125, "dt": .015625}, max_trials=2)
            assert paused["stop"] == "budget" and paused["unrun"] == 4
            resumed = await invoke("grid_study", path=paused["study"], action="resume")
            comparison = await invoke("grid_study", path=grid["study"], action="compare",
                                      other=resumed["study"])
            assert comparison["comparison"]["same_results"]
            assert Path(grid["csv"]).read_bytes() == Path(resumed["csv"]).read_bytes()
            last = await invoke("scientific_report", **opts)
            assert first["report"] == last["report"]
            assert abs(last["report"]["mean_period"] - 2*math.pi) < 1e-5
            return last, grid

        result, grid = asyncio.run(mixed_session())
        assert grid["complete"] and grid["runs"] == 6 and grid["shape"] == [2, 3]
        # With mu below both squared initial radii, the radius decreases.
        # Each maximum of x is therefore the positive initial value.
        expected = np.array([[1., 1., 1.], [2., 2., 2.]])
        from xpplab.studies import read_grid
        study = read_grid(grid["study"])
        assert study.record["settings"]["backend"] == "c"
        assert study.source == path.read_bytes()
        np.testing.assert_array_equal(study.values, expected)
        np.testing.assert_array_equal(np.loadtxt(grid["csv"], delimiter=",", skiprows=1,
                                                usecols=2), expected.ravel())
        replay = {}
        exec(grid["python"], replay)
        try:
            np.testing.assert_array_equal(replay["measurements"], expected)
        finally:
            replay["m"].close()
        namespace = {}
        exec(result["python"], namespace)
        try:
            assert namespace["report"] == result["report"] == json.loads(Path(result["file"]).read_text())
        finally:
            namespace["m"].close()
        print("10 report families agree across native and CLI. MCP replay and grid recovery passed in one session.")


if __name__ == "__main__":
    main()

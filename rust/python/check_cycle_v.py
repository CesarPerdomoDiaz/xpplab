"""Verify the installed scientific APIs, both transports, resources and executable MCP replay."""
import asyncio
import hashlib
import json
import math
from pathlib import Path
import tempfile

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
    with model.fork() as equilibrium:
        equilibrium.set(mu=0, x=0, y=0)
        results += [equilibrium.hopf_criticality("mu"), equilibrium.hopf_orbit("mu", .05)]
        assert results[-2]["classification"] == "supercritical" and results[-1]["residual"] < 1e-8
    for report in results:
        assert report.pop("transport") == model.transport
        assert report["source_sha256"] == model.source_sha256 and report["backend"] == "rust"
        assert report["termination"] == "completed" and report["dependencies"] == {}
    return results


def main():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "cycle.ode")
        path.write_text(CYCLE, encoding="utf-8")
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
        async def call():
            return await server.call_tool("scientific_report", {"model": str(path),
                "operation": "poincare_section", "options": {"axis": "x", "total": 20}})
        response = asyncio.run(call())
        content = response[0] if isinstance(response, tuple) else response
        result = json.loads(content[0].text)
        namespace = {}
        exec(result["python"], namespace)
        try:
            assert namespace["report"] == result["report"] == json.loads(Path(result["file"]).read_text())
        finally:
            namespace["m"].close()
        print("10 scientific report families agree across native and CLI; confirmed register, resource and MCP replay.")


if __name__ == "__main__":
    main()

"""Run with the installed experimental wheel in a clean Python environment."""
import concurrent.futures
import asyncio
from contextlib import closing
import csv
import gc
import importlib.metadata
import json
import os
from pathlib import Path
import tempfile
import time
import weakref

import numpy as np
import xpplab as xs
from xpplab.mcp.session import Session
from xpplab.mcp import create_server


def main():
    assert importlib.metadata.version("xpplab").endswith("+rust.5")
    assert not any(os.environ.get(k) for k in ("XPPLAB_RUST_CLI","XPPLAB_RUST_LIBRARY","XPPLAB_ENGINE"))
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "décay.ode"
        path.write_text("par k=.5\ninit x=2\nx'=-k*x\n@ dt=.125,total=1\ndone\n", encoding="utf-8")
        with xs.load(path) as c, xs.load(path, backend="rust") as r:
            assert c.backend == "c" and r.backend == "rust"
            np.testing.assert_array_equal(c.rhs(), r.rhs())
            sol = r.run()
            assert r.transport == "native" and sol.diagnostics["abi_version"] == 1
            with xs.load(path,backend="rust",transport="cli") as reference:
                np.testing.assert_array_equal(reference.run().to_numpy(),sol.to_numpy())
            np.testing.assert_array_equal(c.run().to_numpy(), sol.to_numpy().astype("f4"))
            assert sol.diagnostics["executed_backend"] == "rust"
            np.testing.assert_allclose(sol.to_pandas()["X"], 2*np.exp(-.5*sol.t), atol=1e-6)
            adaptive = r.run(method="bs32", atol=1e-10, rtol=1e-7)
            np.testing.assert_allclose(adaptive["X"], 2*np.exp(-.5*adaptive.t), rtol=4e-7)
            assert adaptive.diagnostics["accepted_steps"] > 0 and adaptive.diagnostics["atol"] == 1e-10
            eq = r.equilibrium({"x": 1})
            assert eq.stable and eq.residual < 1e-9 and abs(eq["x"]) < 1e-8
            np.testing.assert_allclose(eq.jacobian, [[-.5]], atol=1e-7)
            path.write_text("bad on disk\n", encoding="utf-8")
            np.testing.assert_array_equal(sol.to_numpy(), r.run(method="rk4").to_numpy())
            r.ics["X"] = 3
            r.parameters["k"] = 1
            np.testing.assert_array_equal(r.rhs({"x": 4}), [-4])
            assert r.ics["x"] == 3 and c.ics["x"] == 2
        try:
            r.rhs()
        except xs.EngineError as error:
            assert "closed" in str(error)
        else:
            raise AssertionError("closed model allowed a calculation")
        transient = xs.Model.from_text("x'=0\ndone", backend="rust")
        snapshot, owner = transient.path, weakref.ref(transient)
        del transient
        gc.collect()
        assert owner() is None and not snapshot.exists()
        with closing(Session(workdir=Path(work)/"mcp")) as session:
            text = "par k=.5\nx'=-k*x\ninit x=2\n@ dt=.125,total=1\ndone\n"
            result = session.simulate(text, {"k": 1.0}, backend="rust", points=5)
            assert result["backend"] == "rust" and result["points"] == 9
            assert "backend='rust'" in result["python"]
            env = {}
            exec(result["python"], env)
            try:
                np.testing.assert_allclose(env["sol"]["x"][-1], 2*np.exp(-1.), atol=3e-6)
            finally:
                env["m"].close()
            with open(result["csv"], newline="") as src:
                assert len(list(csv.reader(src))) == 10
            server = create_server(session)
            schemas = {tool.name: getattr(tool, "input_schema", None) or tool.inputSchema
                       for tool in asyncio.run(server.list_tools())}
            for name in ("describe_model", "simulate", "equilibria"):
                assert schemas[name]["properties"]["backend"]["enum"] == ["c", "rust"]
            answer = asyncio.run(server.call_tool("equilibria", {"model": "x'=0\ndone\n", "backend": "rust"}))
            content = answer[0] if isinstance(answer, tuple) else answer
            blocks = content if isinstance(content, list) else content.content
            eqs = json.loads(blocks[0].text)
            assert eqs["backend"] == "rust" and eqs["equilibria"][0]["stable"] is None
        def experiment(k):
            with xs.Model.from_text(text, backend="rust") as m:
                return m.run(k=k)["X"][-1]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            rates = [.5, 1., 1.25, 2.] * 2
            endpoints = list(pool.map(experiment, rates))
        np.testing.assert_allclose(endpoints, 2*np.exp(-np.asarray(rates)), atol=3e-5)
        assert endpoints[:4] == endpoints[4:]
        with xs.Model.from_text("x'=1\n@ total=2,dt=.125,bound=.5\ndone", backend="rust") as m:
            try:
                m.run()
            except xs.EngineError as error:
                assert error.diagnostics["status"] == "bound"
                assert len(error.trajectory) > 0
                assert error.trajectory.t[-1] <= error.diagnostics["achieved_time"]
            else:
                raise AssertionError("bounded run unexpectedly completed")
            assert len(m.run(total=.25)) == 3
        with xs.Model.from_text("x'=v\nv'=-x\ninit x=1\n@ dt=.00001,total=9,nout=1000\ndone", backend="rust") as m:
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                running = pool.submit(m.run)
                end = time.monotonic() + 10
                while not m.cancel() and not running.done() and time.monotonic() < end:
                    time.sleep(.001)
                try:
                    running.result(timeout=10)
                except xs.EngineError as error:
                    assert error.diagnostics["status"] == "cancelled"
                    assert len(error.trajectory) == error.diagnostics["rows"]
                else:
                    raise AssertionError("cancellation did not reach the Rust worker")
            assert len(m.run(total=.00002, nout=1)) == 3
        try:
            xs.Model.from_text("kernel convolution\nx'=z\ndone", backend="rust")
        except xs.EngineError as error:
            assert str(error)
        else:
            raise AssertionError("unsupported source was accepted")


if __name__ == "__main__":
    main()

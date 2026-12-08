"""Compare persistent and process scientific reports and replay MCP results."""
from contextlib import closing
import hashlib
from pathlib import Path
import tempfile

import numpy as np
import xpplab as xs
from xpplab.mcp.session import Session


MODEL = "par u=1\nx'=-2*x+u\ninit x=.5\n@ dt=.125,total=1\ndone\n"


def main():
    with xs.Model.from_text(MODEL, backend="rust") as native, xs.Model.from_text(
            MODEL, backend="rust", transport="cli") as cli:
        for operation in (lambda m: m.linearization_report("u"), lambda m: m.jacobian_report(),
                          lambda m: m.branch_report("u", .1, 8)):
            returned = [operation(m) for m in (native, cli)]
            assert [r.pop("transport") for r in returned] == ["native","cli"]
            assert returned[0] == returned[1]
        system = native.linearization_report("u")
        np.testing.assert_allclose(system["a"], [[-2]], atol=1e-8)
        np.testing.assert_allclose(system["b"], [1], atol=1e-8)
        np.testing.assert_allclose(system["steady_sensitivity"], [.5], atol=1e-8)
        assert system["controllability_rank"] == system["observability_rank"] == 1
        jac = native.jacobian_report()
        assert jac["automatic"] == [[-2.0]]
        for p in native.branch_report("u", .1, 8)["points"]:
            assert abs(2*p["state"][0]-p["parameter"]) < 1e-8

    inc = "par k=3\n"
    with xs.Model.from_text("#include coeff.ode\nx'=k\ndone", backend="rust", resources={"coeff.ode": inc}) as m:
        assert m.dependencies == {"coeff.ode":hashlib.sha256(inc.encode()).hexdigest()}
        np.testing.assert_array_equal(m.rhs(), [3.])
    with tempfile.TemporaryDirectory() as work, closing(Session(workdir=Path(work))) as session:
        hybrid = "x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=1\ndone"
        for transport in ("native", "cli"):
            with xs.Model.from_text(hybrid, backend="rust", transport=transport) as model:
                sol = model.run()
                assert sol.event == 1 and sol.diagnostics["status"] == "event"
                assert abs(sol.diagnostics["achieved_time"]-.37) < 1e-12
        stopped = session.simulate(hybrid, backend="rust")
        assert stopped["transport"] == "native" and stopped["termination"] == "event"
        results = [session.linearize(MODEL, inputs=["u"], backend="rust"),
                   session.continuation(MODEL, parameter="u", settings={"nmax":8,"ds":.1}, backend="rust")]
        for out in results:
            assert out["backend"] == "rust" and out["transport"] == "native" and Path(out["csv"]).is_file()
            ns = {}
            exec(out["python"], ns)
            try:
                report = ns["report"]
                for k, v in report.items():
                    assert v == out[k], k
            finally:
                ns["m"].close()
    print("Both transports match for control, AD and continuation; verified independent MCP replays")


if __name__ == "__main__":
    main()

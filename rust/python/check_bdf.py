"""Exercise an extracted optional BDF executable with the public Python model API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bdf", type=Path, required=True)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--native-library", type=Path)
    parser.add_argument("--installed", action="store_true", help="use the installed package")
    args = parser.parse_args()
    if not args.installed:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python/src"))
    import xpplab as xs

    os.environ["XPPLAB_BDF"] = str(args.bdf.resolve(strict=True))
    clients = [dict(transport="cli", rust_executable=args.cli.resolve(strict=True))]
    if args.native_library or args.installed:
        clients.append(dict(transport="native", rust_library=args.native_library))
    source = "par k=2,u=1\nx'=-k*x+u\naux slope=-k*x+u\ninit x=2\ndone\n"
    grid = [0., .0125, .15, .55, 1.]
    digest = hashlib.sha256(source.encode()).hexdigest()
    stats = []
    with tempfile.TemporaryDirectory() as work:
        for i, client in enumerate(clients):
            path = Path(work)/f"source{i}.ode"
            path.write_bytes(source.encode())
            with xs.load(path, backend="rust", **client) as model:
                path.write_bytes(b"x'=0\ndone")  # The loaded experiment owns its source.
                model.set(k=4, u=-2, x=.75)
                for solver in ("dense", "sparse"):
                    report = model.bdf_report(grid, linear_solver=solver, rtol=1e-8, atol=1e-11)
                    assert report["backend"]=="rust-diffsol-bdf" and report["transport"]=="subprocess"
                    assert report["source_sha256"]==digest and report["status"]=="completed"
                    assert report["time"]==grid and report["columns"]==["x"]
                    assert report["parameter_values"]==[4,-2] and report["initial_values"]==[.75]
                    expected = -.5 + 1.25*np.exp(-4*np.array(grid))
                    error = np.max(np.abs(np.asarray(report["states"])[:,0]-expected))
                    assert error<2e-6
                    assert report["auxiliary_columns"] == ["slope"]
                    np.testing.assert_allclose(np.asarray(report["auxiliary_values"])[:, 0], -4*expected-2, atol=8e-6)
                    stats.append(dict(client=client["transport"],solver=solver,maximum_error=error))
                for kwargs, status in (({"max_steps":1},"step_limit"),({"deadline_ms":0},"deadline")):
                    partial = model.bdf_report(grid, **kwargs)
                    assert partial["status"]==status and partial["time"]==[0.] and partial["states"]==[[.75]]
                assert model.get("k")==4 and model.rhs()[0]==-5
                precise = np.nextafter(1.401247198721137, 2.)
                model.set(k=precise, x=precise)
                report=model.bdf_report([0., .00001], deadline_ms=0)
                assert report["parameter_values"][0]==precise and report["initial_values"]==[precise]
                for invalid in ([1., 1.], [0,1,1], [3,10004], range(65_537)):
                    try:
                        model.bdf_report(invalid)
                    except ValueError:
                        continue
                    raise AssertionError("invalid grid accepted")
            shifted = "x'=-40*(x-t*t)+2*t\ninit x=4\naux obs=x+t\naux rate=-40*(x-t*t)+2*t\ndone"
            with xs.Model.from_text(shifted, backend="rust", **client) as model:
                # The decimal grid would overflow the Windows process command-line limit.
                times = np.linspace(-2., 4., 8193)
                for solver in ("dense", "sparse"):
                    report = model.bdf_report(times, linear_solver=solver, rtol=1e-9, atol=1e-12)
                    assert report["status"] == "completed" and report["time_origin"] == -2
                    assert report["requested_endpoint"] == 4 and report["solver_time"] == 4
                    assert report["auxiliary_columns"] == ["obs", "rate"]
                    np.testing.assert_array_equal(report["time"], times)
                    np.testing.assert_allclose(np.asarray(report["states"])[:,0], times**2, atol=4e-8, rtol=0)
                    np.testing.assert_allclose(report["auxiliary_values"], np.column_stack((times**2+times, 2*times)), atol=2e-6, rtol=0)
            for radicand, prefix in [("2-t", []), ("3.55-t", [3., 3.5])]:
                with xs.Model.from_text(f"x'=-x\ninit x=1\naux q=sqrt({radicand})\ndone", backend="rust", **client) as model:
                    report = model.bdf_report([3., 3.5, 3.75, 4.])
                    assert report["status"] == "model_failure" and report["time"] == prefix
                    assert len(report["states"]) == len(report["auxiliary_values"]) == len(prefix)
            fast = "x'=-7000*y\ny'=7000*x\ninit x=1,y=0\ndone"
            with xs.Model.from_text(fast, backend="rust", **client) as model, ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(model.bdf_report, [0,10000.], rtol=1e-10)
                for _ in range(5000):
                    if model.cancel():
                        break
                    if future.done():
                        raise AssertionError("BDF ended before cancellation")
                    time.sleep(.001)
                partial = future.result(timeout=30)
                assert partial["status"]=="cancelled" and partial["states"]==[[1,0]]
                assert not model.cancel() and model.bdf_report([0,.0001])["status"]=="completed"
            if client["transport"]=="native":
                with xs.Model.from_text("#include rates.inc\nx'=k\ndone", backend="rust",
                                        resources={"rates.inc":"par k=2"}, **client) as model:
                    try:
                        model.bdf_report(grid)
                    except xs.EngineError as e:
                        assert "self-contained" in str(e)
                    else:
                        raise AssertionError("external dependency identity was lost")
    print(json.dumps({"bdf":os.environ["XPPLAB_BDF"],"cases":stats,"partial":["step_limit","deadline","cancelled"]}))


if __name__=="__main__":
    main()

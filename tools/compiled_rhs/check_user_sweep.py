"""Verify an ordinary shipped model, compiler fallback and analytical trajectories."""
import argparse
import csv
import math
from pathlib import Path
import sys

import numpy as np
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from run_compiled_model import checked_model, check_expression, sweep
from xpplab.batch import run_batch
from benchmark_compiled_rhs import fixture


def main(probe, compiler):
    with TemporaryDirectory() as temporary:
        for expression in ("1 2", "k x", "sin x", "sin()", "x(1)", "(x", "2**3", "x//2", "2e999"):
            try:
                check_expression(expression, {"x", "k", "t"})
            except ValueError:
                continue
            raise AssertionError(f"malformed expression accepted: {expression!r}")
        check_expression("-(k * t) + sin(-x) / 2e-2", {"x", "k", "t"})
        work = Path(temporary)
        oscillator = ROOT / "examples/classics/oscillator.ode"
        gains = [0.8, 1., 1.2]
        result = sweep(oscillator, "k", gains, probe, compiler, work / "compiled")
        assert all(row["backend"] == "compiled" for row in result["trials"])
        for row in csv.DictReader((work / "compiled/sweep.csv").open()):
            k, t = float(row["parameter_value"]), float(row["t"])
            w = math.sqrt(k - 0.1**2)
            exact = math.exp(-0.1*t)*(math.cos(w*t) + 0.1/w*math.sin(w*t))
            assert abs(float(row["x"]) - exact) < 3e-6
        fallback = sweep(oscillator, "k", gains, probe, "xpplab-no-such-compiler", work / "fallback")
        assert all(row["backend"] == "interpreter" for row in fallback["trials"])
        assert (work / "fallback/sweep.csv").read_bytes() == (work / "compiled/sweep.csv").read_bytes()
        unsupported = ROOT / "examples/classics/toggle_switch.ode"
        result2 = sweep(unsupported, "a", [4.], probe, compiler, work / "power")
        assert result2["trials"][0]["backend"] == "interpreter"
        assert "subset" in result2["trials"][0]["reason"]
        interpreted = run_batch(oscillator, work / "ordinary", parameter="k", values=gains)
        assert all(t["backend"] == "interpreter" and t["complete"] for t in interpreted["trials"])
        assert (work / "ordinary/sweep.csv").read_bytes() == (work / "compiled/sweep.csv").read_bytes()
        public = run_batch(oscillator, work / "public", parameter="k", values=gains,
                           backend="compiled", compiler=compiler, probe=probe)
        assert all(t["backend"] == "compiled" and t["complete"] for t in public["trials"])
        assert (work / "public/sweep.csv").read_bytes() == (work / "ordinary/sweep.csv").read_bytes()
        no_compiler = run_batch(oscillator, work / "nocc", backend="compiled",
                                compiler="xpplab-no-such-compiler", probe=probe)
        assert no_compiler["trials"][0]["reason"] == "system compiler unavailable"
        unavailable = run_batch(oscillator, work / "nohelper", backend="compiled")
        assert unavailable["trials"][0]["reason"] == "compiled helper unavailable"
        one = run_batch(oscillator, work / "single", backend="compiled", compiler=compiler, probe=probe)
        assert one["trials"][0]["backend"] == "compiled"
        assert one["trials"][0]["trace_sha256"] == interpreted["trials"][1]["trace_sha256"]
        bounded = work / "bound.ode"
        bounded.write_text("x'=2000\ninit x=0\n@ total=100,dt=1,meth=rungekutta\ndone\n")
        partial = run_batch(bounded, work / "partial", backend="compiled", compiler=compiler, probe=probe)
        row = partial["trials"][0]
        assert not partial["complete"] and row["backend"] == "interpreter"
        assert row["reference_diagnostics"]["status"] == "bound" and 0 < row["rows"] < 101
        repeat = run_batch(oscillator, work / "replay", backend="compiled", compiler=compiler, probe=probe)
        assert one["trials"][0]["trace_sha256"] == repeat["trials"][0]["trace_sha256"]
        updated = work / "edit.ode"
        updated.write_bytes(oscillator.read_bytes().replace(b"-(k*x+c*v)/m", b"-(2*k*x+c*v)/m"))
        edit = run_batch(updated, work / "changed", backend="compiled", compiler=compiler, probe=probe)
        assert edit["kernel_key"] != one["kernel_key"]
        assert edit["trials"][0]["trace_sha256"] != one["trials"][0]["trace_sha256"]
        chain = work / "advection.ode"
        chain.write_text(fixture("advection", 128), encoding="ascii")
        gains = [4., 8., 12.]
        large = run_batch(chain, work / "large", backend="compiled", compiler=compiler, probe=probe,
                          parameter="gain", values=gains)
        assert all(t["backend"] == "compiled" and t["compiled_calls"] for t in large["trials"])
        initial = np.asarray([float(i < 128 // 3) for i in range(128)])
        eigenvalues = np.exp(-2j * np.pi * np.arange(128) / 128) - 1
        with (work / "large/sweep.csv").open() as f:
            endpoints = [r for r in csv.DictReader(f) if float(r["t"]) == 6.]
        assert len(endpoints) == len(gains)
        for gain, row in zip(gains, endpoints):
            expected = np.fft.ifft(np.fft.fft(initial) * np.exp(.1*gain*6*eigenvalues)).real
            np.testing.assert_allclose([float(row[f"u{i}"]) for i in range(128)], expected,
                                       atol=7e-8, rtol=0)
        data = oscillator.read_bytes()
        for outside in (b"include other.ode", b"aux energy=x*x", b"global 1 x {v=0}"):
            try:
                checked_model(outside + b"\n" + data, "k")
            except ValueError:
                continue
            raise AssertionError(f"out-of-scope construct admitted: {outside!r}")
        print("Native and checked compiled sweeps matched the oscillator and 128-state analytical references. "
              "Fallback, partial output, replay, source edits and model refusals passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--compiler", default="gcc")
    args = parser.parse_args()
    main(args.probe, args.compiler)

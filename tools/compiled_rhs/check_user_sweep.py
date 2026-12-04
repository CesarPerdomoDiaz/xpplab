"""Verify an ordinary shipped model, compiler fallback and analytical trajectories."""
import argparse
import csv
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from run_compiled_model import checked_model, check_expression, sweep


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
        data = oscillator.read_bytes()
        for outside in (b"include other.ode", b"aux energy=x*x", b"global 1 x {v=0}"):
            try:
                checked_model(outside + b"\n" + data, "k")
            except ValueError:
                continue
            raise AssertionError(f"out-of-scope construct admitted: {outside!r}")
        print("Three oscillator sweeps matched the interpreter and exact displacement; "
              "both interpreter fallbacks and three model refusals passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--compiler", default="gcc")
    args = parser.parse_args()
    main(args.probe, args.compiler)

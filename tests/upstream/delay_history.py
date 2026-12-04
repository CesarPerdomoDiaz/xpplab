"""Time-domain control for the upstream change to delayed RK stage evaluation."""

import argparse
import json
import math
from pathlib import Path
import tempfile

from compare_corpus import capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    engines = ("stock80", "embedded", "stock842")
    for engine in engines:
        parser.add_argument("--" + engine, required=True, type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    errors = {name: [] for name in engines}
    for dt in (.2, .1, .05):
        # x'=e*x(t-1), x(s)=exp(s) for -1<=s<=0 has x(t)=exp(t).
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "expdelay.ode"
            path.write_text("x'=exp(1)*delay(x,1)\nx(0)=exp(t)\ninit x=1\n"
                            f"@ delay=2,total=3,dt={dt},meth=rungekutta\ndone\n")
            for name in engines:
                status, rows = capture(getattr(args, name).resolve(), path, args.out / str(dt) / name)
                assert status["status"] == "ok" and abs(rows[-1][0]-3) < 1e-6
                err = max(abs(x/math.exp(t)-1) for t, x in rows)
                errors[name].append(err)
    assert errors["stock80"] == errors["embedded"]
    assert errors["stock842"][-1] < 2e-6 and errors["stock80"][-1] > 1e-3
    result = json.dumps(errors, indent=2)
    (args.out / "delay-history.json").write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()

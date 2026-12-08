"""Time public Python model, RHS, trajectory and export calls on both Rust transports."""
import argparse
import hashlib
import json
import platform
import statistics
import tempfile
import time
from pathlib import Path

import numpy as np
import xpplab as xs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    model = Path(__file__).resolve().parents[1] / "qualification/gui/oscillator.ode"
    values = {t: {} for t in ("native", "cli")}
    reference = {}

    def timed(transport, name, operation):
        begin = time.perf_counter_ns()
        result = operation()
        values[transport].setdefault(name, []).append((time.perf_counter_ns()-begin)/1e6)
        return result

    with tempfile.TemporaryDirectory() as work:
        csv = Path(work)/"run.csv"
        for i in range(7):
            for transport in (("native", "cli") if i % 2 == 0 else ("cli", "native")):
                # Imported Python, fresh compiled-model owner in an already running interpreter.
                with timed(transport, "load", lambda: xs.load(model, backend="rust", transport=transport)) as r:
                    r.set(k=4, x=.5)
                    for n in range(4):
                        rhs = timed(transport, "warm_rhs", r.rhs)
                        np.testing.assert_array_equal(rhs, [0., -2.])
                    for tag, dt in [("65_rows", .03125), ("4097_rows", 2/4096)]:
                        def run():
                            return r.run(dt=dt, maxstor=5000).to_numpy()
                        data = timed(transport, "integrate_numpy_"+tag, run)
                        digest = hashlib.sha256(data.tobytes()).hexdigest()
                        assert digest == reference.setdefault(tag, digest)
                    sol = r.run(dt=2/4096, maxstor=5000)
                    timed(transport, "export_existing_4097_rows", lambda: sol.to_csv(csv))
                    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
                    assert digest == reference.setdefault("csv", digest)
    summary = {transport: {key: statistics.median(raw) for key, raw in series.items()}
               for transport, series in values.items()}
    receipt = {"platform": platform.platform(), "architecture": platform.machine(),
               "python": platform.python_version(), "numpy": np.__version__, "unit": "ms",
               "source_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
               "digests": reference, "median": summary, "samples": values}
    args.out.write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

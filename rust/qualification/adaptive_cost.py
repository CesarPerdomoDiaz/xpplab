"""Measure end-to-end Python cost, including transfer of the orbit report.

Use a release build, set XPPLAB_RUST_LIBRARY and run once per N and mode
in a fresh interpreter. The process high-water mark includes Python and
NumPy, the library and any arrays retained by the runtime.
"""
import argparse
import json
from statistics import median
import time

import psutil
import xpplab as xs


SOURCE = "g=.12*(1-x*x-y*y)\nw=1+.8*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("segments", type=int, choices=[16, 32, 64])
    parser.add_argument("moves", type=int, choices=[0, 2])
    args = parser.parse_args()
    process = psutil.Process()
    initial_rss = process.memory_info().rss
    start = time.perf_counter()
    with xs.Model.from_text(SOURCE, backend="rust", transport="native") as model:
        prepared = time.perf_counter()
        times = []
        for _ in range(12):
            t = time.perf_counter()
            report = model.periodic_collocation(10.4, segments=args.segments, grid=1024, tol=1e-11,
                                                refinements=0, redistributions=args.moves)
            times.append(1000*(time.perf_counter()-t))
            assert report["termination"] == "completed"
            evaluations = report["evaluations"]
            del report
        info = process.memory_info()
    print(json.dumps(dict(segments=args.segments, moves=args.moves, evaluations=evaluations,
                          load_ms=1000*(prepared-start), first_ms=times[0], warm_ms=median(times[1:]),
                          initial_rss_bytes=initial_rss, final_rss_bytes=info.rss,
                          peak_working_set_bytes=getattr(info, "peak_wset", None))))


if __name__ == "__main__":
    main()

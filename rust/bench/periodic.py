"""Time repeated native RK4 trajectories and the full mesh turning-point workflow.

Use a release build. C and Rust compare the same initial-value problems.
The optional previous Rust library must expose the same mesh report schema.
All timed runs are validated, including the complete returned trajectories.
"""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import platform
import statistics
import time

import numpy as np
import xpplab

ROOT = Path(__file__).resolve().parents[2]
PRISM = ROOT / "examples/studies/square-prism-galloping/prism.ode"
CASES = {
    "square_prism": (PRISM, dict(wind=45., q=11.)),
    "goodwin": (ROOT / "examples/classics/goodwin.ode", {}),
    "van_der_pol": (ROOT / "examples/classics/vanderpol.ode", dict(mu=5.)),
}
STEPS = 8192
DT = 1 / 256


def digest(blob):
    return sha256(blob).hexdigest()


def measure(operations, repeats, validate):
    """Warm separately, then rotate order and alternate forward and reverse."""
    keys = list(operations)
    elapsed = {key: [] for key in keys}
    orders = []
    for trial in range(repeats + 1):
        split = trial % len(keys)
        order = keys[split:] + keys[:split]
        if len(keys) > 2 and trial % 2:
            order.reverse()
        orders.append(order)
        for key in order:
            start = time.perf_counter_ns()
            output = operations[key]()
            delta = (time.perf_counter_ns() - start) / 1e6
            validate(key, output)
            elapsed[key].append(delta)
            del output
    result = {}
    for key, (first, *values) in elapsed.items():
        median = statistics.median(values)
        result[key] = dict(first_ms=first, median_ms=median, samples_ms=values,
                           mad_ms=statistics.median(abs(t - median) for t in values))
    return dict(order=orders, timings=result)


def trajectories(args, path, overrides):
    settings = dict(maxstor=STEPS + 64, total=STEPS * DT, dt=DT, nout=1,
                    meth="rungekutta", **overrides)
    signatures = {}
    times = np.arange(STEPS + 1, dtype=np.float64) * DT

    def check(key, trajectory):
        cells = np.column_stack([trajectory.t, *[trajectory[k] for k in variables]])
        assert cells.shape == (STEPS + 1, len(variables) + 1)
        assert np.isfinite(cells).all()
        np.testing.assert_array_equal(cells[:, 0], times)
        signature = dict(storage=digest(cells.astype("<f4").tobytes()),
                         full=digest(cells.astype("<f8").tobytes()))
        assert signatures.setdefault(key, signature) == signature

    with ExitStack() as stack:
        models = {"c": stack.enter_context(xpplab.load(path, engine_library=args.engine, backend="c"))}
        variables = list(models["c"].variables)
        for key in ("stack", "register"):
            models[key] = stack.enter_context(xpplab.load(
                path, backend="rust", transport="native", rust_library=args.library, evaluator=key))
        for model in models.values():
            assert [v.upper() for v in model.variables] == [v.upper() for v in variables]
            model.set(**settings)
        report = measure({name: model.run for name, model in models.items()}, args.repeats, check)
    assert len({data["storage"] for data in signatures.values()}) == 1
    assert signatures["stack"]["full"] == signatures["register"]["full"]
    return dict(**report, source_sha256=digest(path.read_bytes()), settings=settings,
                rows=STEPS + 1, fixed_steps=STEPS, variables=variables, digests=signatures)


def branch(args, method, count):
    options = {"--method": method, "--segments": count, "--grid": 256, "--period": 2*np.pi,
               "--vary": "wind", "--ds": .4, "--steps": 28, "--turn-tol": 1e-6, "--tol": 1e-12}
    signature = {}
    libraries = {"current": args.library}
    if args.previous:
        libraries["previous"] = args.previous

    def check(key, report):
        assert report["termination"] == "completed" and len(report["points"]) == 28
        assert report["segments"] == count and report["fold_brackets"] == [[25, 26]]
        turn, = report["turn_localization"]["turns"]
        assert turn["kind"] == "maximum" and turn["width"] <= 1e-6
        assert abs(turn["point"]["parameter"] - 54.58189367658) < 1e-4
        payload = json.dumps(report, sort_keys=True, allow_nan=False).encode("utf-8")
        data = dict(work_units=report["work_units"], report_sha256=digest(payload))
        assert signature.setdefault(key, data) == data

    with ExitStack() as stack:
        models = {k: stack.enter_context(xpplab.load(PRISM, backend="rust", transport="native",
                                                    rust_library=library))
                  for k, library in libraries.items()}
        for model in models.values():
            model.set(wind=45., q=4.5)
        runs = {k: (lambda m=m: m.scientific_report("mesh-branch", options))
                for k, m in models.items()}
        report = measure(runs, args.repeats, check)
    assert all(v == signature["current"] for v in signature.values())
    return dict(**report, source_sha256=digest(PRISM.read_bytes()), options=options,
                settings=dict(wind=45., q=4.5), **signature["current"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("use at least three repetitions")
    if args.previous and args.previous.samefile(args.library):
        parser.error("select two different native libraries")
    data = dict(platform=platform.platform(), processor=platform.processor(), python=platform.python_version(),
                numpy=np.__version__, repetitions=args.repeats,
                binaries={k: digest(v.read_bytes()) for k, v in vars(args).items()
                          if v and k in ("engine", "library", "previous")})
    data["rk4"] = {key: trajectories(args, *case) for key, case in CASES.items()}
    data["mesh"] = [branch(args, "multiple", 8)] + [
        branch(args, "collocation", n) for n in (16, 32, 64, 128)]
    args.out.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

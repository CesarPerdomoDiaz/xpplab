"""Compare the initial SBML importer against the official semantic suite."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from sbml_scope import inventory
from xpplab import EngineError, Model
from xpplab.sbml import _compile_sbml


def _names(text):
    return [name.strip() for name in text.split(",") if name.strip()]


def _c_run(source, dt, end, capacity):
    with Model.from_text(source) as model:
        return model.run(meth="cvode", dt=dt, total=end, tol=1e-10, atol=1e-12,
                         bound=1e30, maxstor=capacity)


def compare_case(directory, case, translated, simulate=_c_run):
    with (directory / f"{case}-settings.txt").open(encoding="utf-8-sig") as stream:
        settings = dict((key.strip(), value.strip())
                        for key, value in (line.split(":", 1) for line in stream if ":" in line))
    names = _names(settings["variables"])
    amounts = set(_names(settings["amount"]))
    concentrations = set(_names(settings["concentration"]))
    columns = {}
    for name in names:
        mapping = (translated.amounts if name in amounts else
                   translated.concentrations if name in concentrations else translated.values)
        if name not in mapping:
            raise ValueError(f"no output column for {name}")
        columns[name] = mapping[name]

    with (directory / f"{case}-results.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header = [name.strip() for name in next(reader)]
        if not header or header[0].lower() != "time" or header[1:] != names:
            raise ValueError("reference CSV columns differ from the settings")
        reference = np.array([[float(value) for value in row] for row in reader])
    times, expected = reference[:, 0], reference[:, 1:]
    absolute, relative = float(settings["absolute"]), float(settings["relative"])
    steps = int(settings["steps"])
    dt = float(settings["duration"]) / steps
    grid = times / dt
    indices = np.rint(grid).astype(int)
    if (len(times) != steps + 1 or times[0] < 0 or
            not np.allclose(grid, indices, rtol=0, atol=2e-7)):
        raise ValueError("reference times are outside the fixed output grid")

    run = simulate(translated.source, dt, float(times[-1]), int(indices[-1]) + 3)
    if len(run) <= indices[-1]:
        raise ValueError(f"only {len(run)} XPPAUT output rows, need {indices[-1] + 1}")
    if not np.allclose(run["T"][indices], times, rtol=2e-7, atol=abs(dt) * 2e-7):
        raise ValueError("XPPAUT produced different output times")
    actual = np.column_stack([run[col][indices] for col in columns.values()])
    if not np.isfinite(actual).all():
        raise ValueError("nonfinite XPPAUT output")
    error = np.abs(actual - expected)
    allowed = absolute + relative * np.abs(expected)
    largest = float(np.max(error))
    if np.any(error > allowed):
        row, col = np.argwhere(error > allowed)[0]
        raise ValueError(f"{names[col]} at t={times[row]:g}: XPPAUT {actual[row, col]:g}, "
                         f"reference {expected[row, col]:g}, allowed {allowed[row, col]:g}")
    return largest


def verify(suite):
    cases = inventory(suite)
    for case, record in cases.items():
        directory = suite / case
        path = directory / f"{case}-sbml-l3v2.xml"
        expected_supported = not record["refusals"]
        if not path.is_file():
            record["status"] = "no_variant"
            continue
        try:
            translated = _compile_sbml(path)
        except ValueError as error:
            record["status"] = "unexpected_refusal" if expected_supported else "refused"
            record["diagnostic"] = str(error)
            continue
        if not expected_supported:
            record["status"] = "unexpected_acceptance"
            continue
        record["ode_sha256"] = hashlib.sha256(translated.source.encode("utf-8")).hexdigest()
        try:
            record["max_absolute_error"] = compare_case(directory, case, translated)
            record["status"] = "passed"
        except (ValueError, KeyError, EngineError) as error:
            record["status"] = "comparison_failed"
            record["diagnostic"] = str(error)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="SBML Test Suite cases/semantic directory")
    parser.add_argument("output", type=Path, help="JSON report with models, hashes and results")
    args = parser.parse_args()
    cases = verify(args.suite)
    counts = Counter(record["status"] for record in cases.values())
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"counts": counts, "cases": cases}, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(counts, sort_keys=True))
    return int(any(counts[key] for key in ("comparison_failed", "unexpected_refusal",
                                          "unexpected_acceptance")))


if __name__ == "__main__":
    raise SystemExit(main())

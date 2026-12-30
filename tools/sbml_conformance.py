"""Compare the initial SBML importer against the official semantic suite."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from import_observations import require_trajectory
from sbml_scope import inventory
from xpplab import EngineError, Model
from xpplab.sbml import _compile_sbml


def _names(text):
    return [name.strip() for name in text.split(",") if name.strip()]


def _c_run(source, dt, end, capacity):
    with Model.from_text(source) as model:
        return model.run(meth="cvode", dt=dt, total=end, tol=1e-10, atol=1e-12,
                         bound=1e30, maxstor=capacity)


def compare_case(directory, case, translated, simulate=_c_run, *, backend="native", report=None):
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
        header = [name.strip() for name in next(reader, ())]
        if not header or header[0].lower() != "time" or header[1:] != names:
            raise ValueError("reference CSV columns differ from the settings")
        reference = np.array([[float(value) for value in row] for row in reader])
    absolute, relative = float(settings["absolute"]), float(settings["relative"])
    start, duration = float(settings["start"]), float(settings["duration"])
    steps = int(settings["steps"])
    if (not np.isfinite([absolute, relative, start, duration]).all() or
            min(absolute, relative, start) < 0 or duration <= 0 or steps <= 0):
        raise ValueError("invalid reference tolerances or time settings")
    if reference.shape != (steps + 1, len(header)) or not np.isfinite(reference).all():
        raise ValueError("incomplete or nonfinite reference trajectory")
    times, expected = reference[:, 0], reference[:, 1:]
    dt = duration / steps
    if dt == 0 or not np.isfinite((start + duration) / dt):
        raise ValueError("unrepresentable reference time grid")
    # Comparing each timestamp only to its nearest integer would admit a
    # duplicate time in place of a missing sample. Check every declared step.
    first = round(start / dt)
    indices = first + np.arange(steps + 1)
    if (abs(start / dt - first) > 2e-7 or times[0] < 0 or
            not np.allclose(times / dt, indices, rtol=0, atol=2e-7)):
        raise ValueError("reference times are outside the fixed output grid")

    run = simulate(translated.source, dt, float(times[-1]), int(indices[-1]) + 3)
    method = "cvode" if backend == "native" else "dopri5"
    require_trajectory(run, dt * np.arange(indices[-1] + 1), backend=backend,
                       method=method, rtol=2e-7, atol=abs(dt) * 2e-7)
    diagnostics = run.diagnostics
    tolerances = (("effective_rtol", "effective_atol") if backend == "native" else ("rtol", "atol"))
    if [diagnostics.get(key) for key in tolerances] != [1e-10, 1e-12]:
        raise ValueError(f"{backend} {method} used different integration tolerances")
    if not np.allclose(run["T"][indices], times, rtol=2e-7, atol=abs(dt) * 2e-7):
        raise ValueError("XPPAUT produced different output times")
    actual = np.column_stack([run[col][indices] for col in columns.values()])
    if not np.isfinite(actual).all():
        raise ValueError("nonfinite XPPAUT output")
    error = np.abs(actual - expected)
    allowed = absolute + relative * np.abs(expected)
    if not np.isfinite(error).all() or not np.isfinite(allowed).all():
        raise ValueError("nonfinite error or tolerance in reference comparison")
    largest = float(np.max(error))
    if np.any(error > allowed):
        row, col = np.argwhere(error > allowed)[0]
        raise ValueError(f"{names[col]} at t={times[row]:g}: XPPAUT {actual[row, col]:g}, "
                         f"reference {expected[row, col]:g}, allowed {allowed[row, col]:g}")
    if report is not None:
        report.update(samples=len(times), observations=int(actual.size), variables=names,
                      first_time=float(times[0]), last_time=float(times[-1]),
                      method=method, termination=diagnostics["status"])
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
            record["max_absolute_error"] = compare_case(directory, case, translated, report=record)
            record["status"] = "passed"
        except (ValueError, KeyError, EngineError) as error:
            record["status"] = "comparison_failed"
            record["diagnostic"] = str(error)
    return cases


def _matches_archived_xml(path, recorded, expected):
    """Match the exact Windows checkout in cycle-iv-imports.json.

    All 292 pinned Git blobs use LF. The archive used autocrlf=true. Recreate
    that one lossless checkout transform only for LF-only files, keeping the
    report's original byte hash and detecting changes since inventory.
    """
    if path is None:
        return recorded == expected
    if not path.is_file():
        return False
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != recorded:
        return False
    if b"\r" not in source:
        source = source.replace(b"\n", b"\r\n")
    return hashlib.sha256(source).hexdigest() == expected


def pinned_mismatches(cases, suite=None):
    """Check coverage and identity independently of the current subset classifier."""
    archive = Path(__file__).resolve().parents[1] / "rust/qualification/cycle-iv-imports.json"
    baseline = json.loads(archive.read_text(encoding="utf-8"))
    if baseline["suite_revision"] != "cf38585fac5de8e0e90112febb62851ee2181816" or len(baseline["sbml"]) != 292:
        raise ValueError("the archived SBML reference must contain all 292 qualified models")
    failures = []
    counts = Counter(record["status"] for record in cases.values())
    if counts != {"passed": 292, "refused": 1400, "no_variant": 131}:
        failures.append("expected 292 passes, 1400 explicit refusals and 131 cases without a Level 3 Version 2 variant")
    for case, expected in baseline["sbml"].items():
        actual = cases.get(case, {})
        if actual.get("status") != "passed":
            failures.append(f"{case}: previously qualified model did not pass")
        elif not _matches_archived_xml(
                suite / case / f"{case}-sbml-l3v2.xml" if suite is not None else None,
                actual["source_sha256"], expected["xml_sha256"]):
            failures.append(f"{case}: official model XML changed")
        elif actual["ode_sha256"] != expected["source_sha256"]:
            failures.append(f"{case}: generated XPPAUT source changed")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="SBML Test Suite cases/semantic directory")
    parser.add_argument("output", type=Path, help="JSON report with models, hashes and results")
    parser.add_argument("--check-pinned", action="store_true",
                        help="require the complete pinned suite and match previously qualified XML and ODE hashes")
    args = parser.parse_args()
    cases = verify(args.suite)
    counts = Counter(record["status"] for record in cases.values())
    report = {"counts": counts, "cases": cases}
    if args.check_pinned:
        report["pinned_mismatches"] = pinned_mismatches(cases, args.suite)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(counts, sort_keys=True))
    if report.get("pinned_mismatches"):
        print("\n".join(report["pinned_mismatches"][:10]))
        return 1
    return int(any(counts[key] for key in ("comparison_failed", "unexpected_refusal",
                                          "unexpected_acceptance")))


if __name__ == "__main__":
    raise SystemExit(main())

"""Replay the complete SBML and NeuroML importer studies from local references."""

import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SUITE_REVISION = "cf38585fac5de8e0e90112febb62851ee2181816"
# Sorted case names, each followed by settings, L3V2 model (when present)
# and results. The fixed digest protects tolerances and observations too.
SUITE_SHA256 = "d44e2db8c5219d3e55d495a2ad3538b44d69fb02ad2d2c6cea43aca126cd48e0"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def suite_digest(suite):
    digest = hashlib.sha256()
    for folder in sorted(suite.iterdir()):
        if not folder.is_dir():
            continue
        for suffix in ("settings.txt", "sbml-l3v2.xml", "results.csv"):
            path = folder / f"{folder.name}-{suffix}"
            if path.is_file():
                data = path.read_bytes().replace(b"\r\n", b"\n")
                digest.update(path.name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def sbml_totals(report):
    cases = report["cases"]
    counts = Counter(row["status"] for row in cases.values())
    if (report["pinned_mismatches"] or counts != report["counts"]
            or counts != {"passed": 292, "refused": 1400, "no_variant": 131}):
        raise ValueError("the pinned SBML inventory changed")
    totals = Counter()
    for case, row in cases.items():
        if row["status"] == "refused" and (not row["refusals"] or not row.get("diagnostic")):
            raise ValueError(f"{case}: missing refusal reason")
        if row["status"] != "passed":
            continue
        if (row["termination"] != "completed" or row["method"] != "cvode"
                or row["samples"] * len(row["variables"]) != row["observations"]):
            raise ValueError(f"{case}: incomplete SBML results")
        totals.update(samples=row["samples"], observations=row["observations"])
    if totals != {"samples": 13562, "observations": 41415}:
        raise ValueError("the pinned SBML sample or observation count changed")
    return {**counts, **totals}


def neuroml_totals(report):
    rows = report["cases"]
    runs = {(r["case"], r["jLEMS_step_ms"]) for r in rows}
    if (len(rows) != 27 or len(runs) != 27 or len({name for name, _ in runs}) != 21
            or sum(map(len, report["units"].values())) != 22):
        raise ValueError("the jLEMS case, refinement or unit inventory changed")
    totals = Counter()
    for row in rows:
        states = 2 if row["component"] == "izhikevich2007Cell" else 1
        if (row["termination"] != "completed" or row["output_points"] != 10001
                or row["jLEMS_points"] != round(100 / row["jLEMS_step_ms"]) + 1
                or row["state_observations"] != row["points_outside_resets"] * states
                or not row["spikes"] == len(row["spike_times_jLEMS_ms"]) == len(row["spike_times_XPPAUT_ms"])):
            raise ValueError(f"{row['case']}: incomplete NeuroML results")
        totals.update(output_points=row["output_points"], jLEMS_points=row["jLEMS_points"],
                      state_observations=row["state_observations"], spikes=row["spikes"],
                      refractory_samples=row.get("refractory_samples", 0))
    if totals != {"output_points": 270027, "jLEMS_points": 15000027, "state_observations": 439536,
                  "spikes": 79, "refractory_samples": 14094}:
        raise ValueError("the pinned jLEMS sample, spike or refractory count changed")
    return {"runs": len(runs), **totals}


def rust_totals(report, c_cases, binaries):
    accepted = {case: row for case, row in c_cases.items() if row["status"] == "passed"}
    if (report["suite_revision"] != SUITE_REVISION or report["binaries"] != binaries
            or report["sbml"].keys() != accepted.keys() or len(accepted) != 292
            or report["sbml_counts"] != {"official-tolerance-pass": 292}):
        raise ValueError("Rust used a different binary or SBML inventory")
    for case, c in accepted.items():
        row = report["sbml"][case]
        if (row["result"] != "official-tolerance-pass" or row["termination"] != "completed"
                or row["method"] != "dopri5" or row["xml_sha256"] != c["source_sha256"]
                or row["source_sha256"] != c["ode_sha256"]
                or any(row[key] != c[key] for key in ("first_time", "last_time", "samples", "observations", "variables"))):
            raise ValueError(f"{case}: Rust did not verify the same SBML observations")
    archive = ROOT / "rust/qualification/cycle-iv-imports.json"
    cells = json.loads(archive.read_text(encoding="utf-8"))["neuroml"]
    columns = {
        "iaf-ref": ["T", "V", "SPIKES", "HOLD", "RESUMEAT", "IMEMB"],
        "iz2007-rs": ["T", "V", "U", "SPIKES", "IMEMB"],
        "iz2007-ib": ["T", "V", "U", "SPIKES", "IMEMB"],
    }
    if report["neuroml"].keys() != cells.keys() or cells.keys() != columns.keys():
        raise ValueError("the Rust NeuroML inventory changed")
    for name, expected in cells.items():
        row = report["neuroml"][name]
        if (any(row[key] != value for key, value in expected.items())
                or row["columns"] != columns[name]
                or row["observations"] != row["rows"] * len(row["columns"])):
            raise ValueError(f"{name}: the Rust NeuroML result changed")
    return {"sbml_observations": sum(r["observations"] for r in report["sbml"].values()),
            "neuroml_table_values": sum(r["observations"] for r in report["neuroml"].values())}


def replay(args):
    # Use this checkout and the supplied C library, even in an environment
    # containing an installed wheel or a different default engine.
    env = os.environ.copy()
    env["XPPLAB_ENGINE"] = str(args.engine.resolve())
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT / "python/src"), env.get("PYTHONPATH"))))
    if suite_digest(args.suite) != SUITE_SHA256:
        raise ValueError(f"expected the unmodified semantic suite at {SUITE_REVISION}")
    tools = ["tools/qualify_imports.py", "tools/sbml_conformance.py", "tools/sbml_scope.py",
             "tools/compare_neuroml_iaf.py", "tools/import_observations.py",
             "python/src/xpplab/sbml.py", "python/src/xpplab/_neuroml.py",
             "python/src/xpplab/model.py", "python/src/xpplab/_engine.py",
             "rust/qualification/cycle-iv-imports.json"]
    binaries = {"engine": sha(args.engine)}
    if args.rust_library:
        tools.extend(["rust/qualification/imported_models.py", "python/tests/test_neuroml_point_cells.py",
                      "python/src/xpplab/rust.py", "python/src/xpplab/_rust_native.py"])
        binaries["library"] = sha(args.rust_library)
    report = {
        "suite_revision": SUITE_REVISION, "suite_sha256": SUITE_SHA256,
        "binaries": binaries, "sources": {name: sha(ROOT / name) for name in tools},
        "versions": {"python": platform.python_version(), "numpy": version("numpy"),
                     "python-libsbml": version("python-libsbml"),
                     "java": subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT,
                                                     text=True).splitlines()[0]},
        "totals": {},
    }
    with TemporaryDirectory() as work:
        def run(script, filename, *options):
            print(f"Running {script}", flush=True)
            target = Path(work) / filename
            subprocess.run([sys.executable, ROOT / script, *options, target], env=env, check=True)
            return json.loads(target.read_text(encoding="utf-8"))

        sbml = run("tools/sbml_conformance.py", "sbml.json", "--check-pinned", args.suite)
        report["totals"]["sbml"] = sbml_totals(sbml)
        report["sbml"] = sbml
        cells = run("tools/compare_neuroml_iaf.py", "neuroml.json", args.jar, "--report")
        report["totals"]["neuroml"] = neuroml_totals(cells)
        report["neuroml"] = cells
        if args.rust_library:
            rust = run("rust/qualification/imported_models.py", "rust.json", "--suite", args.suite,
                       "--engine", args.engine, "--library", args.rust_library, "--output")
            report["totals"]["rust"] = rust_totals(rust, sbml["cases"], binaries)
            report["rust"] = rust
    if (sha(args.engine) != binaries["engine"]
            or (args.rust_library and sha(args.rust_library) != binaries["library"])
            or any(sha(ROOT / name) != digest for name, digest in report["sources"].items())):
        raise ValueError("the engine or importer sources changed during replay")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", required=True, type=Path, help="pinned SBML cases/semantic directory")
    parser.add_argument("--jar", required=True, type=Path, help="jNeuroML 0.14.0 JAR with dependencies")
    parser.add_argument("--engine", required=True, type=Path, help="C engine library")
    parser.add_argument("--rust-library", type=Path, help="also qualify the Rust ABI library")
    parser.add_argument("--output", required=True, type=Path, help="new combined JSON report")
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("--output must be a new file in an existing directory")
    for path in (args.jar, args.engine, args.rust_library):
        if path is not None and not path.is_file():
            parser.error(f"missing input file {path}")
    if not args.suite.is_dir():
        parser.error("missing SBML cases/semantic directory")
    report = replay(args)
    payload = json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n"
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        out.write(payload)
    print(json.dumps(report["totals"], sort_keys=True))


if __name__ == "__main__":
    main()

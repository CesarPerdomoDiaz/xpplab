"""Compare a Node XPPAUT executable with native XPPAUT in isolated folders."""

import argparse
from collections import Counter
import json
import shutil
import sys
import tempfile
from time import perf_counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from golden import compare, models, run_model


BUNDLED = {"ode/lecar", "ode/lorenz", "ode/vdp", "ode/pend", "ode/delay"}


def fixtures(directory, all_models):
    for folder, model in models():
        key = f"{folder}/{model.stem}"
        if all_models or key in BUNDLED:
            yield key, model, True

    for method in ("euler", "rungekutta", "gear", "cvode"):
        model = directory / f"{method}.ode"
        model.write_text(f"x'=-x\ninit x=1\n@ meth={method},dt=.025,total=2\ndone\n")
        yield f"method/{method}", model, True

    table = directory / "table.ode"
    table.write_text("table rate support.tab\nx'=rate(t)-x\n@ dt=.025,total=2\ndone\n")
    (directory / "support.tab").write_text("3\n0\n2\n0\n1\n2\n")
    yield "file/table", table, True

    invalid = directory / "invalid.ode"
    invalid.write_text("x'=missing_symbol\ndone\n")
    yield "error/invalid-expression", invalid, False


def inspect_trace(native, wasm):
    """Find the first differing stored sample in each column."""
    first_by_column = {}
    differing_rows = time_rows = 0
    for index, (left, right) in enumerate(zip(native, wasm)):
        changes = [column for column, (a, b) in enumerate(zip(left, right))
                   if a.hex() != b.hex()]
        if not changes:
            continue
        differing_rows += 1
        time_rows += int(changes[0] == 0)
        for column in changes:
            if column not in first_by_column:
                first_by_column[column] = {
                    "row": index, "native_time": left[0].hex(), "wasm_time": right[0].hex(),
                    "native_value": left[column].hex(), "wasm_value": right[column].hex(),
                }
    return {"differing_rows": differing_rows, "time_coordinate_rows": time_rows,
            "first_by_column": first_by_column}


def qualify(native, node, all_models):
    cases = []
    with tempfile.TemporaryDirectory(prefix="xpplab-node-") as tmp:
        root = Path(tmp)
        synthetic = root / "fixtures"
        synthetic.mkdir()
        for key, model, valid in fixtures(synthetic, all_models):
            results, rows = [], []
            for exe in (native, node):
                with tempfile.TemporaryDirectory(dir=root) as isolated:
                    work = Path(isolated) / "model"
                    shutil.copytree(model.parent, work)
                    started = perf_counter()
                    result, data = run_model(exe, work, work / model.name)
                    result["wall_seconds"] = round(perf_counter() - started, 4)
                    results.append(result)
                    rows.append(data)
            a, b = results
            detail = trace = None
            if a["status"] != b["status"] or a.get("code") != b.get("code"):
                detail = "exit or output status differs"
            elif (a.get("rows"), a.get("cols")) != (b.get("rows"), b.get("cols")):
                detail = "output dimensions differ"
            elif a.get("sha256") != b.get("sha256"):
                detail = compare(*rows, 0.0) or "exact numerical digest differs"
                trace = inspect_trace(*rows)
            elif valid and a["status"] != "ok" and (not all_models or key in BUNDLED
                                                   or key.startswith(("method/", "file/"))):
                detail = "valid fixture did not produce a trajectory"
            elif not valid and a["status"] not in ("exit", "nooutput"):
                detail = "invalid fixture was not rejected"
            cases.append({"case": key, "native": a, "node": b, "difference": detail})
            if trace is not None:
                cases[-1]["trace"] = trace
            print(f"{key}: {detail or a['status']}", flush=True)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--all", action="store_true", help="include all shipped golden fixtures")
    parser.add_argument("--inventory", action="store_true",
                        help="record differences without using them as an equality gate")
    args = parser.parse_args()
    cases = qualify(args.native.resolve(), args.node.resolve(), args.all)
    args.report.write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(Counter("different" if case["difference"] else case["native"]["status"]
                             for case in cases), sort_keys=True))
    return int(not args.inventory and any(case["difference"] for case in cases))


if __name__ == "__main__":
    sys.exit(main())

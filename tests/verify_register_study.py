"""Check coverage, provenance and timing arithmetic without requiring a speedup."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median


def require(condition, message):
    if not condition:
        raise ValueError(message)


def corpus(report):
    rows = report["originals"]
    previous = sum(bool(r.get("previous_register_equal")) for r in rows)
    counts = Counter(r["status"] for r in rows)
    require(len({r["path"] for r in rows}) == len(rows) == 206, "source inventory changed")
    require(counts == {"binary64 CSV equal": 106, "source refused": 71, "ineligible": 29},
            f"review changed coverage {counts}")
    require(previous == report["previous_register_equal"] == report["equal_originals"] == 106,
            "a register or stack comparison is missing")
    contributed = report["contributed"]
    require(len(contributed) == 1 and contributed[0]["path"] == "examples/classics/goodwin.ode"
            and contributed[0]["previous_register_equal"], "missing Goodwin comparison")
    print(f"206 originals, {previous} three-way matches, 71 source refusals, 29 evaluator "
          "exclusions. Goodwin matched separately.")


def ratios(case, data, key, stats):
    pairs = data["measurements"]
    require(len(pairs) == 20 and data["warmup"]["order"] == ["after", "before"],
            f"{case} needs a warmup and 20 pairs")
    values = []
    for i, pair in enumerate(pairs):
        order = ["after", "before"] if i % 2 else ["before", "after"]
        require(pair["order"] == order, f"{case} lost alternating order at pair {i + 1}")
        a, b = pair["before"][key], pair["after"][key]
        require(min(a, b) > 0 and math.isfinite(a + b), f"nonfinite timing in {case}")
        values.append(a / b)
    require(median(values) == stats["paired_ratio"]["median"] and
            sum(x > 1 for x in values) == stats["faster_pairs"], f"inconsistent {case} {key}")
    return median(values)


def timings(report, control):
    engine = hashlib.sha256(Path(os.environ["XPPLAB_ENGINE"]).read_bytes()).hexdigest()
    require(report["engine_sha256"] == engine, "C library changed")
    before, after = (report["binaries"][k] for k in ("before", "after"))
    require((before == after) == control and report["same_binary_control"] == control,
            "wrong build pair")
    cases = {"reaction-diffusion-64", "reaction-diffusion-256", "advection-1000",
             "forced-oscillators-256", "user-function-64", "goodwin", "prism"}
    require(set(report["models"]) == cases and report["repetitions"] == 20,
            "missing benchmark coverage")
    for case, model in report["models"].items():
        require(model["checks"]["rows"] == model["control"]["c_storage"]["rows"],
                f"missing C reference rows in {case}")
        require("run_s" in model["stats"], f"missing trajectory timing in {case}")
        for key, stats in model["stats"].items():
            ratios(case, model, key, stats)
        loaded = model["loaded"]
        require(loaded["batch"] == 8 and len(loaded["rust_binary64_trajectory_sha256"]) == 64,
                f"incomplete loaded-model evidence in {case}")
        ratio = ratios(case, loaded, "run_s", loaded["stats"])
        print(f"{case} loaded paired median {ratio:.4f}x")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("paired", "control", "corpus"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    report = json.loads(args.path.read_text(encoding="utf-8"))
    if args.kind == "corpus":
        corpus(report)
    else:
        timings(report, args.kind == "control")

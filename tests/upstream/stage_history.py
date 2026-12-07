"""Verify the opt-in history on the eleven original fixtures affected by the delay changes."""

import argparse
import json
import math
from pathlib import Path

from compare_corpus import capture, DELAY_DIFFERENCES, DELAY_ROUNDOFF, golden


def observable(key, rows):
    """A late-time physical observable, in each model's own units."""
    late = rows[len(rows)//2:]
    if key in ("ode/fr", "canonical/fp"):
        return "mean optical power", sum(r[4]**2 + r[5]**2 for r in late)/len(late)
    if key == "ode/myret":
        initial = sum(rows[0][1:4])
        return "maximum population balance error", max(abs(sum(r[1:4])-initial) for r in rows)
    if key == "ode/vtst":
        return "late maximum error relative to sin(t)", max(abs(r[1]-r[2]) for r in late)
    if key == "ode/junk":
        return "late mean network activity", sum(sum(r[1:])/ (len(r)-1) for r in late)/len(late)
    if key in DELAY_ROUNDOFF:
        coherence = [abs(sum(complex(math.cos(x), math.sin(x)) for x in r[1:]))/(len(r)-1)
                     for r in late]
        return "late mean phase coherence", sum(coherence)/len(coherence)
    return "late peak-to-peak state excursion", max(r[1] for r in late)-min(r[1] for r in late)


def compare_models(stock, embedded, out):
    report = {}
    for key in sorted(DELAY_DIFFERENCES | DELAY_ROUNDOFF):
        model = golden.UPSTREAM / (key + ".ode")
        rs, expected = capture(stock, model, out / key / "stock842")
        re, actual = capture(embedded, model, out / key / "stage", option="DDEHIST=1")
        assert rs["status"] == re["status"] == "ok", (key, rs, re)
        assert (rs["rows"], rs["columns"]) == (re["rows"], re["columns"])
        assert [r[0] for r in actual] == [r[0] for r in expected]
        absolute = max(abs(a-b) for u, v in zip(expected, actual) for a, b in zip(u, v))
        name, value = observable(key, actual)
        report[key] = {"rows": re["rows"], "columns": re["columns"], "max_abs_difference": absolute,
                       "observable": name, "stage_value": value, "stock842_value": observable(key, expected)[1]}
        print(key, absolute, name, value, flush=True)
    (out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    assert all(r["max_abs_difference"] == 0 for r in report.values()), report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--embedded", type=Path, required=True)
    cli.add_argument("--stock842", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    compare_models(args.stock842.resolve(), args.embedded.resolve(), args.out)

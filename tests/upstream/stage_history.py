"""Verify the opt-in history on the eleven original fixtures affected by the delay changes."""

import argparse
import json
import math
from pathlib import Path
import re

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


def source_grid(model):
    settings = {}
    for line in model.read_text(encoding="latin-1").splitlines():
        if line.lstrip().startswith("@"):
            for name, value in re.findall(r"\b(dt|nout|njmp)\s*=\s*([^\s,]+)", line, re.I):
                settings.setdefault(name.lower(), value)
    return float(settings.get("dt", ".05")), int(settings.get("nout", settings.get("njmp", 1)))


def grid_comparison(stock, embedded, model, key, out, option):
    rs, expected = capture(stock, model, out / "stock842", option=option)
    stage_option = "DDEHIST=1" + ("," + option if option else "")
    result, actual = capture(embedded, model, out / "stage", option=stage_option)
    assert rs["status"] == result["status"] == "ok", (key, rs, result)
    assert (rs["rows"], rs["columns"]) == (result["rows"], result["columns"])
    assert [r[0] for r in actual] == [r[0] for r in expected]
    absolute = max(abs(a-b) for u, v in zip(expected, actual) for a, b in zip(u, v))
    name, value = observable(key, actual)
    return ({"rows": result["rows"], "columns": result["columns"], "max_abs_difference": absolute,
             "observable": name, "stage_value": value, "stock842_value": observable(key, expected)[1]},
            actual)


def compare_models(stock, embedded, out):
    report = {}
    for key in sorted(DELAY_DIFFERENCES | DELAY_ROUNDOFF):
        model = golden.UPSTREAM / (key + ".ode")
        dt, stride = source_grid(model)
        original, coarse_rows = grid_comparison(stock, embedded, model, key, out / key / "original", None)
        refined, fine_rows = grid_comparison(stock, embedded, model, key, out / key / "half-step",
                                             f"dt={dt/2:.17g},nout={stride*2}")
        coarse_times = {r[0] for r in coarse_rows}
        matched = [r for r in fine_rows if r[0] in coarse_times]
        assert [r[0] for r in matched] == [r[0] for r in coarse_rows], key
        report[key] = {"dt": dt, "output_stride": stride, "common_save_times": len(matched),
                       "original": original, "half_step": refined,
                       "matched_half_step_observable": observable(key, matched)[1],
                       "observable_change_at_common_times": observable(key, matched)[1]-original["stage_value"]}
        print(key, original["max_abs_difference"], refined["max_abs_difference"], flush=True)
    (out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for key, model in report.items():
        for grid in ("original", "half_step"):
            assert model[grid]["max_abs_difference"] == 0, (key, grid, model[grid])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--embedded", type=Path, required=True)
    cli.add_argument("--stock842", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    compare_models(args.stock842.resolve(), args.embedded.resolve(), args.out)

"""Check the browser's physical bifurcations against native Python continuation."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import xpplab

ROOT = Path(__file__).resolve().parents[2]


def rows(directory, browser, stage, model):
    with (directory / f"{browser}-{stage}-{model}-diagram.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def compare_events(native, exported, kind, par, tolerance):
    points = native.special(kind)
    observed = [float(p[par]) for p in exported if p["type"] == kind]
    assert points and len(points) == len(observed), f"{kind}: {len(points)} vs {len(observed)}"
    np.testing.assert_allclose(observed, [p.value for p in points], atol=tolerance, rtol=0)


def compare(directory, browser, key):
    canonical = (ROOT / "engine/xppaut/ode/lecar.ode" if key == "lecar" else
                 ROOT / f"tools/wasm_probe/fixtures/{key}.ode")
    source = directory / f"{browser}-{key}.ode"
    assert source.read_text(encoding="utf-8") == canonical.read_text(encoding="utf-8")
    settings = json.loads((directory / f"{browser}-{key}-settings.json").read_text())
    par = settings["parameter"]
    with xpplab.load(canonical) as model:
        if settings["parameterSet"]:
            model.apply_set(settings["parameterSet"])
        auto = model.auto
        steady = auto.equilibria(par, nmax=settings["limit"])
        compare_events(steady, rows(directory, browser, "steady", key),
                       "LP" if key == "saddle_node" else "HB", par, 2e-4)
        if key == "saddle_node":
            return
        primary = auto.continue_from(steady.first("HB"), "periodic")
        cycles = [p for p in rows(directory, browser, "primary", key) if int(p["branch"]) < 0]
        if key == "lecar":
            compare_events(primary, cycles, "LP", par, 2e-4)
        else:
            np.testing.assert_allclose(float(cycles[-1]["period"]), primary[-1].period, atol=1e-4, rtol=0)
        if key in ("period_doubling", "torus"):
            kind = "PD" if key == "period_doubling" else "TR"
            compare_events(primary, cycles, kind, par, 1e-4)
        if key == "period_doubling":
            daughter = auto.continue_from(primary.first("PD"), "doubling")
            last = rows(directory, browser, "daughter", key)[-1]
            np.testing.assert_allclose(float(last["period"]), daughter[-1].period, atol=1e-3, rtol=0)
            assert daughter[-1].stable and last["stability"] == "stable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    for browser in ("chrome", "firefox"):
        for key in ("saddle_node", "hopf", "lecar", "period_doubling", "torus"):
            compare(args.artifacts, browser, key)
            print(f"{browser}: {key} model and physical events matched native continuation")


if __name__ == "__main__":
    main()

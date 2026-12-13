"""Check the browser's physical bifurcations against native Python continuation."""

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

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


def compare_scalar(directory, browser):
    source = directory / f"{browser}-scalar.ode"
    saved = json.loads((directory / f"{browser}-scalar-analysis.json").read_text())
    assert source.read_bytes().decode("ascii") == saved["source"]
    with xpplab.load(source) as model:
        eq = model.equilibrium()
        np.testing.assert_allclose(eq["q"], -0.3, atol=1e-7)
        settings = {k.lower(): v for k, v in saved["numerics"].items()}
        native = model.auto.equilibria("a", **settings)
        observed = rows(directory, browser, "fold", "scalar")
        compare_events(native, observed, "LP", "a", 1e-6)
        np.testing.assert_allclose([float(p["min_Q"]) for p in observed],
                                   [p.u0["Q"] for p in native], atol=1e-5, rtol=0)
        np.testing.assert_allclose([float(p["a"]) for p in observed],
                                   [p.value for p in native], atol=1e-5, rtol=0)
        for i, (p, exported) in enumerate(zip(native, observed)):
            if i and p.type != "LP":
                assert exported["stability"] == ("stable" if abs(p.multipliers[0]) < 1 else "unstable")


def compare_budworm(directory, browser):
    """Compare the rescaled polynomial with physical AUTO continuation."""
    exported = rows(directory, browser, "budworm", "scalar")
    with xpplab.load(ROOT / "examples/classics/budworm.ode") as model:
        native = model.auto.equilibria("r", ds=.01, dsmax=.04, parmin=.3, parmax=.65,
                                       nmax=400, epsl=1e-9, epsu=1e-9, epss=1e-8)
        compare_events(native, exported, "LP", "r", 1e-6)
        observed = [10 * float(p["min_V"]) for p in exported if p["type"] == "LP"]
        assert len(observed) == 2
        np.testing.assert_allclose(observed, [p.u0["U"] for p in native.special("LP")],
                                   atol=3e-5, rtol=0)


def compare_planar(directory, browser):
    """Match physical fold and Hopf points, and the final cycle from the saved model."""
    for study, parameter, event in (("mechanical", "a", "LP"), ("clock", "mu", "HB")):
        source = directory / f"{browser}-{study}-planar.ode"
        saved = json.loads((directory / f"{browser}-{study}-planar-analysis.json").read_text())
        assert source.read_bytes().decode("ascii") == saved["source"]
        settings = {k.lower(): v for k, v in saved["numerics"].items()}
        with xpplab.load(source) as model:
            branch = model.auto.equilibria(parameter, **settings)
            diagram = rows(directory, browser, study, "planar")
            steady = [p for p in diagram if int(p["branch"]) > 0]
            compare_events(branch, steady, event, parameter, 1e-5)
            if study == "mechanical":
                np.testing.assert_allclose([float(p["min_Q"]) for p in steady],
                                           [p.u0["Q"] for p in branch], atol=2e-5, rtol=0)
                continue
            cycles = model.auto.continue_from(branch.first("HB"), "periodic")
            endpoint = next(p for p in reversed(diagram) if int(p["branch"]) < 0)
            last = cycles[-1]
            np.testing.assert_allclose([float(endpoint["period"]), float(endpoint["mu"])],
                                       [last.period, last.value], atol=2e-5, rtol=0)
            np.testing.assert_allclose(np.sort(np.abs(last.multipliers)), [np.exp(-2 * last.value * last.period), 1],
                                       atol=1e-4, rtol=0)
            assert last.stable
        # Execute the downloaded public Python workflow with its original model filename.
        if study == "clock":
            with TemporaryDirectory() as work:
                Path(work, "planar.ode").write_bytes(source.read_bytes())
                script = (directory / f"{browser}-clock-planar-replay.py").resolve()
                subprocess.run([sys.executable, str(script)], cwd=work, check=True)
                assert Path(work, "diagram.csv").stat().st_size > 100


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
        compare_budworm(args.artifacts, browser)
        print(f"{browser}: both budworm folds matched native AUTO in physical coordinates")
        compare_planar(args.artifacts, browser)
        print(f"{browser}: imported planar fold, Hopf and radial orbit matched native continuation")
        compare_scalar(args.artifacts, browser)
        print(f"{browser}: imported scalar fold coordinates, both arms and stability matched native continuation")
        for key in ("saddle_node", "hopf", "lecar", "period_doubling", "torus"):
            compare(args.artifacts, browser, key)
            print(f"{browser}: {key} model and physical events matched native continuation")


if __name__ == "__main__":
    main()

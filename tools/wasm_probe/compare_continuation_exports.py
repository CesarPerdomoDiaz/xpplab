"""Check the browser's physical bifurcations against native Python continuation."""

import argparse
import csv
import json
import runpy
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


def compare_wilson(directory, browser):
    """Check both AUTO stages, a native workflow and independent shooting."""
    reference = runpy.run_path(str(ROOT / "examples/studies/wilson-cowan/verify.py"))
    prefix = directory / (browser + "-wilson-")

    def artifact(name):
        return prefix.with_name(prefix.name + name)

    def table(name):
        with artifact(name).open(newline="", encoding="utf-8") as stream:
            return list(csv.DictReader(stream))

    source = artifact("wilson_cowan.ode")
    saved = json.loads(artifact("analysis.json").read_text(encoding="utf-8"))
    canonical = ROOT / "examples/classics/wilson_cowan.ode"
    assert source.read_bytes().decode("ascii") == saved["source"]
    assert source.read_text(encoding="ascii") == canonical.read_text(encoding="ascii")
    assert saved["parameters"]["drive"] == -.08 and saved["parameters"]["bias"] == 0
    assert saved["request"]["parameter"] == "drive"
    diagram, steady = table("diagram.csv"), table("steady.csv")
    assert diagram[:len(steady)] == steady
    hb, = [p for p in steady if p["type"] == "HB"]
    exact = 8*np.pi/np.sqrt(11)
    assert abs(float(hb["period"]) - exact) < 1e-8 and abs(float(hb["drive"])) < 2e-9
    for p in steady[1:]:
        rates = [float(p["min_U"]), float(p["min_V"])]
        rhs = reference["field"](float(p["drive"]))
        assert max(abs(v) for v in rhs(0, rates)) < 1e-8
    end = diagram[-1]
    drive, period = float(end["drive"]), float(end["period"])
    assert end["type"] == "EP" and end["termination"] == "parameter_max"
    assert end["stability"] == "stable" and end["native_stability"] == "stable"
    pair = [complex(float(end[f"spectrum_real_{i}"]), float(end[f"spectrum_imag_{i}"])) for i in (1, 2)]
    neutral, transverse = sorted(pair, key=lambda x: abs(x-1))
    independent = reference["reference_cycle"](drive)
    period_error = abs(period - independent["period"])
    transverse_error = abs(transverse - independent["transverse"])
    extrema_error = max(abs(float(end[f"{kind}_U"]) - independent[f"u_{kind}"]) for kind in ("min", "max"))
    assert independent["dop853_radau"] < 1e-10
    assert abs(neutral-1) < 1e-8 and 0 < independent["transverse"] < .5
    assert period_error < 1e-9 and transverse_error < 1e-9 and extrema_error < 4e-6

    # Stored trajectories use binary32. Start a fresh high-accuracy solve at
    # their first row and test all 421 recorded times in physical coordinates.
    mesh = np.array([[float(p[k]) for k in ("T", "U", "V")] for p in table("orbit.csv")])
    assert mesh.shape == (421, 3) and mesh[0, 0] == 0 and np.all(np.diff(mesh[:, 0]) > 0)
    assert abs(mesh[-1, 0] - independent["period"]) < 4e-7
    replay = reference["integrate"](reference["field"](drive), mesh[-1, 0], mesh[0, 1:], t_eval=mesh[:, 0])
    mesh_error = np.max(np.abs(mesh[:, 1:] - replay.y.T))
    assert mesh_error < 8*np.finfo(np.float32).eps
    assert np.max(np.abs(mesh[-1, 1:] - mesh[0, 1:])) < np.finfo(np.float32).eps

    # Run the actual public workflow, including the saved orbit label.
    with TemporaryDirectory() as work:
        Path(work, "wilson_cowan.ode").write_bytes(source.read_bytes())
        subprocess.run([sys.executable, str(artifact("replay.py").resolve())], cwd=work, check=True)
        with Path(work, "diagram.csv").open(newline="") as stream:
            native = list(csv.DictReader(stream))
    native_hb, = [p for p in native if p["type"] == "HB"]
    assert abs(float(native_hb["value"])) < 2e-9 and abs(float(native_hb["period"]) - exact) < 1e-8
    assert native[-1]["type"] == "EP"
    np.testing.assert_allclose([drive, period], [float(native[-1]["value"]), float(native[-1]["period"])],
                               rtol=0, atol=1e-8)
    print(f"{browser} Wilson–Cowan HB and cycle replayed. Errors in period {period_error:.3g}, "
          f"neutral multiplier {abs(neutral-1):.3g}, transverse multiplier {transverse_error:.3g}, "
          f"extrema {extrema_error:.3g}, stored orbit {mesh_error:.3g}")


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
    compare_cycles = runpy.run_path(str(Path(__file__).with_name("compare_cycle_seed.py")))["compare_cycles"]
    compare_crossings = runpy.run_path(str(Path(__file__).with_name("compare_crossing.py")))["compare_crossings"]
    for browser in ("chrome", "firefox"):
        compare_cycles(args.artifacts, browser)
        compare_crossings(args.artifacts, browser)
        compare_wilson(args.artifacts, browser)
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

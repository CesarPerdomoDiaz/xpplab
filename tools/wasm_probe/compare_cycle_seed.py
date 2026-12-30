"""Replay each browser's measured van der Pol cycle and compare every corrected row."""

import argparse
import csv
import json
import os
import runpy
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
import xpplab

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "examples/classics/vanderpol.ode"


def table(file):
    with file.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def trajectory(file):
    with file.open(encoding="utf-8") as stream:
        assert stream.readline().strip() == "T,X,Y"
        values = np.loadtxt(stream, delimiter=",")
    assert np.isfinite(values).all() and values[0, 0] == 0 and np.all(np.diff(values[:, 0]) > 0)
    return values


def replay(source, program, ntst):
    # Downloads are untrusted. Execute only an exact match to the public
    # workflow for the three fixed meshes and the checked-in model.
    expected = f'''import xpplab as xs

with xs.load("vanderpol.ode") as m:
    m.set(x=2.00862, y=0, mu=1)
    m.set_options(t0=0, trans=0, total=6.663296, dt=0.01301425, nout=1)
    trajectory = m.run()
    trajectory.to_csv("trial.csv")
    seed = m.auto.cycle_seed()
    print(seed)
    primary = m.auto.start("periodic", "mu",
        ds=0.02, dsmax=0.02, parmin=0.5, parmax=3, nmax=10, npr=3,
        ntst={ntst}, ncol=4, epsl=1e-9, epsu=1e-9, epss=1e-9, itnw=12, itmx=20)
    primary.to_csv("diagram.csv", evidence=True)
    cycle = m.auto.orbit(primary.label(5))
    cycle.to_csv("orbit.csv")
'''
    if ntst not in (16, 32, 64) or program != expected or source != MODEL.read_text(encoding="ascii"):
        raise ValueError("Unexpected cycle replay or model")
    previous = Path.cwd()
    with TemporaryDirectory() as temporary:
        try:
            os.chdir(temporary)
            Path("vanderpol.ode").write_text(source, encoding="ascii")
            Path("cycle.py").write_text(program, encoding="ascii")
            result = runpy.run_path("cycle.py")
            return (result["seed"], result["primary"], table(Path("diagram.csv")),
                    trajectory(Path("trial.csv")), trajectory(Path("orbit.csv")))
        finally:
            os.chdir(previous)


def refusals(prefix):
    for name, x, duration, reason in (("half", 2.00862, 3.331648, "endpoints of X differ by 100%"),
                                      ("stationary", 0, 6.663296, "trajectory is stationary")):
        with xpplab.load(MODEL) as model:
            model.set(x=x, y=0, mu=1)
            model.set_options(t0=0, trans=0, total=duration, dt=.01301425, nout=1)
            native = model.run().to_numpy()
            np.testing.assert_array_equal(native, trajectory(Path(prefix + name + ".csv")))
            try:
                model.auto.cycle_seed()
            except xpplab.EngineError as error:
                assert reason in str(error), error
            else:
                raise AssertionError(f"Native engine accepted the {name} trial")


def compare_row(row, native, exported):
    for key in ("branch", "point", "type", "label", "stable"):
        assert row[key] == exported[key], (key, row[key], exported[key])
    assert row["termination"] == exported["auto_termination"]
    assert row["stability"] == row["native_stability"] == exported["auto_stability"]
    assert int(row["floquet_flags"]) == native.floquet.flags
    np.testing.assert_allclose([float(row[k]) for k in ("mu", "period", "start_X", "start_Y")],
                               [float(exported["value"]), float(exported["period"]), native.u0["X"], native.u0["Y"]],
                               atol=1e-10, rtol=0)
    for bound in ("min", "max"):
        np.testing.assert_allclose([float(row[f"{bound}_{v}"]) for v in ("X", "Y")],
                                   [float(exported[f"{v}_{bound}"]) for v in ("X", "Y")],
                                   atol=1e-9, rtol=0)
    if row["stage"] == "guess":
        assert native.index == 0 and row["stability"] == "unknown" and row["floquet_issues"] == "missing_spectrum"
        return None
    assert row["stage"] == "corrected" and native.index > 0 and row["stability"] == "stable"
    pair = [complex(float(row[f"spectrum_real_{i}"]), float(row[f"spectrum_imag_{i}"])) for i in (1, 2)]
    np.testing.assert_allclose(pair[0], native.multipliers[0], atol=1e-8, rtol=0)
    np.testing.assert_allclose(pair[1], native.multipliers[1], atol=1e-11, rtol=0)
    # Pass the browser's own parameter, period, U0 and spectrum to the
    # independent checks used for the manual. Do not compare row indices
    # across meshes, since the parameter values differ.
    return SimpleNamespace(index=int(exported["auto_row"]) - 1, value=float(row["mu"]), period=float(row["period"]),
                           u0={v: float(row["start_" + v]) for v in ("X", "Y")}, multipliers=pair,
                           stability_description=row["stability"], floquet=SimpleNamespace(radius=float(row["floquet_radius"])))


def compare_mesh(prefix, ntst, reference):
    source = Path(prefix + "vanderpol.ode").read_text(encoding="ascii")
    base = prefix + str(ntst) + "-"
    workflow = Path(base + "replay.py").read_text(encoding="ascii")
    seed, native, exported, trial, orbit = replay(source, workflow, ntst)
    saved = json.loads(Path(base + "analysis.json").read_text(encoding="utf-8"))
    assert saved["trial"]["seed"] == asdict(seed) and seed.samples == 513
    assert saved["numerics"]["NTST"] == ntst and saved["numerics"]["NCOL"] == 4
    np.testing.assert_array_equal(trial, trajectory(Path(base + "trial.csv")))
    mesh = trajectory(Path(base + "orbit.csv"))
    assert mesh.shape == (4 * ntst + 1, 3)
    np.testing.assert_allclose(mesh, orbit, atol=4e-7, rtol=0)
    rows = table(Path(base + "diagram.csv"))
    assert len(rows) == len(exported) == len(native) == 10 and native.termination == "step_limit"
    points = [compare_row(row, p, data) for row, p, data in zip(rows, native, exported)]
    assert points[0] is None
    corrected = [reference["inspect"](p) for p in points[1:]]
    maxima = {key: max(row[key] for row in corrected) for key in
              ("period_error", "return_gap", "transverse_error", "integral_error")}
    # At every stored time compare the collocation orbit with the independent
    # flow from the last corrected state. The exported time grid is binary32.
    last = corrected[-1]
    shot = reference["solve_ivp"](reference["flow"], (0, mesh[-1, 0]), [*last["state"], 0.],
                                   args=(last["mu"],), method="DOP853", t_eval=mesh[:, 0], rtol=1e-13, atol=1e-14)
    assert shot.success and shot.t[-1] == mesh[-1, 0] and abs(shot.t[-1] - last["period"]) < 4e-7
    maxima["mesh_error"] = float(np.max(np.abs(mesh[:, 1:] - shot.y[:2].T)))
    return dict(ntst=ntst, maxima=maxima, corrected=corrected)


def compare_cycles(directory, browser):
    prefix = str(directory / (browser + "-vanderpol-"))
    reference = runpy.run_path(str(ROOT / "tests/verify_cycle_seed.py"))
    controls = {method: reference["reference"](1., method) for method in ("DOP853", "Radau")}
    for key in ("period", "maximum", "transverse"):
        assert abs(controls["DOP853"][key] - controls["Radau"][key]) < 2e-9
    refusals(prefix)
    studies = [compare_mesh(prefix, ntst, reference) for ntst in (16, 32, 64)]
    for key, bound in dict(period_error=1e-8, return_gap=1e-8, transverse_error=1e-10,
                           integral_error=1e-10, mesh_error=2e-6).items():
        errors = [run["maxima"][key] for run in studies]
        assert errors[2] < bound and errors[2] < errors[1] < errors[0], (key, errors)
    Path(prefix + "verification.json").write_text(
        json.dumps(dict(controls=controls, runs=studies), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{browser}: 27 corrected cycles and 451 mesh rows matched native and independent checks. "
          f"Finest mesh maxima {studies[-1]['maxima']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    for name in ("chrome", "firefox"):
        compare_cycles(args.artifacts, name)

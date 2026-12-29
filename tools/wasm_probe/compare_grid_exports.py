"""Replay actual parameter-map downloads with native XPPAUT and independent mathematics."""

import argparse
import csv
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import xpplab
from xpplab.studies import read_grid

ROOT = Path(__file__).resolve().parents[2]


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream))


def compare_script(prefix, expected):
    """Require the downloaded code to produce a native, reopenable study."""
    record = json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8"))
    study = record["study"]
    table = rows(prefix.with_suffix(".csv"))
    with TemporaryDirectory() as work:
        script = prefix.with_suffix(".py").resolve()
        subprocess.run([sys.executable, str(script)], cwd=work, check=True)
        archive, = Path(work, "xpplab-out").glob("*.json")
        native = read_grid(archive)
        assert native.completed == expected and native.complete == (expected == 35)
        assert native.stop == ("completed" if expected == 35 else "budget")
        assert native.source.decode("ascii") == study["source"]
        for field in ("axes", "variable", "measure", "transient"):
            assert native.record[field] == study[field], field
        exported = list(csv.reader(native.to_csv().splitlines()))
        assert len(table) == len(exported) == 36 and table[0] == exported[0]
        for i, (browser, actual, cell) in enumerate(zip(table[1:], exported[1:], record["cells"], strict=True)):
            assert browser[:2] == actual[:2] == [str(i // 7 + 1), str(i % 7 + 1)]
            assert browser[4] == actual[4] == cell["status"]
            for field in (2, 3, 6):
                assert float(browser[field]) == float(actual[field])
            if i >= expected:
                assert cell == {"status": "unrun", "value": None}
                assert browser[5] == actual[5] == ""
                continue
            assert float(browser[5]) == float(actual[5]) == cell["value"] == native.values.flat[i]
            assert cell["status"] == "measured"
            info = cell["diagnostics"]
            assert info["backend"] == "webassembly" and info["status"] == "completed"
            assert native.record["diagnostics"][i] == {**info, "backend": "native"}
            assert info["samples"] == study["total"] // study["dt"] + 1
            assert info["solver_time"] == info["requested_end_time"] == info["last_sample_time"] == study["total"]
        if not native.complete:
            resumed = native.resume()
            assert resumed.complete and resumed.completed == 35
            np.testing.assert_array_equal(resumed.values.ravel()[:expected], native.values.ravel()[:expected])
            return resumed.values.copy()
        value = native.values.copy()
    # The independent cell download includes the specific input and original grid.
    cell = record["cells"][record["selected"]]
    with xpplab.load(prefix.with_suffix(".ode")) as model:
        simulation = model.run()
        assert simulation.diagnostics["status"] == "completed"
        time = np.arange(study["total"] // study["dt"] + 1) * study["dt"]
        np.testing.assert_array_equal(time, simulation.t)
        trace = simulation[study["variable"]]
        index = len(time) - 1
        if study["measure"] == "max":
            first = int(study["transient"] / study["dt"])
            index = first + np.argmax(trace[first:])
        assert time[index] == cell["time"] and trace[index] == cell["value"]
    return value


def reference(artifacts, harmonic, population):
    omega = np.arange(2, 9) / 4
    starts = np.arange(-2, 3) / 2
    exact = np.outer(starts, np.cos(8 * omega))
    # RK4 truncation bound on this grid with one binary32 storage unit.
    bound = 512 * (2/64)**5 / 120 + np.finfo(np.float32).eps + 64 * 512 * np.finfo(float).eps
    err = np.max(abs(harmonic - exact))
    assert err <= bound
    print(f"Harmonic grid, largest error {err:.3g} within {bound:.3g}")

    # The logistic response and independent DOP853 integrator also check the
    # marked *sample* for each cell. Near equal peaks need not share an argmax.
    wc = runpy.run_path(str(ROOT / "examples/studies/wilson-cowan/verify.py"))
    samples = np.arange(2048, 4097) / 32
    peaks = np.empty((5, 7))
    marks = []
    for browser in ("chrome", "firefox"):
        saved = json.loads((artifacts / f"{browser}-grid-wilson_cowan.json").read_text(encoding="utf-8"))
        marks.append([c["time"] for c in saved["cells"]])
    assert marks[0] == marks[1]
    measured_error = 0.
    for j in range(5):
        for i in range(7):
            rhs = wc["field"]((i - 3) / 32, (j - 2) / 32)
            solution = wc["integrate"](rhs, 128., t_eval=samples)
            peaks[j, i] = solution.y[0].max()
            k = marks[0][j * 7 + i] * 32 - 2048
            assert k == int(k) and 0 <= k < len(samples)
            measured_error = max(measured_error, abs(population[j, i] - solution.y[0, int(k)]))
    peak_error = np.max(abs(population - peaks))
    # A single binary32 epsilon on the unit scale of population rates.
    assert max(peak_error, measured_error) < np.finfo(np.float32).eps
    print(f"Wilson–Cowan grid, DOP853 maximum error {peak_error:.3g}, marked sample error {measured_error:.3g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    folder = parser.parse_args().artifacts
    results = []
    for browser in ("chrome", "firefox"):
        prefix = browser + "-grid-"
        resumed = compare_script(folder / (prefix + "row"), 7)
        harmonic = compare_script(folder / (prefix + "harmonic"), 35)
        population = compare_script(folder / (prefix + "wilson_cowan"), 35)
        np.testing.assert_array_equal(resumed, harmonic)
        results.append((harmonic, population))
        print(f"{browser} native replay checked all 70 cells, both selected models and a seven-trial restart.")
    np.testing.assert_array_equal(results[0], results[1])
    reference(folder, *results[0])


if __name__ == "__main__":
    main()

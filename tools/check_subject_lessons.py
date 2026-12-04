"""Replay downloads in the built teaching site, optionally comparing desktop CSVs."""

import argparse
import csv
import gc
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import xpplab as xs

from subject_lessons import (
    BRANCHES, COMPARISONS, CONTROLS, branch_commands, control_commands, lessons, primary_name, settings,
)


def desktop_trace(executable, path, key, scratch):
    item = COMPARISONS[key]
    instructions = []
    for row, changes in enumerate((item.first, item.second)):
        instructions += [f"set {settings(changes)}", "run", f"export run-{row}.csv"]
    if key in BRANCHES:
        instructions += branch_commands(BRANCHES[key])
    if key in CONTROLS:
        instructions += control_commands(CONTROLS[key])
    # Relative exports go next to the model opened by the desktop app.
    temporary_model = scratch / path.name
    temporary_model.write_bytes(path.read_bytes())
    args = [str(executable), str(temporary_model)]
    for command in instructions:
        args.extend(["-c", command])
    subprocess.run(args, cwd=scratch, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    with xs.load(temporary_model) as model:
        for row, changes in enumerate((item.first, item.second)):
            run = model.run(**changes)
            data = np.genfromtxt(scratch / f"run-{row}.csv", delimiter=",", names=True)
            assert tuple(run.columns) == data.dtype.names
            for name in run.columns:
                np.testing.assert_array_equal(run[name], data[name])
    if key in BRANCHES:
        branch = BRANCHES[key]
        with (scratch / "branch.csv").open(newline="", encoding="utf-8") as handle:
            values = [float(row["value"]) for row in csv.DictReader(handle) if row["type"] == branch.point]
        if not any(abs(value - branch.near) < 0.002 for value in values):
            raise AssertionError(f"{key}: expected {branch.point} near {branch.near}, got {values}")
    if key in CONTROLS:
        control = CONTROLS[key]
        data = np.genfromtxt(scratch / "controlled.csv", delimiter=",", names=True)
        np.testing.assert_allclose(data[control.column][-1], control.target, atol=1e-4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--batch", type=Path, help="xpplab-batch executable for the desktop replay")
    args = parser.parse_args()
    site = args.site.resolve()
    executable = args.batch.resolve() if args.batch else None
    completed = set()
    for key, _, models in lessons():
        root = site / "learn/worked" / key
        book = json.loads((root / f"{key}.ipynb").read_text(encoding="utf-8"))
        for name, source in models.items():
            assert (root / name).read_text(encoding="utf-8") == source
        cells = [cell for cell in book["cells"] if cell["cell_type"] == "code"]
        namespace = {}
        previous = Path.cwd()
        with TemporaryDirectory() as output:
            scratch = Path(output)
            try:
                os.chdir(scratch)
                for index, cell in enumerate(cells):
                    code = "".join(cell["source"])
                    exec(compile(code, f"{key}.ipynb cell {index + 1}", "exec"), namespace)
                assert plt.get_fignums(), f"{key}: notebook produced no figure"
                if executable:
                    desktop_trace(executable, root / primary_name(key), key, scratch)
            finally:
                os.chdir(previous)
                for obj in namespace.values():
                    if isinstance(obj, xs.Model):
                        obj.close()
                namespace.clear()
                plt.close("all")
                gc.collect()
        completed.add(key)
        print(f"PASS {key}")
    assert completed == set(COMPARISONS)
    print(f"Replayed {len(completed)} worked notebooks.")


if __name__ == "__main__":
    main()

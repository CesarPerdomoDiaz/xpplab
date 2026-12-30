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
    BRANCHES, COMPARISONS, CONTROLS, LEARN, Branch, branch_commands, control_commands,
    lessons, model_sources, primary_name, settings,
)


def desktop_exports(executable, path, scratch, cases, branch=None, control=None):
    instructions = []
    for row, changes in enumerate(cases):
        instructions += [f"set {settings(changes)}", "run", f"export run-{row}.csv"]
    if branch:
        instructions += branch_commands(branch)
    if control:
        instructions += control_commands(control)
    # Relative exports go next to the model opened by the desktop app.
    temporary_model = scratch / path.name
    temporary_model.write_bytes(path.read_bytes())
    args = [str(executable), str(temporary_model)]
    for command in instructions:
        args.extend(["-c", command])
    subprocess.run(args, cwd=scratch, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return temporary_model


def compare_run(scratch, row, run):
    data = np.genfromtxt(scratch / f"run-{row}.csv", delimiter=",", names=True)
    assert tuple(run.columns) == data.dtype.names
    for name in run.columns:
        np.testing.assert_array_equal(run[name], data[name])


def desktop_trace(executable, path, key, scratch):
    item = COMPARISONS[key]
    cases = (item.first, item.second)
    temporary_model = desktop_exports(executable, path, scratch, cases, BRANCHES.get(key), CONTROLS.get(key))
    with xs.load(temporary_model) as model:
        for row, changes in enumerate(cases):
            compare_run(scratch, row, model.run(**changes))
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


def desktop_sir(executable, path, scratch, notebook):
    """Match both trajectories and the full equilibrium diagram from the SIR notebook."""
    branch = Branch(
        "beta", {"beta": 0.125, "s": 1, "i": 0, "r": 0},
        {"ds": 0.003, "dsmax": 0.01, "parmin": 0.1, "parmax": 0.5,
         "nmax": 150, "epss": 1e-8, "epsl": 1e-9, "epsu": 1e-9},
        "BP", 0.25,
    )
    desktop_exports(executable, path, scratch, ({"beta": 0.125}, {"beta": 0.5}), branch)
    for index, name in enumerate(("low", "high")):
        compare_run(scratch, index, notebook[name])

    curve = notebook["curve"]
    assert round(curve.first(branch.point).value, 5) == branch.near
    assert curve.termination == "parameter_max"
    with (scratch / "branch.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(curve)
    for index, (row, point) in enumerate(zip(rows, curve)):
        assert row["type"] == point.type and row["parameter"] == point.parameter == branch.parameter, index
        for field in ("branch", "point", "label", "stable", "periodic", "two_parameter"):
            assert int(row[field]) == getattr(point, field), (index, field)
        for field in ("value", "norm", "period"):
            assert float(row[field]) == getattr(point, field), (index, field)
        for name in curve.variables:
            assert float(row[f"{name}_min"]) == point.umin[name], (index, name)
            assert float(row[f"{name}_max"]) == point.umax[name], (index, name)
    print(f"Matched both SIR time series and all {len(rows)} AUTO points against the notebook.")


def replay(root, key, models, executable=None):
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
                path = root / primary_name(key)
                if key == "sir_demography":
                    desktop_sir(executable, path, scratch, namespace)
                else:
                    desktop_trace(executable, path, key, scratch)
        finally:
            os.chdir(previous)
            for obj in namespace.values():
                if isinstance(obj, xs.Model):
                    obj.close()
            namespace.clear()
            plt.close("all")
            gc.collect()


def check_pairs(site):
    """Only the Markdown source may differ between a learner notebook and its translation."""
    catalog = json.loads(Path(__file__).with_name("learner_notebooks_es.json").read_text(encoding="utf-8"))
    folder = site / "learn/es/cuadernos"
    files = catalog["notebooks"]
    assert {p.name for p in folder.glob("*.ipynb")} == {Path(uri).name for uri in files}
    count = 0
    for uri, record in files.items():
        en = json.loads((site / uri).read_bytes())
        es = json.loads((folder / Path(uri).name).read_bytes())
        translated = 0
        assert len(en["cells"]) == len(es["cells"]), uri
        assert any(c["cell_type"] == "code" for c in en["cells"]), uri
        for source, target in zip(en["cells"], es["cells"]):
            if source["cell_type"] == "markdown":
                paragraphs = record["markdown"][translated]
                if not translated and uri.startswith("learn/worked/"):
                    paragraphs = [*paragraphs, catalog["worked_setup"]]
                assert "".join(target["source"]) == "\n\n".join(paragraphs), uri
                assert target["source"] != source["source"], uri
                source["source"] = target["source"]
                translated += 1
            if source["cell_type"] == "code":
                count += 1
        assert translated == len(record["markdown"]) and en == es, uri
    print(f"Matched {len(files)} notebook pairs including {count} executable cells.")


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
        replay(root, key, models, executable)
        completed.add(key)
        print(f"PASS {key}")
    assert completed == set(COMPARISONS)
    print(f"Replayed {len(completed)} worked notebooks.")
    # Keep supplementary downloads separate from the measured case registry.
    if (site / "learn/epidemics").is_dir():
        key = "sir_demography"
        models = model_sources(key, (LEARN / "epidemics.md").read_text(encoding="utf-8"))
        replay(site / "learn/files", key, models, executable)
        print(f"PASS {key}")
    if (site / "learn/es").is_dir():
        check_pairs(site)


if __name__ == "__main__":
    main()

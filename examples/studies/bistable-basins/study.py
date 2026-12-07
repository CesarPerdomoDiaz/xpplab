"""Reproduce the finite-time basin grid of a bistable planar polynomial system."""

import argparse
import csv
import hashlib
import json
import platform
import shutil
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import xpplab as xs
from matplotlib.colors import BoundaryNorm, ListedColormap
from xpplab.basins import equilibrium_basins


MODEL = Path(__file__).with_name("bistable.ode")
AXIS = np.linspace(-1.5, 1.5, 17).tolist()
RECIPE = {
    "axes": {"x": AXIS, "y": AXIS}, "guesses": [{"x": -1, "y": -1}, {"x": 1, "y": 1}],
    "radii": [.02, .02], "dwell": 1., "stability_tol": 1e-6,
    "settings": {"a": 1., "b": 1., "total": 10., "dt": .025, "nout": 4},
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_endpoint(x, y, duration):
    u0, v0 = (x+y)/2, (x-y)/2
    u = u0 / np.sqrt(u0**2 + (1-u0**2) * np.exp(-2*duration))
    v = v0 * np.exp(-duration)
    return np.stack((u+v, u-v), axis=-1)


def save_table(path, grid):
    with path.open("w", newline="", encoding="utf-8") as file:
        rows = csv.writer(file)
        rows.writerow(["initial_x", "initial_y", "label", "status", "last_time", "final_x", "final_y"])
        for r, y in enumerate(grid.axes[1]):
            for c, x in enumerate(grid.axes[0]):
                sampled = grid.labels[r, c] >= 0
                endpoint = [grid.last_time[r, c], *grid.final_state[r, c]] if sampled else [""] * 3
                rows.writerow([x, y, grid.labels[r, c], grid.status[r, c], *endpoint])


def draw(path, dense, adaptive):
    colors = ListedColormap(["#dedede", "#f7b755", "#31688e", "#8d3883"])
    norm = BoundaryNorm([-1.5, -.5, .5, 1.5, 2.5], colors.N)
    fig, panels = plt.subplots(1, 2, figsize=(8, 4), layout="constrained", sharey=True)
    for ax, grid, title in zip(panels, (dense, adaptive), ("Full grid", "Boundary refinement")):
        mesh = ax.pcolormesh(*grid.axes, grid.labels, shading="nearest", cmap=colors, norm=norm)
        ax.plot(grid.axes[0], -grid.axes[0], "k--", lw=.9, label="Exact boundary")
        ax.set(aspect="equal", xlabel="Initial x", title=title)
    panels[0].set_ylabel("Initial y")
    panels[0].legend(loc="upper right", fontsize=8)
    bar = fig.colorbar(mesh, ax=panels, location="bottom", shrink=.85, ticks=[-1, 0, 1, 2])
    bar.ax.set_xticklabels(["Unsampled", "Unresolved", "Sink (−1, −1)", "Sink (+1, +1)"])
    fig.savefig(path, dpi=165)
    plt.close(fig)


def compare(original, repeated):
    for name in ("dense.csv", "adaptive.csv"):
        with (original / name).open(newline="") as a, (repeated / name).open(newline="") as b:
            left, right = list(csv.DictReader(a)), list(csv.DictReader(b))
        if len(left) != len(right):
            raise ValueError(f"{name}: grid dimensions changed")
        for previous, current in zip(left, right):
            for field in ("initial_x", "initial_y", "label", "status"):
                if previous[field] != current[field]:
                    raise ValueError(f"{name}: {field} changed at {current['initial_x']}, {current['initial_y']}")
            if current["status"] != "unsampled":
                numeric = ("last_time", "final_x", "final_y")
                np.testing.assert_allclose([float(current[k]) for k in numeric],
                                           [float(previous[k]) for k in numeric], atol=2e-6, rtol=2e-6)


def study(output, replay=None):
    source, recipe = MODEL, RECIPE
    if replay:
        prior = json.loads(replay.read_text(encoding="utf-8"))
        if (prior.get("schema"), prior.get("study")) != (1, "bistable-basins"):
            raise ValueError("expected a schema 1 bistable-basins record")
        source = replay.with_name("bistable.ode")
        for filename in ("bistable.ode", "study.py", "dense.csv", "adaptive.csv", "basins.png"):
            if digest(replay.with_name(filename)) != prior["sha256"][filename]:
                raise ValueError(f"{filename}: fingerprint differs from the original record")
        recipe = dict(prior["recipe"])
        recipe["axes"] = {name: recipe["axes"][name] for name in prior["axis_order"]}
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("choose a new or empty result directory")
    shutil.copyfile(source, output / "bistable.ode")
    shutil.copyfile(__file__, output / "study.py")
    dense = equilibrium_basins(output / "bistable.ode", **recipe)
    adaptive = equilibrium_basins(output / "bistable.ode", **recipe, refine=True)
    x, y = np.meshgrid(*dense.axes)
    expected = np.where(x+y < 0, 1, np.where(x+y > 0, 2, 0))
    np.testing.assert_array_equal(dense.labels, expected)
    sampled = adaptive.labels >= 0
    np.testing.assert_array_equal(adaptive.labels[sampled], dense.labels[sampled])
    np.testing.assert_array_equal(dense.status, "completed")
    final = exact_endpoint(x, y, recipe["settings"]["total"])
    error = float(np.max(np.abs(dense.final_state - final)))
    np.testing.assert_allclose(dense.final_state, final, atol=2e-6, rtol=0)
    save_table(output / "dense.csv", dense)
    save_table(output / "adaptive.csv", adaptive)
    draw(output / "basins.png", dense, adaptive)
    if replay:
        compare(replay.parent, output)
    record = {
        "schema": 1, "study": "bistable-basins", "model": "bistable.ode", "script": "study.py",
        "recipe": recipe, "axis_order": list(recipe["axes"]),
        "effective_options": dense.options, "parameters": dense.parameters,
        "engine_version": dense.engine_version, "engine_sha256": digest(Path(xs.find_engine_library())),
        "software": {"xpplab": xs.__version__, "python": platform.python_version(),
                     "numpy": np.__version__, "matplotlib": matplotlib.__version__},
        "initial_conditions": "row-major Cartesian product of the horizontal and vertical axes",
        "random_seed": None, "equilibria": dense.equilibria,
        "operations": ["Newton equilibria and local eigenvalues", "dense RK4 trajectories",
                       "coarse-to-fine RK4 trajectories", "independent exact-solution comparison",
                       "tabulate outcomes", "plot discrete labels and exact separatrix"],
        "figure": {"input": ["dense.csv", "adaptive.csv"], "horizontal": "initial_x",
                   "vertical": "initial_y", "color": "label", "boundary": "initial_y = -initial_x"},
        "outcomes": {"full_runs": dense.labels.size, "refined_runs": int(sampled.sum()),
                     "unresolved": int((dense.labels == 0).sum()), "max_endpoint_error": error,
                     "incomplete": dense.failures},
        "replay": ["python", "study.py", "--replay", "record.json", "--output", "repeat"],
        "sha256": {name: digest(output/name) for name in
                   ("bistable.ode", "study.py", "dense.csv", "adaptive.csv", "basins.png")},
    }
    (output / "record.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    print(json.dumps(study(args.output, args.replay)["outcomes"], indent=2))

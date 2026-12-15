"""Compare finite returns with exact radial dynamics and damped transients."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from time import perf_counter
from uuid import uuid4

import numpy as np

from xpplab.basins import run_basins
from xpplab.recurrence import read_returns, run_returns


AXIS = np.arange(-4, 5) / 4
BOX = dict(x=AXIS, y=AXIS)
START = dict(guesses=[dict(x=0., y=0.)], radii=[.005, .005], dwell=1.)
SECTION = dict(axis="y", level=0., direction="rising", intervals=4, min_speed=.2,
               min_excursion=.1, state_tolerance={"x": .001, "y": .001}, time_tolerance=.001)
RATES = (.01, .00002, .000005)


def verify(basins, returns):
    """Check all starting states, crossings and intervals against the polar equations."""
    x, y = np.meshgrid(AXIS, AXIS)
    radius2 = x*x + y*y
    np.testing.assert_array_equal(basins.status == "consistent", radius2 < .25)
    np.testing.assert_array_equal(basins.status == "unresolved", radius2 >= .25)
    if returns.record["basins"] != basins.record:
        raise RuntimeError("The basin labels changed")
    x_errors = [0.] * 3
    interval_errors = [0.] * 3
    intervals = []
    boundary = []
    observed = np.full(x.shape, "excluded", dtype=object)
    for cell in returns.record["cells"]:
        i, result = cell["index"], cell["summary"]
        observed.flat[i] = result["status"]
        if radius2.flat[i] == .25:
            if result["mean_return_time"] is not None:
                raise RuntimeError("A numerically unstable boundary orbit gave a return time")
            boundary.append(dict(index=i, reasons=result["reasons"]))
            continue
        if radius2.flat[i] <= .25 or result["status"] != "repeatable":
            raise RuntimeError("Unexpected return status")
        intervals.append(result["mean_return_time"])
        phase = np.arctan2(y.flat[i], x.flat[i])
        for j, stage in enumerate(cell["stages"]):
            t, u, v = np.array([hit["crossing"] for hit in stage["hits"]]).T
            turns = np.rint((t + phase) / (2*np.pi))
            np.testing.assert_array_equal(np.diff(turns), np.ones(4))
            np.testing.assert_allclose(t, 2*np.pi*turns - phase, atol=1e-5, rtol=0.)
            np.testing.assert_allclose(v, 0., atol=1e-7, rtol=0.)
            x_errors[j] = max(x_errors[j], float(np.max(abs(u - 1))))
            interval_errors[j] = max(interval_errors[j], float(np.max(abs(np.diff(t) - 2*np.pi))))
    np.testing.assert_array_equal(observed == "repeatable", radius2 > .25)
    np.testing.assert_array_equal(observed == "unresolved", radius2 == .25)
    np.testing.assert_array_equal(observed == "excluded", radius2 < .25)
    if not (x_errors[0] < .00013 and max(x_errors[1:]) < x_errors[0] / 3.8):
        raise RuntimeError("Unexpected crossing interpolation errors")
    error = float(np.max(abs(np.array(intervals) - 2*np.pi)))
    if not error < 2e-6 or max(interval_errors) >= 1e-5:
        raise RuntimeError("The measured time intervals disagree with the exact rotation")
    return observed, dict(max_x_errors=x_errors, max_interval_errors=interval_errors,
                          max_mean_error=error, boundary=boundary)


def transient(folder, rate):
    """An exact exponentially damped spiral can outlast all tested windows."""
    axes = dict(x=[.75, 1.], y=[0., .125])
    first = run_basins(folder / "spiral.ode", axes, values={"a": rate}, workdir=folder, **START)
    report = run_returns(first, workdir=folder, **dict(SECTION, min_speed=.001, min_excursion=.001))
    if first.counts["unresolved"] != 4 or report.record["basins"] != first.record:
        raise RuntimeError("The finite basin labels changed")
    x, y = np.meshgrid(*axes.values())
    decisions = []
    errors = []
    for cell in report.record["cells"]:
        i = cell["index"]
        result = cell["summary"]
        if rate == RATES[0]:
            if result["reasons"] != ["state_drift"] * 3:
                raise RuntimeError("The changing return states were missed")
        elif rate == RATES[1]:
            if result["disagreement"] != "duration":
                raise RuntimeError("The long transient should depend on horizon")
        elif result["status"] != "repeatable":
            raise RuntimeError("Expected finite agreement despite eventual decay")
        decisions.append(result)
        for stage in cell["stages"]:
            t, u, _ = np.array([hit["crossing"] for hit in stage["hits"]]).T
            expected = np.hypot(x.flat[i], y.flat[i]) * np.exp(-rate*t)
            errors.append(float(np.max(abs(u - expected))))
    if max(errors) >= .00014:
        raise RuntimeError("The spiral crossings disagree with exponential decay")
    return dict(rate=rate, max_x_error=max(errors), counts=report.counts, decisions=decisions,
                original=first.path.name, study=report.path.name)


def draw(path, basins, returns, status):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, green, red, grey = "#145a8d", "#007965", "#ad392e", "#8a949f"
    fig, grid = plt.subplots(2, 2, figsize=(11.5, 8.3), constrained_layout=True)
    if hasattr(fig, "get_layout_engine"):
        fig.get_layout_engine().set(wspace=.05, hspace=.03)
    source, follow, unstable, decay = grid.ravel()
    fig.suptitle("Repeated returns and the limits of a finite experiment", fontsize=16)
    for ax in grid.ravel():
        ax.spines["right"].set_visible(False)
        ax.spines["top"].set_visible(False)
        ax.grid(axis="y", color="#e1e6eb", linewidth=.7)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=9)
    x, y = np.meshgrid(AXIS, AXIS)
    theta = np.linspace(0, 2*np.pi, 400)
    for ax, title in ((source, "A   Finite basin study"), (follow, "B   Separate return check")):
        ax.set(title=title, xlabel="Initial x", ylabel="Initial y", aspect="equal")
        ax.plot(.5*np.cos(theta), .5*np.sin(theta), ls="--", color=red, lw=1.2)
        ax.plot(np.cos(theta), np.sin(theta), color=green, lw=1.2)
        ax.set_xticks(np.arange(-1, 1.1, .5))
        ax.set_yticks(np.arange(-1, 1.1, .5))

    def markers(ax, mask, symbol, color, label):
        ax.scatter(x[mask], y[mask], marker=symbol, color=color, s=30, zorder=3,
                   label=f"{int(mask.sum())} {label}")

    sink = basins.status == "consistent"
    markers(source, sink, "s", blue, "near sink")
    markers(source, ~sink, "o", grey, "unresolved")
    markers(follow, status == "excluded", "s", grey, "excluded")
    markers(follow, status == "repeatable", "o", green, "repeatable")
    markers(follow, status == "unresolved", "x", red, "unresolved")
    for ax in (source, follow):
        ax.legend(loc="center left", bbox_to_anchor=(1., .5), frameon=False, fontsize=9)

    boundary, = [cell for cell in returns.record["cells"]
                 if x.flat[cell["index"]] == .5 and y.flat[cell["index"]] == 0]
    unstable.axhline(.5, color="black", ls=":", lw=1.5, label="Exact x = 0.5")
    for stage, color, symbol in zip(boundary["stages"][:2], (blue, red), ("o", "s")):
        t, hit, _ = np.array([e["crossing"] for e in stage["hits"]]).T
        unstable.plot(t, hit, marker=symbol, color=color, lw=1.4,
                      label=f"Step 1/{round(1/stage['ordinary']['dt'])}")
    unstable.set(title="C   Drift off the unstable circle", xlabel="Time of upward crossing",
                 ylabel="Crossing x", ylim=(-.02, .57))
    unstable.legend(loc="lower left", frameon=False, fontsize=9)

    times = np.geomspace(1, 1e6, 600)
    for rate, color, style in zip(RATES, (red, blue, green), ("-", "--", "-.")):
        decay.semilogx(times, np.exp(-rate*times), linestyle=style, color=color, lw=1.7,
                       label=f"a = {rate:g}")
    decay.axvline(128, color="black", lw=1., ls=":")
    decay.text(150, .48, "Last horizon", va="center", fontsize=9)
    decay.set(title="D   All three spirals eventually decay", xlabel="Time (log scale)",
              ylabel="Exact remaining radius fraction", ylim=(-.02, 1.05))
    decay.legend(loc="center left", bbox_to_anchor=(1., .5), frameon=False, fontsize=9)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def study(output, plot=False):
    folder = Path(output).resolve() / ("finite-returns-" + uuid4().hex)
    folder.mkdir(parents=True)
    for name in ("study.py", "radial.ode", "spiral.ode"):
        shutil.copyfile(Path(__file__).with_name(name), folder / name)
    start = perf_counter()
    first = run_basins(folder / "radial.ode", BOX, workdir=folder, **START)
    basins_seconds = perf_counter() - start
    start = perf_counter()
    saved = run_returns(first, max_cells=7, workdir=folder, **SECTION)
    if saved.counts["unrun"] != 65 or saved.stop != "budget":
        raise RuntimeError("The partial section study lost its unrun cells")
    finished = read_returns(saved.path).resume()
    return_seconds = perf_counter() - start
    status, evidence = verify(first, finished)
    repeated = finished.replay()
    comparison = finished.compare(repeated)
    if not comparison["same_results"]:
        raise RuntimeError("Replayed return measurements differ")
    spirals = [transient(folder, rate) for rate in RATES]
    if plot:
        draw(folder / "returns.png", first, finished, status)
    files = sorted(folder.iterdir())
    record = dict(
        format="xpplab.finite-returns-example/1", protocol=SECTION,
        original=first.path.name, checkpoint=saved.path.name, study=finished.path.name,
        replay=repeated.path.name, basin_counts=first.counts, return_counts=finished.counts,
        elapsed_s=dict(basins=basins_seconds, sections_with_resume=return_seconds),
        radial=evidence, replay_agreement=comparison, spirals=spirals,
        sha256={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
    )
    path = folder / "record.json"
    path.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plot", action="store_true", help="draw the comparison with Matplotlib")
    args = parser.parse_args()
    saved = study(args.output, args.plot)
    print(saved)
    report = json.loads(saved.read_text(encoding="utf-8"))
    for name in ("basin_counts", "return_counts", "radial", "elapsed_s"):
        print(name, report[name])
    for result in report["spirals"]:
        print(result["rate"], result["counts"], result["max_x_error"])

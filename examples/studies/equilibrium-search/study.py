"""Check Newton search and physical attraction independently on the same initial grid."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
import shutil
from uuid import uuid4

import numpy as np

from xpplab.basins import read_basins, run_basins
from xpplab.equilibria import read_equilibria
from xpplab.mcp import Session


HERE = Path(__file__).resolve().parent
AXIS = (-1.25, -.75, -.5, -.25, 0., .25, .5, .75, 1.25)
GRID = [(x, y) for y in AXIS for x in AXIS]
ROOTS = set(product((-1, 0, 1), repeat=2))
SINKS = {p for p in ROOTS if all(p)}
RATES = np.array([1., 1.5])
SEED = 17


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def verify_replay(study):
    copy = study.replay()
    delta = study.compare(copy)
    require(delta["same_inputs"] and delta["same_results"], "Replay changed a stored measurement")
    return dict(study=study.path.name, replay=copy.path.name, record_sha256=study.fingerprint,
                replay_sha256=copy.fingerprint, counts=study.counts, comparison=delta)


def root(row):
    """Match only after checking position, spectrum and the actual stability decision."""
    q = row["evidence"]
    require(q is not None, "Use a C engine with equilibrium checks, API 33 or later")
    require(q["unstable_count"] is not None, f"Inconclusive stability check {q['issues']}")
    point = tuple(round(v) for v in q["point"])
    require(point in ROOTS, "Newton returned a point outside the known roots")
    np.testing.assert_allclose(row["state"], point, rtol=0., atol=1e-5)
    np.testing.assert_allclose(q["point"], point, rtol=0., atol=1e-8)
    expected = RATES * (1 - 3*np.square(q["point"]))
    np.testing.assert_allclose(sorted(z[0] for z in q["eigenvalues"]), sorted(expected),
                               atol=1e-8, rtol=0.)
    np.testing.assert_allclose([z[1] for z in q["eigenvalues"]], 0., atol=1e-10)
    require(q["margin"] > q["neutral_band"] and q["unstable_count"] == point.count(0),
            "Checked signs disagree with the analytic spectrum")
    require(row["stable"] is (point in SINKS), "Wrong or unresolved stability")
    return point


def sampled(session, radius):
    """Change only the box size, keeping the seed and number of starts fixed."""
    box = {axis: [-radius, radius] for axis in ("x", "y")}
    live = session.find_equilibria("wells.ode", guesses=200, seed=SEED, box=box)
    study = read_equilibria(live["study"])
    require(study.record["coverage"] == "distinct_roots_only" and study.counts["failed"] is None,
            "Monte Carlo did not supply individual attempts")
    found = {root(row) for row in study.record["roots"]}
    require(len(found) == len(study.roots), "Duplicate analytic root returned")
    report = verify_replay(study)
    report.update(box=box, seed=SEED, csv=Path(live["csv"]).name, missing=sorted(ROOTS - found))
    return study, report


def exact_newton(x):
    """Use the derivative of the cubic directly, independent of XPPAUT's finite differences."""
    for _ in range(12):
        x = 2*x**3 / (3*x*x - 1)
    require(abs(x - round(x)) < 1e-12, "Scalar Newton reference failed")
    return round(x)


def named(session):
    # The first start is already (0, 0), from the file's initial conditions.
    points = [(0., 0.)] + [p for p in GRID if p != (0., 0.)]
    live = session.equilibria("wells.ode", guesses=[dict(x=x, y=y) for x, y in points[1:]])
    study = read_equilibria(live["study"])
    require(study.record["coverage"] == "all_attempts" and study.counts["recorded_attempts"] == len(GRID),
            "Missing a starting point")
    rows = {}
    for i, (start, attempt) in enumerate(zip(points, study.record["attempts"])):
        require(attempt["status"] in ("found", "grouped"), f"Newton failed at {start}")
        # A grouped start has its own measured candidate. Its representative
        # can have a smaller residual or slightly different coordinates.
        result = (attempt["candidate"] if attempt["status"] == "grouped"
                  else study.record["roots"][attempt["index"]])
        point = root(result)
        require(point == tuple(map(exact_newton, start)), f"Unexpected Newton outcome at {start}")
        check = result["evidence"]
        rows[start] = dict(x0=start[0], y0=start[1], attempt=i, outcome=attempt["status"],
                           root_index=attempt["index"], newton_x=point[0], newton_y=point[1],
                           kind=result["kind"], raw_x=result["state"][0], raw_y=result["state"][1],
                           checked_x=check["point"][0], checked_y=check["point"][1],
                           raw_residual_inf=check["raw_residual_inf"], residual_inf=check["residual_inf"])
    occupancy = Counter((r["newton_x"], r["newton_y"]) for r in rows.values())
    require(occupancy == {p: 9 for p in ROOTS}, "Unexpected occupancy of the nine Newton limits")
    report = verify_replay(study)
    report.update(max_raw_residual=max(r["raw_residual_inf"] for r in rows.values()),
                  max_checked_residual=max(r["residual_inf"] for r in rows.values()),
                  starts_per_root=[dict(x=x, y=y, count=n) for (x, y), n in sorted(occupancy.items())])
    return rows, report


def exact_flow(times):
    initial = np.asarray(GRID)
    return initial / np.sqrt(initial**2 + (1-initial**2) * np.exp(-2*times[:, None, None]*RATES))


def verify_flow(study):
    require(study.complete and study.dwell_evidence == {"checked": 3*len(GRID), "unavailable": 0},
            "Incomplete basin evidence")
    targets = {row["label"]: tuple(round(v) for v in row["state"])
               for row in study.record["search"] if row["status"] == "sink"}
    require(set(targets.values()) == SINKS and len(targets) == 4, "Need all four distinct sinks")
    for row in study.record["search"]:
        if row["status"] == "sink":
            np.testing.assert_allclose(row["state"], targets[row["label"]], atol=1e-8, rtol=0.)
    reports = []
    for stage, end in zip(study.record["stages"], (5., 5., 10.)):
        cells = stage["cells"]
        require(all(c["status"] == "completed" and c["time"] == end
                    and c["dwell"]["samples"] == 9 and c["dwell"]["first_time"] == end-1
                    and c["dwell"]["next_time"] == end-.875 for c in cells),
                "A dwell window or integration endpoint is missing")
        exact = exact_flow(end - 1 + np.arange(9)/8)
        endpoint = np.array([c["final"] for c in cells])
        final_error = float(np.max(abs(endpoint-exact[-1])))
        errors = []
        for key, bound in (("minimum", exact.min(axis=0)), ("maximum", exact.max(axis=0))):
            measured = np.array([c["dwell"][key] for c in cells])
            errors.append(float(np.max(abs(measured-bound))))
        require(max(final_error, *errors) < 2e-6, "Unexpected trajectory or dwell error")
        expected = np.zeros(len(GRID), dtype=int)
        for label, point in targets.items():
            inside = np.all(abs(exact-point) <= .02, axis=(0, 2))
            expected[inside] = label
        wrong = int(np.count_nonzero(expected != np.array([c["label"] for c in cells])))
        require(not wrong, f"Incorrect dwell assignments in {stage['name']}")
        reports.append(dict(stage=stage["name"], options=stage["options"], endpoint_error=final_error,
                            dwell_extrema_error=max(errors), false_labels=wrong))
    return targets, reports


def compare(rows, study, targets):
    counts = Counter()
    for start, label, status in zip(GRID, study.labels.flat, study.status.flat):
        row = rows[start]
        newton = row["newton_x"], row["newton_y"]
        limit = tuple(int(np.sign(v)) for v in start)
        sink = targets.get(label)
        if limit not in SINKS:
            require(status == "unresolved" and label == 0, f"False sink on invariant axis at {start}")
            category = "axis"
        else:
            require(status == "consistent" and sink == limit, f"Wrong physical sink at {start}")
            category = ("non_sink" if newton not in SINKS else
                        "same_sink" if newton == sink else "wrong_sink")
        counts[category] += 1
        row.update(limit_x=limit[0], limit_y=limit[1], basin_status=status, basin_label=int(label),
                   sink_x=sink[0] if sink else None, sink_y=sink[1] if sink else None, comparison=category)
    require(counts == dict(axis=17, non_sink=28, same_sink=16, wrong_sink=20),
            f"Unexpected comparison counts {counts}")
    return dict(counts)


def plot(folder, rows):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    fig = Figure(figsize=(11.2, 6.4), facecolor="#fcfcfa")
    FigureCanvasAgg(fig)
    ink = "#192e3d"
    palette = {(-1, -1): ("#7254a5", "s"), (1, -1): ("#2873aa", "v"),
               (-1, 1): ("#d47627", "^"), (1, 1): ("#008673", "D")}
    fig.text(.055, .93, "Newton search and physical attraction", fontsize=20, weight="bold", color=ink)
    fig.text(.055, .874, "At the circled start (0.5, 0.5), Newton converges to (−1, −1). "
             "The trajectory tends to (1, 1).", fontsize=12, color=ink)
    for left, field, title in [(.066, "newton", "Newton limit"), (.54, "sink", "Integrated sink")]:
        ax = fig.add_axes((left, .25, .385, .535))
        ax.set_title(title, fontsize=14, color=ink, pad=9, weight="bold")
        ax.set(aspect="equal", xlabel="Initial x", ylabel="Initial y", xlim=(-1.42, 1.42),
               ylim=(-1.42, 1.42), xticks=AXIS, yticks=AXIS)
        for spine in ax.spines.values():
            spine.set_color("#ced6d8")
        ax.set_xticklabels([f"{x:g}" for x in AXIS])
        ax.set_yticklabels([f"{y:g}" for y in AXIS])
        ax.tick_params(labelsize=8, length=0, pad=5, colors=ink)
        for coord in (ax.axhline, ax.axvline):
            coord(0, color="#e1e6e8", zorder=0)
        for (x, y), row in rows.items():
            style = palette.get((row[field+"_x"], row[field+"_y"]))
            if style:
                color, marker = style
                ax.scatter(x, y, marker=marker, s=126, color=color, linewidths=0)
            elif field == "newton":
                ax.scatter(x, y, marker="x", s=54, color="#677780", linewidths=1.5)
            else:
                ax.scatter(x, y, marker="o", s=55, facecolors="none", edgecolors="#677780")
        ax.scatter(.5, .5, s=343, facecolors="none", edgecolors=ink, linewidths=1.7)
    legend = [Line2D([], [], marker=marker, ms=10, color=color, ls="", label=f"{point}")
              for point, (color, marker) in palette.items()]
    legend.extend([Line2D([], [], marker="x", color="#677780", ls="", label="Saddle or source"),
                   Line2D([], [], marker="o", mfc="none", color="#677780", ls="", label="Unresolved")])
    fig.legend(handles=legend, loc="lower center", bbox_to_anchor=(.5, .095), ncol=6,
               frameon=False, handletextpad=.25, columnspacing=1.45, fontsize=10)
    counts = Counter(row["comparison"] for row in rows.values())
    fig.text(.5, .043, f"Of the {len(rows)-counts['axis']} starts that approach a sink, Newton found "
             f"that sink for {counts['same_sink']}, a different sink for {counts['wrong_sink']} "
             f"and a saddle or source for {counts['non_sink']}.", ha="center", color=ink, fontsize=10)
    fig.savefig(folder / "attraction.png", dpi=150)


def study(output, *, figure=False):
    folder = Path(output).resolve() / ("equilibrium-search-" + uuid4().hex)
    folder.mkdir(parents=True)
    for name in ("study.py", "wells.ode"):
        shutil.copyfile(HERE / name, folder / name)
    with closing(Session(cwd=folder, workdir=folder)) as session:
        _, wide = sampled(session, 10.)
        focused, narrow = sampled(session, 1.5)
        rows, targeted = named(session)
    require(not narrow["missing"], "This seeded search missed an analytic root")
    guesses = [eq.values for eq in focused.roots if eq.stable is True]
    first = run_basins(folder / "wells.ode", {"x": AXIS, "y": AXIS}, guesses=guesses,
                       radii=[.02, .02], dwell=1., max_stages=1, workdir=folder)
    require(first.stop == "budget" and first.counts["pending"] == len(GRID),
            "One stage cannot establish agreement")
    result = read_basins(first.path).resume()
    targets, stages = verify_flow(result)
    counts = compare(rows, result, targets)
    basins = verify_replay(result)
    basins.update(checkpoint=first.path.name, stages=stages, csv=result.path.with_suffix(".csv").name,
                  dwell_evidence=result.dwell_evidence, equilibrium_evidence=result.equilibrium_evidence)
    with (folder / "comparison.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[GRID[0]]))
        writer.writeheader()
        writer.writerows(rows[start] for start in GRID)
    if figure:
        plot(folder, rows)
    files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(folder.iterdir())}
    record = folder / "record.json"
    engine = focused.record["settings"]
    software = dict(xpplab=focused.record["xpplab"], numpy=np.__version__, backend=engine["backend"],
                    api=engine["api"], engine=engine["engine"], engine_sha256=engine["engine_sha256"])
    with record.open("x", encoding="utf-8") as stream:
        json.dump(dict(study="equilibrium-search", schema=1, software=software, axis=AXIS,
                       wide=wide, narrow=narrow, targeted=targeted, basins=basins,
                       comparison=counts, sha256=files), stream, indent=2, allow_nan=False)
        stream.write("\n")
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", default="results/equilibrium-search")
    cli.add_argument("--plot", action="store_true", help="Write attraction.png with Matplotlib.")
    args = cli.parse_args()
    print(study(args.output, figure=args.plot))

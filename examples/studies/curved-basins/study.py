"""Study a curved basin boundary with known endpoints and two independent refinements."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from xpplab.basins import read_basins, run_basins


AXES = {"x": np.linspace(-1., 1., 17), "y": np.linspace(-1., 1., 9)}


def endpoint(x, y, elapsed):
    u0 = x - y**2
    u = u0 / np.sqrt(u0**2 + (1 - u0**2) * np.exp(-2 * elapsed))
    v = y * np.exp(-elapsed)
    return np.stack((u + v**2, v), axis=2)


def verify(study):
    if not study.complete:
        raise RuntimeError(f"Incomplete study: {study.stop}")
    x, y = np.meshgrid(*AXES.values())
    sinks = [row for row in study.record["search"] if row["status"] == "sink"]
    if len(sinks) != 2:
        raise RuntimeError("The search did not return both sinks")
    by_sign = {}
    for row in sinks:
        sign = int(np.sign(row["state"][0]))
        if not sign:
            raise RuntimeError("The saddle cannot be a sink")
        np.testing.assert_allclose(row["state"], [sign, 0.], atol=1e-10, rtol=0.)
        np.testing.assert_allclose(sorted(z[0] for z in row["eigenvalues"]), [-2., -1.], atol=1e-5, rtol=0.)
        by_sign[sign] = row["label"]
    predicted = np.where(x < y**2, by_sign[-1], np.where(x > y**2, by_sign[1], 0))
    if study.dwell_evidence != {"checked": 459, "unavailable": 0}:
        raise RuntimeError("Missing sampled dwell evidence")
    errors, unresolved, bound_errors = [], [], []
    for stage, total in zip(study.record["stages"], (5, 5, 10)):
        cells = stage["cells"]
        if any(cell["time"] != total for cell in cells):
            raise RuntimeError("Missing or shifted endpoints")
        labels = np.array([c["label"] for c in cells]).reshape(x.shape)
        np.testing.assert_array_equal(labels[labels > 0], predicted[labels > 0])
        times = total - 1 + np.arange(17) / 16
        exact = np.stack([endpoint(x, y, t) for t in times])
        expected = np.zeros_like(labels)
        for sign, label in by_sign.items():
            inside = np.all(abs(exact - [sign, 0]) <= .02, axis=(0, 3))
            expected[inside] = label
        np.testing.assert_array_equal(labels, expected)
        if any(c["dwell"]["samples"] != 17 for c in cells):
            raise RuntimeError("Unexpected dwell sampling interval")
        discrepancies = []
        for key, bound in (("minimum", exact.min(axis=0)), ("maximum", exact.max(axis=0))):
            stored = np.array([c["dwell"][key] for c in cells]).reshape(bound.shape)
            discrepancies.append(float(np.max(abs(stored - bound))))
        bound_errors.append(max(discrepancies))
        last = np.array([c["final"] for c in cells]).reshape(*x.shape, 2)
        errors.append(float(np.max(np.abs(last - endpoint(x, y, total)))))
        unresolved.append(int(np.count_nonzero(labels == 0)))
    for name, result in (("endpoint", errors), ("dwell extrema", bound_errors)):
        if not (result[0] < 8e-6 and result[1] < result[0] / 12 and result[2] < 8e-5):
            raise RuntimeError(f"Unexpected {name} errors: {result}")
    if unresolved != [13, 13, 5] or study.step_changed.any() or int(study.horizon_changed.sum()) != 8:
        raise RuntimeError("Unexpected dependence on step size or duration")
    np.testing.assert_array_equal(study.status == "unresolved", (x == y**2) | study.horizon_changed)
    return errors, unresolved, bound_errors


def figure(study):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    study.plot(ax)
    y = np.linspace(-1., 1., 301)
    ax.plot(y**2, y, color="0.35", lw=1.5, ls="--", label="Exact boundary")
    x, y = np.meshgrid(*AXES.values())
    changed = study.horizon_changed
    ax.scatter(x[changed], y[changed], s=110, facecolors="none", edgecolors="#cc6d00",
               linewidths=1.8, label="Duration-sensitive")
    ax.set(aspect="equal", xlabel="Initial x", ylabel="Initial y",
           title="Agreement across two steps and two durations")
    ax.legend(loc="center left", bbox_to_anchor=(1, .5), frameon=False)
    path = study.path.with_suffix(".png")
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plot", action="store_true", help="also save a PNG using Matplotlib")
    args = parser.parse_args()
    first = run_basins(Path(__file__).with_name("curved.ode"), AXES, radii=[.02, .02], dwell=1.,
                       starts=16, seed=17, max_stages=1, workdir=args.output)
    if first.stop != "budget" or first.counts["pending"] != 153:
        raise RuntimeError("The first stage cannot establish temporal agreement")
    study = read_basins(first.path).resume()
    errors, unresolved, bound_errors = verify(study)
    repeated = study.replay()
    report = {
        "study": str(study.path), "csv": str(study.path.with_suffix(".csv")),
        "record_sha256": study.record["record_sha256"], "replay": str(repeated.path),
        "newton_starts": len(study.record["search"]), "counts": study.counts,
        "endpoint_errors": errors, "unresolved_per_stage": unresolved,
        "dwell_evidence": study.dwell_evidence, "dwell_extrema_errors": bound_errors,
        "step_changed": int(study.step_changed.sum()), "horizon_changed": int(study.horizon_changed.sum()),
        "comparison": study.compare(repeated),
    }
    if args.plot:
        report["figure"] = str(figure(study))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

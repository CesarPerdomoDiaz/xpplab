"""Check saddle directions, finite offsets and a sampled basin boundary."""
import argparse
import platform
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import warnings

import numpy as np
import xpplab as xs
from xpplab.basins import read_basins, run_basins
from xpplab.mcp import Session


HERE = Path(__file__).resolve().parent
SECTIONS = np.array([-.25, -.125, 0., .125, .25])
MARGIN = 1/32


def require(condition, message):
    if not condition:
        raise ValueError(message)


def curve(s):
    return .5*s + 2*s*s


def exact(s0, w0, t, *, tilt=.5, bend=2.):
    """Return (s, y) along a trajectory, with s initially s0 and y-curve(s) initially w0."""
    s = s0*np.exp(-t)
    w = w0/np.sqrt(w0*w0 + (1.-w0*w0)*np.exp(-2.*t))
    return np.stack((s, tilt*s + bend*s*s + w), axis=-1)


def samples(run, step, total, kind=None):
    info = run.diagnostics
    require(not run.failure and info and info["status"] == "completed", "Incomplete integration")
    if kind:
        require(info["manifold"] == kind and info["pair_visible"], "Unverified branch starts")
    times = np.arange(round(total/abs(step))+1)*step
    require(info["samples"] == len(times) and info["dt"] == step and
            info["solver_time"] == info["last_sample_time"] == info["requested_end_time"] == times[-1],
            "Unexpected solver horizon")
    np.testing.assert_array_equal(run.t, times)
    rows = np.column_stack((run["X"], run["Y"]))
    require(np.isfinite(rows).all(), "Nonfinite state")
    return rows


def compare_branches(model, unit, delta, tables):
    """Match the max-component XPPAUT offset with a Euclidean shooting distance."""
    d = max(unit, .5)*delta
    dt, total = 10*d, 6.25
    model.set(scale=1./unit)
    model.set_options(dt=dt, total=total)
    root, branches = model.manifolds()
    require(root.kind == "saddle" and not root.evidence.flags, "Unresolved saddle")
    require(len(branches) == 4, "Expected four branches")
    np.testing.assert_allclose(sorted(root.evidence.eigenvalues, key=lambda z: z.real),
                               [-1., 1.], atol=1e-10, rtol=0.)
    key = f"scan{len(tables)+1}"
    table = []
    worst, matched, miss = 0., 0., 0.
    cuts = {0.: 0.}
    for kind, step, eps, axis in (("stable", -dt, np.hypot(unit, .5)*delta, "X"),
                                   ("unstable", dt, d, "Y")):
        pair = [r for label, r in branches if label == kind]
        shots = model.shoot(root, eps=eps, directions=kind)
        require(len(pair) == len(shots) == 2, "Missing a branch")

        def initial(run):
            return run[axis][0]

        for sign, run, shot in zip((-1, 1), sorted(pair, key=initial), sorted(shots, key=initial)):
            points = samples(run, step, total, kind)/[unit, 1.]
            other = samples(shot, step, total)/[unit, 1.]
            s0, w0 = (sign*delta, -2*delta**2) if kind == "stable" else (0., sign*d)
            truth = exact(s0, w0, run.t)
            table.append(np.column_stack((run.t, points, other, truth)))
            for observed in (points, other):
                np.testing.assert_allclose(observed[0], truth[0], rtol=0., atol=8*np.finfo("f").eps*delta)
                worst = max(worst, float(np.max(abs(observed-truth))))
            matched = max(matched, float(np.max(abs(points-other))))
            if kind == "stable":
                s, y = points.T
                launch = float(y[0]-curve(s[0]))
                require(launch < 0., "Both tangent starts must lie below the parabola")
                miss = max(miss, abs(launch))
                require(np.all(np.diff(sign*s) > 0.) and sign*s[-1] >= .25,
                        "The sampled branch does not cover the sections")
                for pos in (.125, .25):
                    cuts[sign*pos] = float(np.interp(pos, sign*s, y))
    require(worst < 1e-6 + dt**4/4 and matched < 1e-6, "Trajectory mismatch")
    tables[key] = np.stack(table)
    y = [cuts[s] for s in SECTIONS]
    error = float(np.max(abs(y-curve(SECTIONS))))
    require(error < MARGIN/100, "The sampled branch does not separate the tested starts")
    return dict(table=key, unit=unit, delta=delta, dt=dt, samples_per_branch=len(run),
                offset_error=miss, trajectory_error=worst, matched_error=matched,
                section_y=y, section_error=error)


def refine(model):
    """Vary the numerical step and the launch distance independently."""
    model.set(scale=1.)
    results = []
    for h, delta in [(h, 1/32) for h in (.25, .125, .0625)] + [
            (1/32, d) for d in (1/32, 1/64, 1/128)]:
        model.set_options(dt=h)
        shots = model.shoot(eps=delta*np.hypot(1., .5), total=2.5, directions="stable")
        require(sorted(np.sign(r["X"][0]) for r in shots) == [-1, 1], "Missing a stable sign")
        errors, misses = [], []
        for run in shots:
            rows = samples(run, -h, 2.5)
            s0 = np.sign(rows[0, 0])*delta
            errors.append(float(np.max(abs(rows-exact(s0, -2*delta**2, run.t)))))
            misses.append(float(curve(rows[0, 0])-rows[0, 1]))
        np.testing.assert_allclose(misses, [2*delta**2]*2, rtol=1e-5, atol=0.)
        results.append(dict(dt=h, delta=delta, trajectory_error=max(errors), offset_error=max(misses)))
    a, b, c = [row["trajectory_error"] for row in results[:3]]
    require(10 < a/b < 20 and 10 < b/c < 20, "Unexpected RK4 convergence")
    return dict(fixed_offset=results[:3], fixed_step=results[3:])


def basins(source, output):
    """Cross the exact curve at five sections and verify the archived finite-time labels."""
    y = np.unique(curve(SECTIONS)[:, None] + [-MARGIN, 0., MARGIN])
    axes = dict(x=SECTIONS, y=y)
    guesses = [dict(x=0., y=v) for v in (-1., 0., 1.)]
    result = run_basins(source, axes, guesses=guesses, radii=[.02, .02], dwell=1.,
                        extended_total=12., workdir=output)
    study = read_basins(result.path)
    sinks = {row["state"][1]: row["label"] for row in study.record["search"]
             if row["status"] == "sink"}
    require(study.complete and set(sinks) == {-1., 1.}, "Both sinks are required")
    s0, y0 = np.meshgrid(SECTIONS, y)
    w0 = y0-curve(s0)
    expected = np.where(w0 < 0., sinks[-1.], np.where(w0 > 0., sinks[1.], 0))
    np.testing.assert_array_equal(study.labels, expected)
    np.testing.assert_array_equal(study.status == "unresolved", w0 == 0.)
    require(study.dwell_evidence == dict(checked=3*w0.size, unavailable=0), "Missing dwell evidence")
    errors, extrema = [], []
    require(len(study.record["stages"]) == 3, "Missing a refinement")
    for stage, total in zip(study.record["stages"], (8., 8., 12.)):
        cells = stage["cells"]
        require(all(c["time"] == total and c["status"] == "completed" for c in cells),
                "A sampled state missed its horizon")
        # Half-step and extended runs retain the same 1/64 observation grid.
        times = total - 1 + np.arange(65)/64
        require(all(c["dwell"]["samples"] == 65 and
                    c["dwell"]["first_time"] == times[0] and
                    c["dwell"]["next_time"] == times[1] for c in cells), "Dwell grid changed")
        truth = exact(s0, w0, times[:, None, None])
        labels = np.zeros_like(expected)
        for sink, label in sinks.items():
            inside = np.all(abs(truth - [0., sink]) <= .02, axis=(0, 3))
            labels[inside] = label
        np.testing.assert_array_equal(labels, expected)
        np.testing.assert_array_equal([c["label"] for c in cells], labels.ravel())
        discrepancies = []
        for field, targets in (("minimum", truth.min(axis=0)), ("maximum", truth.max(axis=0))):
            observed = np.array([c["dwell"][field] for c in cells]).reshape(targets.shape)
            discrepancies.append(float(np.max(abs(observed-targets))))
        extrema.append(max(discrepancies))
        final = np.array([c["final"] for c in cells]).reshape(*s0.shape, 2)
        errors.append(float(np.max(abs(final-exact(s0, w0, total)))))
    require(max(errors) < 5e-6 and errors[1] < errors[0]/10, "Unexpected basin endpoint errors")
    require(max(extrema) < 5e-6 and extrema[1] < extrema[0]/10, "Unexpected dwell errors")
    # Repeat the ten immediately adjacent starts without the basin classifier.
    direct = []
    baseline = study.record["stages"][0]["cells"]
    with xs.load(source) as model:
        for i, j in zip(*np.where(abs(w0) == MARGIN)):
            run = model.run(x=s0[i, j], y=y0[i, j])
            rows = samples(run, 1/64, 8.)
            np.testing.assert_array_equal(rows[-1], baseline[i*len(SECTIONS)+j]["final"])
            direct.append(float(np.max(abs(rows-exact(s0[i, j], w0[i, j], run.t)))))
    require(len(direct) == 10 and max(direct) < 1e-6, "Direct integration failed")
    repeated = study.replay()
    comparison = study.compare(repeated)
    require(comparison["same_search"] and comparison["same_results"], "Basin replay changed")
    return dict(study=study.path.name, replay=repeated.path.name, counts=study.counts,
                record_sha256=study.record["record_sha256"], dwell=study.dwell_evidence,
                endpoint_errors=errors, extrema_errors=extrema, direct_errors=direct, exact_replay=True)


def translated(source, output):
    """Check a horizontal tangent whose one-sided difference can be badly tilted."""
    values = dict(base=100., tilt=0., bend=8., x=100.)
    d = 1/256
    options = dict(dt=10*d, total=.625)
    with closing(Session(workdir=output)) as session:
        record = session.saddle_manifolds(str(source), values=values, options=options)
    require(record["status"] == "completed", "The translated branches are incomplete")
    saved, angles, errors = [], [], []
    with xs.load(source) as model:
        model.set(**values)
        model.set_options(**options)
        eq, paths = model.manifolds()
        require(eq.kind == "saddle" and not eq.evidence.flags, "Translated saddle unresolved")
        require(len(paths) == len(record["branches"]) == 4, "Missing a translated branch")
        for label, axis in (("stable", "X"), ("unstable", "Y")):
            signs = [np.sign(run[axis][0]-values.get(axis.lower(), 0.))
                     for kind, run in paths if kind == label]
            require(sorted(signs) == [-1, 1], "Missing a translated sign")
        for (kind, run), item in zip(paths, record["branches"]):
            table = np.ascontiguousarray(run.to_numpy(), dtype="<f8")
            digest = sha256(table.tobytes()).hexdigest()
            require(kind == item["direction"] and item["diagnostics"] == run.diagnostics and
                    digest == item["samples_sha256"], "Fresh branch replay changed")
            path = Path(item["csv"])
            np.testing.assert_array_equal(np.loadtxt(path, delimiter=",", skiprows=1), table)
            saved.append(dict(csv=path.relative_to(output).as_posix(), direction=kind,
                              samples_sha256=digest, diagnostics=run.diagnostics))
            step = 10*d if kind == "unstable" else -10*d
            rows = samples(run, step, .625, kind)
            dx, dy = rows[0]-[100., 0.]
            if kind == "stable":
                angles.append(float(abs(dy)/np.hypot(dx, dy)))
                require(abs(dx) == d and dy-8*dx**2 < 0., "Wrong translated start")
                s0, w0 = dx, -8*d**2
            else:
                require(dx == 0. and abs(dy) == d, "Wrong translated unstable start")
                s0, w0 = 0., dy
            predicted = exact(s0, w0, run.t, tilt=0., bend=8.) + [100., 0.]
            errors.append(np.max(abs(rows-predicted), axis=0).tolist())
    require(len(angles) == 2 and max(angles) < 1e-6, "Wrong translated tangent")
    # At x=100, half a binary32 spacing is 2^-18. y has much finer resolution.
    require(np.all(np.max(errors, axis=0) < [4e-6, 1e-9]), "Wrong translated trajectory")
    return dict(values=values, options=options, max_sine=max(angles), branches=saved,
                trajectory_errors=errors)


def check_map(source):
    with xs.load(source) as model:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            root, paths = model.manifolds()
        require(root.discrete and root.evidence.unstable_count == 1 and
                [k for k, _ in paths] == ["unstable", "unstable"], "Unexpected map branches")
        require(any("inverse map" in str(w.message) for w in seen), "Missing inverse warning")
        shots = model.shoot(eps=.1*np.hypot(1., .5))
        for pair in ([run for _, run in paths], shots):
            require(sorted(np.sign(r["X"][0]) for r in pair) == [-1, 1], "Missing a map sign")
        errors = []
        for run in [r for _, r in paths] + list(shots):
            rows = samples(run, 1., 6.)
            sign = np.sign(rows[0, 0])
            ideal = sign*(-2.)**run.t[:, None]*[.1, .05]
            errors.append(float(np.max(abs(rows-ideal))))
        require(max(errors) < 3e-7, "Wrong map direction or multiplier")
        try:
            model.shoot(directions="stable")
        except ValueError as exc:
            require("inverse map" in str(exc), "Unexpected inverse failure")
        else:
            raise ValueError("A forward iterate cannot supply a stable inverse branch")
    return dict(multiplier=-2., forward=2, inverse_available=False, maximum_error=max(errors))


def draw(output, result):
    """Plot the archived finite-time observations and the two independent controls."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4.8), layout="constrained")
    study = read_basins(output / result["basins"]["study"])
    x, y = np.meshgrid(*(axis["values"] for axis in study.record["axes"]))
    sinks = {row["state"][1]: row["label"] for row in study.record["search"]
             if row["status"] == "sink"}
    for label, marker, color, name in [(sinks[1.], "^", "#006da8", "Upper sink"),
                                       (sinks[-1.], "v", "#b94c14", "Lower sink"),
                                       (0, "x", "#232e41", "Unresolved")]:
        mask = study.labels == label
        left.scatter(x[mask], y[mask], marker=marker, c=color, label=name, s=44, zorder=3)
    s = np.linspace(x.min(), x.max(), 401)
    left.plot(s, curve(s), color="#232e41", lw=1.5, label="Exact boundary")
    left.set(title="Observed basin destinations", xlabel="Initial s", ylabel="Initial y")
    left.set_xticks(SECTIONS)
    controls = result["refinement"]
    right.semilogy([r["offset_error"] for r in controls["fixed_step"]], "s-",
                   color="#8650a0", label="Tangent gap, halving the offset")
    right.semilogy([r["trajectory_error"] for r in controls["fixed_offset"]], "o-",
                   color="#027766", label="Trajectory error, halving the time step")
    right.set(title="Independent refinement tests", xlabel="Number of halvings",
              ylabel="Maximum absolute error", xticks=[0, 1, 2])
    for axis, columns in [(left, 2), (right, 1)]:
        axis.grid(axis="y", alpha=.25)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
        axis.legend(loc="upper center", bbox_to_anchor=(.5, -.18), frameon=False, ncol=columns)
    fig.savefig(output / "summary.png", dpi=150)
    plt.close(fig)


def investigate(output, *, plot=False):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    files = ("boundary.ode", "flip.ode", "study.py")
    for name in files:
        shutil.copyfile(HERE / name, output / name)
    path = output / "boundary.ode"
    tables = {}
    with xs.load(path) as model:
        scans = [compare_branches(model, unit, delta, tables)
                 for unit in (.25, 1., 4.) for delta in (1/512, 1/1024, 1/2048)]
        refinement = refine(model)
    np.savez_compressed(output / "branches.npz", **tables)
    result = dict(engine_sha256=sha256(xs.find_engine_library().resolve().read_bytes()).hexdigest(),
                  python=platform.python_version(), xpplab=xs.__version__, numpy=np.__version__,
                  sections=SECTIONS.tolist(), margin=MARGIN, branches=scans, refinement=refinement,
                  translated=translated(path, output), basins=basins(path, output),
                  flip=check_map(output / "flip.ode"))
    if plot:
        draw(output, result)
    result["sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())
                        if p.is_file()}
    (output / "record.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="a new results directory")
    parser.add_argument("--plot", action="store_true", help="save a PNG summary with Matplotlib")
    args = parser.parse_args()
    report = investigate(args.output, plot=args.plot)
    print(json.dumps(dict(basin_counts=report["basins"]["counts"],
                          largest_section_error=max(d["section_error"] for d in report["branches"]),
                          translated_tangent_error=report["translated"]["max_sine"],
                          flip=report["flip"]), indent=2, allow_nan=False))

"""Calibrate from independent releases, then predict a carried, unobserved input path."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

import numpy as np

import xpplab as xs
from xpplab.calibration import read_calibration, run_calibration
from xpplab.identification import Observation
from xpplab.sweeps import read_sweep, run_sweep


HERE = Path(__file__).resolve().parent
SEED = 20261229
TRUE_RATE = 1.25
BOUNDS = (.25, 3.)
STARTS = (.4, 2.5, 1.)
LEVELS = np.arange(-4, 5) / 8
DT = 1/32
HOLD = .5
DELTA = 1e-4


def releases():
    """Noise comes from one fixed PCG64 stream. The means use the exact solution."""
    rng = np.random.Generator(np.random.PCG64(SEED))
    times = np.arange(1, 9) / 4
    rows = []
    for initial, sigma in [(1., .004), (-1.25, .006), (.75, .005)]:
        measured = initial * np.exp(-TRUE_RATE*times) + sigma * rng.standard_normal(len(times))
        rows.append(Observation(times.copy(), {"x": measured}, initial={"x": initial}, sigma={"x": sigma}))
    return rows[:2], rows[2:]


def reference(training):
    """Certify a unique least-squares minimum of the continuous-time release model."""
    samples = [(t, r.initial["x"], y, r.sigma["x"]) for r in training
               for t, y in zip(r.times, r.values["x"])]
    rates = [-math.log(y/x)/t for t, x, y, _ in samples]
    low, high = min(rates), max(rates)
    # The gradient has one sign outside this bracket. Within it, positive
    # curvature follows termwise when each predicted magnitude exceeds
    # half the measured magnitude.
    if not BOUNDS[0] < low < high < BOUNDS[1] or max(t for t, *_ in samples)*(high-low) >= math.log(2):
        raise AssertionError("This draw does not certify strict convexity throughout the root bracket")
    bracket = [low, high]
    for _ in range(64):
        rate = (low+high)*.5
        gradient = 0.
        for t, initial, y, sigma in samples:
            p = initial * math.exp(-rate*t)
            gradient += (-t*p) * (p-y) / sigma**2
        if gradient > 0:
            high = rate
        else:
            low = rate
    info = sum((t*initial*math.exp(-rate*t)/sigma)**2 for t, initial, _, sigma in samples)
    return dict(bracket=bracket, rate=rate, linearized_variance=1/info)


def calibrate(folder, *, progress=None, max_starts=None, shift=0.):
    training, validation = releases()
    validation[0].values["x"] += shift
    return run_calibration(
        folder / "relax.ode", training, held_out=validation, bounds={"rate": BOUNDS},
        starts=[{"rate": rate} for rate in STARTS], known_noise=True, workdir=folder,
        progress=progress, max_starts=max_starts)


def _interrupted_worker():
    """Only invoked in a disposable subprocess. Exit after a real solve in start two."""
    published = []
    solve = xs.Model.run

    def stop_inside_start(model, **values):
        run = solve(model, **values)
        if published:
            print(json.dumps(dict(saved=published[-1].index, rate=float(values["rate"]),
                                  time=run.diagnostics["solver_time"])), flush=True)
            os._exit(79)
        return run

    xs.Model.run = stop_inside_start
    calibrate(Path.cwd(), progress=published.append)


def interrupt(folder):
    """Keep the one durable JSON and a witness of the unpublished work."""
    with tempfile.TemporaryDirectory() as name:
        child = Path(name)
        shutil.copyfile(folder / "relax.ode", child / "relax.ode")
        env = dict(os.environ, TMP=name, TEMP=name, TMPDIR=name,
                   XPPLAB_ENGINE=str(xs.find_engine_library().resolve()),
                   PYTHONPATH=str(Path(xs.__file__).resolve().parents[1]))
        call = 'import runpy, sys; runpy.run_path(sys.argv[1])["_interrupted_worker"]()'
        result = subprocess.run([sys.executable, "-c", call, str(HERE / "study.py")],
                                env=env, cwd=child, timeout=120, capture_output=True)
        if result.returncode != 79:
            raise RuntimeError(f"Expected child exit 79, got {result.returncode}: {result.stderr!r}")
        trace = json.loads(result.stdout)
        if trace != dict(saved=1, rate=STARTS[1], time=2.):
            raise AssertionError(f"Unexpected interruption point {trace}")
        original, = child.glob("calibration-*.json")
        saved = folder / "calibration-interrupted.json"
        shutil.copyfile(original, saved)
    return read_calibration(saved), dict(child_exit=result.returncode, **trace)


def check_fit(folder, simulate_exit):
    if simulate_exit:
        checkpoint, trace = interrupt(folder)
    else:
        checkpoint, trace = calibrate(folder, max_starts=1), None
    if (checkpoint.stop != ("checkpoint" if simulate_exit else "budget")
            or checkpoint.counts != dict(converged=1, failed=0, unrun=2)
            or checkpoint.estimate is not None):
        raise AssertionError("Unexpected calibration checkpoint")
    original = checkpoint.path.read_bytes()
    prefix_replay = checkpoint.replay()
    added = []
    study = read_calibration(checkpoint.path).resume(progress=lambda event: added.append(event.index))
    if (added != [2, 3] or study.record["restored"] != 1
            or checkpoint.path.read_bytes() != original or study.counts["converged"] != 3):
        raise AssertionError("The recovered fit did not preserve the published prefix")
    replay = study.replay()
    fit = study.estimate
    if fit is None or fit.uncertainty["withheld"] or fit.identifiability["resolved_rank"] != 1:
        raise AssertionError(f"Missing fit or local variance. Inspect {study.path}")
    rate, se = fit.parameters["rate"], fit.uncertainty["standard_errors"]["rate"]
    training, validation = releases()
    expected = reference(training)
    if abs(expected["rate"] - rate) > 2e-6 or abs(se**2 / expected["linearized_variance"] - 1) > 1e-5:
        raise AssertionError("Estimated rate or known-noise variance differs from the exact inverse problem")
    jacobian = np.concatenate([-r.times * r.initial["x"] * np.exp(-rate*r.times) / r.sigma["x"]
                               for r in training])
    np.testing.assert_allclose(fit.weighted_jacobian[:, 0], jacobian, rtol=2e-6, atol=1e-7)
    for r, curve in zip(training + validation, fit.predictions + fit.held_out):
        exact = r.initial["x"] * np.exp(-rate*r.times)
        np.testing.assert_allclose(curve["x"], exact, rtol=0, atol=1e-7)

    # Move every held-out measurement by 50 standard deviations. This
    # should change the validation score without changing the estimator.
    shifted = calibrate(folder, shift=.25)
    original_fit, shifted_fit = study.record["result"], shifted.record["result"]
    comparison = study.compare(shifted)
    if (study.record["attempts"] != shifted.record["attempts"] or original_fit != shifted_fit
            or comparison["same_inputs"] or comparison["same_results"]
            or comparison["same_validation_residuals"] is not False):
        raise AssertionError("Validation data affected the fit or were missing from its recipe")

    rms, shifted_rms = comparison["validation_standardized_rms"]
    if rms >= 2 or shifted_rms <= 45:
        raise AssertionError("The independent validation control did not separate the two records")
    return study, dict(
        checkpoint=checkpoint.path.name, checkpoint_replay=prefix_replay.path.name,
        interruption=trace, resumed=study.path.name, replay=replay.path.name,
        validation_control=shifted.path.name, added_starts=added,
        rate=rate, standard_error=se, reference=expected,
        rate_discrepancy=rate-expected["rate"], validation_standardized_rms=rms,
        shifted_standardized_rms=shifted_rms)


def recurrence(coordinates, rate, hold, carry=True):
    """Exact state and derivative for a sequence of constant drive levels."""
    state, tangent = -.5, 0.
    decay = math.exp(-rate*hold)
    states, tangents = [], []
    for level in coordinates:
        if not carry:
            state, tangent = -.5, 0.
        tangent = decay * (tangent - hold*(state-level))
        state = level + (state-level)*decay
        states.append(state)
        tangents.append(tangent)
    return np.array(states), np.array(tangents)


def endpoints(sweep):
    return np.array([trial["end"]["X"] for trial in sweep.record["trials"]])


def check_path(sweep, rate, dt, hold, carry):
    if not sweep.complete or sweep.counts["measured"] != 2*len(LEVELS)-1:
        raise AssertionError(f"Incomplete sweep {sweep.path}")
    np.testing.assert_array_equal(sweep.coordinates, np.r_[LEVELS, LEVELS[-2::-1]])
    x, _ = recurrence(sweep.coordinates, rate, hold, carry)
    # Each step contracts the old error by R. The local exponential
    # remainder is bounded by z^5/120 because |x-drive| <= 1 throughout.
    z = rate*dt
    contraction = 1 - z + z*z/2 - z**3/6 + z**4/24
    bound = z**5 / (120*(1-contraction))
    bound += float(64 * np.finfo(float).eps * sweep.completed * round(hold/dt))
    endpoint_error = float(np.max(np.abs(endpoints(sweep)-x)))
    stored_error = float(np.max(np.abs(sweep.values-x)))
    if endpoint_error > bound or stored_error > bound + 2**-25:
        raise AssertionError("The relaxation path differs from the independent solution")
    return dict(study=sweep.path.name, rate=rate, dt=dt, hold=hold, carry=carry,
                max_endpoint_error=endpoint_error, max_stored_error=stored_error, allowance=bound,
                center_gap=float(sweep.return_gaps[len(LEVELS)//2]),
                max_abs_gap=float(np.max(np.abs(sweep.return_gaps))))


def predict(folder, result):
    rate = result["rate"]
    se = result["standard_error"]
    paths, evidence = {}, {}
    for name, value, dt, hold, carry in [
            ("coarse", rate, 4*DT, HOLD, True), ("medium", rate, 2*DT, HOLD, True),
            ("fine", rate, DT, HOLD, True), ("reset", rate, DT, HOLD, False),
            ("longer", rate, DT, 4., True), ("settled", rate, DT, 16., True),
            ("minus", rate-DELTA, DT, HOLD, True), ("plus", rate+DELTA, DT, HOLD, True)]:
        path = run_sweep(folder / "relax.ode", "drive", LEVELS, "x", round_trip=True,
                         continue_runs=carry, workdir=folder, max_trials=11 if name == "fine" else None,
                         values=dict(rate=value, total=hold, dt=dt, nout=round(.125/dt)))
        if name == "fine":
            prefix = path
            payload = prefix.path.read_bytes()
            path = read_sweep(prefix.path).resume()
            if path.record["verified"] != 11 or prefix.path.read_bytes() != payload:
                raise AssertionError("The verified return leg did not preserve the path checkpoint")
            replay = path.replay()
        paths[name] = path
        evidence[name] = check_path(path, value, dt, hold, carry)

    errors = [evidence[name]["max_endpoint_error"] for name in ("coarse", "medium", "fine")]
    ratios = [a/b for a, b in zip(errors, errors[1:])]
    if not all(14 < ratio < 20 for ratio in ratios):
        raise AssertionError("The solver endpoints do not show fourth-order refinement")
    if (evidence["reset"]["max_abs_gap"] != 0 or evidence["fine"]["center_gap"] <= .2
            or not 1e-4 < evidence["longer"]["center_gap"] < .01
            or evidence["settled"]["max_abs_gap"] > 1e-8):
        raise AssertionError("The carry, reset and long-hold controls do not distinguish lag")

    sweep = paths["fine"]
    predicted, derivative = recurrence(sweep.coordinates, rate, HOLD)
    truth, _ = recurrence(sweep.coordinates, TRUE_RATE, HOLD)
    numerical = (endpoints(paths["plus"])-endpoints(paths["minus"])) / (2*DELTA)
    tangent_error = float(np.max(np.abs(derivative-numerical)))
    if tangent_error > 1e-6:
        raise AssertionError("The sensitivity of the carried initial state is missing")
    first, last = np.flatnonzero(sweep.coordinates == 0.)
    # Both visits depend on one fitted rate. Differentiate their difference.
    gap_se = abs(derivative[last]-derivative[first])*se
    with (folder / "prediction.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["visit", "leg", "drive", "stored", "endpoint", "exact_at_fit",
                         "exact_at_true_rate", "derivative", "local_standard_error"])
        for i, row in enumerate(zip(sweep.legs, sweep.coordinates, sweep.values, endpoints(sweep),
                                    predicted, truth, derivative, np.abs(derivative)*se), 1):
            writer.writerow([i, *row])
    return paths, dict(
        paths=evidence, path_checkpoint=prefix.path.name, path_replay=replay.path.name,
        error_ratios=ratios, sensitivity_step=DELTA, max_sensitivity_error=tangent_error,
        center_gap_at_fitted_rate=float(predicted[last]-predicted[first]),
        center_gap_at_true_rate=float(truth[last]-truth[first]),
        center_gap_derivative=float(derivative[last]-derivative[first]),
        center_gap_standard_error=float(gap_se))


def plot(folder, result, paths):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10.5, 4.65))
    left, right = fig.subplots(1, 2)
    fig.subplots_adjust(left=.085, right=.97, top=.86, bottom=.26, wspace=.28)
    blue, rust, teal, ink = "#224f88", "#ae4318", "#087262", "#263447"
    for axis, title in zip((left, right), ("A    Independent releases", "B    Ordered drive prediction")):
        axis.set_title(title, loc="left", fontsize=13, fontweight="bold", color=ink, pad=15)
        axis.grid(axis="y", color="#e3e7ed", lw=.8)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
        axis.tick_params(labelsize=9, colors=ink)
    training, validation = releases()
    t = np.linspace(0, 2, 301)
    for i, row in enumerate(training + validation):
        color = rust if i == 2 else blue
        y = row.initial["x"] * np.exp(-result["rate"]*t)
        left.plot(t, y, "--" if i == 2 else "-", color=color, lw=1.6)
        left.plot(row.times, row.values["x"], "s" if i == 2 else "o", markersize=4, color=color,
                  label=("Training", None, "Held out")[i])
    left.set(xlabel="Time since release", ylabel="State x", xticks=np.arange(0, 2.1, .5))
    left.legend(loc="lower center", bbox_to_anchor=(.5, -.37), ncol=2, frameon=False, fontsize=9)
    right.plot(LEVELS, LEVELS, ":", lw=1.5, color="#717883", label="Equilibrium")
    sweep = paths["fine"]
    for part, label, style, color in [(slice(None, len(LEVELS)), "Outbound", "o-", blue),
                                      (slice(len(LEVELS)-1, None), "Return", "s-", rust)]:
        right.plot(sweep.coordinates[part], sweep.values[part], style, lw=1.8, markersize=4,
                   color=color, label=label)
    right.plot(LEVELS, paths["reset"].values[:len(LEVELS)], "^--", lw=1.2, markersize=4,
               color=teal, label="Reset")
    first, last = np.flatnonzero(sweep.coordinates == 0.)
    right.annotate("", (0, sweep.values[last]), (0, sweep.values[first]),
                   arrowprops=dict(arrowstyle="<->", color=ink))
    right.set(xlabel="Drive held for 0.5 time units", ylabel="End state x",
              xticks=np.arange(-.5, .51, .25))
    right.legend(loc="lower center", bbox_to_anchor=(.5, -.405), ncol=2, frameon=False, fontsize=9)
    fig.savefig(folder / "prediction.png", dpi=160)


def study(output, *, simulate_exit=False, figure=False):
    folder = Path(output).resolve() / ("relaxation-" + uuid4().hex)
    folder.mkdir(parents=True)
    for name in ("study.py", "relax.ode"):
        shutil.copyfile(HERE / name, folder / name)
    fit, calibration = check_fit(folder, simulate_exit)
    paths, prediction = predict(folder, calibration)
    if figure:
        plot(folder, calibration, paths)
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
    report = folder / "record.json"
    with report.open("x", encoding="utf-8") as file:
        json.dump(dict(software=fit.estimate.provenance, seed=SEED, true_rate=TRUE_RATE,
                       calibration=calibration, prediction=prediction, sha256=hashes),
                  file, allow_nan=False, indent=2)
        file.write("\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", default="results/ordered-calibration")
    cli.add_argument("--interrupt", action="store_true",
                     help="Simulate an abrupt exit inside start two in an isolated child process.")
    cli.add_argument("--plot", action="store_true", help="Also write prediction.png with Matplotlib.")
    args = cli.parse_args()
    print(study(args.output, simulate_exit=args.interrupt, figure=args.plot))

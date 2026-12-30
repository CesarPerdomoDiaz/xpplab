"""Separate parameter ambiguity from optimizer convergence with a known load."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
from uuid import uuid4

import numpy as np

from xpplab import Model
from xpplab.identification import Observation, estimate_parameters


MODEL = Path(__file__).with_name("oscillator.ode")
NAMES = ("mass", "drag", "spring")
TRUTH = np.array([1.25, .7, 18.])
BOUNDS = {"mass": [.5, 2.4], "drag": [.2, 1.8], "spring": [8., 48.]}
WIDTHS = np.array([hi - lo for lo, hi in BOUNDS.values()])
STARTS = [dict(zip(NAMES, theta)) for theta in
          ((.65 * TRUTH).tolist(), (1.5 * TRUTH).tolist(), [1.8, .4, 24.])]
INITIAL = [
    dict(x=.04, v=0., force=0.),
    dict(x=0., v=0., force=.0012),
    dict(x=0., v=0., force=1.2),
    dict(x=-.02, v=.01, force=-.7),
]
TIMES = np.arange(161) / 32
SIGMA = .0002
LABELS = ("free", "weak", "strong", "validation")
DESIGNS = {"free": (0,), "weak": (0, 1), "strong": (0, 2)}


def exact(theta, initial):
    """Underdamped solution. Also analytic for tiny complex parameter steps."""
    mass, drag, spring = theta
    g = drag / (2 * mass)
    omega = np.sqrt(spring / mass - g*g)
    equilibrium = initial["force"] / spring
    z = initial["x"] - equilibrium
    return equilibrium + np.exp(-g * TIMES) * (
        z * np.cos(omega * TIMES) + (initial["v"] + g*z) / omega * np.sin(omega * TIMES))


def observations(seed):
    rng = np.random.default_rng(seed)
    truth = [exact(TRUTH, initial) for initial in INITIAL]
    # Pair the two alternative force experiments by sharing their noise.
    # No fit uses both force traces at once.
    release, load = rng.normal(0, SIGMA, (2, len(TIMES)))
    data = [Observation(TIMES, {"x": x + noise}, initial, {"x": SIGMA})
            for initial, x, noise in zip(INITIAL, truth, (release, load, load))]
    held = Observation(TIMES, {"x": truth[-1]}, INITIAL[-1])
    return truth, data, held


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def tangent_check(fit, theta, data):
    """Differentiate the exact displacement, independent of the C integrator."""
    def reference(values):
        return np.concatenate([exact(values, row.initial) for row in data]) / SIGMA

    delta = 1e-20
    columns = [reference(theta + 1j * delta * shift).imag / delta for shift in np.diag(WIDTHS)]
    independent = np.column_stack(columns)
    stored = fit.weighted_jacobian * WIDTHS
    scale = np.linalg.norm(independent, ord=2)
    if not np.isfinite(scale) or scale <= 0:
        raise RuntimeError("The reference tangent is invalid")
    # Scaling the three coefficients together has this direction in the
    # normalized coordinates of the weighted Jacobian.
    direction = theta / WIDTHS
    direction /= np.linalg.norm(direction)
    weak = fit.identifiability["weak_directions"]
    reference_rank = int(np.linalg.matrix_rank(independent))
    if reference_rank != fit.identifiability["resolved_rank"]:
        raise RuntimeError("The exact and stored sensitivity ranks disagree")
    relative = float(np.linalg.norm(stored - independent, ord=2) / scale)
    if not relative < 1e-6:
        raise RuntimeError("The integrated and exact sensitivities disagree")
    qr_error = None
    if fit.uncertainty["covariance"] is not None:
        # Use a QR solve on the exact derivative in physical units as an
        # independent control of each reported SVD-based covariance.
        _, upper = np.linalg.qr(independent / WIDTHS)
        inverse = np.linalg.solve(upper, np.eye(len(theta)))
        expected = inverse @ inverse.T
        difference = fit.uncertainty["covariance"] - expected
        qr_error = float(np.linalg.norm(difference, ord=2) / np.linalg.norm(expected, ord=2))
        if not qr_error < 1e-5:
            raise RuntimeError("The SVD and exact QR covariance calculations disagree")
    return {
        "reference_rank": reference_rank,
        "reference_spectrum": np.linalg.svd(independent, compute_uv=False).tolist(),
        "relative_operator_error": relative,
        "relative_qr_covariance_error": qr_error,
        "relative_scale_response": float(np.linalg.norm(independent @ direction) / scale),
        "scale_direction_cosine": abs(float(np.dot(weak[0]["scaled_direction"], direction)))
        if len(weak) == 1 else None,
    }


def estimate(path, data, held, truth):
    fit = estimate_parameters(path, data, bounds=BOUNDS, starts=STARTS, held_out=[held],
                              known_noise=True)
    theta = np.array([fit.parameters[name] for name in NAMES])
    prediction = fit.held_out[0]["x"]
    if not np.isfinite(prediction).all():
        raise RuntimeError("The validation prediction contains missing values")
    reference = exact(theta, INITIAL[-1])
    with Model(path) as model:
        # Keep the physical sampling times fixed at 32 Hz.
        fine = model.run(**fit.parameters, **INITIAL[-1], dt=1/512, nout=16)
        if (not fine.diagnostics or fine.diagnostics["status"] != "completed"
                or not np.array_equal(fine.t, TIMES) or not np.isfinite(fine["x"]).all()):
            raise RuntimeError(f"Incomplete refined prediction: {fine.diagnostics}")
        refined = fine["x"].copy()
    if max(np.max(abs(prediction - reference)), np.max(abs(refined - reference))) >= 2e-8:
        raise RuntimeError("The validation integrations disagree with the exact solution")
    attempts = []
    for row in fit.attempts:
        item = dict(row)
        if row["success"]:
            check = exact(row["coefficients"], INITIAL[-1])
            item["exact_validation_rms_m"] = rms(check - truth[-1])
        attempts.append(item)
    return fit, {
        "parameters": fit.parameters,
        "attempts": attempts,
        "identifiability": fit.identifiability,
        "uncertainty": fit.uncertainty,
        "correlation": fit.correlation.tolist() if fit.correlation is not None else None,
        "tangents": tangent_check(fit, theta, data),
        "validation_rms_m": rms(prediction - truth[-1]),
        "validation_max_solver_error_m": float(np.max(abs(prediction - reference))),
        "refined_max_solver_error_m": float(np.max(abs(refined - reference))),
        "refinement_max_change_m": float(np.max(abs(prediction - refined))),
    }


def scale_check(data):
    """Scan a known symmetry of the exact equations, without fitting a model."""
    rows = []
    for scale in np.arange(120, 301) / 200:
        residuals = [(exact(scale * TRUTH, row.initial) - row.values["x"]) / SIGMA for row in data]
        rows.append([scale] + [rms(np.concatenate([residuals[i] for i in indices]))
                               for indices in DESIGNS.values()])
    return np.array(rows)


def write_traces(writer, seed, truth, data, fits):
    predictions = {}
    for key, indices in DESIGNS.items():
        predictions[key] = dict(zip(indices, fits[key].predictions))
        predictions[key][len(data)] = fits[key].held_out[0]
    for i, name in enumerate(LABELS):
        measured = data[i].values["x"] if i < len(data) else None
        for j, t in enumerate(TIMES):
            row = [seed, name, t, truth[i][j], "" if measured is None else measured[j]]
            row.extend(series[i]["x"][j] if i in series else "" for series in predictions.values())
            writer.writerow(row)


def summarize(records):
    def span(values):
        return [float(min(values)), float(np.median(values)), float(max(values))]
    report = {}
    for key in DESIGNS:
        fits = [row[key] for row in records]
        eligible = [r for r in fits if not r["uncertainty"]["withheld"]]
        reasons = Counter(reason for r in fits for reason in r["uncertainty"]["withheld"])
        spread = {n: float(np.std([r["parameters"][n] for r in fits], ddof=1))
                  for n in NAMES} if len(fits) > 1 else None
        errors = {n: float(np.median([r["uncertainty"]["standard_errors"][n] for r in eligible]))
                  for n in NAMES} if eligible else None
        # With the exact ratios drag/mass and spring/mass given, only
        # the loaded trace responds to a common scale. This optimistic
        # one-parameter reference uses the true coefficients at design time.
        ideal = None
        if key != "free":
            load = exact(TRUTH, INITIAL[DESIGNS[key][-1]])
            ideal = float(TRUTH[0] * SIGMA / np.linalg.norm(load))
        report[key] = dict(
            resolved_ranks=[r["identifiability"]["resolved_rank"] for r in fits],
            nominal_ranks=[r["identifiability"]["numerical_rank"] for r in fits],
            successful_starts=sum(s["success"] for r in fits for s in r["attempts"]),
            fits_at_bound=sum(bool(r["identifiability"]["active_bounds"]) for r in fits),
            covariances_issued=len(eligible), covariance_exclusions=dict(reasons),
            sample_sd=spread, median_issued_standard_error=errors,
            ideal_known_ratios_mass_sd_kg=ideal,
            max_relative_qr_covariance_error=max(
                (r["tangents"]["relative_qr_covariance_error"] for r in eligible), default=None),
            total_starts=sum(len(r["attempts"]) for r in fits),
            validation_rms_m_min_median_max=span([r["validation_rms_m"] for r in fits]),
            mass_kg_min_median_max=span([r["parameters"]["mass"] for r in fits]),
            max_validation_solver_error_m=max(r["validation_max_solver_error_m"] for r in fits),
            max_refined_solver_error_m=max(r["refined_max_solver_error_m"] for r in fits),
            max_refinement_change_m=max(r["refinement_max_change_m"] for r in fits),
            max_relative_tangent_error=max(r["tangents"]["relative_operator_error"] for r in fits),
        )
    return report


def draw_plot(path, truth, data, records, profile):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, amber, green = "#185887", "#b2531f", "#007665"
    fig, panels = plt.subplots(2, 2, figsize=(10.5, 7.5), constrained_layout=True)
    traces, loss, free_test, transfer = panels.ravel()
    fig.suptitle("How a known force separates mass, damping and stiffness", fontsize=16)
    for ax in panels.ravel():
        ax.spines["right"].set_visible(False)
        ax.spines["top"].set_visible(False)
        ax.grid(axis="y", color="#e1e6eb", linewidth=.7)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=9)
    for i, color, name, marker in ((0, blue, "Free release", "o"), (2, amber, "1.2 N load", "s")):
        traces.plot(TIMES, 1e3*truth[i], color=color, lw=1.5)
        traces.plot(TIMES[::5], 1e3*data[i].values["x"][::5], linestyle="none", marker=marker,
                     ms=3, color=color, label=name)
    traces.set(title="A   Synthetic measurements", xlabel="Time (s)", ylabel="Displacement (mm)")
    traces.legend(frameon=False, loc="upper right", ncol=2, fontsize=9)

    loss.semilogy(profile[:, 0], profile[:, 1], color=blue, ls="--", label="Free release")
    loss.semilogy(profile[:, 0], profile[:, 3], color=amber, label="Free + 1.2 N")
    loss.axvline(1., color=".35", lw=1, ls=":")
    loss.set(title="B   Change all three coefficients together",
             xlabel="Common scale factor", ylabel="RMS residual (noise units)")
    loss.legend(frameon=False, loc="upper right", fontsize=9)

    free = records[0]["free"]["attempts"]
    for attempt, color, style in zip(free, (blue, amber, green), ("-", "--", "-.")):
        if attempt["success"]:
            values = attempt["coefficients"]
            free_test.plot(TIMES, 1e3*exact(values, INITIAL[-1]), color=color, ls=style,
                           label=f"{values[0]:.3f} kg", lw=1.5)
    free_test.plot(TIMES, 1e3*truth[-1], color="#111111", ls=":", lw=2, label="Exact")
    free_test.set(title="C   Predict −0.7 N from free release alone",
                  xlabel="Time (s)", ylabel="Displacement (mm)")
    free_test.legend(frameon=False, loc="lower right", ncol=2, fontsize=9)

    for i, (key, color) in enumerate(zip(DESIGNS, (blue, "#774783", amber))):
        errors = 1e3 * np.array([row[key]["validation_rms_m"] for row in records])
        shift = np.linspace(-.19, .19, len(records)) if len(records) > 1 else np.zeros(1)
        transfer.scatter(i + shift, errors, color=color, s=22, alpha=.8, edgecolors="none")
        transfer.hlines(np.median(errors), i - .26, i + .26, color="black", lw=1.1)
    noun = "draw" if len(records) == 1 else "draws"
    transfer.set(yscale="log", xlim=(-.5, 2.5), title="D   Prediction errors at −0.7 N",
                 ylabel="RMS error (mm)", xlabel=f"Training data  ·  {len(records)} noise {noun}")
    transfer.set_xticks(range(3))
    transfer.set_xticklabels(["Free only", "+ 1.2 mN", "+ 1.2 N"])
    fig.savefig(path, dpi=160)
    plt.close(fig)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def study(output, seed=17, replicates=1, plot=False):
    if type(seed) is not int or seed < 0 or type(replicates) is not int or replicates < 1:
        raise ValueError("Provide a nonnegative integer seed and a positive integer replicate count")
    folder = Path(output) / ("known-force-" + uuid4().hex)
    folder.mkdir(parents=True)
    model = folder / MODEL.name
    shutil.copyfile(MODEL, model)
    shutil.copyfile(__file__, folder / "study.py")
    records = []
    with (folder / "observations.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["seed", "record", "time_s", "generated_m", "observed_m"]
                        + [f"{key}_prediction_m" for key in DESIGNS])
        for draw in range(seed, seed + replicates):
            truth, data, held = observations(draw)
            fits, entry = {}, {"seed": draw}
            for key, indices in DESIGNS.items():
                training = [data[i] for i in indices]
                fit, entry[key] = estimate(model, training, held, truth)
                if draw == seed and not fits:
                    provenance = dict(fit.provenance, python=sys.version.split()[0])
                if (fit.provenance["source_sha256"] != digest(model)
                        or any(provenance[k] != v for k, v in fit.provenance.items())):
                    raise RuntimeError("The study inputs or software changed between experiments")
                fits[key] = fit
            records.append(entry)
            write_traces(writer, draw, truth, data, fits)
    first_truth, first_data, _ = observations(seed)
    profile = scale_check(first_data)
    np.savetxt(folder / "scale.csv", profile, delimiter=",", comments="",
               header="factor,free_rms_standardized,weak_rms_standardized,strong_rms_standardized")
    if plot:
        draw_plot(folder / "predictions.png", first_truth, first_data, records, profile)
    files = ("study.py", MODEL.name, "observations.csv", "scale.csv") + (("predictions.png",) if plot else ())
    record = dict(
        format="xpplab.known-force-identification/1", provenance=provenance,
        settings=dict(truth=TRUTH.tolist(), parameter_order=NAMES, bounds=BOUNDS, starts=STARTS,
                      initial=INITIAL, labels=LABELS, designs=DESIGNS, paired_noise=["weak", "strong"],
                      sigma_m=SIGMA, known_noise=True, seed=seed, replicates=replicates,
                      sample_rate_hz=32, duration_s=5, dt=1/256, nout=8, refined_dt=1/512,
                      refined_nout=16, objective="standardized linear least squares"),
        results=records, summary=summarize(records),
        replay=["python", "study.py", "--output", "repeat", "--seed", str(seed),
                "--replicates", str(replicates)] + (["--plot"] if plot else []),
        sha256={name: digest(folder / name) for name in files},
    )
    path = folder / "record.json"
    path.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--plot", action="store_true",
                        help="plot the first seed and validation errors with Matplotlib")
    args = parser.parse_args()
    saved = study(args.output, args.seed, args.replicates, args.plot)
    print(saved)
    print(json.dumps(json.loads(saved.read_text(encoding="utf-8"))["summary"], indent=2))

"""Fit two stiffness coefficients to independent synthetic displacement records."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
from pathlib import Path

import matplotlib
import numpy as np
import scipy
from scipy.special import ellipj

import xpplab as xs
from xpplab.identification import Observation, estimate_parameters


MODEL = Path(__file__).with_name("spring.ode")
TRUTH = [2.0, 1.5]
BOUNDS = ([0.5, 0.1], [4.0, 3.0])
STARTS = ([1.0, 0.5], [2.8, 2.5], [3.5, 0.4])
TIMES = np.arange(41) / 10
AMPLITUDES = (0.25, 1.0, 0.65)


def exact(amplitude, times, alpha, beta):
    omega2 = alpha + beta * amplitude**2
    parameter = beta * amplitude**2 / (2 * omega2)
    return amplitude * ellipj(np.sqrt(omega2) * times, parameter)[1]


def check_tangents(amplitudes, coefficients, estimate):
    """Compare every fitted tangent to central differences of the exact solution."""
    widths = np.array(estimate.identifiability["parameter_widths"])
    weighted = estimate.weighted_jacobian * widths
    scale = np.linalg.norm(weighted, ord=2)
    if not scale:
        raise RuntimeError("The engine returned an all-zero tangent matrix")

    def reference(values):
        return np.concatenate([exact(a, TIMES, *values) for a in amplitudes])

    steps = [1e-4, 1e-5]
    checks = []
    previous = None
    for step in steps:
        # Derivative in interval-scaled coordinates. Dividing by 2*step
        # rather than 2*step*width incorporates column scaling directly.
        columns = [(reference(coefficients + delta) - reference(coefficients - delta)) / (2 * step)
                   for delta in np.diag(step * widths)]
        matrix = np.column_stack(columns)
        change = None if previous is None else float(np.linalg.norm(matrix - previous, ord=2) / scale)
        checks.append({
            "step_fraction_of_width": step,
            "relative_operator_error": float(np.linalg.norm(matrix - weighted, ord=2) / scale),
            "relative_reference_change": change,
            "reference_singular_values": np.linalg.svd(matrix, compute_uv=False).tolist(),
        })
        previous = matrix
    return checks


def prediction(model, amplitudes, coefficients, dt):
    result = []
    for amplitude in amplitudes:
        run = model.run(alpha=coefficients[0], beta=coefficients[1], x=amplitude,
                        v=0, dt=dt, total=TIMES[-1])
        if (not run.diagnostics or run.diagnostics["status"] != "completed"
                or len(run.t) < 2 or not np.all(np.diff(run.t) > 0) or
                abs(run.t[0]) > 1e-6 or abs(run.t[-1] - TIMES[-1]) > 1e-6 or
                not np.all(np.isfinite(run["X"]))):
            raise RuntimeError("The simulation did not cover the observation interval")
        result.append(np.interp(TIMES, run.t, run["X"]))
    return np.concatenate(result)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_revision(directory):
    """Identify a checkout only when it tracks these exact study inputs."""
    if not shutil.which("git"):
        return None
    git = ["git", "-C", str(directory)]
    paths = ["study.py", "spring.ode"]
    head = subprocess.run([*git, "rev-parse", "--verify", "HEAD"], capture_output=True, text=True)
    if head.returncode:
        return None
    revision = head.stdout.strip()
    tracked = subprocess.run([*git, "ls-files", "--error-unmatch", "--", *paths], capture_output=True)
    if tracked.returncode:
        return None
    same = subprocess.run([*git, "diff", "--quiet", revision, "--", *paths], capture_output=True)
    return revision if same.returncode == 0 else None


def study(output, noise_std, seed):
    if not np.isfinite(noise_std) or noise_std < 0:
        raise ValueError("noise standard deviation must be finite and nonnegative")
    output.mkdir(parents=True, exist_ok=True)
    source = output / "spring.ode"
    shutil.copyfile(MODEL, source)
    rng = np.random.default_rng(seed)
    exact_data = np.array([exact(a, TIMES, *TRUTH) for a in AMPLITUDES])
    observations = exact_data[:2] + rng.normal(0, noise_std, exact_data[:2].shape)
    amplitudes = AMPLITUDES[:2]
    dt = 0.005
    names = ("alpha", "beta")
    training = [Observation(TIMES, {"X": y}, {"x": a, "v": 0})
                for a, y in zip(amplitudes, observations)]
    held = Observation(TIMES, {"X": exact_data[2]}, {"x": AMPLITUDES[2], "v": 0})
    estimate = estimate_parameters(source, training, bounds=dict(zip(names, zip(*BOUNDS))),
                                   starts=[dict(zip(names, s)) for s in STARTS],
                                   settings={"dt": dt}, held_out=[held])
    best = [float(estimate.parameters[k]) for k in names]
    fitted = np.array([record["X"] for record in estimate.predictions + estimate.held_out])
    with xs.load(source) as model:
        refined = prediction(model, AMPLITUDES, best, dt / 2).reshape(exact_data.shape)

    times = np.tile(TIMES, len(AMPLITUDES))
    measured = np.vstack((observations, exact_data[2]))
    residuals = fitted - measured
    np.savetxt(output / "traces.csv", np.column_stack((
        np.repeat(AMPLITUDES, len(TIMES)), times, measured.ravel(), fitted.ravel(),
        residuals.ravel(), exact_data.ravel(), refined.ravel())), delimiter=",",
        header="amplitude_m,time_s,observation_m,fitted_m,residual_m,exact_m,refined_m", comments="")
    # Columns are derivatives with respect to relative changes in each coefficient.
    scaled = estimate.weighted_jacobian * best
    singular = {label: np.linalg.svd(block, compute_uv=False).tolist() for label, block in
                (("low_amplitude", scaled[:len(TIMES)]), ("combined", scaled))}
    import matplotlib.pyplot as plt
    fig, (trace, error) = plt.subplots(2, 1, sharex=True, figsize=(7, 5), layout="constrained")
    for i, amplitude in enumerate(AMPLITUDES):
        label = f"{amplitude:g} m " + ("(validation)" if i == 2 else "(fit)")
        line, = trace.plot(TIMES, fitted[i], label=label)
        trace.plot(TIMES[::3], measured[i, ::3], ".", color=line.get_color())
        error.plot(TIMES, residuals[i], color=line.get_color())
    trace.set_ylabel("Displacement (m)")
    trace.legend()
    error.set(xlabel="Time (s)", ylabel="Residual (m)")
    fig.savefig(output / "fit.png", dpi=160)
    plt.close(fig)
    record = {
        "schema": 1, "model": source.name, "script": Path(__file__).name,
        "source_checkout": source_revision(MODEL.parent),
        "engine_sha256": digest(xs.find_engine_library()),
        "software": {"xpplab": xs.__version__, "python": platform.python_version(),
                     "numpy": np.__version__, "scipy": scipy.__version__, "matplotlib": matplotlib.__version__},
        "settings": {"solver": "rungekutta", "dt": dt, "refined_dt": dt/2, "seed": seed,
                     "noise_std_m": noise_std, "truth": TRUTH, "bounds": BOUNDS,
                     "starts": STARTS, "v0_m_per_s": 0.0, "fit_amplitudes_m": amplitudes,
                     "validation_amplitude_m": AMPLITUDES[2], "measured_variable": "X",
                     "objective": "unweighted displacement least squares",
                     "jacobian": "forward variational equations with fixed initial states"},
        "interval_scaled_identifiability": estimate.identifiability,
        "independent_tangent_check": check_tangents(amplitudes, np.asarray(best), estimate),
        "fits": estimate.attempts, "parameter_correlation": (
            estimate.correlation.tolist() if estimate.correlation is not None else None),
        "best_coefficients": best, "relative_parameter_singular_values": singular,
        "validation_rms_m": float(np.sqrt(np.mean(residuals[-1]**2))),
        "refinement_max_change_m": float(np.max(np.abs(fitted-refined))),
        "replay": ["python", "study.py", "--output", "repeat", "--noise-std", str(noise_std),
                   "--seed", str(seed)],
    }
    shutil.copyfile(__file__, output / "study.py")
    record["sha256"] = {name: digest(output / name) for name in
                        ("study.py", "spring.ode", "traces.csv", "fit.png")}
    (output / "record.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--noise-std", type=float, default=0.0, help="training noise in metres")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    result = study(args.output, args.noise_std, args.seed)
    print("Estimated linear and cubic stiffness per unit mass:", result["best_coefficients"])
    print("Held-out displacement RMS (m):", result["validation_rms_m"])

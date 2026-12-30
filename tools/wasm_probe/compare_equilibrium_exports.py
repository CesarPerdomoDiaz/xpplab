"""Replay the Newton evidence and check independent physical equations."""

import argparse
import copy
import json
import math
from pathlib import Path
import runpy
import tempfile

import numpy as np
import xpplab


PENDULUM = {"focus": .2, "critical": 2., "saddle": .2, "far": .2, "failure": .2}
HOOP = {"singular": 1., "flat": 1., "near": 1.00000005, "branch": 2.}
DRIVE = {"onset": 0., "active": .08, "rest": -.08}


def population_root(drive):
    """Eliminate v with the logit and bracket the remaining scalar zero."""
    def other_rate(u):
        return .25 + (12*(u - .25) + drive - math.log(3*u/(1-u))) / 8

    def residual(u):
        v = other_rate(u)
        return 1/(1 + 3*math.exp(-8*(u - .25) + 4*(v - .25)/3)) - v

    lo, hi = .2, .3
    assert residual(lo) < 0 < residual(hi)
    for _ in range(60):
        u = (lo + hi) / 2
        if residual(u) > 0:
            hi = u
        else:
            lo = u
    u = (lo + hi) / 2
    return np.array([u, other_rate(u)])


def exact_point(label):
    if label in DRIVE:
        return population_root(DRIVE[label])
    theta = {"saddle": math.pi, "far": 4*math.pi, "branch": math.pi/3}.get(label, 0)
    return np.array([theta, 0.])


def equations_and_jacobian(label, state):
    """Independent closed-form RHS and derivative at the actual candidate."""
    x, y = state
    if label == "harmonic":
        return [y, -4*x], [[0, 1], [-4, 0]]
    if label in PENDULUM:
        damping = PENDULUM[label]
        return [y, -math.sin(x) - damping*y], [[0, 1], [-math.cos(x), -damping]]
    if label in HOOP:
        spin = HOOP[label]
        acceleration = .5*spin*math.sin(2*x) - math.sin(x) - .8*y
        return [y, acceleration], [[0, 1], [spin*math.cos(2*x) - math.cos(x), -.8]]
    if label == "clock":
        gain = 1 - x*x - y*y
        return ([gain*x - y, gain*y + x],
                [[gain - 2*x*x, -2*x*y - 1], [1 - 2*x*y, gain - 2*y*y]])
    u = 1/(1 + 3*math.exp(-12*x + 8*y + 1 - DRIVE[label]))
    v = 1/(1 + 3*math.exp(-8*x + 4*y/3 + 5/3))
    a, b = u*(1-u), v*(1-v)
    return [u-x, v-y], [[12*a - 1, -8*a], [8*b, -4*b/3 - 1]]


def pair_error(a, b):
    """Compare entire conjugate pairs without assuming a library ordering."""
    return min(np.max(np.abs(a-b)), np.max(np.abs(a-b[::-1])))


def spectrum(item):
    return np.array(item["real"]) + 1j*np.array(item["imag"])


def check_measurements(label, attempt):
    x = np.array(attempt["state"])
    measured = attempt["checks"]
    rhs, jac = equations_and_jacobian(label, x)
    scale = np.maximum(1., np.abs(x))
    scaled = np.asarray(jac) * scale[None, :] / scale[:, None]
    residual = np.max(np.abs(rhs))
    np.testing.assert_allclose(measured["residualInf"], residual, rtol=0, atol=2e-14)
    np.testing.assert_allclose(measured["scaledResidual"], np.max(np.abs(rhs/scale)), rtol=0, atol=2e-14)
    rcond = 1/np.linalg.cond(scaled, np.inf)
    np.testing.assert_allclose(measured["rcond"], rcond, rtol=2e-7, atol=1e-10)
    if rcond > 0:
        correction = np.linalg.solve(scaled, rhs/scale)
        # Trigonometric and sigmoid evaluation roundoff can be amplified by
        # the inverse Jacobian near a multiple root.
        amplified = 16*np.finfo(float).eps*max(1., np.linalg.norm(np.linalg.inv(scaled), np.inf))
        np.testing.assert_allclose(measured["scaledCorrection"], np.max(np.abs(correction)),
                                   rtol=2e-7, atol=amplified)
    checked = spectrum(attempt["checked"])
    error = pair_error(checked, np.linalg.eigvals(jac))
    # The critically damped system has a defective double eigenvalue.
    assert error <= (2e-6 if label == "critical" else 1e-7), (label, error)
    np.testing.assert_allclose(measured["spectralDifference"], pair_error(spectrum(attempt["native"]), checked),
                               rtol=1e-10, atol=1e-13)
    if attempt["stability"] != "unresolved":
        assert measured["flags"] in (0, 64)
        assert np.min(np.abs(checked.real)) > measured["neutralBand"]
    return error


def verify_study(model, study, label):
    assert study["states"] == model.variables
    guess = np.array(study["sample"])
    if label == "failure":
        assert study["failure"]["code"] == "equilibrium"
        assert not study["attempts"]
        try:
            model.equilibrium(dict(zip(model.variables, guess)))
        except xpplab.EngineError as error:
            assert "Newton" in str(error)
        else:
            raise AssertionError("The failed pendulum search unexpectedly converged")
        return 0, 0.
    assert study["failure"] is None
    attempts = study["attempts"]
    assert len(attempts) == (3 if label in ("active", "rest", "branch", "flat") else 1)
    worst = 0.
    for attempt in attempts:
        np.testing.assert_array_equal(attempt["guess"], guess)
        native = model.equilibrium(dict(zip(model.variables, guess)))
        x = np.array([native.values[key] for key in model.variables])
        np.testing.assert_allclose(attempt["state"], x, rtol=0, atol=1e-9)
        assert pair_error(spectrum(attempt["native"]), native.eigenvalues) < 1e-7
        worst = max(worst, check_measurements(label, attempt))
        guess = np.array(attempt["state"])
        np.testing.assert_allclose(attempt["driftFromFirst"], np.max(np.abs(guess - attempts[0]["state"])))
    if label == "flat":
        # A tiny residual is insufficient to identify this cubic zero.
        assert abs(guess[0]) > 1e-4 and attempts[-1]["stability"] == "unresolved"
    else:
        np.testing.assert_allclose(guess, exact_point(label), rtol=0, atol=1e-7)
    if label == "onset":
        assert np.min(spectrum(attempts[0]["native"]).real) > 1e-4
        expected = np.array([1j, -1j]) * math.sqrt(11)/4
        assert pair_error(spectrum(attempts[0]["checked"]), expected) < 1e-7
        assert attempts[0]["stability"] == "unresolved"
    return len(attempts), worst


def verify_saddles(artifacts, browser):
    """Run the trusted local script only after checking the download."""
    script = Path(__file__).resolve().parents[2] / "docs/lab/assets/saddle.py"
    assert script.read_bytes() == (artifacts / f"{browser}-saddle.py").read_bytes()
    verify = runpy.run_path(str(script))["verify"]
    total, worst = 0, 0.
    for scenario in ("tilted", "flip", "bounded", "neutral"):
        stem = artifacts / f"{browser}-saddle-{scenario}"
        study = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
        assert scenario == study["scenario"]
        assert study["source"].encode("utf-8") == stem.with_suffix(".ode").read_bytes()
        samples, error = verify(study)
        total += samples
        worst = max(worst, error)
        if scenario == "tilted":
            # Make sure a changed model, a corrupted middle sample, or an
            # incorrect endpoint cannot pass by matching the final state.
            for field in ("source", "point", "stop"):
                changed = copy.deepcopy(study)
                if field == "source":
                    changed["source"] = changed["source"].replace("4*y", "3*y")
                elif field == "point":
                    changed["branches"][2]["rows"][32][1] *= -1
                else:
                    changed["branches"][0]["diagnostics"]["solver_time"] = 0
                try:
                    verify(changed)
                except ValueError:
                    continue
                raise AssertionError(f"The replay accepted a changed {field}")
    assert total == 380
    print(f"{browser} verified {total} saddle samples against native and exact solutions. "
          f"Largest difference relative to a branch peak {worst:.4g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        for browser in ("chrome", "firefox"):
            verify_saddles(args.artifacts, browser)
            total, worst = 0, 0.
            for label in ("harmonic", "clock", *PENDULUM, *HOOP, *DRIVE):
                source = args.artifacts / f"{browser}-root-{label}.json"
                study = json.loads(source.read_text(encoding="utf-8"))
                assert study["schema"] == "xpplab.browser-equilibrium" and study["version"] == 1
                model_file = Path(directory) / f"{label}.ode"
                model_file.write_text(study["source"], encoding="utf-8")
                with xpplab.load(model_file) as model:
                    n, error = verify_study(model, study, label)
                total += n
                worst = max(worst, error)
            print(f"{browser} verified {total} native solves and one expected failure. "
                  f"Largest checked spectral error against the analytic Jacobian {worst:.4g}")


if __name__ == "__main__":
    main()

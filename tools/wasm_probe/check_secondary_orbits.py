"""Verify higher-dimensional AUTO branches against two analytic flow models."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

import period_doubling
import torus


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_branches(directory, target):
    diagram = np.loadtxt(directory / f"auto-{target}.dat", ndmin=2)
    spectra = np.loadtxt(directory / f"auto-{target}.spectra", ndmin=2)
    require(diagram.shape[1] == 9 and spectra.shape == (len(diagram), 10),
            "expected diagram and four-state spectrum for every point")
    require(np.isfinite(diagram).all() and (diagram[:, :4] == np.trunc(diagram[:, :4])).all()
            and np.array_equal(diagram[:, :2], spectra[:, :2]), "invalid or mismatched point identifiers")
    labels = diagram[:, 3]
    require((labels >= 0).all() and (np.diff(labels[labels > 0]) > 0).all(),
            "duplicate or out-of-order restart labels")
    branches = []
    for indices in np.split(np.arange(len(diagram)), np.flatnonzero(np.diff(diagram[:, 0])) + 1):
        rows, values = diagram[indices], spectra[indices, 2:]
        require(np.array_equal(abs(rows[:, 1]), np.arange(1, len(rows) + 1)),
                "incomplete continuation branch")
        require(np.isnan(values[0]).all() and np.isfinite(values[1:]).all(),
                "missing measured spectrum or stale restart spectrum")
        modes = values[:, ::2] + 1j * values[:, 1::2]
        branches.append((rows, modes))
    return branches


def check_cycles(rows, spectra, model, doubled=False):
    period = model.PERIOD * (2 if doubled else 1)
    reference = model.doubled_spectrum if doubled else model.expected_spectrum
    require(np.max(abs(rows[:, 8] - period)) < 1e-5, "unexpected period along branch")
    require(np.all(np.diff(rows[:, 4]) > 0), "fixture branch did not advance in its parameter")
    max_error = 0.
    for row, modes in zip(rows[1:], spectra[1:]):
        index, a = int(abs(row[1])), row[4]
        radius = np.sqrt(a)
        amplitude = model.doubled_amplitude(a) if doubled else 0.
        require(abs(row[5] - np.hypot(radius, amplitude)) < 2e-6 and
                max(abs(row[6] - radius), abs(row[7] + radius)) < 2e-6 + .001 * radius,
                f"incorrect cycle geometry at point {index}")
        expected = np.asarray(reference(a))
        # FLOWKM may return equivalent modes in a different order, including
        # the two conjugates. Require a one-to-one match for the full spectrum.
        error = abs(modes[:, None] - expected[None, :])
        observed, matched = linear_sum_assignment(error)
        errors = error[observed, matched]
        require(np.all(errors <= 3e-9 + 2e-5 * abs(expected[matched])),
                f"incorrect Floquet spectrum at point {index}, a={a}: {modes} vs {expected}")
        max_error = max(max_error, float(max(errors)))
        # The multiplier is marginal at the crossing. Its numerical sign
        # there is sensitive to rounding; both ordinary neighbors are tested.
        if doubled or row[2] not in (7, 8):
            require((row[1] < 0) == (doubled or a < model.CROSSING),
                    f"incorrect stability at point {index}, a={a}")
    return {"rows": len(rows), "measured_spectra": len(rows) - 1, "max_multiplier_error": max_error}


def check_child_orbit(path, source_label, last):
    with path.open(encoding="utf-8") as file:
        header = file.readline().split()
        cycle = np.loadtxt(file, ndmin=2)
    require(len(header) == 11 and header[0] == "#" and
            header[1::2] == ["source", "branch", "label", "parameter", "period"],
            "missing doubled-orbit metadata")
    source, branch, label = map(int, header[2:7:2])
    a, period = map(float, header[8::2])
    require(source == source_label and branch == last[0] and
            label == last[3] and label > 0 and abs(a - last[4]) < 1e-8
            and abs(period - last[8]) < 1e-6, "orbit does not belong to the doubled endpoint")
    require(cycle.shape[1] == 5 and len(cycle) >= 3 and np.isfinite(cycle).all(), "invalid stored orbit")
    time, x, y, u, v = cycle.T
    steps = np.diff(time)
    require(abs(time[0]) < 1e-7 and abs(time[-1] - period) < 2e-6 and
            np.all(steps > 0) and max(steps) < period / 20, "incomplete doubled orbit")
    base = x + 1j * y
    secondary = u + 1j * v
    radius = np.sqrt(a)
    amplitude = period_doubling.doubled_amplitude(a)
    require(np.max(abs(base - base[0] * np.exp(1j*time))) < 2e-5 and
            np.max(abs(abs(base) - radius)) < 2e-5, "incorrect clock on the doubled orbit")
    require(np.max(abs(secondary - secondary[0] * np.exp(.5j*time))) < 2e-5 and
            np.max(abs(abs(secondary) - amplitude)) < 2e-5 and
            abs((secondary[0]/amplitude)**2 - base[0]/radius) < 1e-4,
            "doubled orbit misses the predicted nonzero transverse oscillation")
    middle = np.interp(period/2, time, secondary)
    require(abs(middle + secondary[0]) < .002 * amplitude and
            abs(secondary[-1] - secondary[0]) < 2e-5, "incorrect half- or full-period return")
    return {"endpoint_label": label, "parameter": a, "period": period, "mesh_points": len(time),
            "transverse_amplitude": amplitude, "one_parent_period_distance": abs(middle-secondary[0]),
            "two_parent_period_distance": abs(secondary[-1]-secondary[0])}


def qualify(directory, target, model):
    doubled = model is period_doubling
    event_type = 7 if doubled else 8
    branches = read_branches(directory, target)
    require(len(branches) == (3 if doubled else 2), "unexpected number of continuation branches")
    steady = branches[0][0]
    hopf = steady[steady[:, 2] == 3]
    require(steady[0, 0] > 0 and len(hopf) == 1 and hopf[0, 3] > 0 and
            abs(hopf[0, 4]) < 1e-5, "missing primary Hopf at a=0")
    rows, spectra = branches[1]
    # AUTO names a periodic branch started at Hopf after its restart label.
    require(rows[0, 0] == -hopf[0, 3] and abs(rows[0, 4] - hopf[0, 4]) < 1e-6 and
            np.allclose(rows[0, 5:8], hopf[0, 5:8], rtol=0, atol=1e-7) and
            np.isin(rows[1:-1, 2], [0, 4, event_type]).all() and rows[-1, 2] == 9,
            "unexpected primary branch or special point")
    (events,) = np.where(rows[:, 2] == event_type)
    require(len(events) == 1, "expected exactly one labelled secondary bifurcation")
    k = events[0]
    require(1 < k < len(rows)-2 and rows[k, 3] > 0 and abs(rows[k, 4]-model.CROSSING) < 1e-5,
            "incorrect secondary bifurcation location")
    before, after = rows[k-1], rows[k+1]
    require(model.CROSSING - .04 < before[4] < model.CROSSING < after[4] < model.CROSSING + .04
            and before[2] in (0, 4) and after[2] in (0, 4), "missing ordinary points bracketing crossing")
    report = {"primary": check_cycles(rows, spectra, model), "event": {
        "type": "PD" if doubled else "TR", "label": int(rows[k, 3]), "parameter": rows[k, 4],
        "period": rows[k, 8], "multipliers": [[m.real, m.imag] for m in spectra[k]],
        "stable_before": before[4], "unstable_after": after[4]}}
    if doubled:
        child, modes = branches[2]
        require(child[0, 0] < 0 and abs(child[0, 4]-rows[k, 4]) < 1e-5 and
                np.allclose(child[0, 5:8], rows[k, 5:8], rtol=0, atol=1e-7) and
                child[-1, 4] > model.CROSSING + .04 and child[-1, 2] == 9 and
                np.isin(child[1:-1, 2], [0, 4]).all(), "incomplete branch switch at the flip")
        report["doubled"] = check_cycles(child, modes, model, doubled=True)
        report["stored_orbit"] = check_child_orbit(directory / f"auto-{target}.cycle", rows[k, 3], child[-1])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with period_doubling/ and torus/ probe output")
    parser.add_argument("--native-cli", type=Path, required=True)
    parser.add_argument("--wasm-cli", type=Path, required=True, help="path to xppaut-node.mjs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {}
    for model in (period_doubling, torus):
        name = model.__name__
        report[name] = {}
        for target in ("native", "wasm", "chrome", "firefox"):
            try:
                report[name][target] = qualify(args.directory / name, target, model)
            except ValueError as exc:
                raise SystemExit(f"{name}/{target}: {exc}") from exc
            event = report[name][target]["event"]
            print(f"{name}/{target}: {event['type']} at {event['parameter']:.9g}")
    report["nonlinear_controls"] = {
        "flip_sections": period_doubling.check_dynamics(),
        "torus_native": torus.nonlinear_control(args.native_cli.resolve()),
        "torus_wasm": torus.nonlinear_control(["node", str(args.wasm_cli.resolve())]),
    }
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

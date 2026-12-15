"""Replay the actual browser downloads with the installed native XPPAUT engine."""

import argparse
import csv
from pathlib import Path

import numpy as np

import xpplab


def check_grid_and_invariants(name, columns, samples, step):
    """Use physical grid times before the native single-precision storage round."""
    t = step * np.arange(len(samples))
    np.testing.assert_array_equal(samples[:, 0], t.astype(np.float32))
    eps = np.finfo(np.float32).eps
    if name == "axes-oscillator":
        assert columns == ["T", "X", "V"]
        # x'' + 0.2 x' + x = 0, x(0)=1, v(0)=0.
        q = np.sqrt(.99)
        decay = np.exp(-.1*t)
        x = decay * (np.cos(q*t) + .1/q * np.sin(q*t))
        v = -decay * np.sin(q*t) / q
        np.testing.assert_allclose(samples[:, 1], x, rtol=0, atol=eps)
        np.testing.assert_allclose(samples[:, 2], v, rtol=0, atol=eps)
    elif name in ("axes-pendulum", "axes-pendulum-builder"):
        # With positive drag and no forcing, energy cannot increase.
        energy = .5 * samples[:, 2]**2 + 1 - np.cos(samples[:, 1])
        assert energy[-1] < energy[0] and np.max(np.diff(energy)) <= 4 * eps
    elif name == "axes-lotka_volterra":
        x, y = samples[:, 1], samples[:, 2]
        assert np.all(x > 0) and np.all(y > 0)
        integral = x + y - np.log(x) - np.log(y)
        np.testing.assert_allclose(integral, 3 - np.log(2), rtol=0, atol=2 * eps)
    elif name == "axes-sir":
        assert np.min(samples[:, 1:]) >= 0
        np.testing.assert_allclose(samples[:, 1:].sum(axis=1), 1, rtol=0, atol=eps)


def compare_original(artifacts, browser, name, original, expected_rows):
    """Check all columns on the same clock, including the rewritten model."""
    prefix = artifacts / f"{browser}-{name}"
    with xpplab.load(original) as model:
        step = model.get('dt')
        reference = model.run()
    with xpplab.load(prefix.with_suffix(".ode")) as model:
        replay = model.run()
    assert reference.diagnostics["status"] == replay.diagnostics["status"] == "completed"
    assert len(reference) == len(replay) == expected_rows
    with prefix.with_suffix(".csv").open(newline="", encoding="utf-8") as file:
        data = csv.reader(file)
        columns = next(data)
        samples = np.array(list(data), dtype=float)
    assert samples.shape == (expected_rows, len(columns))
    assert reference.columns == replay.columns == columns
    assert np.isfinite(samples).all()
    check_grid_and_invariants(name, columns, samples, step)
    for col, key in enumerate(columns):
        message = f"{prefix.name} {key}"
        np.testing.assert_array_equal(reference[key], replay[key], err_msg=message)
        np.testing.assert_array_equal(samples[:, col], reference[key], err_msg=message)
    print(f"{prefix.name} matched the original and reopened model at all {expected_rows} rows")


def compare_phase_fields(artifacts, browser):
    """Use the downloaded parameters, model order and unreduced grid."""
    for name in ("harmonic", "pendulum", "hoop", "clock", "wilson_cowan"):
        prefix = artifacts / f"{browser}-field-{name}"
        with prefix.with_suffix(".csv").open(newline="", encoding="utf-8") as file:
            table = csv.reader(file)
            header = next(table)
            grid = np.array(list(table), dtype=float)
        assert grid.shape == (289, 4)
        assert np.isfinite(grid).all()
        with xpplab.load(prefix.with_suffix(".ode")) as model:
            x, y = model.variables
            assert header == [x, y, f"d{x}_dt", f"d{y}_dt"]
            native = np.array([model.rhs(point) for point in grid[:, :2]])
        # Allow only a few last-place differences in native and WASM libm.
        np.testing.assert_allclose(grid[:, 2:], native, rtol=2e-15, atol=2e-15)
        print(f"{prefix.name} matched 289 native RHS evaluations")


def compare_nullclines(artifacts, browser):
    """Match the native segment sequence and recompute every signed residual."""
    cases = {
        "population": ((0, 1), [31, 95]), "onset": ((0, 1), [31, 95]),
        "pendulum": ((-np.pi, np.pi), [95]), "hoop": ((-np.pi, np.pi), [95]),
        "harmonic": ((-2, 2), [95]), "clock": ((-2, 2), [95]),
    }
    for name, (limits, meshes) in cases.items():
        for grid in meshes:
            prefix = artifacts / f"{browser}-null-{name}-{grid}"
            with prefix.with_suffix(".csv").open(newline="", encoding="utf-8") as file:
                table = csv.reader(file)
                header = next(table)
                data = list(table)
            with xpplab.load(prefix.with_suffix(".ode")) as model:
                x, y = model.variables
                assert header == ["component", "cells", x + "1", y + "1", x + "2", y + "2",
                                  "f_start", "f_mid", "f_end"]
                native = model.nullclines(x, y, limits, limits, grid=grid)
                offset = 0
                for k, lines in enumerate(native):
                    rows = data[offset:offset + len(lines)]
                    assert rows and all(row[:2] == [model.variables[k], str(grid)] for row in rows)
                    values = np.array([row[2:] for row in rows], dtype=float)
                    assert values.shape == (len(lines), 7) and np.isfinite(values).all()
                    xy = values[:, :4]
                    np.testing.assert_array_equal(xy, xy.astype(np.float32))
                    # The engine stores contour locations in binary32. Check
                    # their order and bound the platform-dependent rounding.
                    tolerance = 8 * np.finfo(np.float32).eps * limits[1]
                    np.testing.assert_allclose(xy, lines, rtol=0, atol=tolerance)
                    for j, points in enumerate((xy[:, :2], (xy[:, :2] + xy[:, 2:]) / 2, xy[:, 2:])):
                        signed = [model.rhs(point)[k] for point in points]
                        np.testing.assert_allclose(values[:, 4 + j], signed, rtol=2e-15, atol=2e-15)
                    offset += len(lines)
                assert offset == len(data)
            print(f"{prefix.name} matched {offset} native segments and {3*offset} signed checks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    lesson = Path(__file__).resolve().parents[2] / "docs" / "learn" / "files"
    for browser in ("chrome", "firefox"):
        compare_phase_fields(args.artifacts, browser)
        compare_nullclines(args.artifacts, browser)
        compare_original(args.artifacts, browser, "wilson-cowan", lesson / "wilson-cowan-browser.ode", 6401)
        compare_original(args.artifacts, browser, "axes-pendulum-builder", lesson / "pendulum-builder.ode", 361)
        for label, rows in (("oscillator", 5001), ("brusselator", 6001), ("fitzhugh_nagumo", 4001),
                            ("lotka_volterra", 6001), ("pendulum", 8001), ("selkov", 4001),
                            ("sir", 2001), ("vanderpol", 6001)):
            compare_original(args.artifacts, browser, "axes-" + label, xpplab.example("classics/" + label), rows)
        with xpplab.load(xpplab.example("classics/wilson_cowan")) as rate:
            for suffix, drive in (("", .08), ("-rest", -.08)):
                samples = np.loadtxt(args.artifacts / f"{browser}-wilson-cowan{suffix}.csv",
                                     delimiter=",", skiprows=1)
                assert samples.shape == (6401, 3)
                native = rate.run(drive=drive, total=200, dt=.03125)
                np.testing.assert_array_equal(samples[:, 0], native.t)
                for col, state in enumerate(("U", "V"), 1):
                    # The browser inlines the native file's smooth response.
                    # Bound discrepancies at the trajectory table's float precision.
                    np.testing.assert_allclose(samples[:, col], native[state], rtol=0, atol=6e-8)
                print(f"{browser} Wilson-Cowan drive {drive} matched 6401 native samples")
        # Compare the time scale as well as the limits. A rescaled field
        # could pass the endpoint checks while distorting the entire transient.
        with xpplab.load(xpplab.example("classics/budworm")) as scalar:
            samples = np.loadtxt(args.artifacts / f"{browser}-budworm.csv", delimiter=",", skiprows=1)
            assert samples.shape == (2561, 4)
            for col, start in enumerate((1.99, 2.01, 2.), start=1):
                native = scalar.run(u=start)
                np.testing.assert_array_equal(samples[:, 0], native.t)
                np.testing.assert_allclose(samples[:, col], native["U"], rtol=0, atol=1e-7)
            print(f"{browser} budworm matched three scalar native runs over the full time grid")
        for case, rows in (("henon-20", 21), ("henon-100", 101), ("rotation-8000", 8001), ("logistic-map-100", 101)):
            prefix = args.artifacts / f"{browser}-{case}"
            with xpplab.load(prefix.with_suffix(".ode")) as model:
                native = model.run()
            with prefix.with_suffix(".csv").open(newline="", encoding="utf-8") as file:
                data = csv.reader(file)
                columns = next(data)
                samples = np.array(list(data), dtype=float)
            assert columns == native.columns, f"{prefix.name} columns {columns} vs {native.columns}"
            assert samples.shape == (rows, len(columns)), f"{prefix.name} shape {samples.shape}"
            for col, name in enumerate(columns):
                np.testing.assert_array_equal(samples[:, col], native[name], err_msg=f"{prefix.name} {name}")
            print(f"{prefix.name} matched native at all {rows} rows across {len(columns)} columns")


if __name__ == "__main__":
    main()

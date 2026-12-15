"""Replay the actual browser downloads with the installed native XPPAUT engine."""

import argparse
import csv
from pathlib import Path

import numpy as np

import xpplab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    for browser in ("chrome", "firefox"):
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

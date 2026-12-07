"""Qualify the native subset against the API 30 Python client and optional stock batch engines."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python/src"))
import xpplab

DT = 1 / 128
STEPS = 128
STOCK = {"stock80": "f48ffdb26936aee638d6720cb3ab865f51af9df8",
         "stock842": "497bf97671fed6fcee85ba1f425bda145dc61f5c"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=60, **kwargs)


def names(items):
    return [s.casefold() for s in items]


def model_files(directory):
    fixtures = sorted((ROOT / "rust/fixtures").glob("*.ode"))
    for name in ["lorenz", "oscillator"]:
        # Shorten the actual gallery experiment to a fixed horizon for all four engines.
        src = (ROOT / f"examples/classics/{name}.ode").read_text(encoding="utf-8")
        src = re.sub(r"\btotal=[\d.]+", "total=1", src)
        src = re.sub(r"\bdt=[\d.]+", f"dt={DT}", src)
        model = directory / f"{name}.ode"
        model.write_text(src, encoding="utf-8")
        fixtures.append(model)
    # A sine mode of the 16-site discrete Dirichlet heat equation decays at a known rate.
    size = 16
    lines = ["par rate=1"]
    for i in range(1, size + 1):
        left = f"u{i-1}" if i > 1 else "0"
        right = f"u{i+1}" if i < size else "0"
        lines += [f"u{i}'=rate*({left}-2*u{i}+{right})",
                  f"init u{i}={math.sin(i*math.pi/(size+1)):.17g}"]
    model = directory / "diffusion.ode"
    model.write_text("\n".join([*lines, f"@ meth=rungekutta,dt={DT},total=1", "done", ""]),
                     encoding="ascii")
    return [*fixtures, model]


def exact(name, t, initial):
    if name == "decay":
        return np.exp(-0.5*t)[:, None]*2
    if name == "logistic":
        return (3 / (1 + 11*np.exp(-1.5*t)))[:, None]
    if name == "driven":
        return (t**3 - t**2 + t)[:, None]
    if name == "harmonic":
        return np.column_stack((np.cos(t), -np.sin(t)))
    if name == "oscillator":
        w = math.sqrt(0.99)
        return np.exp(-0.1*t[:, None])*np.column_stack(
            (np.cos(w*t) + 0.1/w*np.sin(w*t), -np.sin(w*t)/w))
    if name == "diffusion":
        eigenvalue = -4*math.sin(math.pi/(2*(len(initial)+1)))**2
        return np.exp(t[:, None]*eigenvalue) * initial
    return None


def stock_rows(exe, model, directory):
    with tempfile.TemporaryDirectory(dir=directory) as work:
        source = Path(work) / "model.ode"
        source.write_bytes(model.read_bytes())
        command([exe, source.name, "-silent", "-outfile", "output.dat"], cwd=work,
                env=dict(os.environ, HOME=work, USERPROFILE=work, LC_ALL="C"))
        return np.loadtxt(Path(work) / "output.dat", ndmin=2)


def qualify(rust, engine, stocks, path, tmp):
    meta = json.loads(command([rust, "inspect", path]).stdout)
    with xpplab.load(path, engine_library=engine) as legacy:
        states = names(legacy.variables)
        require(names(meta["states"]) == states, "state order")
        require(names(meta["parameters"]) == names(legacy.parameters), "parameter order")
        np.testing.assert_array_equal(meta["initial"], list(legacy.ics.values()))
        np.testing.assert_array_equal(meta["parameter_values"], list(legacy.parameters.values()))
        np.testing.assert_array_equal([meta["dt"], meta["total"], meta["t0"]],
                                      [legacy.get("dt"), legacy.get("total"), legacy.get("t0")])
        for offset in [0, 0.25]:
            initial = [v + offset for v in meta["initial"]]
            overrides = [s for name, value in zip(states, initial)
                         for s in ["--initial", f"{name}={value}"]]
            varied = meta["parameters"][:1] if offset else []
            for name in varied:
                value = legacy.parameters[name] + offset
                legacy.parameters[name] = value
                overrides.extend(["--param", f"{name}={value}"])
            rhs = json.loads(command([rust, "rhs", path, "--time", str(offset), *overrides]).stdout)
            np.testing.assert_allclose(rhs["rhs"], legacy.rhs(initial, t=offset), rtol=2e-15, atol=1e-15)
            for name in varied:
                legacy.parameters[name] = meta["parameter_values"][0]
        sol = legacy.run()
        require(sol.diagnostics["status"] == "completed" and sol.diagnostics["solver_time"] == 1
                and sol.diagnostics["method"] == "rungekutta", "C termination/settings")
        cref = np.column_stack([sol.t, *[sol[s] for s in states]])
    run = command([rust, "run", path, "--dt", str(DT), "--steps", str(STEPS)])
    diag = json.loads(run.stderr)
    require(diag["method"] == "rk4" and diag["rhs_evaluations"] == 4*STEPS and
            diag["steps"] == STEPS and diag["rows"] == STEPS+1, "Rust step accounting")
    data = csv.reader(io.StringIO(run.stdout))
    require(names(next(data)) == ["time", *states], "trajectory columns")
    arr = np.array(list(data), dtype=np.float64)
    require(arr.shape == cref.shape == (STEPS+1, len(states)+1), "trajectory dimensions")
    require(np.isfinite(arr).all() and np.isfinite(cref).all(), "nonfinite trajectory")
    np.testing.assert_array_equal(arr[:, 0], np.arange(STEPS+1)*DT)
    # The C storage array is float even though the RK4 state and RHS are doubles.
    require(arr.astype("<f4").tobytes() == cref.astype("<f4").tobytes(), "stored binary32 mismatch")
    result = {"source_sha256": sha(path), "rows": len(arr), "states": len(states),
              "binary32_identical": True, "max_abs_vs_C_stored": float(np.max(np.abs(arr-cref)))}
    analytical = exact(path.stem, arr[:, 0], arr[0, 1:])
    if analytical is not None:
        error = float(np.max(np.abs(arr[:, 1:] - analytical)))
        require(error < 1e-9, f"{path.stem} closed-form error {error}")
        result["max_abs_vs_closed_form"] = error
    for label, exe in stocks.items():
        stock = stock_rows(exe, path, tmp)
        require(stock.shape == arr.shape and np.isfinite(stock).all(), f"{label} shape/finite")
        # Batch writer formats the stored floats as %.8g; allow half its last decimal place.
        decimal_unit = 10.**(np.floor(np.log10(np.where(cref != 0, np.abs(cref), 1.))) - 7)
        require(np.all(np.abs(stock-cref) <= 0.501*decimal_unit), f"{label} batch mismatch")
        result[label+"_max_abs_vs_C_stored"] = float(np.max(np.abs(stock-cref)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["rust", "engine", *STOCK]:
        parser.add_argument("--"+name, type=Path, required=name in ("rust", "engine"))
    args = parser.parse_args()
    binaries = {k: v.resolve(strict=True) for k, v in vars(args).items() if v}
    stocks = {k: binaries[k] for k in STOCK if k in binaries}
    report = {"platform": platform.platform(), "binary_sha256": {k: sha(v) for k, v in binaries.items()},
              "expected_stock_sources": {k: STOCK[k] for k in stocks}, "dt": DT, "steps": STEPS, "cases": {}}
    with tempfile.TemporaryDirectory() as work:
        for path in model_files(Path(work)):
            try:
                report["cases"][path.stem] = qualify(binaries["rust"], binaries["engine"], stocks, path, work)
            except Exception as exc:
                raise RuntimeError(f"qualification failed for {path.name}") from exc
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

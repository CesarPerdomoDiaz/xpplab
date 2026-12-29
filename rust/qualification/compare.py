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
from original_sources import cycle_iv_results, original_sources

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
    if name in {"euler", "heun"}:
        z = -2 * DT
        factor = 1 + z + (z*z/2 if name == "heun" else 0)
        return (factor**np.rint(t/DT))[:,None]
    if name == "rotation":
        quadrants = np.asarray([[1,0],[0,-1],[-1,0],[0,1]])[t.astype(int) % 4]
        return np.column_stack((quadrants, quadrants[:,0]+2*quadrants[:,1]))
    if name == "equilibrium-switch":
        # The parent used for the pitchfork switch is an invariant solution.
        return np.zeros((len(t), 1))
    if name == "decay":
        return np.exp(-0.5*t)[:, None]*2
    if name == "logistic":
        return (3 / (1 + 11*np.exp(-1.5*t)))[:, None]
    if name == "driven":
        return (t**3 - t**2 + t)[:, None]
    if name == "functions":
        x = 3*np.exp(t)-t-2
        return np.column_stack((x, x+t+1, t))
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


def stock_rows(exe, model, directory, resources=None):
    with tempfile.TemporaryDirectory(dir=directory) as work:
        source = Path(work) / "model.ode"
        source.write_bytes(model.read_bytes())
        for name, content in (resources or {}).items():
            (Path(work) / name).write_text(content, encoding="utf-8", newline="\n")
        command([exe, source.name, "-silent", "-outfile", "output.dat"], cwd=work,
                env=dict(os.environ, HOME=work, USERPROFILE=work, LC_ALL="C"))
        return np.loadtxt(Path(work) / "output.dat", ndmin=2)


def qualify(rust, engine, stocks, path, tmp, *, dt=DT, steps=STEPS, analytic=True):
    meta = json.loads(command([rust, "inspect", path]).stdout)
    with xpplab.load(path, engine_library=engine) as legacy:
        states = names(legacy.variables)
        require(names(meta["states"]) == states, "state order")
        columns = names(legacy.columns)
        auxiliary = names(meta["auxiliaries"])
        require(columns == ["t", *states, *auxiliary], "state and auxiliary output order")
        method = meta["method"]
        c_method = "rungekutta" if method == "rk4" else method
        require(legacy.get("meth") == c_method, "effective source method")
        require(names(meta["parameters"]) == names(legacy.parameters), "parameter order")
        np.testing.assert_array_equal(meta["initial"], list(legacy.ics.values()))
        np.testing.assert_array_equal(meta["parameter_values"], list(legacy.parameters.values()))
        np.testing.assert_array_equal([meta["dt"], meta["total"], meta["t0"]],
                                      [legacy.get("dt"), legacy.get("total"), legacy.get("t0")])
        for key in ["nout", "trans", "maxstor", "bound"]:
            require(meta[key] == legacy.get(key), f"effective source option {key}")
        if method == "discrete":
            dt = 1.
        elif not analytic:
            # Keep short explicit-stability probes within the author's step size.
            dt = min(dt, 2.**math.floor(math.log2(abs(meta["dt"]))))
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
        sol = legacy.run(dt=dt, total=steps*dt, nout=1, trans=0)
        end = meta["t0"] + steps*dt
        require(sol.diagnostics["status"] == "completed" and sol.diagnostics["solver_time"] == end
                and sol.diagnostics["method"] == c_method, "C termination/settings")
        cref = np.column_stack([sol.t, *[sol[s] for s in [*states, *auxiliary]]])
    run = command([rust, "run", path, "--dt", str(dt), "--steps", str(steps), "--nout", "1", "--trans", "0"])
    diag = json.loads(run.stderr)
    expected_rhs = {"rk4": 4, "euler": 1, "modeuler": 2, "discrete": 1}[method]
    require(diag["status"] == "completed" and diag["method"] == method and
            diag["achieved_time"] == end and diag["rhs_evaluations"] == expected_rhs*steps and
            diag["steps"] == steps and diag["rows"] == steps+1, "Rust step accounting")
    data = csv.reader(io.StringIO(run.stdout))
    require(names(next(data)) == ["time", *states, *auxiliary], "trajectory columns")
    arr = np.array(list(data), dtype=np.float64)
    require(arr.shape == cref.shape == (steps+1, len(columns)), "trajectory dimensions")
    require(np.isfinite(arr).all() and np.isfinite(cref).all(), "nonfinite trajectory")
    np.testing.assert_array_equal(arr[:, 0], meta["t0"] + np.arange(steps+1)*dt)
    # The C storage array is float even though the RK4 state and RHS are doubles.
    require(arr.astype("<f4").tobytes() == cref.astype("<f4").tobytes(), "stored binary32 mismatch")
    result = {"source_sha256": sha(path), "rows": len(arr), "states": len(states),
              "auxiliaries": auxiliary, "method": method, "dt": dt,
              "binary32_identical": True, "max_abs_vs_C_stored": float(np.max(np.abs(arr-cref)))}
    analytical = exact(path.stem, arr[:, 0], arr[0, 1:]) if analytic else None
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


def shipped(rust, engine, tmp):
    """Keep accepted files as regressions; exercise newly accepted files automatically."""
    roots = {
        "examples/classics": "brusselator chua duffing fitzhugh_nagumo heat henon hindmarsh_rose hodgkin_huxley kepler logistic_map lorenz lotka_volterra oscillator pendulum repressilator rossler selkov sir toggle_switch vanderpol",
        "engine/xppaut/ode": "6x6 ai bnn bob borcol cobweb2 crazy doubpend ecofilip ev1 evelyn fhn fhn3d forcpend greg idoubpend lamprey linc lo lor2 lorenz2 nochaos phs ross-orbit rossler simplecube triple vanderpol vlsi wcstim",
        "engine/xppaut/tstauto": "ab bob brper frcp lamom lamom2 lo pen phs2 phsmod phssimp pp2 simplefold tsthom wcbiwave",
    }
    results = {}
    original = original_sources()
    qualified = {ROOT / r["path"] for r in cycle_iv_results()["sources"] if "short_grid" in r}
    for folder, baseline in roots.items():
        cases = {}
        files = sorted(p for p in original if p.parent == ROOT / folder)
        for path in files:
            proc = subprocess.run([rust, "inspect", path], capture_output=True, text=True, timeout=60)
            if proc.returncode:
                # Only a declared parser diagnostic counts as a model refusal.
                require(proc.returncode == 1 and json.loads(proc.stderr).get("error"),
                        f"unexpected inspect failure for {path.name}")
                continue
            try:
                if path.stem in baseline.split():
                    cases[path.stem] = qualify(rust, engine, {}, path, tmp, dt=1/256, steps=32, analytic=False)
                else:
                    # Source stochastic and delay models need their owned stream or history to evaluate.
                    from source_corpus import paired
                    meta = json.loads(proc.stdout)
                    replay = paired(rust, engine, path, meta)
                    require(replay["classification"] == "completed-binary32-equal", f"new source mismatch: {replay}")
                    cases[path.stem] = dict(source_sha256=sha(path), rows=replay["rows"][1], states=len(meta["states"]),
                                            auxiliaries=meta["auxiliaries"], method=meta["method"], dt=replay["dt"],
                                            binary32_identical=True, max_abs_vs_C_stored=max(replay["max_time_abs"],replay["max_state_aux_abs"]))
            except Exception as exc:
                raise RuntimeError(f"short-run qualification failed for {folder}/{path.name}") from exc
        missing = {p.stem for p in qualified if p.parent == ROOT / folder} - cases.keys()
        require(not missing, f"{folder} lost qualified models: {sorted(missing)}")
        results[folder] = dict(total=len(files), refused=len(files)-len(cases), qualified=cases)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shipped", action="store_true", help="also qualify every accepted original file in three shipped model directories")
    for name in ["rust", "engine", *STOCK]:
        parser.add_argument("--"+name, type=Path, required=name in ("rust", "engine"))
    args = parser.parse_args()
    binaries = {k: v.resolve(strict=True) for k, v in vars(args).items() if isinstance(v, Path)}
    stocks = {k: binaries[k] for k in STOCK if k in binaries}
    report = {"platform": platform.platform(), "binary_sha256": {k: sha(v) for k, v in binaries.items()},
              "expected_stock_sources": {k: STOCK[k] for k in stocks}, "dt": DT, "steps": STEPS, "cases": {}}
    with tempfile.TemporaryDirectory() as work:
        for path in model_files(Path(work)):
            try:
                report["cases"][path.stem] = qualify(binaries["rust"], binaries["engine"], stocks, path, work,
                                                       steps=8000 if path.stem == "rotation" else STEPS)
            except Exception as exc:
                raise RuntimeError(f"qualification failed for {path.name}") from exc
        if args.shipped:
            report["shipped_short_runs"] = shipped(binaries["rust"], binaries["engine"], work)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

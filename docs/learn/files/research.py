"""Spring study. Inspect this file, then run with Python and xpplab[plot]==0.2.0.

No private data or previous results are inputs. Replaying creates a fresh
directory in the working directory. Settings are embedded in the script.
"""
import csv
import hashlib
from importlib import metadata
import json
from pathlib import Path
import platform
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib
from matplotlib.figure import Figure
import numpy as np
import xpplab as xs

# Selected damping ratio, observation time, Spanish labels.
ZETA, TIME, SPANISH = 0.25, 4.00, False
DT = 1 / 64
TIMES = np.arange(769) * DT
GRID = [i / 20 for i in range(41)]
STATE_LIMIT = 1e-6
ROOT_LIMIT = 1e-7


def source(zeta):
    return f"""par zeta={zeta:.2f}
x'=v
v'=-x-2*zeta*v
init x=1,v=0
@ total=12,dt=0.015625,meth=rungekutta
done
"""


def exact(zeta):
    """Independent closed form with the repeated root handled explicitly."""
    d = complex(zeta**2 - 1) ** 0.5
    a, b = -zeta + d, -zeta - d
    if zeta == 1:
        decay = np.exp(-TIMES)
        return (1 + TIMES) * decay, -TIMES * decay, (a, b)
    p, q = np.exp(a * TIMES), np.exp(b * TIMES)
    return ((a * q - b * p) / (a - b)).real, ((q - p) / (a - b)).real, (a, b)


def measure(model, zeta):
    model.set(zeta=zeta)
    run = model.run()
    info = getattr(run, "diagnostics", None)  # Development builds also report solver status.
    if info is not None and (info["status"] != "completed" or info["solver_time"] != 12):
        raise ValueError(f"Unfinished run at zeta={zeta}: {info}")
    if not np.array_equal(run.t, TIMES):
        raise ValueError(f"Incomplete or unexpected time grid at zeta={zeta}")
    x, v = run["X"], run["V"]
    x_ref, v_ref, roots = exact(zeta)
    state_error = np.max(np.abs([x - x_ref, v - v_ref]))
    if not state_error <= STATE_LIMIT:
        raise ValueError(f"Trajectory check failed at zeta={zeta}: {state_error}")
    eq = model.equilibrium({"x": 0.0, "v": 0.0})
    if eq.values != {"X": 0.0, "V": 0.0}:
        raise ValueError(f"Unexpected equilibrium at zeta={zeta}: {eq.values}")
    a, b = eq.eigenvalues
    # Match the pair with multiplicity, independent of the solver's ordering.
    root_error = min(max(abs(a - u), abs(b - w)) for u, w in (roots, roots[::-1]))
    if not np.isfinite([a, b]).all() or not root_error <= ROOT_LIMIT:
        raise ValueError(f"Spectrum check failed at zeta={zeta}: {a}, {b}")
    return x, v, a, b, float(state_error), float(root_error)


def plot(path, results):
    """Two linked views, with line styles and shapes for monochrome printing."""
    figure = Figure(figsize=(7, 3.2), constrained_layout=True)
    time, spectrum = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1.4, 1]})
    time.axhline(0, color="0.75", linewidth=0.7)
    time.axvline(TIME, color="0.5", linewidth=0.7)
    for z, color, style in zip(dict.fromkeys([ZETA, 0.25, 1.0, 2.0]),
                               ["#007477", "#b74700", "#53319d", "#293b54"],
                               ["-", "--", "-.", ":"]):
        x = results[z][0]
        time.plot(TIMES, x, color=color, linestyle=style, label=f"ζ = {z:g}")
        time.plot(TIME, x[int(TIME / DT)], "o", color=color, ms=4)
    time.set(xlabel="t", ylabel="x(t)", xlim=(0, 12))
    time.legend(fontsize=8, loc="best", frameon=False)
    spectrum.axvline(0, color="0.75", linewidth=0.7)
    spectrum.axhline(0, color="0.75", linewidth=0.7)
    for z in GRID:
        for root in results[z][2:4]:
            spectrum.plot(root.real, root.imag, ".", color="#293b54", ms=4)
    for root in results[ZETA][2:4]:
        spectrum.plot(root.real, root.imag, "o", color="#007477", fillstyle="none", ms=9)
    spectrum.set(xlabel="Re λ", ylabel="Im λ", aspect="equal")
    time.set_title("Desplazamiento" if SPANISH else "Displacement", fontsize=11)
    spectrum.set_title("Valores propios" if SPANISH else "Eigenvalues", fontsize=11)
    figure.savefig(path, metadata={"CreationDate": None})


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    if ZETA not in GRID or TIME not in TIMES[::16]:
        raise ValueError("Choose zeta in 0:0.05:2 and time in 0:0.25:12.")
    with xs.Model.from_text(source(ZETA)) as model:
        results = {z: measure(model, z) for z in GRID}
    dest = Path(mkdtemp(prefix="spring-", dir="."))
    (dest / "research.py").write_bytes(Path(__file__).read_bytes())
    (dest / "damping.ode").write_bytes(source(ZETA).encode())
    with (dest / "sweep.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["zeta", "t", "x", "v", "real1", "imag1", "real2", "imag2",
                         "max_state_error", "max_eigenvalue_error"])
        i = int(TIME / DT)
        for z, (x, v, a, b, state_error, root_error) in results.items():
            writer.writerow([z, TIME, x[i], v[i], a.real, a.imag, b.real, b.imag,
                             state_error, root_error])
    with (dest / "trajectories.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["zeta", "t", "x", "v"])
        for z, (x, v, *_) in results.items():
            writer.writerows((z, *row) for row in zip(TIMES, x, v))
    plot(dest / "spring.pdf", results)
    try:
        version = metadata.version("xpplab")
    except metadata.PackageNotFoundError:
        version = None  # Running from a checkout.
    files = ["research.py", "damping.ode", "sweep.csv", "trajectories.csv", "spring.pdf"]
    report = {
        "replay": "python research.py",
        "python": platform.python_version(), "system": platform.system(), "cpu": platform.machine(),
        "xpplab_distribution": version, "xpplab_module": xs.__version__,
        "engine_sha256": digest(xs.find_engine_library()),
        "numpy": np.__version__, "matplotlib": matplotlib.__version__,
        "selected_zeta": ZETA, "observation_time": TIME, "grid": GRID,
        "method": "rungekutta", "dt": DT, "end": 12, "samples_per_run": len(TIMES),
        "max_state_error": max(r[4] for r in results.values()), "state_limit": STATE_LIMIT,
        "max_eigenvalue_error": max(r[5] for r in results.values()), "root_limit": ROOT_LIMIT,
        "sha256": {name: digest(dest / name) for name in files},
    }
    (dest / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    bundle = dest / "spring.zip"
    with ZipFile(bundle, "x", compression=ZIP_DEFLATED) as archive:
        for name in files + ["manifest.json"]:
            archive.write(dest / name, "spring/" + name)
    print("41 casos verificados." if SPANISH else "41 cases checked.", bundle)


if __name__ == "__main__":
    main()

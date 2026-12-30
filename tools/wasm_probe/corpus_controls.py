"""Run controlled numerical experiments on the 17 differing shipped trajectories.

This is a diagnostic suite. It never writes to the model corpus or golden references.
Outputs are the original XPPAUT batch output (stored single precision, printed
as decimal); first differences therefore refer to observable samples.
"""

import argparse
from collections import Counter
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CASES = (
    "ode/cuplamdif", "ode/doubpend", "ode/idoubpend", "ode/duck", "ode/duckx",
    "ode/fr", "canonical/fp", "ode/geisel", "ode/hhred", "ode/itoy", "ode/toy_ok",
    "ode/nf3", "ode/r3b", "ode/sine-circel", "canonical/sine-circle", "ode/waterwheel",
    "ode/wcring",
)


def options(source, *lines):
    """Override a named fixture's settings before its first d/done terminator."""
    revised, count = re.subn(r"(?im)^\s*d(?:one)?\s*$", lambda _: "\n" + "\n".join(lines) + "\ndone",
                             source, count=1)
    if count != 1:
        raise ValueError("Missing ODE terminator")
    return revised


def replace(source, old, new):
    if old not in source:
        raise ValueError(f"Fixture changed: missing {old!r}")
    return source.replace(old, new)


def shared_tanh(source):
    """Same arithmetic on both engines. Expand at x/32, then use five doublings."""
    coeffs = [Fraction(1)]
    for k in range(1, 11):
        coeffs.append(-sum(coeffs[j] * coeffs[k - 1 - j] for j in range(k)) / (2 * k + 1))
    poly = f"{float(coeffs[-1]):.17g}"
    for c in reversed(coeffs[:-1]):
        poly = f"({float(c):.17g}+s*{poly})"
    funcs = [f"pol(s)={poly}", "small(z)=z*pol(z*z)", "dbl(z)=2*z/(1+z*z)",
             "f(x)=" + "dbl(" * 5 + "small(x/32)" + ")" * 5]
    return replace(source, "f(x)=tanh(x)", "\n".join(funcs))


def controls(key, source):
    name = key.split("/")[1]
    if name == "cuplamdif":
        yield "unwrapped-phase", replace(source, "mod(th1-th2,2*pi)", "th1-th2"), {}
    if name in ("doubpend", "idoubpend"):
        yield "half-step", options(source, "@ dt=.025,nout=2"), {}
        yield "displaced-IC", options(source, "init t1=1.5000000001"), {}
    if name in ("duck", "duckx"):
        yield "tight-tolerance", options(source, "@ toler=1e-8,atoler=1e-9"), {}
        yield "no-dip-reset", replace(source, "global 1 x-xdip {xdot=0;mu=mutot}", "# reset removed for control"), {}
    if name in ("fr", "fp"):
        step = ".0125" if name == "fr" else ".025"
        yield "half-step", options(source, f"@ dt={step},nout=2"), {}
        yield "displaced-IC", options(source, "init x=1.0800000001"), {}
    if name == "geisel":
        yield "displaced-IC", options(source, "init x=-29.9999999999"), {}
        yield "tight-tolerance", options(source, "@ toler=1e-8,atoler=1e-9"), {}
    if name == "hhred":
        yield "tight-gear", options(source, "@ toler=1e-8,atoler=1e-9"), {}
        yield "fixed-rk4", options(source, "@ meth=rungekutta,dt=.0025,nout=100"), {}
        yield "refined-rk4", options(source, "@ meth=rungekutta,dt=.00125,nout=200"), {}
    if name in ("itoy", "toy_ok"):
        yield "tight-cvode", options(source, "@ toler=1e-8,atoler=1e-9"), {}
        yield "displaced-IC", options(source, "init t1=.0000000001"), {}
    if name == "nf3":
        yield "multiply-square", replace(source, "x^2", "x*x"), {}
        plain = replace(source, "@ poimap=section,poivar=x,poisgn=1,poipln=0", "# record all time samples")
        yield "short-single-trajectory", options(plain, "@ range=0,trans=0,total=40", "init c=2.88"), {}
        yield "displaced-IC", options(source, "init x=.5000000001"), {}
    if name == "r3b":
        for var, term in [("d1", "(x+m)^2+y^2"), ("d2", "(x-1+m)^2+y^2")]:
            source = replace(source, f"{var}=({term})^1.5", f"{var}=({term})*sqrt({term})")
        yield "sqrt-product", source, {}
    if name in ("sine-circel", "sine-circle"):
        yield "uncoupled", replace(source, "par k=.2", "par k=0"), {}
        yield "short-untrimmed", options(source, "@ total=.5,trans=0"), {}
    if name == "waterwheel":
        yield "tight-cvode", options(source, "@ toler=1e-8,atoler=1e-9"), {}
        yield "displaced-IC", options(source, "init theta=.0500000001"), {}
        uniform = replace(source, "ff(u)=heav(cos(u)-cos(pi/n))", "ff(u)=1/n")
        # Reproduce the original physical control with its actual CVODE
        # semantics. Keep the unmodified public inputs on the current solver
        # as a separate observation, then refine BOTH tolerances twice.
        yield "uniform-inflow", options(uniform, "@ cvodeold=1"), {}
        yield "uniform-input", uniform, {}
        yield "uniform-refined", options(uniform, "@ cvodeold=0,toler=1e-6,atoler=1e-5"), {}
        yield "uniform-fine", options(uniform, "@ cvodeold=0,toler=1e-7,atoler=1e-6"), {}
    if name == "wcring":
        yield "shared-activation", shared_tanh(source), {}
        source = replace(source, "cos(beta*([j]-i'))", "weights([j]-i')")
        values = [math.cos(0.31415926 * k) for k in range(-19, 20)]
        table = "39\n-19\n19\n" + "".join(f"{v:.17g}\n" for v in values)
        yield "shared-cosine-table", "table weights cos.tab\n" + source, {"cos.tab": table}
        yield "shared-kernel-and-activation", "table weights cos.tab\n" + shared_tanh(source), {"cos.tab": table}


def trace(exe, source, extras, *, allow_partial=True):
    with tempfile.TemporaryDirectory(prefix="xpplab-corpus-") as directory:
        folder = Path(directory)
        (folder / "test.ode").write_text(source, encoding="ascii", errors="replace")
        for name, body in extras.items():
            (folder / name).write_text(body, encoding="ascii")
        proc = subprocess.run([*exe, "test.ode", "-silent", "-outfile", "trace.dat"],
                              cwd=folder, env={**os.environ, "HOME": str(folder)},
                              capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        path = folder / "trace.dat"
        # Compare stored prefixes too; the tight-Gear control measures
        # this truncation. All other process failures remain fatal.
        partial = proc.returncode == 3 and b"Integration incomplete at t=" in (proc.stdout + proc.stderr)
        if (proc.returncode and not (partial and allow_partial)) or not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"Trajectory failed ({proc.returncode}): {(proc.stdout + proc.stderr)[-600:]!r}")
        data = np.loadtxt(path, ndmin=2)
        if not np.all(np.isfinite(data)):
            raise ValueError("Nonfinite trajectory")
        return data


def comparison(a, b, section=False):
    """Compare at native physical times in the overlap; align sections by range parameter."""
    out = {"rows": [len(a), len(b)], "columns": a.shape[1], "complete_match": np.array_equal(a, b),
           "final_times": [float(a[-1, 0]), float(b[-1, 0])]}
    if a.shape[1] != b.shape[1]:
        raise ValueError("Output dimensions differ")
    if section:
        counts_a, counts_b = Counter(a[:, -1]), Counter(b[:, -1])
        out["return_counts_differ"] = sum(counts_a[k] != counts_b[k] for k in counts_a.keys() | counts_b.keys())
        out["parameter_values"] = len(counts_a.keys() | counts_b.keys())
        out["max_count_difference"] = max(abs(counts_a[k] - counts_b[k]) for k in counts_a.keys() | counts_b.keys())
        # Event times and successive return states are meaningful only for paired
        # returns. Match by parameter and ordinal, never across parameter blocks.
        paired = [(a[a[:, -1] == k], b[b[:, -1] == k]) for k in sorted(counts_a.keys() & counts_b.keys())]
        a = np.concatenate([x[:min(len(x), len(y))] for x, y in paired])
        b = np.concatenate([y[:min(len(x), len(y))] for x, y in paired])
    elif not np.array_equal(a[:, 0], b[:, 0]):
        if np.any(np.diff(a[:, 0]) <= 0) or np.any(np.diff(b[:, 0]) <= 0):
            raise ValueError("A time trajectory must have increasing physical times")
        # Gear can store a successful internal time slightly past the requested
        # output grid. Compare in the common interval and count interpolations.
        a = a[(a[:, 0] >= b[0, 0]) & (a[:, 0] <= b[-1, 0])]
        out["interpolated_samples"] = int(np.count_nonzero(~np.isin(a[:, 0], b[:, 0])))
        b = np.column_stack([a[:, 0], *(np.interp(a[:, 0], b[:, 0], col) for col in b[:, 1:].T)])
    if not len(a):
        return out
    diff = np.abs(a - b)
    scaled = diff / np.maximum(1, np.maximum(np.abs(a), np.abs(b)))
    worst = scaled[:, 1:].max(axis=1)
    first = np.flatnonzero(np.any(diff > 0, axis=1))
    out.update(paired=len(a), differing_rows=len(first),
               first_time=float(a[first[0], 0]) if len(first) else None,
               max_scaled=float(worst.max()), max_abs_columns=diff.max(axis=0).tolist())
    for threshold in (1e-6, 1e-3, 0.1):
        above = np.flatnonzero(worst > threshold)
        out[f"first_above_{threshold}"] = float(a[above[0], 0]) if len(above) else None
    return out


def observables(key, a):
    """Physical checks use stored output, not unrounded internal solver state."""
    name = key.split("/")[1]
    if name in ("duck", "duckx"):
        # A reset increases the fluid mass; between resets mudot <= 0.
        return {"dip_sample_times": a[1:, 0][np.diff(a[:, 1]) > 1e-5].tolist()}
    if name == "hhred":
        t, v = a[:, 0], a[:, 1]
        hits = np.where((v[:-1] < 50) & (v[1:] >= 50))[0]
        return {"voltage_50_upcrossings": (t[hits] + (50 - v[hits]) *
                np.diff(t)[hits] / np.diff(v)[hits]).tolist()}
    if name == "r3b":
        t, x, y, u, v = a.T
        mu = 0.012277471
        j = x*x + y*y + 2*((1-mu)/np.hypot(x+mu, y) + mu/np.hypot(x-1+mu, y)) - u*u - v*v
        return {"jacobi_drift": float(np.max(np.abs(j - j[0])))}
    if name == "geisel":
        t, x, y, u, v = a.T
        energy = (u*u + v*v) / 2 + 1.5*(np.cos(x) + np.cos(y)) + 0.5*np.cos(x)*np.cos(y)
        return {"energy_drift": float(np.max(np.abs(energy - energy[0])))}
    if name in ("doubpend", "idoubpend"):
        t, q1, q2, v2, v1 = a.T
        kinetic = 24*v1*v1 + 0.5*v2*v2 + 4*v1*v2*np.cos(q1-q2)
        energy = kinetic - 9.8*(12*np.cos(q1) + np.cos(q2))
        loss = np.r_[0, np.cumsum(0.01 * (kinetic[1:] + kinetic[:-1]) * np.diff(t))]
        return {"energy_balance_residual": float(np.max(np.abs(energy - energy[0] + loss)))}
    if name in ("sine-circel", "sine-circle"):
        coherence = np.abs(np.exp(1j*a[:, 1:]).mean(axis=1))
        return {"coherence_range": [float(coherence.min()), float(coherence.max())]}
    return {}


def bucket_observations(d):
    # Ten equal buckets, flow=.5, leakage=.1 and zero initial fill.
    # An inaccurate prefix or a missing output must not reduce the maximum.
    if d.shape != (4001, 13) or not np.isfinite(d).all():
        raise ValueError("Incomplete waterwheel output")
    t = np.arange(4001, dtype=float) / 20
    # The CLI prints decimal representations of binary32 output times.
    if not np.all(np.abs(d[:, 0] - t) <= np.spacing(t.astype(np.float32))):
        raise ValueError("Incorrect waterwheel output clock")
    fill = 0.5 * (1 - np.exp(-0.1 * d[:, 0]))
    errors = np.abs(d[:, 1:11] - fill[:, None])
    row, bucket = np.unravel_index(errors.argmax(), errors.shape)
    error = float(errors[row, bucket])
    return dict(analytic_fill_error=error, peak_time=float(d[row, 0]), peak_bucket=int(bucket),
                fill_status="resolved" if error < 0.00025 else "outside_budget")


def run(key, native, wasm):
    source = (ROOT / "engine" / "xppaut" / (key + ".ode")).read_text(encoding="latin-1")
    baseline = None
    report = {}
    for variant, model, extras in [("baseline", source, {}), *controls(key, source)]:
        uniform = key == "ode/waterwheel" and variant.startswith("uniform-")
        a, b = (trace(command, model, extras, allow_partial=not uniform) for command in (native, wasm))
        section = key == "ode/nf3" and variant != "short-single-trajectory"
        cross = comparison(a, b, section)
        if variant == "short-single-trajectory" and (len(a) != 801 or len(b) != 801):
            raise ValueError(f"{key} short trajectory failed to reach t=40")
        if key == "ode/cuplamdif":
            phase = np.remainder(a[:, 5] - b[:, 5] + math.pi, 2 * math.pi) - math.pi
            cross["max_circular_phase_error"] = float(np.max(np.abs(phase)))
        if key.endswith(("sine-circle", "sine-circel")) and np.array_equal(a[:, 0], b[:, 0]):
            delta = np.remainder(a[:, 1:] - b[:, 1:] + math.pi, 2 * math.pi) - math.pi
            coherence = [np.abs(np.exp(1j*d[:, 1:]).mean(axis=1)) for d in (a, b)]
            cross["max_circular_phase_error"] = float(np.max(np.abs(delta)))
            cross["max_coherence_error"] = float(np.max(np.abs(coherence[0] - coherence[1])))
        if key.endswith("wcring"):
            # Decimal CLI output represents the stored binary32 states.
            raw_a, raw_b = [x[:, 1:].astype("float32").view("int32").astype("int64") for x in (a, b)]
            if np.array_equal(raw_a < 0, raw_b < 0):
                cross["max_float32_steps"] = int(np.max(np.abs(raw_a - raw_b)))
        data = {"native_vs_wasm": cross, "native": observables(key, a), "wasm": observables(key, b)}
        if uniform:
            for name, d in [("native", a), ("wasm", b)]:
                data[name].update(bucket_observations(d))
        if baseline is None:
            baseline = a, b
        elif variant != "short-single-trajectory":
            data["native_vs_baseline"] = comparison(baseline[0], a, section)
            data["wasm_vs_baseline"] = comparison(baseline[1], b, section)
        report[variant] = data
    return report


def power_probe(native, wasm):
    # Every z is an exactly representable binary rational in [1,2).
    # Scaling the difference before XPPAUT stores its single-precision
    # outputs makes even a one-ulp discrepancy observable.
    model = """i(t+1)=i+1
z=1+mod(i*829348951,17179869184)/17179869184
aux square=(z^2-z*z)*4503599627370496
aux threehalves=(z^1.5-z*sqrt(z))*4503599627370496
@ meth=discrete,dt=1,total=65535,maxstor=65536,bound=100000
done
"""
    a, b = (trace(command, model, {}) for command in (native, wasm))
    if len(a) != 65536 or not np.array_equal(a[:, :2], b[:, :2]):
        raise ValueError("Power probe did not visit the same integer indices")
    data = {}
    for j, key in [(2, "square"), (3, "threehalves")]:
        unequal = np.flatnonzero(a[:, j] != b[:, j])
        first = int(unequal[0]) if len(unequal) else None
        data[key] = {"different_results": len(unequal), "input_count": len(a), "first_index": first,
                     "first_native_residual": None if first is None else float(a[first, j]),
                     "first_wasm_residual": None if first is None else float(b[first, j])}
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True, help="compiled xppaut-node.mjs wrapper")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--case", action="append", choices=CASES)
    args = parser.parse_args()
    native, wasm = [str(args.native.resolve())], ["node", str(args.node.resolve())]
    reports = {"power_probe": power_probe(native, wasm)}
    for key in args.case or CASES:
        reports[key] = run(key, native, wasm)
        print(f"{key}: {', '.join(reports[key])}", flush=True)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(reports, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

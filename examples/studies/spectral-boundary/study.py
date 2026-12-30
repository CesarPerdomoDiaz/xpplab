"""Check sensitive spectra against exact triangular systems and their invariant directions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil

import numpy as np
import xpplab as xs


HERE = Path(__file__).resolve().parent
FEEDS = (0., 1/32, 1/8, 1/4, 1/2, 1., 2., 4.)
FACTORS = (-4., -1., -.5, 0., .5, 1., 4.)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def expected(flow, alpha, beta, feed):
    # All arithmetic here is exact in binary64. No numerical eigensolver
    # supplies the reference. S = I + e_n e_1^T has determinant one.
    n = 4 if flow else 6
    s = np.eye(n)
    s[-1, 0] = 1.
    rates = alpha + beta * np.arange(n)
    diagonal = rates if flow else -(1. + rates)
    t = np.diag(diagonal) + np.diag(np.full(n-1, feed), 1)
    if flow:
        # Real and imaginary components are interleaved in the ODE.
        t = np.kron(t, np.eye(2)) + np.kron(np.eye(n), [[0., -2.], [2., 0.]])
        s = np.kron(s, np.eye(2))
    margin = diagonal if flow else abs(diagonal) - 1.
    unstable = int(np.sum(margin > 0.)) * (2 if flow else 1)
    status = "neutral" if min(abs(margin)) == 0. else "unstable" if unstable else "stable"
    return s, t, unstable, status


def projected_rcond(a, values, flow):
    """Independent LAPACK check of sampled shifts, in the same real block norm."""
    eye = np.eye(len(a))
    shifts = {(0., abs(z.imag)) if flow else (z.real / abs(z), abs(z.imag) / abs(z))
              for z in values if flow or z != 0}
    out = []
    for r, w in sorted(shifts):
        b = a - r * eye
        matrix = np.block([[b, w*eye], [-w*eye, b]]) if w else b
        cond = float(np.linalg.cond(matrix, np.inf))
        out.append(1. / cond if np.isfinite(cond) else 0.)
    return min(out)


def evaluate(model, flow, alpha, beta, feed):
    model.set(alpha=alpha, beta=beta, feed=feed)
    s, t, count, status = expected(flow, alpha, beta, feed)
    eye = np.eye(len(s))
    a = np.column_stack([model.rhs(v) for v in eye])
    # Check every column and independently apply the equations to the
    # growing plane (or the alternating eigenvector), including its sign.
    require(np.array_equal(a @ s, s @ t), "the stored equations differ from the triangular model")
    for j in range(2 if flow else 1):
        require(np.array_equal(model.rhs(s[:, j]), s @ t[:, j]), "invariant direction changed")
    root = model.equilibrium()
    e = root.evidence
    require(e is not None and e.eigenvalues is not None and e.residual_inf == 0.,
            "missing evidence or incorrect equilibrium")
    result = "unresolved" if root.stable is None else "stable" if root.stable else "unstable"
    known = result != "unresolved"
    valid = (result == status and e.unstable_count == count and e.stable_count == len(s)-count
             if known else e.unstable_count is None and e.stable_count is None)
    if not feed and status != "neutral":
        valid = valid and known
    return dict(alpha=alpha, beta=beta, feed=feed, reference=status,
                reference_unstable=count, status=result, valid=valid, flags=int(e.flags),
                issues=list(e.issues), raw_count=int(root.unstable_count),
                raw_spectrum=[[float(z.real), float(z.imag)] for z in root.eigenvalues],
                checked_spectrum=[[float(z.real), float(z.imag)] for z in e.eigenvalues],
                checked_unstable=e.unstable_count, margin=e.margin, band=e.neutral_band,
                root_rcond=e.rcond, sampled_rcond=projected_rcond(a, e.eigenvalues, flow))


def investigate(directory, name):
    flow = name == "flow"
    alpha0, beta = (2.**-17, -2.**-12) if flow else (2.**-12, -2.**-9)
    alphas = [q * alpha0 for q in FACTORS]
    source = directory / (name + ".ode")
    rows = []
    with xs.load(source) as model:
        require(model.get("alpha") == alpha0 and model.get("beta") == beta and model.get("feed") == 1.,
                "the worked example changed")
        for feed in FEEDS:
            group = [evaluate(model, flow, alpha, beta, feed) for alpha in alphas]
            sweep = model.equilibrium_sweep("alpha", alphas, checked=True)
            require(sweep.status == tuple(r["status"] for r in group),
                    "single-point and range decisions differ")
            require(tuple(map(int, sweep["eq_flags"])) == tuple(r["flags"] for r in group),
                    "single-point and range warnings differ")
            require(np.array_equal(sweep["alpha"], alphas), "sweep coordinates changed")
            require(model.get("alpha") == alphas[-1], "the range changed the active parameter")
            rows.extend(group)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="a new results directory")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    files = ("study.py", "flow.ode", "map.ode")
    for filename in files:
        shutil.copyfile(HERE / filename, output / filename)
    record = dict(sha256={p: digest(output / p) for p in files},
                  software=dict(python=platform.python_version(), numpy=np.__version__,
                                engine_sha256=digest(xs.find_engine_library().resolve())))
    scans = record["scans"] = {}
    failed = []
    for name in ("flow", "map"):
        rows = scans[name] = investigate(output, name)
        wrong = sum(not r["valid"] for r in rows)
        held = sum(r["status"] == "unresolved" for r in rows)
        raw_missed = sum(r["raw_count"] == 0 and r["reference"] == "unstable" for r in rows)
        print(f"{name}   {len(rows)} points   {held} withheld   {wrong} invalid decisions   "
              f"{raw_missed} growing examples with zero raw unstable count")
        if wrong:
            failed.append(name)
    (output / "record.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    if failed:
        raise SystemExit(f"Unjustified signs or missing regular controls in {', '.join(failed)}")


if __name__ == "__main__":
    main()

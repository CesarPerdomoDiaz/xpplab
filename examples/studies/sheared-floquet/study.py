"""Check a moving-shear cycle, all four multipliers and saved torus labels."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import cmath
from hashlib import sha256
from itertools import permutations
import json
import math
from pathlib import Path
import platform
import shutil
from uuid import uuid4

import numpy as np

import xpplab as xs


A, START, SHEAR = .25, .20, 3.
T, NU = math.tau, math.sqrt(2.) / 4.
SENSES = (1., -1., 0., 1e-9, -1e-9)
STEP = .013
AUTO = dict(ncol=4, npr=3, dsmax=STEP, iads=0, epsl=1e-9, epsu=1e-9, epss=1e-9,
            itmx=20, itnw=12)
# Study-only margin in log |mu|. See the independent return measurements.
MARGIN = 1e-6


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pair(z):
    return [float(z.real), float(z.imag)]


def spectrum(values, sense, crit):
    """Match the whole pencil without assuming AUTO's ordering or signed point flag."""
    log_radius = T * sense * (A - crit)
    z = cmath.exp(complex(log_radius, NU*T))
    target = np.array([1., math.exp(-2.*A*T), z, z.conjugate()])
    measured = dict(exact=[pair(v) for v in target], exact_log_radius=log_radius)
    if len(values) == 4 and np.isnan(values).all():
        return dict(measured, diagnosis="unmeasured", matched=None)
    if len(values) != 4 or not np.isfinite(values).all():
        raise AssertionError(f"Incomplete Floquet spectrum at crit={crit}")
    ordered = min(permutations(values), key=lambda order: max(abs(target - order)))
    errors = abs(target - ordered)
    if max(errors) > 1e-6:
        raise AssertionError(f"Wrong pencil at sense={sense}, crit={crit}, errors={errors}")
    logs = [math.log(abs(v)) for v in ordered[2:]]
    all_logs = [log_radius, *logs]
    diagnosis = ("attracting" if max(all_logs) < -MARGIN else
                 "repelling" if min(all_logs) > MARGIN else "unresolved")
    return dict(measured, diagnosis=diagnosis, matched=[pair(v) for v in ordered],
                mode_error=errors.tolist(), measured_log_radii=logs)


def cycle(sol, steps):
    """Compare every saved sample with the exact cycle at the measured initial phase."""
    w = sol["X"] + 1j*sol["Y"]
    phase = cmath.phase(w[0])
    error = float(np.max(abs(w - .5*np.exp(1j*(sol.t + phase)))))
    transverse = float(np.max(np.hypot(sol["U"], sol["V"])))
    if not (len(sol) == steps+1 and sol.t[0] == 0. and np.all(np.diff(sol.t) > 0.)
            and abs(sol.t[-1] - T) < 1e-6 and error < 2e-6 and transverse < 1e-12):
        raise AssertionError(f"Off cycle at {steps} steps, error={error}, transverse={transverse}")
    return dict(samples=len(sol), phase=phase, period=float(sol.t[-1]),
                max_orbit_error=error, max_transverse=transverse)


def transverse_return(model, sense, x, y, steps):
    """Measure the physical (u,v) return independently with centered RK4 runs."""
    model.set(a=A, crit=START, sense=sense)
    delta = 1e-5

    def endpoint(u, v):
        sol = model.run(x=x, y=y, u=u, v=v, dt=T/steps, total=T, nout=1)
        if not (len(sol) == steps+1 and abs(sol.t[-1]-T) < 1e-6):
            raise AssertionError("The perturbed run did not cover one turn")
        return np.array([sol["U"][-1], sol["V"][-1]])

    columns = [endpoint(u, v) - endpoint(-u, -v) for u, v in ((delta, 0.), (0., delta))]
    observed = np.column_stack(columns) / (2.*delta)
    k = SHEAR*x
    log_radius = T*sense*(A - START)
    z = cmath.exp(complex(log_radius, NU*T))
    rotation = np.array([[z.real, -z.imag], [z.imag, z.real]])
    exact = np.array([[1., k], [0., 1.]]) @ rotation @ np.array([[1., -k], [0., 1.]])
    error = float(np.max(abs(observed - exact)))
    logs = np.log(abs(np.linalg.eigvals(observed)))
    if not (error < 1e-6 and max(abs(logs - log_radius)) < MARGIN/4.):
        raise AssertionError(f"Bad transverse return for sense={sense}, steps={steps}")
    return dict(sense=sense, x=x, y=y, steps=steps, delta=delta,
                measured=observed.tolist(), exact=exact.tolist(), max_error=error,
                measured_log_radii=logs.tolist(), exact_log_radius=log_radius)


def inspect(model, point, sense, ntst):
    if (not point.periodic or point.parameter != "crit" or
            point.parameters != dict(a=A, crit=point.value, sense=sense, shear=SHEAR)):
        raise AssertionError(f"Wrong model or parameter at point {point.index}")
    state = point.u0
    if not (abs(point.period-T) < 1e-6 and
            abs(math.hypot(state["X"], state["Y"]) - .5) < 2e-6 and
            math.hypot(state["U"], state["V"]) < 1e-12):
        raise AssertionError(f"Wrong cycle at point {point.index}")
    orbit = cycle(model.auto.orbit(point), ntst*AUTO["ncol"]) if point.label else None
    evidence = spectrum(point.multipliers, sense, point.value)
    return dict(index=point.index, point=point.point, label=point.label, type=point.type,
                crit=point.value, period=point.period, raw_stable=point.stable,
                stability_description=point.stability_description,
                floquet=asdict(point.floquet) if point.floquet is not None else None,
                orbit=orbit, **evidence)


def reopen(source, path, original, branch, sense, ntst):
    """Check all rows including the parent, then measure the newly added segment."""
    with xs.load(source) as model:
        restored = model.auto.load(path)
        if len(restored) != len(original) + len(branch):
            raise AssertionError(f"Wrong row count after reloading {path.name}")
        for old, new in zip([*original, *branch], restored):
            if old.floquet != new.floquet or old.stability_description != new.stability_description:
                raise AssertionError(f"Changed Floquet evidence at {path.name} row {old.index}")
            for key in ("index", "branch", "point", "type", "label", "value", "period",
                        "parameters", "u0", "stable", "multipliers"):
                np.testing.assert_equal(getattr(old, key), getattr(new, key),
                                        err_msg=f"{path.name} row {old.index}, {key}")
        rows = [inspect(model, p, sense, ntst) for p in list(restored)[len(original):]]
    return dict(archive=path.name, sha256=digest(path), ntst=ntst,
                termination=branch.termination, rows=rows)


def scan_one(source, sense, ntst):
    prefix = f"sense-{sense:g}-ntst-{ntst}"
    archive = source.with_name(prefix + ".auto")
    with xs.load(source) as model:
        model.set(a=A, crit=START, sense=sense)
        seed = cycle(model.run(x=.5, y=0., u=0., v=0., dt=T/512, total=T, nout=1), 512)
        branch = model.auto.start("periodic", "crit", ds=STEP, ntst=ntst, nmax=12, **AUTO)
        model.auto.save(archive)
    scan = reopen(source, archive, [], branch, sense, ntst)
    rows = scan["rows"]
    crossings = [row for row in rows if row["type"] == "TR"]
    scan.update(sense=sense, seed=seed, tr_offsets=[row["crit"] - A for row in crossings],
                reversed_at=[b["index"] for a, b in zip(rows, rows[1:]) if b["crit"] < a["crit"]],
                extensions=[])
    if abs(sense) < 1.:
        # Keep raw flags, TR labels and step reversals even on unresolved controls.
        if any(row["diagnosis"] in ("attracting", "repelling") for row in rows):
            raise AssertionError("Unexpected sign on the near-neutral control")
        return scan
    signs = {row["diagnosis"] for row in rows}
    if (len(crossings) != 1 or abs(crossings[0]["crit"] - A) > 1e-7
            or crossings[0]["diagnosis"] != "unresolved" or scan["reversed_at"]
            or not {"attracting", "repelling"} <= signs):
        raise AssertionError(f"Expected one crossing near crit={A} in {archive.name}")

    for ds in (-STEP, STEP):
        path = source.with_name(f"{prefix}-ds{ds:+g}.auto")
        with xs.load(source) as model:
            saved = model.auto.load(archive)
            tr = saved.first("TR")
            extension = model.auto.continue_from(tr, "extend", ds=ds, nmax=5,
                                                 ntst=2*ntst, **AUTO)
            model.auto.save(path)
        run = reopen(source, path, saved, extension, sense, 2*ntst)
        child = run["rows"]
        expected = "attracting" if sense*ds > 0 else "repelling"
        if (len(child) != 5 or abs(child[0]["crit"] - tr.value) > 1e-7 or
                any((b["crit"] - a["crit"])*ds <= 0. or b["diagnosis"] != expected
                    for a, b in zip(child, child[1:]))):
            raise AssertionError(f"Wrong side of TR when restarting {path.name}")
        scan["extensions"].append(dict(run, from_label=tr.label, ds=ds))
    return scan


def study(output):
    folder = Path(output) / ("sheared-floquet-" + uuid4().hex)
    folder.mkdir(parents=True)
    source = folder / "sheared.ode"
    script = folder / "study.py"
    shutil.copyfile(Path(__file__).with_name(source.name), source)
    shutil.copyfile(__file__, script)
    with xs.load(source) as model:
        software = dict(python=platform.python_version(), numpy=np.__version__, xpplab=xs.__version__,
                        engine=model._engine.version, api=model._engine.api_version,
                        engine_sha256=digest(xs.find_engine_library()))
        returns = [transverse_return(model, s, x, y, steps) for s in SENSES
                   for x, y in ((.5, 0.), (0., .5)) for steps in (128, 256)]
    scans = [scan_one(source, s, n) for s in SENSES for n in (16, 32)]
    report = dict(software=software, script_sha256=digest(script), model_sha256=digest(source),
                  a=A, crit_start=START, shear=SHEAR, nu=NU, ds=STEP, auto=AUTO,
                  log_radius_margin=MARGIN, returns=returns, scans=scans)
    record = folder / "record.json"
    record.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results"))
    output = study(parser.parse_args().output)
    print("   sense  NTST   raw stable/measured   unresolved   TR crit offset   backward steps")
    for run in json.loads(output.read_text(encoding="utf-8"))["scans"]:
        points = [p for p in run["rows"] if p["matched"] is not None]
        stable = sum(p["raw_stable"] for p in points)
        unresolved = sum(p["diagnosis"] == "unresolved" for p in points)
        offsets = ", ".join(f"{e:+.3g}" for e in run["tr_offsets"]) or "none"
        print(f"{run['sense']:8g}  {run['ntst']:4}   {stable:10}/{len(points):<8}"
              f"{unresolved:12}   {offsets:>14}   {len(run['reversed_at']):14}")
    print(output)

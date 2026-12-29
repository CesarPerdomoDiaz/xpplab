"""Compare the phase screen and determinant with individually known Floquet modes."""

from __future__ import annotations

import argparse
from dataclasses import asdict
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


T = math.tau
AUTO = dict(ncol=4, nmax=4, npr=2, ds=.01, dsmax=.01, iads=0, epsl=1e-9, epsu=1e-9,
            epss=1e-9, itmx=20, itnw=12)
SINGLE = dict(rate=-.01, bias=.02, gain=12., mirror=0.)
CASES = (
    # name, parameter overrides, circular phase, mesh intervals
    ("balanced", {}, 0., (24, 32, 64, 128)),
    ("rotated", dict(angle=.37), 0., (32, 64, 128)),
    ("moving", dict(angle=.37, twist=1.), 0., (24, 32, 48, 64, 96, 128)),
    ("attracting", dict(angle=.37, twist=1., rate=-1e-5, bias=0.), 0., (24, 32, 64, 128)),
    ("neutral", dict(rate=0., bias=0.), 0., (24, 32, 64, 128)),
    ("one-gain", SINGLE, 0., (32, 64, 128)),
    ("quarter-turn", SINGLE, math.pi/2, (32, 64, 128)),
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pairs(modes):
    return [[float(v.real), float(v.imag)] for v in modes]


def reference(par):
    rate, bias = par["rate"], par["bias"]
    rates = [rate+bias, rate-bias]
    modes = np.exp(T*np.array([0., -.5, *rates]))
    status = "stable" if max(rates) < 0 else "unstable" if max(rates) > 0 else "neutral"
    return modes, status


def errors(mu, par):
    """Compare the full set and the stricter assignment that preserves phase slot zero."""
    target, _ = reference(par)
    if len(mu) != 4 or not np.isfinite(mu).all() or not np.all(abs(mu) > 0.):
        raise AssertionError("This logarithmic comparison needs four finite nonzero modes")

    def distance(indices):
        return float(max(abs(target - mu[list(indices)])))

    order = min(permutations(range(4)), key=distance)
    log_abs = np.log(abs(mu))
    exact_log_det = T * (-.5 + 2.*par["rate"])
    return dict(measured=pairs(mu), closest_to_one=int(np.argmin(abs(mu-1.))),
                assignment=order, max_mode_error=distance(order),
                phase_locked_error=min(distance((0, *p)) for p in permutations((1, 2, 3))),
                log_det_error=float(sum(log_abs) - exact_log_det),
                log_det_without_slot_zero_error=float(sum(log_abs[1:]) - exact_log_det))


def compare(point):
    mu, f = point.multipliers, point.floquet
    par = point.parameters
    if not (point.periodic and point.parameter == "gain" and par["a"] == .25
            and abs(point.period-T) < 1e-6 and abs(par["gain"]-point.value) < 1e-12):
        raise AssertionError(f"Unexpected branch at point {point.index}")
    target, status = reference(par)
    row = dict(index=point.index, point=point.point, label=point.label, type=point.type,
               gain=point.value, raw_stable=point.stable, description=point.stability_description,
               flags=f.flags, issues=f.issues, phase_error=f.phase_error, band=f.band,
               radius=f.radius, gap=f.gap, outside=f.outside, expected=target.tolist(),
               variation=asdict(f.variation) if f.variation is not None else None,
               reference=status, raw_mismatch=("stable" if point.stable else "unstable") != status)
    if len(mu) == 4 and np.isnan(mu).all():
        return dict(row, measured=None, raw_mismatch=None)
    if row["description"] not in (status, "unknown"):
        raise AssertionError(f"Incorrect resolved sign at row {point.index}, {status=}")
    return dict(row, **errors(mu, par))


def cycle_error(sol):
    w = sol["X"] + 1j*sol["Y"]
    circular = abs(w - .5*np.exp(1j*(np.angle(w[0]) + sol.t)))
    error = float(np.max(np.maximum(circular, np.hypot(sol["U"], sol["V"]))))
    if not (error < 2e-6 and abs(sol.t[-1] - T) < 1e-6 and np.all(np.diff(sol.t) > 0.)):
        raise AssertionError(f"Orbit differs from the reference, max error={error}")
    return error


def continuation(source, name, overrides, phase, ntst):
    path = source.with_name(f"{name}-{ntst}.auto")
    with xs.load(source) as model:
        if overrides:
            model.set(**overrides)
        seed = model.run(x=.5*math.cos(phase), y=.5*math.sin(phase), u=0., v=0.,
                         dt=T/512, total=T, nout=1)
        seed_error = cycle_error(seed)
        branch = model.auto.start("periodic", "gain", ntst=ntst, **AUTO)
        model.auto.save(path)
    with xs.load(source) as model:
        again = model.auto.load(path)
        if len(again) != len(branch):
            raise AssertionError(f"Row count changed in {path.name}")
        for old, new in zip(branch, again):
            np.testing.assert_array_equal(old.multipliers, new.multipliers)
            if (old.floquet != new.floquet or old.parameters != new.parameters
                    or old.point != new.point or old.label != new.label or old.u0 != new.u0
                    or old.period != new.period or old.type != new.type
                    or old.stability_description != new.stability_description):
                raise AssertionError(f"Changed evidence in {path.name} at row {old.index}")
        rows = [compare(p) for p in again]
        end = again[-1]
        sol = model.auto.orbit(end)
        if len(sol) != ntst*AUTO["ncol"]+1 or abs(end.period-T) > 1e-6:
            raise AssertionError(f"Unexpected endpoint mesh in {path.name}")
        orbit_error = cycle_error(sol)
    return dict(archive=path.name, sha256=digest(path), name=name, ntst=ntst, phase=phase,
                endpoint_parameters=end.parameters, seed_error=seed_error, orbit_error=orbit_error,
                termination=branch.termination, rows=rows)


def transverse_return(model, steps):
    """The transverse equations are linear. Two scaled basis runs suffice."""
    epsilon = 1e-5
    par = dict(model.parameters)
    target, _ = reference(par)
    c, s = math.cos(par["angle"]), math.sin(par["angle"])
    rotation = np.array([[c, -s], [s, c]])
    exact = rotation @ np.diag(target[2:]) @ rotation.T
    columns = []
    for u, v in ((epsilon, 0.), (0., epsilon)):
        sol = model.run(x=.5, y=0., u=u, v=v, dt=T/steps, total=T, nout=1)
        if not (len(sol) == steps+1 and abs(sol.t[-1]-T) < 1e-6):
            raise AssertionError(f"Incomplete perturbed turn with {steps} steps")
        columns.append(np.array([sol["U"][-1], sol["V"][-1]]) / epsilon)
    matrix = np.column_stack(columns)
    return dict(steps=steps, epsilon=epsilon, parameters=par, exact=exact.tolist(),
                matrix=matrix.tolist(), multipliers=pairs(np.linalg.eigvals(matrix)),
                max_entry_error=float(np.max(abs(matrix-exact))))


def study(output):
    folder = Path(output) / ("floquet-cancellation-" + uuid4().hex)
    folder.mkdir(parents=True)
    source = folder / "pulses.ode"
    script = folder / "audit.py"
    shutil.copyfile(Path(__file__).with_name(source.name), source)
    shutil.copyfile(__file__, script)
    scans = [continuation(source, name, par, phase, n)
             for name, par, phase, meshes in CASES for n in meshes]
    with xs.load(source) as model:
        software = dict(python=platform.python_version(), numpy=np.__version__, xpplab=xs.__version__,
                        engine=model._engine.version, api=model._engine.api_version,
                        engine_sha256=digest(xs.find_engine_library()))
        model.set(gain=5.03, angle=.37, twist=1.)
        returns = [transverse_return(model, n) for n in (256, 512, 1024, 2048, 4096)]
    report = dict(software=software, script_sha256=digest(script), model_sha256=digest(source),
                  auto=AUTO, scans=scans, returns=returns)
    record = folder / "record.json"
    record.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results"))
    output = study(parser.parse_args().output)
    print("case          NTST   log det error    mode error     raw    description  reference")
    for run in json.loads(output.read_text(encoding="utf-8"))["scans"]:
        last = run["rows"][-1]
        raw = "stable" if last["raw_stable"] else "unstable"
        print(f"{run['name']:13} {run['ntst']:4}   {last['log_det_error']:+13.4g}"
              f"  {last['max_mode_error']:12.3g}  {raw:>8}   {last['description']:>10}"
              f"  {last['reference']:>9}")
    print(output)

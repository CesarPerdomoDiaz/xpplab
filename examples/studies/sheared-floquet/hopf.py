"""Measure how a second pair affects Hopf labels on the zero equilibrium."""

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


STEPS = (.02, .013, .005)
SENSES = (1., -1., .1, -.1, .03, -.03, .01, -.01, .001, -.001, 1e-6, -1e-6, 1e-9, -1e-9, 0.)
AUTO = dict(epsl=1e-9, epsu=1e-9, epss=1e-9, itmx=20, itnw=12, npr=6, iads=0)
NU = math.sqrt(2.) / 4.


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def measure(point, sense):
    a = point.value
    if not (not point.periodic and point.parameter == "a" and
            point.parameters == dict(a=a, crit=.25, sense=sense, shear=3.) and
            max(abs(v) for v in point.u0.values()) < 1e-12):
        raise AssertionError(f"Wrong equilibrium at point {point.index}")
    row = dict(index=point.index, point=point.point, a=a, type=point.type, label=point.label,
               raw_stable=point.stable, stability_description=point.stability_description)
    values = point.eigenvalues
    if np.isnan(values).all():
        return dict(row, matched=None, max_error=None)

    # Both frequencies are below pi, so log(exp(lambda)) has the right imaginary part.
    fixed = complex(-sense/4., NU)
    exact = np.array([a + 1j, a - 1j, fixed, fixed.conjugate()])
    if len(values) != 4 or not np.isfinite(values).all():
        raise AssertionError(f"Incomplete equilibrium spectrum at a={a}")
    best = min(permutations(values), key=lambda order: max(abs(exact - order)))
    error = float(max(abs(exact - best)))
    if error > 1e-9:
        raise AssertionError(f"Wrong equilibrium modes at a={a}, sense={sense}, error={error}")
    return dict(row, matched=[[float(z.real), float(z.imag)] for z in best], max_error=error)


def check_pair(model, branch, sense):
    """Compare the interval and local refinement with the analytic spectrum."""
    b, = branch.hopf_brackets()
    if not (b.values[0] < 0 < b.values[1] and b.pairs == 1
            and max(abs(r-a) for r, a in zip(b.rates, b.values)) < 1e-9
            and max(abs(z-1.) for z in b.phases) < 1e-9
            and abs(b.companion_gap - abs(sense)/4.) < 1e-9):
        raise AssertionError(f"Unmatched observed oscillatory interval: {b}")
    before = len(branch)
    try:
        h = model.auto.refine_hopf(b)
    except xs.EngineError as error:
        # At |sense|=1e-9 the fixed pair's real part is 2.5e-10,
        # inside the floor on spectral resolution. At zero it is neutral.
        if abs(sense) > 1e-9 or "another mode is too close" not in str(error):
            raise
        return dict(bracket=asdict(b), estimate=None, reason=str(error).splitlines()[0])
    if not (abs(sense) > 1e-9 and abs(h.value) < 1e-10 and abs(h.frequency - 1.) < 1e-10
            and abs(h.slope - 1.) < 1e-9 and abs(h.coarse_slope - 1.) < 1e-9
            and abs(h.local_slope - 1.) < 1e-9 and h.scales >= 2
            and 0 < h.spacing <= 4*h.scale
            and abs(h.rate) < h.band < h.companion_gap and h.rcond > 0
            and h.residual <= 1e-10 and 0 < h.scale < 1e-6
            and h.unstable_others == (2 if sense < 0 else 0)
            and max(abs(v) for v in h.state.values()) < 1e-10):
        raise AssertionError(f"Incorrect or unresolved linear crossing: {h}")
    if len(model.auto.diagram) != before:
        raise AssertionError("A local check changed the recorded branch")
    return dict(bracket=asdict(b), estimate=asdict(h), reason=None)


def scan(source, sense, ds):
    settings = dict(AUTO, ds=ds, dsmax=ds, nmax=int(.2/ds) + 2)
    archive = source.with_name(f"sense-{sense:g}-ds-{ds:g}.auto")
    with xs.load(source) as model:
        model.set(sense=sense)
        branch = model.auto.equilibria("a", **settings)
        rows = [measure(p, sense) for p in branch]
        checked = check_pair(model, branch, sense)
        model.auto.save(archive)
    with xs.load(source) as model:
        model.auto.load(archive)
        if check_pair(model, model.auto.diagram, sense) != checked:
            raise AssertionError("Crossing diagnostic changed on disk")

    # Omit the narrow central band when finding a measured sign bracket.
    # A companion pair can be unstable on both sides, hiding the crossing in raw flags.
    bracket = left = None
    for row in rows:
        if row["matched"] is None:
            continue
        signs = [row["a"], row["matched"][0][0], row["matched"][1][0]]
        if max(signs) < -1e-9:
            left = row["index"]
        elif min(signs) > 1e-9 and left is not None:
            bracket = [left, row["index"]]
            break
    labels = [r["a"] for r in rows if r["type"] == "HB"]
    status = ("degenerate" if sense == 0. else "unbracketed" if bracket is None else
              "labelled" if labels else "missed")
    return dict(sense=sense, ds=ds, fixed_real=-sense/4., status=status, bracket=bracket,
                hb_a=labels, checked=checked, settings=settings, termination=branch.termination, rows=rows,
                archive=archive.name, sha256=digest(archive))


def study(output):
    folder = Path(output) / ("sheared-hopf-" + uuid4().hex)
    folder.mkdir(parents=True)
    source = folder / "sheared.ode"
    script = folder / "hopf.py"
    shutil.copyfile(Path(__file__).with_name(source.name), source)
    shutil.copyfile(__file__, script)
    with xs.load(source) as model:
        software = dict(python=platform.python_version(), numpy=np.__version__, xpplab=xs.__version__,
                        engine=model._engine.version, api=model._engine.api_version,
                        engine_sha256=digest(xs.find_engine_library()))
    scans = [scan(source, sense, ds) for sense in SENSES for ds in STEPS]
    report = dict(software=software, script_sha256=digest(script), model_sha256=digest(source),
                  crossing_a=0., frequencies=[1., NU], scans=scans)
    record = folder / "record.json"
    record.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results"))
    output = study(parser.parse_args().output)
    scans = json.loads(output.read_text(encoding="utf-8"))["scans"]
    print("Signed HB location error in a (exact crossing at zero)")
    print("   sense", *(f"{'ds=' + str(ds):>15}" for ds in STEPS))
    for sense in SENSES:
        entries = [", ".join(f"{a:+.5g}" for a in r["hb_a"]) or r["status"]
                   for r in scans if r["sense"] == sense]
        print(f"{sense:8g}", *(f"{entry:>15}" for entry in entries))
    resolved = [s for s in scans if s["checked"]["estimate"] is not None]
    print(f"Linear crossings resolved {len(resolved)}/{len(scans)}, "
          f"including {sum(s['status'] == 'missed' for s in resolved)} without a native HB")
    print(output)

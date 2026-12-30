"""Measure how many unstable modes are hidden by a two-root delay solve."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import shutil
from uuid import uuid4

import numpy as np
import scipy
from scipy.special import lambertw

import xpplab as xs


def pair(z):
    return [float(z.real), float(z.imag)]


def finite(value):
    return float(value) if np.isfinite(value) else None


def measure(tau, mesh, rate=1., shear=1.):
    # The lower triangular coupling changes eigenvectors but leaves the
    # characteristic determinant equal to the product of two scalar factors.
    result = xs.delay_spectrum(
        [[0., 0.], [shear*rate, 0.]], [1./rate, tau/rate],
        [rate*np.diag([-2., 0.]), rate*np.diag([0., -.1/tau])],
        count=2, mesh=mesh)
    check = result.coverage
    if shear == 1.:
        if check.positive_roots != 2:
            raise AssertionError(f"Expected two positive modes at tau={tau}, mesh={mesh}")
    elif check.status != "axis_unresolved" or check.positive_roots is not None:
        raise AssertionError("The ill-conditioned control needs an unknown count")

    # Compare in each mode's own time units so that a very slow mode
    # cannot appear accurate simply because its root lies near zero.
    refs = [(name, j, multiple, lambertw(-k, j))
            for name, multiple, k in (("fast", 1., 2.), ("slow", tau, .1))
            for j in range(-8, 8)]
    candidates = []
    for i, root in enumerate(result.roots):
        mode, branch, scale, exact = min(refs, key=lambda a: abs(root*a[2]/rate - a[3]))
        distance = float(abs(root*scale/rate - exact))
        sign = str(result.real_part_sign[i])
        if result.resolved[i] and distance > 1e-8:
            raise AssertionError("Resolved root disagrees with its nearest Lambert W branch")
        if sign != "uncertain" and sign != ("positive" if exact.real > 0 else "negative"):
            raise AssertionError("A reported sign disagrees with the reference")
        candidates.append(dict(root=pair(root), polished=bool(result.polished[i]),
                               resolution=str(result.resolution[i]), real_part_sign=sign,
                               residual=finite(result.residuals[i]),
                               derivative_ratio=finite(result.derivative_ratio[i]),
                               mesh_change=finite(result.mesh_change[i]),
                               error_estimate=finite(result.error_estimate[i]),
                               sign_margin=finite(result.sign_margin[i]),
                               nearest_mode=mode, branch=branch, reference=pair(rate*exact/scale),
                               dimensionless_error=distance))
    return dict(tau=tau, mesh=mesh, rate=rate, shear=shear,
                positive_candidates=result.positive_candidates,
                coverage=asdict(check), candidates=candidates)


def study(output):
    """Save an independent measurement and the exact script in a fresh directory."""
    rows = [measure(tau, mesh) for tau in (10., 100., 1000., 1e6) for mesh in (16, 30, 40)]
    rows.extend(measure(1000., 16, rate) for rate in (2.**-12, 2.**12))
    rows.append(measure(1000., 16, shear=1e8))
    missed = [i for i, row in enumerate(rows)
              if row["coverage"]["positive_roots"] == 2 and row["positive_candidates"] == 0
              and len(row["candidates"]) == 2
              and all(c["real_part_sign"] == "negative" for c in row["candidates"])]
    if not missed or any("more_modes_than_candidates" not in rows[i]["coverage"]["issues"]
                         for i in missed):
        raise AssertionError("Expected the independent count to expose the missed pair")
    folder = Path(output) / ("delay-coverage-" + uuid4().hex)
    folder.mkdir(parents=True)
    script = folder / "study.py"
    shutil.copyfile(__file__, script)
    software = dict(xpplab=xs.__version__, numpy=np.__version__, scipy=scipy.__version__,
                    engine_sha256=sha256(xs.find_engine_library().read_bytes()).hexdigest())
    record = dict(software=software, script_sha256=sha256(script.read_bytes()).hexdigest(),
                  fast_pair=[pair(w) for w in lambertw(-2., [0, -1])],
                  missed_pair_rows=missed, rows=rows)
    path = folder / "record.json"
    path.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results"))
    print(study(parser.parse_args().output))

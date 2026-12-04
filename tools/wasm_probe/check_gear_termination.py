"""Reproduce reduced HH Gear outcomes and check independent voltage references.

Run with Python, NumPy and SciPy, passing the native xppaut-headless binary
or the executable xppaut-node wrapper. The output is a JSON report.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from scipy.integrate import solve_ivp

from corpus_controls import ROOT, options


def rate(z):
    return z / np.expm1(z) if z else 1.0


def rhs(t, state):
    v, n = state
    am, an = rate(.1 * (25 - v)), .1 * rate(.1 * (10 - v))
    m = am / (am + 4 * np.exp(-v / 18))
    return [20 - 120 * m**3 * (.8 - n) * (v - 115)
            - 36 * n**4 * (v + 12) - .3 * (v - 10.5989),
            an - (an + .125 * np.exp(-v / 80)) * n]


def upstroke(t, state):
    return state[0] - 50


upstroke.direction = 1


def reference(method):
    sol = solve_ivp(rhs, (0, 40), (20, 0), method=method, events=upstroke,
                    rtol=1e-10, atol=(1e-10, 1e-12), dense_output=True)
    if not sol.success or len(sol.t_events[0]) != 5:
        raise ValueError(f"{method} failed to resolve five spikes through t=40")
    return sol


def trace(exe, source, settings, scale):
    if scale != 1:
        # u=V/scale; adjust the numerical bound so it does not stop a spike.
        source = (source.replace("init v=20", f"init u={20 / scale}")
                  .replace("v'=(", f"u'=(1/{scale})*(")
                  .replace("phi=3", f"v=u*{scale}\nphi=3"))
    source = options(source, "@ " + settings)
    with tempfile.TemporaryDirectory(prefix="xpp-gear-") as directory:
        work = Path(directory)
        (work / "hh.ode").write_text(source, encoding="ascii")
        p = subprocess.run([exe, "hh.ode", "-silent", "-outfile", "trace.dat"],
                           cwd=work, env={**os.environ, "HOME": directory},
                           capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
        log = (p.stdout + p.stderr).decode("ascii", errors="replace")
        data = np.loadtxt(work / "trace.dat", ndmin=2)
    if not np.isfinite(data).all():
        raise ValueError("Nonfinite retained samples")
    data[:, 1] *= scale
    result = {"exit": p.returncode, "rows": len(data), "last_stored_t": data[-1, 0]}
    if p.returncode:
        if p.returncode != 3 or "Integration incomplete at t=" not in log:
            raise ValueError(log[-1000:])
        if "Gear kflag=-4" in log:
            match = re.search(r"local-error rejection at t=([^,]+), order=1, "
                              r"h=([^,]+), hmin=([^,]+), error/limit=([^\s]+)", log)
            if not match:
                raise ValueError("Missing Gear first-order rejection evidence")
            t, h, hmin, ratio = map(float, match.groups())
            if not (h > hmin and ratio > 1 and data[-1, 0] <= t < 40):
                raise ValueError(f"Unexpected rejection scales: {match.groups()}")
            result.update(kflag=-4, failure_t=t, step=h, minimum=hmin, error_ratio=ratio)
        else:
            raise ValueError(log[-1000:])
    elif result["rows"] != 161 or result["last_stored_t"] != 40:
        raise ValueError(f"Finite prefix with success exit: {result}")
    return data, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    exe = args.executable.resolve()
    source = (ROOT / "engine/xppaut/ode/hhred.ode").read_text()
    direct, implicit = reference("DOP853"), reference("Radau")
    grid = np.arange(161) / 4
    np.testing.assert_allclose(direct.sol(grid), implicit.sol(grid), atol=3e-7, rtol=0)
    np.testing.assert_allclose(direct.t_events[0], implicit.t_events[0], atol=1e-8, rtol=0)
    report = {"reference_spikes": direct.t_events[0].tolist(),
              "reference_endpoint": direct.y[:, -1].tolist(), "runs": {}}
    cases = [
        ("tight", "toler=1e-8,atoler=1e-9", 1),
        ("absolute_tolerance", "toler=1e-8,atoler=1e-2", 1),
        ("lower_minimum", "toler=1e-8,dtmin=1e-14", 1),
        ("higher_minimum", "toler=1e-8,dtmin=1e-10", 1),
        ("tolerance_1e-6", "toler=1e-6", 1),
        ("tolerance_1e-7", "toler=1e-7", 1),
        ("tolerance_1e-9", "toler=1e-9", 1),
        ("rescale_voltage", "toler=1e-7,bound=50000", 100),
        ("rk4", "meth=rungekutta,dt=.00125,nout=200", 1),
    ]
    for name, settings, scale in cases:
        data, outcome = trace(exe, source, settings, scale)
        report["runs"][name] = outcome
        if name == "tight":
            tight = data
        if name == "absolute_tolerance":
            np.testing.assert_array_equal(data, tight)
        if name == "rk4":
            np.testing.assert_allclose(data[:, 1], direct.sol(grid)[0], rtol=0, atol=.005)
            np.testing.assert_allclose(data[:, 2], direct.sol(grid)[1], rtol=0, atol=.00001)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

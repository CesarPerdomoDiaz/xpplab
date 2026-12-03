"""Analytic reference and nonlinear trajectory controls for fixtures/torus.ode."""

import cmath
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np


CROSSING = 0.2
PERIOD = math.tau
OMEGA = math.sqrt(2) - 1


def expected_spectrum(a):
    """Linearize on the primary cycle, whose squared radius is a."""
    radial = math.exp(-2 * a * PERIOD)
    transverse = cmath.exp(complex(a - CROSSING, OMEGA) * PERIOD)
    return (1, radial, transverse, transverse.conjugate())


def nonlinear_control(executable):
    """Perturb the primary cycle and verify its fate on both sides of TR.

    Run the native or WebAssembly headless integrator once per parameter.
    In polar coordinates r'=(a-r²)r, s'=(r²-0.2-s²)s. On the attracting
    torus the radii are sqrt(a) and sqrt(a-0.2), and the secondary angle
    advances by 2π(√2-1) on every return of the primary oscillator.
    """
    command = [executable] if isinstance(executable, (str, os.PathLike)) else list(executable)
    fixture = Path(__file__).with_name("fixtures") / "torus.ode"
    source = fixture.read_text(encoding="utf-8")
    results = {}
    for side, a in (("below", 0.1), ("above", 0.3)):
        # Only the parameter, initial state and output cadence differ from
        # continuation. Both command-line engines read the fixture's equations.
        prepared = source.replace("par a=-.1", f"par a={a}").replace(
            "init x=0,y=0,u=0,v=0",
            "init x=.5,y=0,u=.03,v=0\n"
            f"@ meth=rungekutta,dt={PERIOD/256:.17g},njmp=256,total={36*PERIOD:.17g}",
        )
        with tempfile.TemporaryDirectory(prefix="xpplab-torus-") as directory:
            work = Path(directory)
            (work / "torus.ode").write_text(prepared, encoding="utf-8")
            completed = subprocess.run(
                [*command, "torus.ode", "-silent", "-outfile", "trajectory.dat"],
                cwd=work, env={**os.environ, "HOME": str(work)}, stdin=subprocess.DEVNULL,
                capture_output=True, timeout=60, text=True,
            )
            if completed.returncode:
                raise ValueError(f"{side}: torus trajectory failed: {completed.stdout}{completed.stderr}")
            samples = np.loadtxt(work / "trajectory.dat", ndmin=2)

        if (samples.shape != (37, 5) or not np.isfinite(samples).all() or
                not np.allclose(samples[:, 0], np.arange(37)*PERIOD, rtol=0, atol=2e-5) or
                not np.allclose(samples[0, 1:], [.5, 0, .03, 0], rtol=0, atol=1e-8)):
            raise ValueError(f"{side}: missing or invalid stroboscopic samples for torus control")
        # Check twelve successive returns after the initial perturbation settles.
        x, y, u, v = samples[-12:, 1:].T
        primary = x + 1j*y
        secondary = u + 1j*v
        primary_error = float(np.max(np.abs(primary - math.sqrt(a))))
        radius = math.sqrt(max(a - CROSSING, 0))
        radius_error = float(np.max(np.abs(np.abs(secondary) - radius)))
        if primary_error > 2e-6 or radius_error > 2e-6:
            raise ValueError(f"{side}: incorrect stroboscopic radii or primary phase "
                             f"(primary error {primary_error:g}, secondary error {radius_error:g})")
        measure = {"parameter": a, "returns_checked": len(primary), "expected_secondary_radius": radius,
                   "max_primary_error": primary_error, "max_secondary_radius_error": radius_error}
        if side == "above":
            advances = secondary[1:] / secondary[:-1]
            angle_errors = np.angle(advances * cmath.exp(-1j*PERIOD*OMEGA))
            rotation_error = float(np.max(np.abs(angle_errors)) / PERIOD)
            if rotation_error > 1e-6:
                raise ValueError(f"Incorrect secondary rotation per primary period: {rotation_error:g} turns error")
            measure.update(expected_turns_per_return=OMEGA, max_rotation_error_turns=rotation_error)
        results[side] = measure
    return results

"""Reproduce the weak-coupling locking threshold and refinement checks."""

from pathlib import Path

import numpy as np
import xpplab as xs


TAU = 2 * np.pi
KAPPA = 0.015
PERIOD = TAU / 1.5
SINGLE = """par w=1.5,q=1.5
g=1-x^2-y^2
om=w+q*g
x'=x*g-y*om
y'=y*g+x*om
init x=1,y=0
@ meth=rungekutta
done
"""


def unwrapped(phase):
    return np.unwrap(TAU * phase) / TAU


def measured_rate(time, phase):
    turns = np.arange(np.ceil(phase[0]), np.floor(phase[-1]) + 1)
    crossing = np.interp(turns, phase, time)
    return (len(turns) - 1) / (crossing[-1] - crossing[0])


def compare(clock, reduction, pair, dw, dt):
    # Keep the stored output interval at 0.5 as the full RK4 step changes.
    full = pair.run(dw=dw, kappa=KAPPA, total=6000, dt=dt, nout=round(.5 / dt))
    result = clock.phase_comparison(
        reduction, full, strength=KAPPA, detuning=dw / TAU,
        lag="LAG", amplitudes=("RADIUS1", "RADIUS2"),
    )
    return full, result, np.max(np.abs(result["phase_error"]))


def check_lock(clock, reduction, pair):
    dw = .029
    expected = np.arcsin(dw / (2 * KAPPA)) / TAU
    unstable = .5 - expected
    locks = clock.phase_locks(reduction, strength=KAPPA, detuning=dw / TAU)
    found = np.isfinite(locks["locked"])
    np.testing.assert_allclose(locks["locked"][found], [expected, unstable], atol=1e-5, rtol=0)
    np.testing.assert_array_equal(locks["stability"][found], [1, -1])
    full, _, error = compare(clock, reduction, pair, dw, .05)
    assert error < 1e-5
    assert abs(full["LAG"][-1] - expected) < 1e-6
    print(f"Stable lock {expected:.8f}, observed {full['LAG'][-1]:.8f}")
    for offset in (-.005, .005):
        angle = TAU * (unstable + offset)
        shifted = pair.run(dw=dw, kappa=KAPPA, x2=np.cos(angle), y2=np.sin(angle),
                           total=6000, dt=.05, nout=10)
        lag = unwrapped(shifted["LAG"])
        target = expected + (1 if offset > 0 else 0)
        assert abs(lag[-1] - target) < 1e-6
        print(f"Start {offset:+.3f} from {unstable:.8f}, final lag {lag[-1]:.8f}")


def main():
    model = Path(__file__).with_name("coupled-clocks.ode")
    dw = .031
    expected = np.sqrt(dw**2 - (2 * KAPPA)**2) / TAU
    for samples in (600, 1800):
        for dt in (.05, .025):
            with xs.Model.from_text(SINGLE) as clock, xs.load(model) as pair:
                clock.run(total=PERIOD, dt=PERIOD / samples)
                clock.adjoint()
                reduction = clock.phase_model({"X": "X'-X", "Y": "Y'-Y"})
                if samples == 600 and dt == .05:
                    check_lock(clock, reduction, pair)
                    locks = clock.phase_locks(reduction, strength=KAPPA, detuning=dw / TAU)
                    assert not np.isfinite(locks["locked"]).any() and np.all(locks["drift"] > 0)
                full, result, error = compare(clock, reduction, pair, dw, dt)
            observed = measured_rate(full["T"], unwrapped(full["LAG"]))
            predicted = measured_rate(result["time"], unwrapped(result["reduced"]))
            assert abs(observed - expected) < 1e-7
            assert abs(predicted - expected) < 1e-7
            print(f"{samples} grid points, RK4 step {dt}: "
                  f"drift {observed:.8f} observed, {predicted:.8f} reduced, "
                  f"{error:.3g} cycles maximum error (target 1e-5)")
            if samples == 1800 and dt == .025:
                assert error < 1e-5


if __name__ == "__main__":
    main()

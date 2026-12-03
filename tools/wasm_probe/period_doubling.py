"""Analytic reference for the four-state period_doubling.ode benchmark.

The clock x+i*y = r*exp(i*t) has r = sqrt(a). Write the transverse state
as u+i*v = exp(i*t/2)*(p+i*q). In this frame the equations are

    p' = (r - 0.4 - p*p - q*q)*p
    q' = (-r - 0.4 - p*p - q*q)*q.

The frame reverses after one clock period. At a=0.16 the first transverse
multiplier passes through -1 with nonzero slope. Above the crossing the
two steady amplitudes p = ±sqrt(r - 0.4), q = 0 represent one doubled
orbit. Its two positions on the section x=r, y=0 alternate each turn.
"""
from math import exp, pi, sqrt


CROSSING = 0.16
PERIOD = 2 * pi


def expected_spectrum(a):
    """Parent cycle: phase, radial mode, flip mode and its companion."""
    r = sqrt(a)
    return (1.0, exp(-2 * a * PERIOD), -exp((r - .4) * PERIOD), -exp((-r - .4) * PERIOD))


def doubled_amplitude(a):
    """Maximum of u (or v) over a full doubled cycle."""
    return sqrt(sqrt(a) - .4)


def doubled_spectrum(a):
    """Doubled cycle: phase, clock radius, p and q in the rotating frame."""
    r = sqrt(a)
    period = 2 * PERIOD
    return (1.0, exp(-2 * a * period), exp(-2 * (r - .4) * period), exp(-2 * r * period))


def check_dynamics():
    """Integrate perturbed orbits on both sides, sampling a fixed clock section."""
    import numpy as np
    from scipy.integrate import solve_ivp

    def sample_section(a):
        def rhs(time, state):
            x, y, u, v = state
            radial = a - x*x - y*y
            decay = -.4 - u*u - v*v
            return (radial*x - y, x + radial*y, decay*u - .5*v + x*u + y*v,
                    .5*u + decay*v + y*u - x*v)

        times = np.array([24, 25, 26]) * PERIOD
        sol = solve_ivp(rhs, (0, times[-1]), (sqrt(a), 0., .04, .03),
                        method="DOP853", rtol=1e-11, atol=1e-13, t_eval=times)
        if not sol.success or sol.y.shape != (4, 3) or not np.isfinite(sol.y).all():
            raise ValueError(f"period-doubling section integration failed at a={a}")
        if np.max(np.hypot(sol.y[0] - sqrt(a), sol.y[1])) > 2e-8:
            raise ValueError(f"period-doubling trajectory missed the clock section at a={a}")
        return sol.y[2:]

    below = sample_section(.09)
    above = sample_section(.25)
    amplitude = doubled_amplitude(.25)
    expected_u = np.array([amplitude, -amplitude, amplitude])
    if np.max(np.hypot(*below)) > 2e-7:
        raise ValueError("transverse perturbation did not decay below the flip")
    if np.max(np.hypot(above[0] - expected_u, above[1])) > 2e-7:
        raise ValueError("transverse coordinates did not alternate on the doubled orbit")
    return {"below_parameter": .09, "below_transverse_amplitudes": np.hypot(*below).tolist(),
            "above_parameter": .25, "above_section_u": above[0].tolist(),
            "one_turn_distance": float(np.linalg.norm(above[:, 1] - above[:, 0])),
            "two_turn_distance": float(np.linalg.norm(above[:, 2] - above[:, 0]))}

"""Compare XPPAUT phase reduction with independently integrated FitzHugh–Nagumo pairs."""
import numpy as np
from scipy.integrate import solve_ivp

import xpplab as xs


def field(v, w):
    return v - v**3/3 - w + .5, .08*(v + .7 - .8*w)


def crossing(column):
    def event(t, state):
        return state[column]
    event.direction = 1
    return event


def independent_cycle():
    single = solve_ivp(lambda t, y: field(*y), (0, 420), [-1, 1], method="DOP853",
                       rtol=2e-9, atol=1e-11, events=crossing(0), dense_output=True)
    if not single.success or len(single.t_events[0]) < 3:
        raise RuntimeError("Independent isolated orbit did not complete")
    start, end = single.t_events[0][-2:]
    return end-start, lambda lag: single.sol(start + (lag % 1)*(end-start))


def reduction(grid_step):
    with xs.load(xs.example("classics/fitzhugh_nagumo")) as m:
        m.set(dt=grid_step)
        period, _ = m.limit_cycle(total=320, transient=320, align=True)
        m.adjoint(tolerance=1e-8)
        interaction = m.phase_model({"V": "V'-V"})
        return period, {name: m.phase_locks(interaction, strength=k, detuning=d)
                        for name, (k, d) in CASES.items()}


CASES = {"weak": (.004, .00025), "strong": (.04, .0025), "slipping": (.004, .0008)}


def full_pair(period, cycle, strength, detuning, lag, duration):
    # Scaling the second isolated vector field changes its frequency by
    # exactly detuning cycles / time; voltage diffusion is added afterwards.
    speed = 1 + period*detuning

    def rhs(t, y):
        v1, w1, v2, w2 = y
        dv1, dw1 = field(v1, w1)
        dv2, dw2 = field(v2, w2)
        coupling = strength*(v2-v1)
        return dv1+coupling, dw1, speed*dv2-coupling, speed*dw2

    solution = solve_ivp(rhs, (0, duration), np.r_[cycle(0), cycle(lag)],
                         method="DOP853", events=(crossing(0), crossing(2)),
                         rtol=2e-8, atol=1e-10, dense_output=True)
    if not solution.success:
        raise RuntimeError(solution.message)
    first, second = solution.t_events
    if min(len(first), len(second)) < 3:
        raise RuntimeError("Too few upward sections to measure phase and amplitude")
    inside = (first > second[0]) & (first < second[-1])
    times = first[inside]
    # At a section crossing of oscillator one, interpolate the cycle count
    # of oscillator two between its own consecutive section crossings.
    phase = np.interp(times, second, np.arange(len(second))) - np.flatnonzero(inside)
    last_period = solution.sol(np.linspace(first[-2], first[-1], 501))
    return times, phase, np.ptp(last_period[0])


def experiment():
    period, cycle = independent_cycle()
    native_period, tables = reduction(.025)
    _, coarse = reduction(.05)
    report = {"period": period, "native_period": native_period,
              "isolated_voltage_range": float(np.ptp(cycle(np.linspace(0, .99999, 501))[0]))}
    for name, (strength, detuning) in CASES.items():
        table = tables[name]
        stable = table["locked"][table["stability"] == 1]
        unstable = table["locked"][table["stability"] == -1]
        times, lag, amplitude = full_pair(period, cycle, strength, detuning, .18,
                                          9000 if name == "slipping" else 2600)
        if len(stable):
            # Compare the same late upward-voltage section in each cycle.
            observed = float(np.mean(lag[-8:]) % 1)
            report[name] = dict(predicted=float(stable[0]), unstable=float(unstable[0]),
                                observed=observed, spread=float(np.ptp(lag[-8:])),
                                amplitude=float(amplitude),
                                coarse=float(coarse[name]["locked"][coarse[name]["stability"] == 1][0]))
        else:
            phase, drift = table["phase"], table["drift"]
            # Travel time round the circle. Include the seam if the sampled
            # interaction doesn't store a duplicate endpoint.
            if phase[-1] < 1:
                phase, drift = np.r_[phase, 1], np.r_[drift, drift[0]]
            around = np.sum(np.diff(phase)*(1/drift[:-1]+1/drift[1:])/2)
            lag, times = lag[3:], times[3:]
            turns = np.arange(np.ceil(lag[0]), np.floor(lag[-1])+1)
            if np.any(np.diff(lag) <= 0) or len(turns) < 2:
                raise RuntimeError("Need increasing phase and at least one full slip")
            passages = np.interp(turns, lag, times)
            report[name] = dict(predicted_rate=float(1/around), turns=len(turns)-1,
                                observed_rate=float((len(turns)-1)/(passages[-1]-passages[0])))
    # The unstable detuned root separates the two directions of approach.
    # Start on either side and measure finite-time motion of the full system.
    root = report["weak"]["unstable"]
    for side, offset in (("below", -.07), ("above", .07)):
        _, lag, _ = full_pair(period, cycle, *CASES["weak"], root+offset, 500)
        report[side] = float(lag[-1] - lag[0])
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(experiment(), indent=2))

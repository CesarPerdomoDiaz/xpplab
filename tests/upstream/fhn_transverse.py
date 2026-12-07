"""FHN section, short-segment tangent propagation and synchrony controls."""

import math
from pathlib import Path
import sys

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples/studies/fhn-floquet"))
from fhn_floquet import CASES, measure


def reference(name):
    eps, a, b, current, duration, _ = CASES[name]

    def field(t, y):
        v, w = y[:2]
        return [v-v**3/3-w+current, eps*(v+a-b*w)]

    def section(t, y):
        return y[0]

    section.direction = 1
    crossing = solve_ivp(field, (0, 2*duration), [-1, 1], events=section,
                         method="DOP853", rtol=2e-12, atol=2e-14)
    assert crossing.success and len(crossing.t_events[0]) >= 4
    cycles = np.diff(crossing.t_events[0])
    assert abs(cycles[-1]-cycles[-2]) < 1e-8
    period = cycles[-1]
    initial = crossing.y_events[0][-1]

    def tangent_step(y, duration, coupling=0):
        def tangent(t, u):
            # Antisymmetric perturbations of two oscillators with
            # diffusive voltage coupling see an additional -2*g.
            jac = np.array([[1-u[0]**2-2*coupling, -1], [eps, -eps*b]])
            return np.r_[field(t, u), (jac @ u[2:].reshape(2, 2)).ravel()]

        step = solve_ivp(tangent, (0, duration), np.r_[y, np.eye(2).ravel()],
                         method="DOP853", atol=2e-14, rtol=2e-12)
        assert step.success
        return step.y[:2, -1], step.y[2:, -1].reshape(2, 2)

    def propagate(segments, coupling=0):
        y = initial
        logdet = 0.0
        flow = np.eye(2)
        for _ in range(segments):
            y, matrix = tangent_step(y, period/segments, coupling)
            signed, logabs = np.linalg.slogdet(matrix)
            assert signed > 0
            logdet += logabs
            flow = matrix @ flow
        assert np.linalg.norm(y-initial) < 1e-8
        return logdet, np.linalg.eigvals(flow)

    return period, initial[1], propagate, tangent_step


def detuned_sections(name, period, w, samples):
    """Compare local locking phase estimates with full, frequency-mismatched oscillators."""
    eps, a, b, current, _, _ = CASES[name]
    coupling = .02
    modes = np.fft.fftfreq(len(samples)-1, 1/(len(samples)-1))
    comparisons = []
    for detuning in (-.0005, .0005):
        def rhs(t, y):
            v1, w1, v2, w2 = y
            return [v1-v1**3/3-w1+current+coupling*(v2-v1), eps*(v1+a-b*w1),
                    (1+detuning)*(v2-v2**3/3-w2+current)+coupling*(v1-v2),
                    (1+detuning)*eps*(v2+a-b*w2)]

        def cross1(t, y):
            return y[0]

        def cross2(t, y):
            return y[2]

        cross1.direction = cross2.direction = 1
        run = solve_ivp(rhs, (0, 18/coupling), [0, w, 0, w], events=(cross1, cross2),
                        method="DOP853", rtol=2e-10, atol=2e-12)
        t1, t2 = run.t_events
        assert run.success and min(len(t1), len(t2)) > 12
        # Compare preceding complete pairs; the last event can be unpaired.
        lags = np.array([t-t2[np.argmin(abs(t2-t))] for t in t1[-10:-1]])/period
        assert np.ptp(lags) < 2e-6
        roots = []
        for correction in (0, 1):
            difference = detuning+coupling*samples[:-1, 1]+correction*coupling**2*samples[:-1, 2]
            coef = np.fft.fft(difference)/len(difference)
            roots.append(brentq(lambda p: np.real(np.sum(coef*np.exp(2j*np.pi*modes*p))), -.15, .15))
        observations = dict(detuning=detuning, coupling=coupling, first=roots[0], second=roots[1],
                            section_phase=float(np.mean(lags)), section_phase_spread=float(np.ptp(lags)))
        assert all(abs(root-observations["section_phase"]) < 1e-4 for root in roots)
        comparisons.append(observations)
    return comparisons


def qualify(groups, mode_directory):
    mode_directory.mkdir(exist_ok=True)
    report = {}
    for name in CASES:
        period, section, propagate, tangent_step = reference(name)
        coarse, _ = propagate(32)
        fine, eig = propagate(64)
        assert abs(fine-coarse) < 1e-8, (name, fine, coarse)
        neutral = np.argmin(abs(eig-1))
        assert abs(eig[neutral]-1) < 1e-8
        native, frame = measure(name, modes=True)
        np.savetxt(mode_directory / (name+".csv"), frame, delimiter=",",
                   header="t,v,w,R_v,R_w,I_v,I_w", comments="")
        # Compare actual finite-interval variational transfer to the moving
        # directions. Biorthogonal pairing alone holds by construction.
        pair = np.sum(frame[:, 3:5]*frame[:, 5:7], axis=1)
        assert np.max(abs(pair-1)) < 1e-10
        clock = np.linspace(0, len(frame)-1, 65, dtype=int)
        right_errors, dual_errors = [], []
        for i, j in zip(clock, clock[1:]):
            dt = frame[j, 0]-frame[i, 0]
            _, matrix = tangent_step(frame[i, 1:3], dt)
            growth = math.exp(dt*fine/period)
            r = matrix @ frame[i, 3:5]
            target = growth*frame[j, 3:5]
            right_errors.append(np.linalg.norm(r-target)/np.linalg.norm(target))
            u = matrix.T @ frame[j, 5:7]
            target = growth*frame[i, 5:7]
            dual_errors.append(np.linalg.norm(u-target)/np.linalg.norm(target))
        tagged = {}
        for case, mesh, T, w, log_mu, iso, skip, mu, has_b in groups["fhncycle"]:
            if case != name:
                continue
            assert abs(float(T)-period) < 3e-6 and abs(float(w)-section) < 5e-8
            supported = name in ("weak", "moderate")
            assert (int(iso), int(skip), int(has_b)) == ((1, 0, 1) if supported else (0, 4, 0))
            tagged[int(mesh)] = float(log_mu)
            if supported:
                assert abs(math.log(float(mu))-fine) < 2e-5
        assert set(tagged) == {800, 1600}
        assert abs(tagged[1600]-fine) < 3e-6
        assert abs(tagged[1600]-fine) < abs(tagged[800]-fine)
        # Mesh sensitivity is empirical; report the independent residual separately.
        assert abs(native[-1]["log_multiplier"]-fine) < 5e-5, (name, native, fine)
        record = dict(period=period, reference_log_multiplier=fine, multiplier=math.exp(fine),
                      exponent=fine/period, segmented_log_change=abs(fine-coarse),
                      full_matrix_eigenvalue=float(eig[1-neutral].real),
                      stock_trace=tagged, embedded=native,
                      right_transfer_error=float(max(right_errors)), dual_transfer_error=float(max(dual_errors)),
                      embedded_last_mesh_change=abs(native[-1]["log_multiplier"]-native[-2]["log_multiplier"]),
                      embedded_reference_residual=abs(native[-1]["log_multiplier"]-fine))
        assert max(right_errors+dual_errors) < 1e-4
        assert record["embedded_last_mesh_change"] < 5e-5
        table = [[int(k), float(first), float(second)] for case, k, first, second
                 in groups["fhninteraction"] if case == name]
        assert bool(table) == (name in ("weak", "moderate"))
        if table:
            samples = np.asarray(table)
            np.testing.assert_array_equal(samples[:, 0], np.arange(len(samples)))
            slopes = []
            for col in (1, 2):
                data = samples[:-1, col]
                k = np.fft.fftfreq(len(data), 1/len(data))
                slopes.append(float(np.real(np.sum(2j*np.pi*k*np.fft.fft(data)/len(data)/period))))
            predictions = []
            for coupling in (.04, .02, .01):
                _, full = propagate(32, coupling)
                rate = math.log(float(np.max(abs(full))))/period
                first = coupling*slopes[0]
                second = first+coupling**2*slopes[1]
                predictions.append(dict(coupling=coupling, full=rate, first=first, second=second,
                                        first_error=abs(first-rate), second_error=abs(second-rate)))
            for prediction in predictions:
                assert prediction["second_error"] < .2 * prediction["first_error"]
            record["voltage_synchrony_rate"] = predictions
            record["detuned_locking"] = detuned_sections(name, period, section, samples)
        report[name] = record
    assert len(groups["fhncycle"]) == 8
    return report

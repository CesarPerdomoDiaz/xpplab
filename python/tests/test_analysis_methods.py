"""Known answers for data analysis on every XPPAUT integration method (#303)."""

import numpy as np
import pytest

import xpplab as xs


METHODS = (
    "discrete", "euler", "modeuler", "rungekutta", "adams", "gear", "volterra",
    "backeul", "qualrk", "stiff", "cvode", "5dp", "83dp", "2rb", "ymp",
)


@pytest.mark.parametrize("method", METHODS)
def test_sampled_tone(method):
    """A free particle advances one turn in 32 steps, also as an exact map.

    Starting from an integrated position tests the solver and stored samples.
    The interleaved position/momentum pair is valid for XPPAUT's symplectic
    integrator. A record of 512 samples contains exactly 16 sampled periods.
    """
    equations = ("q(t+1)=q+p\np(t+1)=p" if method == "discrete" else "q'=p\np'=0")
    model = f"""{equations}
init q=0,p=0.03125
aux wave=cos(2*pi*q)+0.5*sin(4*pi*q)
@ meth={method},dt=1,total=511
done
"""
    times = np.arange(512)
    phase = times * (2 * np.pi / 32)
    signal = np.cos(phase) + 0.5 * np.sin(2 * phase)
    with xs.Model.from_text(model) as m:
        run = m.run()
        assert run.diagnostics["method"] == method
        assert run.diagnostics["status"] == "completed"
        np.testing.assert_array_equal(run.t, times)
        np.testing.assert_allclose(run["Q"], times / 32, rtol=0, atol=2e-6)
        np.testing.assert_allclose(run["WAVE"], signal, rtol=0, atol=2e-5)

        fourier = m.fourier("WAVE")
        # XPPAUT labels whole-record modes by k/(t_last-t_first).
        assert fourier["freq"][16] == pytest.approx(16 / 511)
        cosine = np.zeros(len(fourier))
        sine = np.zeros(len(fourier))
        cosine[16], sine[32] = 1, 0.5
        np.testing.assert_allclose(fourier["cos"], cosine, atol=2e-5)
        np.testing.assert_allclose(fourier["sin"], sine, atol=2e-5)

        spectrum = m.spectrum("WAVE", length=64, window="square")
        # XPPAUT's square-window spectrum reports average Fourier magnitude.
        magnitude = np.zeros(32)
        magnitude[2], magnitude[4] = 1, 0.5
        np.testing.assert_allclose(spectrum["power"], magnitude, atol=2e-5)
        assert spectrum["freq"][2] == pytest.approx(1 / 32, rel=0.002)

        hist = m.histogram("Q", bins=16, range=(-1 / 64, 16 - 1 / 64))
        np.testing.assert_array_equal(hist["count"], [32] * 16 + [0])
        # Direct covariance at integer shifts k is 0.5*cos(w*k) +
        # 0.125*cos(2*w*k). XPPAUT's published table includes an extra
        # direct row and two trailing FFT slots outside its computed range.
        for fft in (False, True):
            corr = m.correlation("WAVE", lags=16, fft=fft)
            shifts = np.arange(-8, 8 if fft else 10)
            angle = shifts * (2 * np.pi / 32)
            covariance = 0.5 * np.cos(angle) + 0.125 * np.cos(2 * angle)
            np.testing.assert_allclose(corr["correlation"][:len(shifts)],
                                       covariance, atol=2e-5)


@pytest.mark.parametrize("method", METHODS)
def test_leading_exponent_at_equilibrium(method):
    """Exact scalar decay, a contracting map, or a conservative oscillator."""
    if method == "discrete":
        source, dt, total, expected = "x(t+1)=0.9*x", 1, 32, np.log(0.9)
    elif method == "ymp":
        source, dt, total, expected = "q'=p\np'=-q", 1 / 128, 2, 0
    else:
        source, dt, total, expected = "x'=-x", 1 / 128, 2, -1
    with xs.Model.from_text(f"{source}\n@ meth={method},dt={dt},total={total}\ndone\n") as m:
        # Euler and backward Euler at h=1/128 have an O(h/2) exponent
        # error. The other methods should resolve substantially more.
        error = 0.0041 if method in ("euler", "backeul") else 0.001
        assert m.lyapunov(tol=1e-8, atol=1e-8) == pytest.approx(expected, abs=error)

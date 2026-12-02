import numpy as np
import pytest

import xpplab as xs


@pytest.mark.parametrize("cubic,third_mode", [
    pytest.param(-1, False, id="stable-planar"),
    pytest.param(1, False, id="unstable-planar"),
    pytest.param(-1, True, id="three-dimensional"),
])
def test_hopf_normal_form_multipliers(cubic, third_mode):
    # r' = (a + cubic*r^2)*r, theta' = 1. On the cycle the radial
    # exponent is -2*a; the independent third exponent is -1/4.
    source = (
        f"par a=-.1,s={cubic}\n"
        "r2=x*x+y*y\n"
        "x'=(a+s*r2)*x-y\n"
        "y'=x+(a+s*r2)*y\n"
    )
    if third_mode:
        source += "z'=-.25*z\n"
    with xs.Model.from_text(source + "done\n") as m:
        steady = m.auto.equilibria("a", ds=.02, dsmax=.025, nmax=18, parmin=-.2, parmax=.2)
        orbit = m.auto.continue_from(steady.first("HB"), "periodic", ds=.035, dsmax=.035,
                                     nmax=13, ntst=30, ncol=4, parmin=-1, parmax=1)
        assert len(orbit) == 13
        for point in orbit[3::3]:
            period = 2*np.pi
            assert point.period == pytest.approx(period, rel=1e-7)
            assert point.stable == (cubic < 0)
            modes = point.multipliers
            phase = np.argmin(abs(modes - 1))
            assert modes[phase] == pytest.approx(1, abs=1e-4)
            expected = [np.exp(-2*point.value*period)]
            if third_mode:
                expected.append(np.exp(-.25*period))
            np.testing.assert_allclose(np.sort(np.delete(modes, phase)), sorted(expected),
                                       rtol=2e-4 if third_mode else 1e-6)

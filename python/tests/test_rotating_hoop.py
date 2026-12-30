"""The critical trajectory is still moving at time 64. Test the actual endpoints."""
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs

MODEL = Path(__file__).resolve().parents[2] / "docs/learn/files/hoop.ode"


@pytest.mark.parametrize("spin,target", [(.5, 0.), (1., .074608807718463), (2., np.pi / 3)])
def test_hoop_angle_reflection_and_energy(spin, target):
    with xs.load(MODEL) as model:
        for sign in (-1, 0, 1):
            run = model.run(spin=spin, th=.1*sign, v=0)
            assert len(run.t) == 4097 and run.t[-1] == 64
            x, v = run["TH"], run["V"]
            assert abs(x[-1] - sign*target) < 2e-6
            if spin == 1 and sign:
                assert sign*v[-1] < -2e-4
            energy = .5*v*v + 1 - np.cos(x) - .5*spin*np.sin(x)**2
            loss = .4 * np.sum(np.diff(run.t) * (v[1:]**2 + v[:-1]**2))
            assert abs(energy[0] - energy[-1] - loss) < 2e-6


def test_hoop_against_independent_dop853():
    solve_ivp = pytest.importorskip("scipy.integrate").solve_ivp
    with xs.load(MODEL) as model:
        for spin in (.5, 1., 2.):
            run = model.run(spin=spin, th=.1, v=0)
            ref = solve_ivp(lambda t, z: (z[1], .5*spin*np.sin(2*z[0])-np.sin(z[0])-.8*z[1]),
                            (0, 64), [.1, 0.], method="DOP853", t_eval=run.t, rtol=3e-13, atol=2e-14)
            assert ref.success
            np.testing.assert_allclose([run["TH"], run["V"]], ref.y, rtol=0., atol=2e-7)

"""Event counts, waiting increments and rates in XPPAUT's direct method."""

from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session


FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "gill_observation.ode"
CHANNELS = """\
p1=1
p2=3
special z=gill(0,p1,p2)
tr'=tr+z(0)
x'=x+z(1)
y'=y+z(2)
aux elapsed=z(0)
aux first=z(1)
aux second=z(2)
@ meth=discrete,total=32,njmp=1
done
"""


@pytest.mark.parametrize("seed", [None, 17, 91])
def test_direct_method_uses_two_uniforms_per_firing(seed):
    # Read the same two independent uniforms per iteration through an ordinary
    # map. Predict the interval and chosen channel without using GILL.
    uniforms = "u'=ran(1)\nv'=ran(1)\n@ meth=discrete,total=32,njmp=1\ndone\n"
    options = {} if seed is None else {"seed": seed}
    with xs.Model.from_text(uniforms) as reference, xs.Model.from_text(CHANNELS) as model:
        for _ in range(2):
            u = reference.run(**options)
            actual = model.run(**options)
            assert [actual[k][0] for k in ("TR", "ELAPSED", "FIRST", "SECOND")] == [0] * 4
            expected_wait = -np.log(u["U"][1:]) / 4
            first = (u["V"][1:] < 0.25).astype(int)
            # Uniforms and reported increments are stored as float32 by XPPAUT.
            np.testing.assert_allclose(actual["ELAPSED"][1:], expected_wait, rtol=2e-6, atol=1e-8)
            np.testing.assert_allclose(actual["TR"][1:], np.cumsum(expected_wait), rtol=2e-6)
            np.testing.assert_array_equal(actual["FIRST"][1:], first)
            np.testing.assert_array_equal(actual["SECOND"][1:], 1 - first)
            np.testing.assert_array_equal(np.diff(actual["X"]), first)
            np.testing.assert_array_equal(np.diff(actual["Y"]), 1 - first)


def test_absorption_after_one_firing_and_each_ensemble_start():
    for _ in range(3):
        with xs.load(FIXTURE) as m:
            for _ in range(2):
                sol = m.run()
                assert sol["ELAPSED"][1] > 0
                assert sol["TR"].tolist() == [0] + [sol["ELAPSED"][1]] * 4
                np.testing.assert_array_equal(sol["FIRED"], [0, 1, 0, 0, 0])
                np.testing.assert_array_equal(sol["RATE"], [2, 0, 0, 0, 0])
                np.testing.assert_array_equal(sol["INACTIVE"], 0)
            ensemble = m.ensemble(8)
            for column in ("ELAPSED", "FIRED", "INACTIVE"):
                assert ensemble.mean[column][0] == ensemble.variance[column][0] == 0


def test_split_run_keeps_event_clock_and_random_stream():
    with xs.Model.from_text(CHANNELS) as m:
        whole = m.run(seed=37)
        first = m.run(seed=37, total=13)
        joined = m.continue_run(first, 19)
        for name in whole.columns:
            if name == "TR":
                # The restart takes the stored single-precision clock as its IC.
                np.testing.assert_allclose(joined[name], whole[name], rtol=2e-7)
            else:
                np.testing.assert_array_equal(joined[name], whole[name])


def test_mcp_restarts_cached_network_with_empty_event(tmp_path):
    session = Session(workdir=tmp_path / "out", cwd=tmp_path)
    try:
        for _ in range(2):
            # The last firing leaves a non-zero record in this network.
            result = session.simulate(CHANNELS, points=33)
            assert result["arrays"]["ELAPSED"][0] == 0
            assert result["arrays"]["FIRST"][0] == result["arrays"]["SECOND"][0] == 0
            assert result["arrays"]["ELAPSED"][-1] > 0
    finally:
        session.close()

"""A failed AUTO correction must exhaust its Newton budget or shorten the step."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import xpplab as xs


def bounded(tmp_path, *cases):
    # A regression in a native loop cannot be interrupted by a Python timer.
    # Confine AUTO's scratch files to this test even if the child times out.
    env = dict(os.environ, XPPLAB_ENGINE=str(xs.find_engine_library().resolve()),
               PYTHONPATH=str(Path(xs.__file__).resolve().parents[1]),
               TMP=str(tmp_path), TEMP=str(tmp_path), TMPDIR=str(tmp_path))
    result = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                            input=json.dumps(cases), text=True, capture_output=True,
                            timeout=30, cwd=tmp_path, env=env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


SWITCH = "par a=-2.5\nx'=x*(a^3-2*a+2*x^2)\ndone\n"
SETTINGS = dict(ds=1., dsmax=1., dsmin=.01, nmax=6, npr=5, mxbf=1,
                parmin=-3., parmax=1.2, itmx=20, itnw=8,
                epsl=1.e-9, epsu=1.e-9, epss=1.e-9)


def test_switched_branch_exhausts_itnw_then_stops_or_retries(tmp_path):
    # At (a,x)=(0,0) AUTO switches from x=0 to x near +/-1. Newton on
    # a^3 - 2a + 2 = 0 alternates between 0 and 1. At half the step the
    # equation becomes a^3 - 2a + 1/2 = 0 and the iteration converges.
    fixed, adaptive = bounded(tmp_path, (SWITCH, dict(SETTINGS, iads=0)),
                              (SWITCH, dict(SETTINGS, iads=1)))
    assert fixed["stop"] == "corrector_failure"
    parent, plus, minus = fixed["runs"]
    assert any(p["type"] == "BP" and abs(p["a"]) < 1.e-8 for p in parent)
    for arm in (plus, minus):
        assert len(arm) == 2
        assert arm[1]["type"] == "MX" and arm[1]["stop"] == "corrector_failure"
        assert arm[1]["x"] == arm[0]["x"] == 0.
        assert arm[1]["a"] == arm[0]["a"]

    assert adaptive["stop"] == "parameter_max"
    _, plus, minus = adaptive["runs"]
    assert plus[1]["x"] * minus[1]["x"] < 0.
    for arm in (plus, minus):
        a, x = arm[1]["a"], arm[1]["x"]
        assert abs(x) == pytest.approx(.5, abs=1.e-6)
        assert 0. < a < .5 and abs(a**3 - 2*a + 2*x*x) < 1.e-8


PARABOLA = "par a=1\nx'=a-x*x\ninit x=1\ndone\n"
ADAPT = dict(SETTINGS, iads=1, ds=.3, dsmax=.3, parmax=3.)


def test_failed_short_correctors_shrink_in_either_direction(tmp_path):
    cases = [(PARABOLA, dict(ADAPT, itnw=budget, ds=ds, dsmin=minimum))
             for budget in (1, 2) for ds in (.3, -.3) for minimum in (.01, 0.)]
    results = bounded(tmp_path, *cases)
    assert len(results) == len(cases)
    for (_, settings), result in zip(cases, results):
        run, = result["runs"]
        if settings["dsmin"]:
            assert result["stop"] == "corrector_failure"
            assert len(run) == 2 and run[-1]["type"] == "MX"
            assert run[-1]["x"] == run[-1]["a"] == 1.
        else:
            # AUTO's default minimum permits the Newton step to converge.
            assert result["stop"] == "step_limit"
            assert len(run) == settings["nmax"]
            assert all((q["a"] - p["a"]) * settings["ds"] > 0.
                       for p, q in zip(run, run[1:]))
            assert all(abs(p["x"]**2 - p["a"]) < 1.e-9 for p in run)


def test_short_successful_corrections_keep_the_original_step_growth(tmp_path):
    # A converged one-iteration solve is different from hitting ITNW.
    # This regular straight branch reproduces AUTO's initial growth rule.
    cases = [("par a=0\nx'=-x\ndone\n",
              dict(ADAPT, ds=.01 * sign, dsmin=1.e-6, itnw=budget))
             for sign in (1, -1) for budget in (1, 2, 8)]
    results = bounded(tmp_path, *cases)
    assert len(results) == 6
    for i, sign in ((0, 1), (3, -1)):
        assert results[i] == results[i+1] == results[i+2]
        assert results[i]["stop"] == "step_limit"
        run, = results[i]["runs"]
        assert all(point["x"] == 0. for point in run)
        assert [point["a"] for point in run] == pytest.approx(
            [sign * .01 * 1.0000001 * k for k in (0, 2, 4, 8, 16, 32)],
            rel=1.e-13, abs=1.e-15)


def test_zero_default_and_underflow_are_distinct(tmp_path):
    # A zero DS requests AUTO's ordinary default. With a subnormal DS,
    # DSMIN and the first retry both round to zero instead.
    tiny = float.fromhex("0x1p-1074")
    cases = [(PARABOLA, dict(ADAPT, ds=ds, dsmin=0.)) for ds in (0., tiny, -tiny)]
    regular, forward, backward = bounded(tmp_path, *cases)
    assert regular["stop"] == "step_limit"
    assert regular["runs"][0][-1]["a"] > 1.
    for failed in (forward, backward):
        assert failed["stop"] == "corrector_failure"
        assert failed["runs"][0][-1]["type"] == "MX"


def test_failed_cycle_step_honours_one_iteration(tmp_path):
    oscillator = "par a=-.1\nq=a-x^2-y^2\nx'=q*x-y\ny'=x+q*y\ndone\n"
    cycle = dict(ADAPT, periodic=True, ds=.2, dsmax=.2, nmax=5, npr=2,
                 ntst=20, ncol=4, iad=0, parmin=-1.)
    exhausted, control = bounded(tmp_path, (oscillator, dict(cycle, itnw=1)),
                                 (oscillator, cycle))
    assert exhausted["stop"] == "corrector_failure"
    assert exhausted["runs"][0][-1]["type"] == "MX"
    assert control["stop"] == "step_limit"
    assert control["runs"][0][-1]["a"] > 0.


if __name__ == "__main__":
    results = []
    for source, settings in json.load(sys.stdin):
        with xs.Model.from_text(source) as model:
            if settings.pop("periodic", False):
                start = dict(SETTINGS, ds=.04, dsmax=.04, nmax=8, iads=0)
                hb = model.auto.equilibria("a", **start).first("HB")
                before = hb.value
                diagram = model.auto.continue_from(hb, "periodic", **settings)
            else:
                before = model.get("a")
                diagram = model.auto.equilibria("a", **settings)
            assert model.get("a") == before
            runs = [[dict(a=p.value, x=p.u0["X"], type=p.type, stop=p.termination)
                     for p in run] for run in diagram.traversals()]
            results.append(dict(stop=diagram.termination, runs=runs))
    print(json.dumps(results, allow_nan=False))

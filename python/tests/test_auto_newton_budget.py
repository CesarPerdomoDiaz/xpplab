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


if __name__ == "__main__":
    results = []
    for source, settings in json.load(sys.stdin):
        with xs.Model.from_text(source) as model:
            before = model.get("a")
            diagram = model.auto.equilibria("a", **settings)
            assert model.get("a") == before
            runs = [[dict(a=p.value, x=p.u0["X"], type=p.type, stop=p.termination)
                     for p in run] for run in diagram.traversals()]
            results.append(dict(stop=diagram.termination, runs=runs))
    print(json.dumps(results, allow_nan=False))

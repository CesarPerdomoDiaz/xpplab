"""Exercise the API 26 candidate through its installed Python binding."""
import re

import numpy as np
import pytest

import xpplab as xs


def test_event_restart_and_historical_preset():
    source = ("x'=-20*(x-cos(t))-sin(t)\ninit x=1\n"
              "global 1 t-.49 {x=.25}\nset historical {cvodeold=1}\n"
              "@ meth=cvode,dt=.03125,total=1,tol=.0002,atol=1e-10\ndone\n")
    with xs.Model.from_text(source) as model:
        fixed = model.run()
        assert model.get("CVODEOLD") == model.get("CVODE.MODE") == 0
        assert model.get("CVODE.RTOL") == model.get("toler") == 2e-4
        assert model.get("CVODE.ATOL") == model.get("atoler") == 1e-10
        with pytest.raises(xs.EngineError, match="must be a number"):
            model.set(atoler="1e-4,1e-7")
        after = fixed.t > .49
        times = fixed.t[after]
        exact = np.cos(times) + (.25-np.cos(.49))*np.exp(-20*(times-.49))
        np.testing.assert_allclose(fixed["X"][after], exact, rtol=0, atol=6e-4)

        model.apply_set("historical")
        prior = model.run()
        assert model.get("CVODE.MODE") == 1
        assert model.get("CVODE.RTOL") == model.get("atoler")
        assert model.get("CVODE.ATOL") == model.get("toler")
        assert not np.array_equal(prior["X"], fixed["X"])
        exchanged = model.run(cvodeold=0, tol=1e-10, atol=2e-4)
        np.testing.assert_array_equal(prior["X"], exchanged["X"])
        with pytest.raises(xs.EngineError, match="CVODEOLD"):
            model.set(cvodeold=2)
        assert model.get("CVODE.MODE") == 0


@pytest.mark.parametrize("old", [0, 1])
def test_accuracy_failure_and_recovery(old):
    with xs.Model.from_text("x'=-x\ninit x=1\n@ meth=cvode,dt=.1,total=1\ndone") as model:
        with pytest.raises(xs.EngineError, match="working precision") as caught:
            model.run(tol=1e-30, atol=2e-30, cvodeold=old)
        numbers = re.search(r"try TOL=(\S+) ATOL=([0-9.eE+-]+)", str(caught.value))
        tol, atol = map(float, numbers.groups())
        assert tol > 1e-30 and atol / tol == pytest.approx(2)
        assert model.run(tol=1e-6, atol=1e-9).t[-1] == 1


def test_invalid_weights_and_source_mode():
    with xs.Model.from_text("x'=-x\n@ meth=cvode\ndone") as model:
        for value in (0, -1):
            with pytest.raises(xs.EngineError, match="invalid input"):
                model.run(tol=1e-4, atol=value)
        assert len(model.run(atol=1e-9).t) > 1
    with pytest.raises(xs.EngineError, match="CVODEOLD"):
        xs.Model.from_text("x'=-x\n@ cvodeold=2\ndone")


def test_robertson_corrected_and_historical():
    source = ("a'=-.04*a+1e4*b*c\nb'=.04*a-1e4*b*c-3e7*b*b\nc'=3e7*b*b\n"
              "init a=1,b=0,c=0\n@ meth=cvode,dt=.78125,total=100,tol=1e-4,atol=1e-9\ndone")
    with xs.Model.from_text(source) as model:
        fixed = model.run()
        assert len(fixed.t) == 129 and fixed.t[-1] == 100
        assert min(fixed[name].min() for name in "ABC") >= 0
        np.testing.assert_allclose(fixed["A"] + fixed["B"] + fixed["C"], 1, atol=1e-7, rtol=0)
        assert abs(fixed["A"][-1] - .617234882396) < 1e-4
        old = model.run(cvodeold=1)
        exchanged = model.run(cvodeold=0, tol=1e-9, atol=1e-4)
        for name in "ABC":
            np.testing.assert_array_equal(old[name], exchanged[name])
        assert not np.array_equal(old["A"], fixed["A"])

"""Public CVODE options, event restarts, retained failures and compatibility."""
import re

import numpy as np
import pytest

import xpplab as xs


def test_cvode_scalar_routing_with_event_restart_and_preset():
    source = ("x'=-20*(x-cos(t))-sin(t)\ninit x=1\n"
              "global 1 t-.49 {x=.25}\nset historical {cvodeold=1}\n"
              "@ meth=cvode,dt=.03125,total=1,tol=.0002,atol=1e-10\ndone\n")
    with xs.Model.from_text(source) as model:
        fixed = model.run()
        assert fixed.diagnostics["cvode_tolerance_mode"] == "corrected"
        assert fixed.diagnostics["effective_rtol"] == 2e-4
        assert fixed.diagnostics["effective_atol"] == 1e-10
        assert model.get("CVODEOLD") == 0
        assert model.get("toler") == 2e-4 and model.get("atoler") == 1e-10
        with pytest.raises(xs.EngineError, match="must be a number"):
            model.set(atoler="1e-4,1e-7")
        # The reset breaks the smooth solution and changes its state for subsequent steps.
        times = fixed.t
        after = times > .49
        exact = np.cos(times[after]) + (.25-np.cos(.49))*np.exp(-20*(times[after]-.49))
        np.testing.assert_allclose(fixed["X"][after], exact, rtol=0, atol=6e-4)

        model.apply_set("historical")
        prior = model.run()
        assert prior.diagnostics["cvode_tolerance_mode"] == "historical"
        assert prior.diagnostics["effective_rtol"] == prior.diagnostics["atoler"]
        assert prior.diagnostics["effective_atol"] == prior.diagnostics["toler"]
        assert not np.array_equal(prior["X"], fixed["X"])
        exchanged = model.run(cvodeold=0, tol=1e-10, atol=2e-4)
        np.testing.assert_array_equal(prior["X"], exchanged["X"])
        assert fixed.diagnostics["effective_rtol"] == 2e-4

        with pytest.raises(xs.EngineError, match="CVODEOLD"):
            model.set(cvodeold=2)
        assert model.get("CVODEOLD") == 0


@pytest.mark.parametrize("old", [0, 1])
def test_cvode_too_much_accuracy_preserves_public_tolerance_scale(old):
    with xs.Model.from_text("x'=-x\ninit x=1\n@ meth=cvode,dt=.1,total=1\ndone") as model:
        with pytest.raises(xs.EngineError, match="working precision") as caught:
            model.run(tol=1e-30, atol=2e-30, cvodeold=old)
        info = caught.value.diagnostics
        assert info["status"] == "failed" and info["samples"] == 1
        assert info["cvode_tolerance_mode"] == ("historical" if old else "corrected")
        numbers = re.search(r"try TOL=(\S+) ATOL=(\S+)", info["message"])
        tol, atol = map(float, numbers.groups())
        assert tol > 1e-30 and atol / tol == pytest.approx(2)
        assert model.run(tol=1e-6, atol=1e-9).diagnostics["status"] == "completed"


def test_invalid_weights_fail_and_recover():
    with xs.Model.from_text("x'=-x\n@ meth=cvode\ndone") as model:
        for value in (0, -1):
            with pytest.raises(xs.EngineError, match="invalid input") as caught:
                model.run(tol=1e-4, atol=value)
            assert caught.value.diagnostics["status"] == "failed"
        assert model.run(atol=1e-9).diagnostics["status"] == "completed"
        with pytest.raises((TypeError, ValueError)):
            model.set(atol=[1e-9, 1e-6])
    with pytest.raises(xs.EngineError, match="CVODEOLD"):
        xs.Model.from_text("x'=-x\n@ cvodeold=2\ndone")

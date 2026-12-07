import numpy as np
import pytest

from xpplab.identification import Observation, estimate_parameters


pytest.importorskip("scipy")


def test_weighted_multistate_fit_and_held_out_prediction(tmp_path):
    model = tmp_path / "linear.ode"
    model.write_text("x'=rate\ny'=rate\npar rate=1\n@ meth=rungekutta,total=2,dt=.05\ndone\n")
    t = np.array([0.13, 0.4, 0.83, 1.77])
    record = Observation(t, {"x": t, "y": 3*t}, sigma={"y": np.full(len(t), 3)})
    held = Observation([0.73], {"x": [900.]}, initial={"x": 4})
    result = estimate_parameters(model, [record], bounds={"rate": (0, 4)},
                                 starts=[{"RATE": .3}, {"rate": 3.5}], held_out=[held])
    # Minimize sum(t^2)*[(r-1)^2+(r-3)^2/9].
    assert result.parameters["rate"] == pytest.approx(1.2, abs=1e-6)
    assert all(fit["success"] for fit in result.attempts)
    np.testing.assert_allclose(result.predictions[0]["x"], 1.2*t, atol=1e-6)
    np.testing.assert_allclose(result.held_out[0]["x"], [4 + 0.73*1.2], atol=1e-6)
    np.testing.assert_allclose(result.weighted_jacobian[:, 0], np.r_[t, t/3], atol=1e-6)
    np.testing.assert_allclose(result.correlation, [[1.]])


def test_indistinguishable_parameters_are_visible_in_the_jacobian(tmp_path):
    model = tmp_path / "sum.ode"
    model.write_text("x'=a+b\npar a=1,b=1\n@ total=2,dt=.05\ndone\n")
    t = np.arange(3)
    data = Observation(t, {"x": 3*t})
    r = estimate_parameters(model, [data], bounds={"a": (0, 5), "b": (0, 5)},
                            starts=[{"a": 1, "b": 1}])
    assert sum(r.parameters.values()) == pytest.approx(3, abs=1e-6)
    assert r.correlation is None
    assert r.scaled_singular_values[-1] < 1e-12


def test_incomplete_coverage_and_invalid_weights(tmp_path):
    model = tmp_path / "model.ode"
    model.write_text("x'=a\npar a=1\n@ total=1\ndone\n")
    options = dict(bounds={"a": (.1, 2)}, starts=[{"a": 1.5}])
    with pytest.raises(RuntimeError, match="cover observation times"):
        estimate_parameters(model, [Observation([0, 2], {"x": [0, 2]})], **options)
    with pytest.raises(ValueError, match="standard deviations"):
        estimate_parameters(model, [Observation([0], {"x": [1]}, sigma={"x": 0})], **options)


def test_decimal_endpoints_match_at_output_precision(tmp_path):
    model = tmp_path / "ramp.ode"
    model.write_text("x'=a\npar a=1\n@ t0=.1,total=.6,dt=.005\ndone\n")
    t = np.array([.1, .3545, .7])
    observations = Observation(t, {"x": .7 * (t - .1)})
    options = dict(bounds={"a": (.1, 2)}, starts=[{"a": 1.5}])
    result = estimate_parameters(model, [observations], **options)
    assert result.parameters["a"] == pytest.approx(.7, abs=1e-6)
    np.testing.assert_allclose(result.weighted_jacobian[:, 0], t - .1, atol=1e-7)
    for outside in ([.09999, .7], [.1, .70001]):
        with pytest.raises(RuntimeError, match="cover observation times"):
            estimate_parameters(model, [Observation(outside, {"x": [0, 1]})], **options)


@pytest.mark.parametrize("switch", ["if(t>a)then(1)else(0)", "heav(t-a)", "abs(t-a)", "(t>a)"])
def test_refuse_branchwise_gradients_in_parameter_estimation(tmp_path, switch):
    # For the moving step x(1) = 1 - a. A branchwise derivative of zero
    # would falsely declare every initial guess a successful optimum.
    model = tmp_path / "switch.ode"
    model.write_text(f"x'=gate(t)\ngate(t)={switch}\npar a=.7\n@ total=1,dt=.005\ndone\n")
    with pytest.raises(ValueError, match="requires a smooth RHS"):
        estimate_parameters(model, [Observation([1], {"x": [.65]})],
                            bounds={"a": (.01, .99)}, starts=[{"a": .7}])

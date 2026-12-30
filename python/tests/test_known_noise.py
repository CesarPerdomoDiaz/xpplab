"""Independent checks for opt-in local covariance with known measurement noise."""

import json
from pathlib import Path
import runpy

import numpy as np
import pytest

from xpplab.identification import Observation, estimate_parameters
from xpplab.mcp import Session, ToolError


pytest.importorskip("scipy")

SOURCE = "x'=a+b\ny'=a-b\npar a=1,b=1\n@ total=1,dt=.125\ndone\n"
DATA = dict(times=[.5, 1.], values={"x": [1., 2.], "y": [.5, 1.]},
            sigma={"x": [.02, .01], "y": .04})
OPTIONS = dict(bounds={"b": [-1, 3], "a": [-2, 5]}, starts=[{"a": 1.5, "b": .5}])


def estimate(tmp_path, row=DATA, source=SOURCE, **changes):
    path = tmp_path / "model.ode"
    path.write_text(source)
    opts = dict(OPTIONS, known_noise=True)
    opts.update(changes)
    fit = estimate_parameters(path, [Observation(**row)], **opts)
    json.dumps([fit.identifiability, fit.uncertainty], allow_nan=False)
    return fit


def reference():
    # The independent through-origin slope estimates of u=a+b and v=a-b
    # have variances 1 / sum((t/sigma)^2). Transform to b=(u-v)/2, a=(u+v)/2.
    u = 1 / ((.5 / .02)**2 + (1 / .01)**2)
    v = .04**2 / (.5**2 + 1.)
    return np.array([[u + v, u - v], [u - v, u + v]]) / 4


def test_known_noise_has_absolute_scale_even_when_all_residuals_are_zero(tmp_path):
    base = estimate(tmp_path, known_noise=False)
    fit = estimate(tmp_path, held_out=[Observation([1], {"x": [99.]})])
    assert base.uncertainty is None and base.parameters == fit.parameters
    assert base.attempts == fit.attempts and fit.attempts[0]["cost"] == 0.
    assert base.identifiability == fit.identifiability
    item = fit.uncertainty
    assert item["parameter_order"] == ["b", "a"]
    assert item["withheld"] == [] and item["near_bounds"] == {}
    assert item["correction_norm"] == 0. and item["threshold_fraction"] < 1e-5
    np.testing.assert_allclose(item["covariance"], reference(), rtol=1e-13)
    for name in ("b", "a"):
        assert item["standard_errors"][name] == pytest.approx(np.sqrt(reference()[0, 0]))
    np.testing.assert_allclose(fit.correlation, reference() / reference()[0, 0], rtol=1e-13)

    # Reweighting all measurements by the same factor changes the scale,
    # even with different numerical parameter widths.
    scaled = estimate(tmp_path, row=dict(DATA, sigma={"x": [.04, .02], "y": .08}),
                      bounds={"b": [-3, 5], "a": [0, 2]})
    np.testing.assert_allclose(scaled.uncertainty["covariance"], 4 * reference(), rtol=1e-13)
    np.testing.assert_allclose(scaled.correlation, base.correlation, rtol=1e-13)


@pytest.mark.parametrize("sigma", [{}, {"y": .04}, {"y": .04, "x": [True, .01]},
                                    {"y": .04, "x": [".02", ".01"]}])
def test_known_errors_require_explicit_numerical_weights_for_every_training_state(tmp_path, sigma):
    with pytest.raises(ValueError, match="known_noise"):
        estimate(tmp_path, row=dict(DATA, sigma=sigma))


@pytest.mark.parametrize("flag", [None, "true", 1])
def test_claiming_independence_requires_an_explicit_flag(tmp_path, flag):
    with pytest.raises(ValueError, match="known_noise"):
        estimate(tmp_path, known_noise=flag)


def withheld(fit, reason):
    assert reason in fit.uncertainty["withheld"]
    assert fit.uncertainty["covariance"] is None and fit.uncertainty["standard_errors"] is None


@pytest.mark.parametrize("loss", ["huber", "soft_l1"])
def test_robust_objectives_withhold_known_variance_results(tmp_path, loss):
    result = estimate(tmp_path, loss=loss)
    assert result.identifiability["resolved_rank"] == 2
    withheld(result, "robust_loss")


def test_small_singular_values_can_be_resolved_but_too_uncertain_to_invert(tmp_path):
    row = dict(times=[1.], values={"x": [2.]}, sigma={"x": .01})
    under = estimate(tmp_path, row=row)
    withheld(under, "numerical_rank_deficient")
    withheld(estimate(tmp_path, perturbation=1.), "perturbation_limited")

    for power, reason in [(23, "storage_limited"), (19, "ill_conditioned")]:
        delta = 2.**-power
        source = SOURCE.replace("y'=a-b", f"y'=a+{1+delta}*b")
        measured = dict(times=[1.], values={"x": [2.], "y": [2. + delta]},
                        sigma={"x": 1e-8, "y": 1e-8})
        result = estimate(tmp_path, measured, source, bounds={"a": [0, 2], "b": [0, 2]},
                          starts=[{"a": 1., "b": 1.}])
        assert result.identifiability["numerical_rank"] == 2
        if power == 19:
            assert result.identifiability["resolved_rank"] == 2
            assert .05 < result.uncertainty["threshold_fraction"] < 1
        withheld(result, reason)


def scalar(tmp_path, value, sigma, *, start=1.):
    return estimate(tmp_path, dict(times=[1.], values={"x": [value]}, sigma={"x": sigma}),
                    "x'=a\npar a=1\n@ total=1,dt=.125\ndone\n",
                    bounds={"a": [0, 2]}, starts=[{"a": start}])


def test_soft_proximity_check_is_distinct_from_an_active_optimizer_bound(tmp_path):
    active = scalar(tmp_path, 3., .1)
    assert active.identifiability["active_bounds"] == {"a": "upper"}
    withheld(active, "active_bounds")
    nearby = scalar(tmp_path, .0625, .025, start=.0625)
    assert not nearby.identifiability["active_bounds"]
    assert nearby.uncertainty["near_bounds"] == {"a": ["lower"]}
    withheld(nearby, "near_bounds")
    both = scalar(tmp_path, 1., .5)
    assert both.uncertainty["near_bounds"] == {"a": ["lower", "upper"]}
    withheld(both, "near_bounds")
    inside = scalar(tmp_path, .0625, .02, start=.0625)
    assert inside.uncertainty["standard_errors"] == pytest.approx({"a": .02})


def test_optimizer_can_stop_on_a_stored_plateau_while_the_tangent_predicts_motion(tmp_path):
    # The measurement differs by less than half an output ulp at x=100000.
    # A true optimum exists at a=.001, but a small trial step leaves the
    # stored trajectory unchanged. SciPy's step test can still report success.
    source = "x'=a\npar a=0\ninit x=100000\n@ total=1,dt=.125,bound=1000000\ndone\n"
    row = dict(times=[1.], values={"x": [100000.001]}, sigma={"x": .0001})
    fit = estimate(tmp_path, row, source, bounds={"a": [-1, 1]}, starts=[{"a": 0.}])
    assert fit.attempts[0]["success"]
    assert fit.identifiability["resolved_rank"] == 1
    assert fit.uncertainty["correction_norm"] == pytest.approx(10.)
    withheld(fit, "nonstationary")


@pytest.mark.parametrize("sigma", [1e-180, 1e180])
def test_unrepresentable_physical_covariance_does_not_become_zero_or_infinite(tmp_path, sigma):
    fit = scalar(tmp_path, 1., sigma)
    assert fit.identifiability["resolved_rank"] == 1
    withheld(fit, "covariance_range")


def test_sub_ulp_noise_cannot_justify_precision_even_at_a_zero_residual(tmp_path):
    result = scalar(tmp_path, 1., 1e-10)
    assert result.attempts[0]["cost"] == 0.
    assert result.uncertainty["output_error_bound"] > 500.
    withheld(result, "output_precision")


def test_gross_mismatch_with_the_assumed_noise_is_visible_at_a_stationary_fit(tmp_path):
    # Residuals are orthogonal to the one fitted slope but much larger
    # than the asserted standard deviation of each measurement.
    source = "x'=a\npar a=1\n@ total=1,dt=.125\ndone\n"
    row = dict(times=[.5, 1.], values={"x": [.25, 1.125]}, sigma={"x": .01})
    fit = estimate(tmp_path, row, source, bounds={"a": [0, 2]}, starts=[{"a": 1.}])
    assert fit.uncertainty["correction_norm"] < 1e-12
    assert fit.uncertainty["residual_rms_dof"] == pytest.approx(np.hypot(25., 12.5))
    withheld(fit, "large_residual")


def test_optional_covariance_and_withheld_reasons_survive_mcp_and_script_replay(tmp_path):
    session = Session(cwd=tmp_path, workdir=tmp_path / "out")
    try:
        base = session.estimate_parameters(model=SOURCE, observations=[DATA], **OPTIONS)
        assert "uncertainty" not in base
        assert "known_noise" not in json.loads(Path(base["study"]).read_bytes())["options"]
        for loss in ("linear", "huber"):
            sample = session.estimate_parameters(model=SOURCE, observations=[DATA],
                                                 known_noise=True, loss=loss, **OPTIONS)
            record = json.loads(Path(sample["study"]).read_bytes())
            assert record["options"]["known_noise"] is True
            assert record["result"]["uncertainty"] == sample["uncertainty"]
            replay = runpy.run_path(sample["script"])
            assert replay["fit"].uncertainty == sample["uncertainty"]
            comparison = replay["comparison"]
            if loss == "linear":
                assert comparison["standard_error_change"] == {"b": 0., "a": 0.}
                np.testing.assert_allclose(sample["uncertainty"]["covariance"], reference())
            else:
                assert comparison["covariance_withheld"] == [["robust_loss"]] * 2
                assert "standard_error_change" not in comparison
                assert sample["uncertainty"]["covariance"] is None
        before = list(session.workdir.iterdir())
        with pytest.raises(ToolError, match="explicit sigma"):
            session.estimate_parameters(model=SOURCE, observations=[dict(DATA, sigma={})],
                                        known_noise=True, **OPTIONS)
        assert list(session.workdir.iterdir()) == before
    finally:
        session.close()

"""Independent calibration and local conditioning controls for the SciPy interface."""

import json

import numpy as np
import pytest

from xpplab.identification import Observation, estimate_parameters


pytest.importorskip("scipy")


def fit(tmp_path, equations, measured, *, bounds=None, starts=None, options="total=1,dt=.125",
        **kwargs):
    path = tmp_path / "model.ode"
    path.write_text(f"{equations}\npar a=1,b=1\n@ {options}\ndone\n")
    result = estimate_parameters(path, [measured], bounds=bounds or {"a": (0, 2), "b": (0, 2)},
                                 starts=starts or [{"a": 1, "b": 1}], **kwargs)
    json.dumps([result.identifiability, result.attempts, result.parameters], allow_nan=False)
    return result


def test_single_observation_retains_the_unmeasured_parameter_direction(tmp_path):
    result = fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}),
                 bounds={"B": (0, 8), "a": (0, 4)})
    d = result.identifiability
    assert d["measurement_count"] == 1
    assert d["numerical_rank"] == d["storage_rank"] == d["resolved_rank"] == 1
    assert d["parameter_order"] == ["b", "a"] and d["parameter_widths"] == [8, 4]
    # The pre-existing reduced spectrum stays the same length.
    np.testing.assert_allclose(result.scaled_singular_values, [np.sqrt(80)])
    np.testing.assert_allclose(d["scaled_spectrum"], [np.sqrt(80), 0])
    direction, = d["weak_directions"]
    np.testing.assert_allclose(direction["scaled_direction"], np.array([-1, 2]) / np.sqrt(5))
    np.testing.assert_allclose(result.weighted_jacobian @ direction["parameter_direction"],
                               0, atol=1e-14)
    assert direction["reason"] == "numerical_null"
    assert d["condition_number"] is None and result.correlation is None
    assert d["correlation_withheld"] == ["numerical_rank_deficient"]


def test_binary32_tangents_can_be_full_rank_but_below_the_storage_bound(tmp_path):
    # The second derivative lookup differs by exactly one float32 ulp. The
    # determinant of J is positive, yet rounding could account for the split.
    result = fit(tmp_path, "x'=a+b\ny'=a+1.0000001192092896*b",
                 Observation([1], {"x": [2], "y": [2]}))
    d = result.identifiability
    eps = 2.0**-23
    expected = np.array([[1., 1.], [1., 1. + eps]])
    np.testing.assert_array_equal(result.weighted_jacobian, expected)
    assert d["numerical_rank"] == 2 and d["storage_rank"] == d["resolved_rank"] == 1
    assert d["condition_number"] > 1e7
    assert d["storage_error_bound"] == pytest.approx(
        2 * np.linalg.norm(expected) * eps / (2 - eps), abs=1e-16, rel=1e-12)
    weak, = d["weak_directions"]
    assert d["machine_threshold"] < weak["singular_value"] < d["storage_error_bound"]
    assert weak["reason"] == "storage_limited"
    assert d["correlation_withheld"] == ["storage_limited"] and result.correlation is None


def test_cancellation_between_output_times_preserves_rounding_evidence(tmp_path):
    # dx/da=t^2-1.25t is exactly -0.375 and +0.375 at the two output samples.
    # Their midpoint interpolates to zero. This also illustrates interpolation
    # error: the exact continuous derivative at 1.125 is -0.140625.
    result = fit(tmp_path, "x'=a*(2*t-1.25)", Observation([1.125], {"x": [0]}),
                 bounds={"a": (0, 2)}, starts=[{"a": 1}], options="total=1.5,dt=.75")
    np.testing.assert_array_equal(result.weighted_jacobian, [[0.]])
    d = result.identifiability
    assert d["storage_error_bound"] == pytest.approx(.75 * 2.0**-24 / (1 - 2.0**-24))
    assert d["numerical_rank"] == d["resolved_rank"] == 0
    assert d["weak_directions"][0]["scaled_direction"] == [1.]
    assert result.correlation is None


def test_rank_scale_weights_and_optional_operator_norm_perturbation(tmp_path):
    data = Observation([1], {"x": [1], "y": [1]}, sigma={"x": 4})
    base = fit(tmp_path, "x'=a\ny'=b", data)
    np.testing.assert_array_equal(base.weighted_jacobian, np.diag([.25, 1]))
    np.testing.assert_array_equal(base.correlation, np.eye(2))
    assert base.identifiability["weak_directions"] == []
    assert base.identifiability["correlation_withheld"] == []
    assert base.identifiability["condition_number"] == 4.
    extra = fit(tmp_path, "x'=a\ny'=b", data, perturbation=.3)
    d = extra.identifiability
    assert d["numerical_rank"] == d["storage_rank"] == 2 and d["resolved_rank"] == 1
    assert d["relative_perturbation"] == .3
    assert d["resolved_threshold"] == pytest.approx(.3 * 2 + d["machine_threshold"]
                                                    + d["storage_error_bound"])
    assert d["correlation_withheld"] == ["perturbation_limited"]
    assert d["weak_directions"][0]["scaled_direction"] == [1, 0]
    assert d["weak_directions"][0]["parameter_direction"] == [2, 0]
    assert extra.correlation is None
    rescaled = fit(tmp_path, "x'=a\ny'=b", data, perturbation=.3,
                   bounds={"a": (0, 8), "b": (0, 2)})
    assert base.parameters == extra.parameters == rescaled.parameters
    assert rescaled.identifiability["condition_number"] == 1
    assert rescaled.identifiability["resolved_rank"] == 2


def test_opposite_sign_fits_agree_despite_full_local_rank(tmp_path):
    result = fit(tmp_path, "x'=a*a", Observation([1], {"x": [1]}),
                 bounds={"a": (-2, 2)}, starts=[{"a": -1}, {"a": 1}])
    d = result.identifiability
    assert d["numerical_rank"] == d["resolved_rank"] == 1
    assert d["best_start_index"] == 0 and result.parameters == {"a": -1}
    first, second = result.attempts
    assert first["cost_delta"] == second["cost_delta"] == 0
    assert first["scaled_distance"] == 0 and second["scaled_distance"] == .5
    assert first["coefficients"] == [-1] and second["coefficients"] == [1]


@pytest.mark.parametrize("loss", ["linear", "huber", "soft_l1"])
def test_active_bound_and_loss_explanations(tmp_path, loss):
    result = fit(tmp_path, "x'=a\ny'=b", Observation([1], {"x": [4], "y": [-1]}), loss=loss)
    d = result.identifiability
    assert d["active_bounds"] == {"a": "upper", "b": "lower"}
    assert d["resolved_rank"] == 2
    assert result.correlation is None
    assert set(d["correlation_withheld"]) == ({"active_bounds"} if loss == "linear"
                                              else {"active_bounds", "robust_loss"})


def test_failed_start_remains_visible_and_held_out_data_cannot_inflate_rank(tmp_path):
    with pytest.warns(RuntimeWarning, match="bounds"):
        result = fit(tmp_path, "x'=a\ny'=b", Observation([1], {"x": [1]}),
                     bounds={"a": (0, 10), "b": (0, 10)},
                     starts=[{"a": 9, "b": 1}, {"a": 1, "b": 1}],
                     held_out=[Observation([1], {"y": [7]})], options="total=1,dt=.125,bound=3")
    first, second = result.attempts
    assert first["success"] is False and "cover observation times" in first["message"]
    assert "cost_delta" not in first and second["success"]
    assert result.identifiability["best_start_index"] == 1
    assert result.identifiability["measurement_count"] == 1
    assert result.identifiability["numerical_rank"] == 1
    assert result.held_out[0]["y"].tolist() == [1]


@pytest.mark.parametrize("bad", [-.01, np.inf, np.nan, True, [1.]])
def test_bad_relative_perturbation(tmp_path, bad):
    with pytest.raises(ValueError, match="nonnegative finite relative error"):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}), perturbation=bad)


def test_unbounded_scales_and_invalid_or_repeated_observations(tmp_path):
    with pytest.raises(ValueError, match="interval widths"):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}), bounds={"a": (-1e308, 1e308)})
    with pytest.raises(ValueError, match="named once"):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2], "X": [2]}))
    with pytest.raises(ValueError, match="initial condition"):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}, initial={"X": np.nan}))
    with pytest.raises(RuntimeError, match="nonfinite weighted"):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}, sigma={"x": 1e-321}))


@pytest.mark.parametrize("settings", [{"nout": .5}, {"maxstor": 12.5}, {"dt": -1},
                                       {"method": "rk4", "meth": "rk4"}, {"seed": 1}])
def test_bad_settings_cannot_be_rounded_or_contradictory(tmp_path, settings):
    with pytest.raises(ValueError):
        fit(tmp_path, "x'=a+b", Observation([1], {"x": [2]}), settings=settings)


def test_estimator_refuses_external_source_before_an_engine_load(tmp_path, monkeypatch):
    from xpplab import _engine
    monkeypatch.setattr(_engine, "Engine", lambda *a, **k: pytest.fail("unexpected model load"))
    with pytest.raises(ValueError, match="self-contained"):
        fit(tmp_path, "#include other.ode\nx'=a+b", Observation([1], {"x": [2]}))


def test_validation_needs_only_physical_states_even_if_an_unused_tangent_would_stop(tmp_path):
    # At a=0, x=2 stays inside BOUND=3 while dx/da=2t would cross it.
    result = fit(tmp_path, "x'=a*x", Observation([2], {"x": [.5]}, initial={"x": .5}),
                 bounds={"a": (-1, 1)}, starts=[{"a": 0}],
                 held_out=[Observation([2], {"x": [2]}, initial={"x": 2})],
                 options="total=2,dt=.125,bound=3")
    assert result.held_out[0]["x"].tolist() == [2]
    assert result.weighted_jacobian.tolist() == [[1]]
    assert result.attempts[0]["optimality"] == 0


def test_a_failed_physical_validation_run_still_stops_the_fit(tmp_path):
    with pytest.warns(RuntimeWarning, match="bounds"):
        with pytest.raises(RuntimeError, match="cover observation times"):
            fit(tmp_path, "x'=a", Observation([1], {"x": [1]}),
                bounds={"a": (0, 2)}, starts=[{"a": 1}],
                held_out=[Observation([1], {"x": [3.5]}, initial={"x": 2.5})],
                options="total=1,dt=.125,bound=3")


def test_a_sigma_series_needs_one_value_per_sample(tmp_path):
    with pytest.raises(ValueError, match="one value per observation"):
        fit(tmp_path, "x'=a+b", Observation([.5, 1], {"x": [1, 2]}, sigma={"x": [1]}))

"""Independent stochastic controls for reseeding, sampling uncertainty and failures."""

import ctypes

import numpy as np
import pytest

import xpplab as xs


WIENER = "x'=w\nwiener w\n@ meth=euler,total=.3,dt=.1\ndone\n"
UNIFORM = "x'=ran(1)\n@ meth=discrete,total=1\ndone\n"


@pytest.mark.parametrize("source", [WIENER, "x'=normal(0,1)\n@ meth=euler,total=.3,dt=.1\ndone\n"])
def test_explicit_reseed_discards_the_unused_normal_only_on_request(source):
    # Three draws leave one member of a Box–Muller pair in reserve. The
    # next unseeded run must use it. Explicit reseeding must discard it.
    with xs.Model.from_text(source) as model, xs.Model.from_text(source) as reference:
        whole = reference.run(seed=17, total=.6)["X"]
        first = model.run(seed=17)["X"]
        second = model.run()["X"]
        np.testing.assert_array_equal(first, whole[:4])
        np.testing.assert_allclose(second, whole[3:] - whole[3], rtol=0, atol=1e-7)
        for _ in range(3):
            np.testing.assert_array_equal(model.run(seed=17)["X"], first)
        assert not np.array_equal(model.run(seed=91)["X"], first)


def test_native_option_and_forced_parameter_set_share_an_explicit_initial_seed():
    source = "set replay {seed=17}\n" + WIENER.replace("meth=", "seed=17,meth=")
    with xs.Model.from_text(source) as model, xs.Model.from_text(WIENER) as reference:
        first = reference.run(seed=17)["X"]
        np.testing.assert_array_equal(model.run()["X"], first)
        for _ in range(3):
            model.apply_set("replay")
            np.testing.assert_array_equal(model.run()["X"], first)
        np.testing.assert_array_equal(model.run(seed=0)["X"], model.run(seed=1)["X"])
        last = model.run(seed=2147483646)["X"]
        np.testing.assert_array_equal(model.run(seed=2147483646)["X"], last)


def test_seeded_gaussian_matches_independent_transform_of_uniform_draws():
    uniform = "u'=ran(1)\nv'=ran(1)\n@ meth=discrete,total=12\ndone\n"
    with xs.Model.from_text(uniform) as source, xs.Model.from_text(WIENER) as model:
        pairs = source.run(seed=17)
        u, v = 2*pairs["U"][1:] - 1, 2*pairs["V"][1:] - 1
        radius = u*u + v*v
        accepted = (radius > 0) & (radius < 1)
        factor = np.sqrt(-2*np.log(radius[accepted])/radius[accepted])
        normals = np.column_stack((factor * v[accepted], factor * u[accepted])).ravel()
        # The independent uniforms are already rounded to binary32.
        np.testing.assert_allclose(np.diff(model.run(seed=17)["X"]), np.sqrt(.1)*normals[:3],
                                   atol=3e-7, rtol=0)


@pytest.mark.parametrize("bad", [-1, 1.5, 2147483647, "17.5", "wrong"])
def test_rejected_seeds_dont_advance_the_current_stream(bad):
    with xs.Model.from_text(WIENER) as model, xs.Model.from_text(WIENER) as reference:
        model.run(seed=17)
        reference.run(seed=17)
        with pytest.raises(xs.EngineError, match="SEED must be an integer"):
            model.set(seed=bad)
        np.testing.assert_array_equal(model.run()["X"], reference.run()["X"])


@pytest.mark.parametrize("bad", ["-1", "1.5", "2147483647", "2147483648", "17wrong", "wrong"])
def test_invalid_file_seed_and_parameter_set_never_silently_change_the_stream(bad):
    source = WIENER.replace("meth=", f"seed={bad},meth=")
    with pytest.raises(xs.EngineError, match="SEED must be an integer"):
        xs.Model.from_text(source)
    source = f"set badseed {{seed={bad}}}\n" + WIENER
    with xs.Model.from_text(source) as model, xs.Model.from_text(WIENER) as reference:
        model.run(seed=17)
        reference.run(seed=17)
        with pytest.raises(xs.EngineError, match="SEED must be an integer"):
            model.apply_set("badseed")
        np.testing.assert_array_equal(model.run()["X"], reference.run()["X"])
        np.testing.assert_array_equal(model.run(seed=91)["X"], reference.run(seed=91)["X"])


@pytest.mark.parametrize("declaration", ["par seed=2\n", "seed'=0\ninit seed=2\n"])
def test_user_seed_names_retain_parameter_and_initial_condition_semantics(declaration):
    source = declaration + "set uservalue {seed=-2.75}\n" + WIENER
    with xs.Model.from_text(source) as model, xs.Model.from_text(WIENER) as reference:
        model.run()
        reference.run()
        model.set(seed=-1.25)
        assert model.get("seed") == -1.25
        model.apply_set("uservalue")
        assert model.get("seed") == -2.75
        np.testing.assert_array_equal(model.run()["X"], reference.run()["X"])
        with pytest.raises(ValueError, match="SEED"):
            model.estimate_ensemble(3, seed=17)


@pytest.mark.parametrize(("trials", "seed"), [(2.5, 17), (2**32+3, 17), (1, 17), (7, -1), (7, True), (7, 1.2)])
def test_bad_request_keeps_existing_inputs(trials, seed):
    with xs.Model.from_text(WIENER) as model:
        with pytest.raises(ValueError):
            model.estimate_ensemble(trials, seed=seed, x=2)
        assert model.get("x") == 0


@pytest.mark.parametrize("initial", [1000, 100000, 1e20])
def test_constant_has_zero_sample_variance_even_when_legacy_cancels_or_overflows(initial):
    source = f"x'=0\ninit x={initial}\n@ total=.25,dt=.125,bound=1e30\ndone\n"
    with xs.Model.from_text(source) as model:
        with pytest.warns(RuntimeWarning, match="Raw XPPAUT moments retained"):
            legacy = model.ensemble(30)
        raw = legacy.variance["X"]
        assert legacy.diagnostics and not np.all(raw == 0)
        if initial == 100000:
            assert raw[0] > 0 and "cancellation" in legacy.diagnostics[0]
        else:
            assert raw[0] < 0 or not np.isfinite(raw[0])
            assert np.isnan(legacy.std["X"]).all()
        estimate = model.estimate_ensemble(30, seed=17)
        np.testing.assert_array_equal(estimate.mean["X"], np.float32(initial))
        np.testing.assert_array_equal(estimate.sample_variance["X"], 0)
        np.testing.assert_array_equal(estimate.standard_error["X"], 0)
        assert estimate.trials == estimate.requested_trials == 30


def test_online_estimates_equal_independent_two_pass_statistics_and_repeat_by_seed():
    with xs.Model.from_text(WIENER) as model:
        rows = [model.run(seed=91)["X"]]
        rows.extend(model.run()["X"] for _ in range(100))
        expected = np.asarray(rows)
        for seed in [91, 91]:
            result = model.estimate_ensemble(101, seed=seed)
            np.testing.assert_allclose(result.mean["X"], np.mean(expected, axis=0), rtol=0, atol=1e-14)
            np.testing.assert_allclose(result.sample_variance["X"], np.var(expected, axis=0, ddof=1),
                                       rtol=0, atol=1e-14)
            np.testing.assert_allclose(result.standard_error["X"], expected.std(axis=0, ddof=1)/np.sqrt(101),
                                       rtol=0, atol=1e-14)
            np.testing.assert_array_equal(model.last_run()["X"], expected[-1])
            assert result.seed == seed and result.complete
            assert result.last_diagnostics["status"] == "completed"


def test_failed_trial_after_a_long_prefix_reports_only_prior_complete_draws():
    # An ordinary map produces the same stream, one uniform per iteration.
    with xs.Model.from_text(UNIFORM) as reference, xs.Model.from_text(UNIFORM) as model:
        draws = reference.run(total=200, seed=17)["X"][1:]
        rejected = int(np.flatnonzero(draws > .99)[0])
        assert rejected == 75
        with pytest.raises(xs.EnsembleError, match="trial 76 of 200") as captured:
            model.estimate_ensemble(200, seed=17, bound=.99)
        exc = captured.value
        assert exc.kind == "bound" and exc.trial == 76 and exc.seed == 17
        assert exc.partial.trials == rejected and not exc.partial.complete
        assert exc.partial.requested_trials == 200 and exc.partial.options["BOUND"] == .99
        assert exc.diagnostics["status"] == "bound"
        np.testing.assert_array_equal(exc.trajectory["X"], [0])
        np.testing.assert_allclose(exc.partial.mean["X"][-1], draws[:rejected].mean(), atol=1e-15, rtol=0)
        np.testing.assert_allclose(exc.partial.sample_variance["X"][-1], draws[:rejected].var(ddof=1),
                                   atol=1e-15, rtol=0)
        np.testing.assert_array_equal(exc.partial.to_table()["trials"], rejected)
        with pytest.raises(xs.EngineError, match="accumulated 75 of 200"):
            model.ensemble(200, seed=17)
        recovered = model.estimate_ensemble(200, seed=17, bound=1)
        assert recovered.complete and recovered.mean["X"][-1] == pytest.approx(draws.mean())


def test_delay_history_reinitialization_does_not_clear_a_rejected_preset():
    source = ("par a=.2\nx'=delay(x,.5)*a\ninit x=1\nset bad {seed=-1}\n"
              "@ total=2,dt=.1,delay=1\ndone\n")
    with xs.Model.from_text(source) as model:
        with pytest.raises(xs.EngineError, match="SEED must be an integer"):
            model.apply_set("bad")
        assert model.run().diagnostics["status"] == "completed"


def test_seed_hidden_by_an_unlisted_auxiliary_is_rejected():
    with xs.Model.from_text("aux seed=4\nonly x\n" + WIENER) as model:
        assert model.columns == ["X"]
        with pytest.raises(xs.EngineError, match="auxiliary column named SEED"):
            model.estimate_ensemble(3, seed=17)


def test_single_accepted_trial_has_no_variance_or_standard_error():
    with xs.Model.from_text(UNIFORM) as model, pytest.raises(xs.EnsembleError) as captured:
        model.estimate_ensemble(4, seed=17, bound=.9)
    partial = captured.value.partial
    assert partial.trials == 1 and partial.sample_variance is None and partial.standard_error is None
    assert partial.to_table().columns == ["T", "trials", "requested", "X_mean"]


def test_failed_native_request_never_exposes_a_stale_ensemble():
    with xs.Model.from_text(UNIFORM) as model:
        assert model.ensemble(5, seed=17).trials == 5
        with pytest.raises(xs.EngineError):
            model.ensemble(1)
        with pytest.raises(xs.EngineError, match="no ensemble yet"):
            model._engine.call("xppe_ensemble_column", 1, 0, (ctypes.c_double * 2)(), 2)


def test_event_parameters_are_reset_between_trials_and_on_failure():
    source = ("par a=2,r=1\nx'=r\nglobal 1 t-.05 {r=r+1}\n"
              "@ total=.2,dt=.1,meth=euler\ndone\n")
    with xs.Model.from_text(source) as model:
        with pytest.warns(RuntimeWarning, match="changed from"):
            model.ensemble(4)
        assert model.get("r") == 5  # XPPAUT range behaviour is retained.
        good = model.estimate_ensemble(4, seed=27, r=1)
        np.testing.assert_allclose(good.mean["X"], [0, .15, .35], atol=1e-7)
        np.testing.assert_array_equal(good.sample_variance["X"], 0)
        assert model.get("r") == 1 and good.parameters["r"] == 1
        with pytest.raises(xs.EnsembleError) as captured:
            model.estimate_ensemble(4, seed=27, bound=.2)
        assert captured.value.partial is None and model.get("r") == 1


def test_legacy_event_moments_keep_the_number_of_runs_and_expose_the_early_stop():
    source = "x'=1\nglobal 1 x-.5 {arret=1}\n@ total=2,dt=.1\ndone"
    with xs.Model.from_text(source) as model, pytest.warns(RuntimeWarning, match="stopped at event"):
        result = model.ensemble(5)
    assert result.trials == 5 and result.t[-1] == pytest.approx(.5)
    assert any("stopped at event 1" in note for note in result.diagnostics)


def test_native_unequal_time_grids_preserve_the_actual_number_of_accumulated_runs():
    source = ("x'=1+.1*w\nwiener w\n"
              "@ total=2,dt=.1,meth=euler,poivar=x,poimap=section,poipln=.5\ndone")
    with xs.Model.from_text(source) as model:
        with pytest.raises(xs.EngineError, match="accumulated 1 of 5.*different output time grids"):
            model.ensemble(5, seed=17)


@pytest.mark.parametrize(("source", "message"), [
    ("x'=1\n@ total=1e-18,dt=1e-17\ndone", "solver stopped"),
    ("x'=1\n@ total=1,dt=.1,t0=1e8\ndone", "repeated"),
    ("x'=1\n@ total=2,dt=.1,poivar=x,poimap=section,poipln=.5\ndone", "Poincaré"),
    ("x'=1\nglobal 1 x-.5 {arret=1}\n@ total=2,dt=.1\ndone", "event"),
    ("x'=1\n@ total=.25,dt=.1\ndone", "solver stopped"),
    ("x'=1\n@ total=.3,dt=.1,nout=2\ndone", "solver stopped"),
    ("x'=1\naux large=1e39\n@ total=.2,dt=.1,bound=1e50\ndone", "nonfinite"),
])
def test_invalid_or_off_horizon_trials_are_never_counted(source, message):
    with xs.Model.from_text(source) as model, pytest.raises(xs.EnsembleError, match=message) as captured:
        model.estimate_ensemble(4, seed=17)
    assert captured.value.partial is None and captured.value.trial == 1


def test_ornstein_uhlenbeck_mean_and_variance_against_exact_euler_moments():
    # x'= -x + sigma*dW/dt. Euler is an AR(1) recursion with rho=1-dt.
    # Check finite-step moments at each resolution separately from the
    # continuum limit. Standard errors measure sampling, not discretization.
    source = "x'=-x+.25*w\nwiener w\ninit x=2\n@ meth=euler,total=1\ndone\n"
    trials = 2048
    errors = []
    with xs.Model.from_text(source) as model:
        for dt in [.25, .125, .0625]:
            result = model.estimate_ensemble(trials, seed=17, dt=dt)
            n, rho = int(1/dt), 1-dt
            mean = 2*rho**n
            variance = .25**2 * dt * (1-rho**(2*n))/(1-rho**2)
            observed = result.mean["X"][-1]
            assert abs(observed - mean) < 5*np.sqrt(variance/trials)
            assert abs(result.sample_variance["X"][-1] - variance) < 5*variance*np.sqrt(2/(trials-1))
            errors.append(abs(observed - 2*np.exp(-1)))
    assert errors[2] < errors[1] < errors[0]

use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model, Termination};

fn experiment(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}

#[test]
fn explicit_methods_match_their_stability_polynomials() {
    let run = experiment("x'=-2*x\ninit x=1\ndone");
    let mut s = run.model().settings();
    s.dt = 0.125;
    for (method, stages, factor) in [
        (Method::Euler, 1, 0.75),
        (Method::ModifiedEuler, 2, 0.78125),
        (Method::Rk4, 4, 0.77880859375),
    ] {
        s.method = method;
        let r = run.run_steps(s, 8, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.termination, Termination::Completed);
        let mut y = 1.0;
        for value in r.trajectory.values {
            assert!((value - y).abs() < 2e-15);
            y *= factor;
        }
        assert_eq!(r.trajectory.rhs_evaluations, 8 * stages);
    }
}

#[test]
fn sampling_distinguishes_requested_endpoint_solver_time_and_last_sample() {
    let run =
        experiment("x'=1\naux q=2*x\n@ meth=euler,dt=-.25,t0=2,total=1.25,nout=2,trans=.75\ndone");
    let s = run.model().settings();
    let r = run.run(s, &AtomicBool::new(false)).unwrap();
    // Five requested internal steps round up to three complete output groups.
    assert_eq!(r.requested_end, 0.75);
    assert_eq!(r.solver_time, 0.5);
    assert_eq!(r.trajectory.times, [2.0, 1.5, 1.0]);
    assert_eq!(r.trajectory.values, [0.0, -0.5, -1.0]);
    assert_eq!(r.trajectory.auxiliary_values, [0.0, -1.0, -2.0]);
    let exact = run.run_steps(s, 5, &AtomicBool::new(false)).unwrap();
    assert_eq!(exact.solver_time, 0.75);
    assert_eq!(exact.trajectory.times, [2.0, 1.5, 1.0]);
}

#[test]
fn partial_bounds_storage_cancellation_and_retry_keep_valid_rows() {
    let mut run =
        experiment("par speed=1\nx'=speed\naux q=2*x\n@ meth=euler,dt=.25,total=2,bound=1\ndone");
    let mut s = run.model().settings();
    let r = run.run(s, &AtomicBool::new(false)).unwrap();
    assert_eq!(r.termination, Termination::Bound);
    assert_eq!(r.solver_time, 0.75);
    assert_eq!(r.trajectory.times, [0., 0.25, 0.5]);
    assert_eq!(r.trajectory.auxiliary_values, [0., 0.5, 1.]);
    run.set_parameter("speed", 0.0).unwrap();
    s.maxstor = 2;
    let r = run.run(s, &AtomicBool::new(false)).unwrap();
    assert_eq!(r.termination, Termination::StorageLimit);
    assert_eq!(r.trajectory.times, [0., 0.25]);
    let r = run.run(s, &AtomicBool::new(true)).unwrap();
    assert_eq!(r.termination, Termination::Cancelled);
    assert!(r.trajectory.times.is_empty());
    assert_eq!(
        run.run(run.model().settings(), &AtomicBool::new(false))
            .unwrap()
            .termination,
        Termination::Completed
    );
}

#[test]
fn adaptive_refinement_dense_output_and_signed_endpoints() {
    use xpplab_core::AdaptiveOptions;
    let run = experiment("x'=-2*x\ninit x=1\naux q=x+t\n@ dt=.07,total=1\ndone");
    let s = run.model().settings();
    let mut previous = f64::INFINITY;
    for tol in [1e-3, 1e-5, 1e-7] {
        let c = AdaptiveOptions {
            atol: tol / 10.,
            rtol: tol,
            first_step: 1.,
            ..Default::default()
        };
        let r = run.adaptive(s, c, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.outcome.termination, Termination::Completed);
        assert!(r.rejected > 0);
        assert_eq!(r.outcome.solver_time, 1.0);
        let tr = r.outcome.trajectory;
        assert_eq!(tr.times.len(), 16);
        assert_eq!(tr.times.last(), Some(&1.0));
        assert_eq!(tr.rhs_evaluations, 4 * (r.accepted + r.rejected));
        let e = tr
            .times
            .iter()
            .zip(&tr.values)
            .map(|(&t, &x)| (x - (-2. * t).exp()).abs())
            .fold(0., f64::max);
        assert!(
            e < previous * 0.1 && e < tol * 5.0,
            "tol={tol}, error={e}, previous={previous}"
        );
        for ((&t, &x), &q) in tr.times.iter().zip(&tr.values).zip(&tr.auxiliary_values) {
            assert_eq!(q, x + t);
        }
        previous = e;
    }
    let run = experiment("x'=3*t^2-2*t+1\nx(0)=6\n@ t0=2,dt=-.07,total=1\ndone");
    let r = run
        .adaptive(
            run.model().settings(),
            AdaptiveOptions::default(),
            &AtomicBool::new(false),
        )
        .unwrap();
    assert_eq!(r.outcome.solver_time, 1.0);
    for (&t, &v) in r
        .outcome
        .trajectory
        .times
        .iter()
        .zip(&r.outcome.trajectory.values)
    {
        assert!((v - (t.powi(3) - t * t + t)).abs() < 1e-11);
    }
}

#[test]
fn adaptive_failed_tolerance_leaves_initial_observation_and_is_reusable() {
    use xpplab_core::AdaptiveOptions;
    let run = experiment("x'=x\ninit x=1\n@ total=1\ndone");
    let c = AdaptiveOptions {
        first_step: 1.,
        min_step: 1.,
        max_step: 1.,
        atol: 1e-14,
        rtol: 1e-14,
        ..Default::default()
    };
    let failed = run
        .adaptive(run.model().settings(), c, &AtomicBool::new(false))
        .unwrap();
    assert_eq!(failed.outcome.termination, Termination::NumericalFailure);
    assert_eq!(failed.outcome.trajectory.values, [1.0]);
    assert_eq!(failed.rejected, 1);
    let ok = run
        .adaptive(
            run.model().settings(),
            AdaptiveOptions::default(),
            &AtomicBool::new(false),
        )
        .unwrap();
    assert_eq!(ok.outcome.termination, Termination::Completed);
}

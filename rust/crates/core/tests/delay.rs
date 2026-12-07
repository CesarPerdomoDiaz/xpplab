use std::sync::atomic::AtomicBool;
use xpplab_core::{delay::ConstantDelay, Settings, Termination};

#[test]
fn exponential_history_converges_over_three_delay_intervals() {
    let model = ConstantDelay {
        lag: 1.,
        initial: &[1.],
        history: &|t, y| y[0] = t.exp(),
        rhs: &|_, _, d, r| r[0] = std::f64::consts::E * d[0],
    };
    let mut previous = f64::INFINITY;
    for dt in [0.2, 0.1, 0.05] {
        let s = Settings {
            dt,
            total: 3.,
            ..Default::default()
        };
        let r = model.rk4_stage_history(s, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.termination, Termination::Completed, "{:?}", r.message);
        let err = r
            .trajectory
            .times
            .iter()
            .zip(&r.trajectory.values)
            .map(|(&t, x)| (x / t.exp() - 1.).abs())
            .fold(0., f64::max);
        assert!(
            err < previous / 10. && err < 3e-6 * (dt / 0.2).powi(4),
            "{dt}: {err}"
        );
        eprintln!("delay dt={dt} exponential maximum relative error {err:.10e}");
        previous = err;
        assert_eq!(r.trajectory.rhs_evaluations, 4 * r.trajectory.steps + 1);
    }
}

#[test]
fn off_grid_lag_and_absolute_history_match_manufactured_polynomials() {
    // At every stage, two history components and the current time must align.
    let lag = 0.175;
    let history = |t: f64, y: &mut [f64]| {
        y[0] = (t + 2.).powi(3);
        y[1] = (t + 1.).powi(2);
    };
    let rhs = |t: f64, _: &[f64], d: &[f64], r: &mut [f64]| {
        r[0] = d[1] - (t + 1. - lag).powi(2) + 3. * (t + 2.).powi(2);
        r[1] = d[0] - (t + 2. - lag).powi(3) + 2. * (t + 1.);
    };
    let model = ConstantDelay {
        lag,
        initial: &[27., 4.],
        history: &history,
        rhs: &rhs,
    };
    let s = Settings {
        t0: 1.,
        dt: 0.1,
        total: 1.04,
        ..Default::default()
    };
    let run = model.rk4_stage_history(s, &AtomicBool::new(false)).unwrap();
    assert_eq!(run.termination, Termination::Completed);
    assert_eq!(run.solver_time, 2.04);
    for (&t, v) in run
        .trajectory
        .times
        .iter()
        .zip(run.trajectory.values.chunks_exact(2))
    {
        assert!((v[0] - (t + 2.).powi(3)).abs() < 5e-14);
        assert!((v[1] - (t + 1.).powi(2)).abs() < 5e-14);
    }
}

#[test]
fn unresolved_lag_failure_and_cancellation_keep_owned_prefixes() {
    let model = ConstantDelay {
        lag: 0.2,
        initial: &[1.],
        history: &|_, y| y[0] = 1.,
        rhs: &|t, _, _, d| {
            if t < 0.35 {
                d[0] = 1.;
            }
        },
    };
    let s = Settings {
        dt: 0.1,
        total: 1.,
        ..Default::default()
    };
    let r = model.rk4_stage_history(s, &AtomicBool::new(false)).unwrap();
    assert_eq!(r.termination, Termination::NumericalFailure);
    assert_eq!(r.trajectory.times.len(), 4);
    assert!(r.solver_time < 0.35);
    assert!(model
        .rk4_stage_history(Settings { dt: 0.3, ..s }, &AtomicBool::new(false))
        .is_err());
    let cancelled = model.rk4_stage_history(s, &AtomicBool::new(true)).unwrap();
    assert_eq!(cancelled.termination, Termination::Cancelled);
    assert!(cancelled.trajectory.times.is_empty());
    assert_eq!(r.trajectory.values.len(), 4);
}

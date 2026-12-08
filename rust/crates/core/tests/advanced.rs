use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::{dual, schur},
    AdaptiveOptions, Experiment, Model, Termination,
};

fn model(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn forward_derivatives_include_fixed_and_function_chains() {
    let exp=model("par a=2\nf(p,q)=exp(p)*sin(q)\nh=x*y\nx'=f(h,y)-x^3\ny'=log(x)+sqrt(y)+tanh(x)\ninit x=2,y=1\ndone\n");
    let j = dual::jacobian(&exp, 0., exp.initial_values()).unwrap();
    let e = 2f64.exp();
    let s = 1f64.sin();
    let exact = [
        [e * s - 12., e * (2. * s + 1f64.cos())],
        [0.5 + 1. - 2f64.tanh().powi(2), 0.5],
    ];
    for (row, want) in j.iter().zip(exact) {
        for (v, w) in row.iter().zip(want) {
            assert!((v - w).abs() < 2e-14);
        }
    }
    for rhs in ["abs(x)", "if(x>0)then(x)else(0)", "sqrt(x)", "1/x"] {
        let exp = model(&format!("x'={rhs}\ndone\n"));
        assert!(dual::jacobian(&exp, 0., &[0.]).is_err(), "{rhs}");
    }
}
#[test]
fn dormand_prince_handles_signed_dense_observations_and_failed_work() {
    let exp = model("x'=x\ninit x=1\ndone\n");
    let ctl = AdaptiveOptions {
        atol: 1e-12,
        rtol: 1e-10,
        first_step: 1.,
        ..Default::default()
    };
    for dt in [-0.031, 0.031] {
        let settings = xpplab_core::Settings {
            dt,
            total: 1.75,
            ..exp.model().settings()
        };
        let result = exp.dopri5(settings, ctl, &AtomicBool::new(false)).unwrap();
        assert_eq!(result.outcome.termination, Termination::Completed);
        assert!(result.rejected > 0);
        let tr = result.outcome.trajectory;
        assert_eq!(
            tr.rhs_evaluations,
            1 + 6 * (result.accepted + result.rejected)
        );
        for (t, x) in tr.times.iter().zip(tr.values) {
            assert!((x - t.exp()).abs() < 2e-9);
        }
        let limited = exp
            .dopri5(
                settings,
                AdaptiveOptions {
                    max_attempts: 1,
                    ..ctl
                },
                &AtomicBool::new(false),
            )
            .unwrap();
        assert_eq!(limited.outcome.termination, Termination::NumericalFailure);
        assert_eq!(
            exp.dopri5(settings, ctl, &AtomicBool::new(true))
                .unwrap()
                .outcome
                .termination,
            Termination::Cancelled
        );
    }
}
#[test]
fn repeated_modes_and_malformed_matrices_are_explicit() {
    let modes = schur::modes(&[vec![1., 1., 0.], vec![0., 1., 0.], vec![0., 0., -2.]]).unwrap();
    assert_eq!(modes.iter().filter(|m| m.vector.is_none()).count(), 2);
    assert!(schur::modes(&[vec![1., 2.]]).is_err());
    assert!(schur::modes(&[vec![f64::NAN]]).is_err());
}
#[test]
fn large_finite_slopes_have_representable_dopri_increments() {
    let exp = model("x'=1e308\ndone\n");
    let settings = xpplab_core::Settings {
        dt: 0.0001,
        total: 0.001,
        bound: 1e307,
        ..exp.model().settings()
    };
    let run = exp
        .dopri5(
            settings,
            AdaptiveOptions::default(),
            &AtomicBool::new(false),
        )
        .unwrap();
    assert_eq!(run.outcome.termination, Termination::Completed);
    for (t, x) in run
        .outcome
        .trajectory
        .times
        .iter()
        .zip(run.outcome.trajectory.values)
    {
        assert!((x / 1e305 - t * 1000.).abs() < 1e-14);
    }
}

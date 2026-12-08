use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis::bvp::{self, Options, Status},
    Experiment, Model,
};

fn settings() -> Options {
    Options {
        start: 0.,
        end: 1.,
        steps: 64,
        tolerance: 1e-10,
        iterations: 12,
    }
}
fn experiment(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn cable_and_robin_flux_have_analytical_solutions() {
    let mut exp = experiment(include_str!("../../../../engine/xppaut/ode/cable.ode"));
    let token = AtomicBool::new(false);
    for (a, b, slope) in [(1., 0., -1. / 1f64.tanh()), (0., 1., -1f64.tanh())] {
        exp.set_parameter("a", a).unwrap();
        exp.set_parameter("b", b).unwrap();
        let r = bvp::solve(&exp, settings(), &token).unwrap();
        assert_eq!(r.status, Status::Converged);
        assert_eq!(exp.initial_values(), [1., 0.]);
        assert!(r.residual.unwrap().into_iter().all(|v| v.abs() < 1e-10));
        for (t, row) in r.times.iter().zip(r.states) {
            assert!((row[0] - (t.cosh() + slope * t.sinh())).abs() < 3e-9);
            assert!((row[1] - (t.sinh() + slope * t.cosh())).abs() < 3e-9);
        }
    }
}

#[test]
fn fixed_and_primed_bindings_in_both_time_directions() {
    let e = experiment("x'=1\nleft=x-t\nb left+2*(x'-t')\ndone");
    for (start, end) in [(1., 4.), (4., 1.)] {
        let r = bvp::solve(
            &e,
            Options {
                start,
                end,
                ..settings()
            },
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(r.status, Status::Converged);
        assert!((r.states[0][0] - start).abs() < 1e-10);
        assert!((r.states.last().unwrap()[0] - end).abs() < 1e-10);
    }
    for src in [
        "x'=v'\ndone",
        "x'=0\nb missing'\ndone",
        "x'=0\ny'=1\nb x'\ndone",
    ] {
        assert!(Model::parse(src).is_err());
    }
}

#[test]
fn singular_cancelled_and_bound_stopped_shots_preserve_valid_prefixes() {
    let token = AtomicBool::new(false);
    let nonunique = experiment("x'=0\nb 1\ndone");
    let r = bvp::solve(&nonunique, settings(), &token).unwrap();
    assert_eq!(r.status, Status::Singular);
    assert_eq!(r.times.len(), 65);
    assert_eq!(r.residual, Some(vec![1.]));
    let bounded = experiment("x'=1\nb x'-1\n@ bound=.5\ndone");
    let r = bvp::solve(&bounded, settings(), &token).unwrap();
    assert_eq!(r.status, Status::Bound);
    assert_eq!(r.times.last(), Some(&0.5));
    assert!(r.residual.is_none());
    let stopped = bvp::solve(&bounded, settings(), &AtomicBool::new(true)).unwrap();
    assert_eq!(stopped.status, Status::Cancelled);
    assert!(stopped.times.is_empty());
}

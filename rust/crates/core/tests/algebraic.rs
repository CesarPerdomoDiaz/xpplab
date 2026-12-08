use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Dynamics, Experiment, Method, Model, Termination};

fn experiment(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}

#[test]
fn consistent_initialization_and_historical_observation() {
    let source="par p=3\nx'=z\nfn(v)=v*v\nh=fn(z)\n0=h-p-x\nsolv z=1\naux alg=z\n@ newt_tol=1e-8,jac_eps=.01,newt_iter=12\ndone";
    let mut e = experiment(source);
    assert_eq!(e.model().dynamics(), Dynamics::Algebraic);
    assert_eq!(e.model().algebraic_variables(), ["z"]);
    let (source, effective) = e.model().algebraic_controls().unwrap();
    assert_eq!(
        (source.tolerance, source.increment, source.iterations),
        (1e-8, 0.01, 12)
    );
    assert_eq!(
        (
            effective.tolerance,
            effective.increment,
            effective.iterations
        ),
        (0.001, 0.001, 100)
    );
    e.set_parameter("p", 4.).unwrap();
    let (root, residual) = e.consistent_algebraic(0., &[0.]).unwrap();
    assert!((root[0] - 2.).abs() < 0.00025 && residual[0].abs() < 0.001);
    assert_eq!(e.auxiliaries_at(0., &[0.]).unwrap(), root);
    let r = e
        .run_steps(e.model().settings(), 1, &AtomicBool::new(false))
        .unwrap();
    assert_eq!(r.termination, Termination::Completed);
    assert_eq!(r.trajectory.auxiliary_values[0], 1.);
    assert!((r.trajectory.values[1] - (2. * 0.05 + 0.05f64.powi(2) / 4.)).abs() < 2e-5);
    assert_eq!(
        e.run_steps(e.model().settings(), 1, &AtomicBool::new(true))
            .unwrap()
            .termination,
        Termination::Cancelled
    );
    let mut settings = e.model().settings();
    settings.method = Method::Euler;
    assert!(e.run_steps(settings, 1, &AtomicBool::new(false)).is_err());
    assert!(e.rhs(0., &[0.]).is_err());
    assert!(e.consistent_algebraic(0., &[]).is_err());
}

#[test]
fn rank_loss_after_a_valid_prefix_and_no_change_checks() {
    let e = experiment("x'=1\n0=(1-x)*z\nsolv z\naux out=z\n@ dt=.25\ndone");
    let r = e
        .run_steps(e.model().settings(), 8, &AtomicBool::new(false))
        .unwrap();
    assert_eq!(r.termination, Termination::NumericalFailure);
    assert!(r
        .message
        .unwrap()
        .contains("singular algebraic constraint Jacobian"));
    assert_eq!(r.trajectory.times, [0., 0.25, 0.5, 0.75]);
    assert!(e.consistent_algebraic(1., &[1.]).is_err());
    let stagnant = experiment("x'=z\n0=1e6*z^2-2\nsolv z=.001\ndone");
    let err = stagnant.consistent_algebraic(0., &[0.]).unwrap_err();
    assert!(err
        .to_string()
        .contains("stagnated above residual tolerance"));
    for eq in ["0=z^2", "0=z^3", "0=3", "0=z-1000"] {
        let e = experiment(&format!("x'=z\n{eq}\nsolv z\ndone"));
        assert!(e.consistent_algebraic(0., &[0.]).is_err(), "{eq}");
    }
}

#[test]
fn coupled_pivot_and_family_limits() {
    let e = experiment("x'=z+w\n0=w-2*x\n0=z+w+1\nsolv z\nsolve w=1\ndone");
    let (v, r) = e.consistent_algebraic(3., &[2.]).unwrap();
    assert!(
        (v[0] + 5.).abs() < 1e-8 && (v[1] - 4.).abs() < 1e-8 && r.iter().all(|v| v.abs() < 1e-8)
    );
    for raw in [
        "0=x+z",
        "solv z",
        "solv z\n0=abs(z)",
        "solv z\n0=delay(x,1)+z",
        "solv z\n0=z\n@ meth=qualrk",
        "solv z\n0=z\nbndry x",
        "solv z\n0=z\nsolv y\n0=y\nsolv u\n0=u",
        "solv z=w\n0=z",
        "solv z\n0=z\n@ newt_iter=101",
        "solv z\n0=z\n@ newt_tol=-1",
        "@ jac_eps=.1",
    ] {
        assert!(
            Model::parse(&format!("x'=x\n{raw}\ndone")).is_err(),
            "{raw}"
        );
    }
}

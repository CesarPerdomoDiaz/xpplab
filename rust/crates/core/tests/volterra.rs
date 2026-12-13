use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model, Termination};

fn experiment(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}
#[test]
fn linear_second_kind_implicit_endpoint_and_stored_initial() {
    let e = experiment("u(t)=1+int{u}\nu(0)=3\n@ dt=.125,total=1\ndone");
    let r = e
        .run(e.model().settings(), &AtomicBool::new(false))
        .unwrap();
    assert_eq!(r.termination, Termination::Completed);
    assert_eq!(r.trajectory.values[0], 3.);
    for (i, u) in r.trajectory.values.iter().enumerate().skip(1) {
        let expected = (1.0625f64 / 0.9375).powi(i as i32);
        assert!((u - expected).abs() < 2e-14);
    }
}
#[test]
fn lag_grid_and_parameters_keep_the_load_time_snapshot() {
    let mut e = experiment("par c=1\nu(t)=1+int{c+t#u}\n@ dt=.2,total=.4\ndone");
    let mut s = e.model().settings();
    s.dt = 0.1;
    e.set_parameter("c", 2.).unwrap();
    let r = e.run_steps(s, 1, &AtomicBool::new(false)).unwrap();
    assert_eq!(e.model().volterra_lag_dt(), Some(0.2));
    assert_eq!(r.trajectory.values[1], (1. + 0.05 * 1.2) / 0.95);
}
#[test]
fn singular_history_bounds_overrides_and_unsupported_kernels() {
    let e = experiment("u(t)=1+int{2*u}\n@ dt=1,total=2\ndone");
    let o = e.model().settings();
    let r = e.run(o, &AtomicBool::new(false)).unwrap();
    assert_eq!(r.termination, Termination::NumericalFailure);
    assert!(r.message.unwrap().contains("singular"));
    assert_eq!(r.trajectory.times, [0.]);
    assert!(e.run_steps(o, 4000, &AtomicBool::new(false)).is_err());
    assert!(e
        .run(
            xpplab_core::Settings {
                method: Method::Rk4,
                ..o
            },
            &AtomicBool::new(false)
        )
        .is_err());
    assert!(e.rhs(0., &[1.]).is_err());
    for raw in [
        "u(t)=int[.5]{u}",
        "u(t)=1+int{u*u}",
        "u(t)=1+int{1+t*u}",
        "u(t)=1+int{u}\nx'=1",
        "u(t)=1+int{t#u}\n@ t0=3",
        "u(t)=1+int{u'#u}",
        "u(t)=u+int{u}",
    ] {
        assert!(Model::parse(&format!("{raw}\ndone")).is_err(), "{raw}");
    }
}

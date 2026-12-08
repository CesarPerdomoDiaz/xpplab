use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model, Termination};

fn experiment(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn weighted_controller_converges_and_normalizes_output_in_both_directions() {
    for alias in ["q", "qualrk", "qualrk4"] {
        let run = experiment(&format!(
            "x'=-2*x+sin(t)\ninit x=1\n@ meth={alias},dt=0.25,total=2,nout=3\ndone"
        ));
        let mut s = run.model().settings();
        assert_eq!(
            (s.method, s.nout, s.tol, s.dtmin),
            (Method::Qualrk, 1, 0.001, 1e-12)
        );
        for dt in [0.25, -0.25] {
            s.dt = dt;
            s.nout = 7;
            s.bound = 1e6;
            s.tol = 1e-3;
            let loose = run.run(s, &AtomicBool::new(false)).unwrap();
            s.tol = 1e-11;
            let tight = run.run(s, &AtomicBool::new(false)).unwrap();
            let exact = |t: f64| 1.2 * (-2. * t).exp() + (2. * t.sin() - t.cos()) / 5.;
            let t = dt * 8.;
            let diff = |r: &xpplab_core::RunOutcome| (r.trajectory.values[8] - exact(t)).abs();
            assert_eq!(tight.termination, Termination::Completed);
            assert_eq!(
                tight.trajectory.times,
                (0..=8).map(|i| dt * f64::from(i)).collect::<Vec<_>>()
            );
            assert!(diff(&tight) < 2e-8 && diff(&tight) < diff(&loose));
            assert!(
                tight.trajectory.steps > loose.trajectory.steps
                    && tight.trajectory.rhs_evaluations > loose.trajectory.rhs_evaluations
            );
        }
    }
}

#[test]
fn dtmin_bound_and_domain_failure_return_only_valid_grid_rows() {
    let m = experiment("x'=sqrt(0.51-t)\naux twice=2*x\n@ meth=q,dt=0.125,total=1,tol=1e-8\ndone");
    let mut s = m.model().settings();
    let cancelled = AtomicBool::new(false);
    let run = m.run(s, &cancelled).unwrap();
    assert_eq!(run.termination, Termination::NumericalFailure);
    assert_eq!(run.trajectory.times, [0., 0.125, 0.25, 0.375, 0.5]);
    assert_eq!(run.solver_time, 0.5);
    for ((&time, &x), &aux) in run
        .trajectory
        .times
        .iter()
        .zip(&run.trajectory.values)
        .zip(&run.trajectory.auxiliary_values)
    {
        assert!((x - 2. / 3. * (0.51_f64.powf(1.5) - (0.51 - time).powf(1.5))).abs() < 1e-7);
        assert_eq!(aux, 2. * x);
    }
    s.dtmin = 0.15;
    let small = m.run(s, &cancelled).unwrap();
    assert!(small.message.unwrap().contains("DTMIN"));
    assert_eq!(small.trajectory.times, [0.]);
    s.dtmin = 0.;
    s.bound = 0.1;
    let bound = m.run(s, &cancelled).unwrap();
    assert_eq!(bound.termination, Termination::Bound);
    assert_eq!(bound.trajectory.times, [0.]);
    let cancelled = m.run(s, &AtomicBool::new(true)).unwrap();
    assert_eq!(cancelled.termination, Termination::Cancelled);
    assert_eq!(cancelled.trajectory.rhs_evaluations, 0);
}

#[test]
fn controls_and_source_eligibility() {
    for source in [
        "x'=1\nglobal 1 x-1 {x=0}\n@ meth=q\ndone",
        "f(x)=heav(x)\nx'=f(x)\n@ meth=q\ndone",
        "x'=x\n@ meth=q,tol=0\ndone",
        "x'=x\n@ meth=q,dtmin=-1\ndone",
        "x'=x\n@ dtmin=0.1\ndone",
    ] {
        assert!(Model::parse(source).is_err(), "{source}");
    }
    let m = experiment("plot(x)=abs(x)\nx'=-x\n@ tol=1e-8,dtmin=1e-15\n@ meth=q\ndone");
    assert_eq!(m.model().settings().tol, 1e-8);
    let m = experiment("x'=x\n@ lt=-2,meth=q\ndone");
    assert_eq!(m.model().plot_options().get("lt").unwrap(), "-2");
    assert!(Model::parse("x'=x\n@ lt=-6,meth=q\ndone").is_err());
}

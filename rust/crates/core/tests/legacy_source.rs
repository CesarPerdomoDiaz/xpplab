use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model, Termination};

#[test]
fn interactive_sets_notes_and_output_aliases_preserve_numeric_state() {
    let source = include_str!("../../../../engine/xppaut/ode/lecar.ode");
    let model = Arc::new(Model::parse(source).unwrap());
    assert_eq!(model.interactive_sets().len(), 2);
    assert!(model
        .interactive_notes()
        .iter()
        .any(|line| line.contains("Calcium")));
    assert_eq!(model.auxiliaries(), ["cur", "ica", "ik", "rate"]);
    let mut study = Experiment::new(model);
    let params = study.parameter_values().to_vec();
    assert!(study
        .apply_set("vvst")
        .unwrap_err()
        .to_string()
        .contains("display commands"));
    assert_eq!(study.parameter_values(), params);
    study.apply_set("hopf").unwrap();
    assert_ne!(study.parameter_values(), params);
    for term in [
        "aux q=0\naux q=0",
        "g=x\naux g=x",
        "f(arg2)=arg2",
        "set s {unknown=2}",
    ] {
        assert!(Model::parse(&format!("x'=0\n{term}\ndone")).is_err());
    }
    assert_eq!(Method::parse("r"), Some(Method::Rk4));
    let m = Model::parse("f(arg1)=arg1^2\nx'=f(x)\naux P.E.=x\ndone").unwrap();
    assert_eq!(m.auxiliaries(), ["p.e."]);
}

#[test]
fn historical_events_reproduce_first_step_and_refuse_unqualified_guards() {
    let m = Arc::new(Model::parse("x'=1\nglobal 1 x-.5 {x=-1}\n@ dt=1,total=3\ndone").unwrap());
    let run = Experiment::new(m.clone())
        .source_hybrid_xppaut8(m.settings(), &AtomicBool::new(false))
        .unwrap();
    assert_eq!(run.hits.len(), 2);
    assert!((run.hits[0].time - 0.50000000005).abs() < 1e-14);
    let expected = [0., -0.5, 0.5, -1.00000036e-10];
    for (value, reference) in run.outcome.trajectory.values.iter().zip(expected) {
        assert_eq!(*value as f32, reference as f32);
    }
    for term in [
        "g=x\nf(z)=g+z\nglobal 1 f(0)-.5 {x=0}",
        "global 0 x-.5 {x=0}",
        "global 1 x-.5 {arret=1}",
    ] {
        let m = Arc::new(Model::parse(&format!("x'=1\n{term}\ndone")).unwrap());
        assert!(Experiment::new(m.clone())
            .source_hybrid_xppaut8(m.settings(), &AtomicBool::new(false))
            .is_err());
    }
}

#[test]
fn historical_time_failure_preserves_the_last_committed_time() {
    let model = Arc::new(
        Model::parse("x'=if(x>100)then(exp(x))else(1)\nglobal 1 x-.5 {x=1000}\ndone").unwrap(),
    );
    let study = Experiment::new(model.clone());
    let cancel = AtomicBool::new(false);
    let mut s = model.settings();
    s.dt = 1.;
    s.total = 1.;
    let run = study.source_hybrid_xppaut8(s, &cancel).unwrap();
    assert_eq!(run.outcome.termination, Termination::NumericalFailure);
    assert_eq!(run.hits.len(), 1);
    assert_eq!(run.outcome.solver_time, run.hits[0].time);
    assert_eq!(run.outcome.trajectory.times, [0.]);

    s.t0 = 1e16;
    s.dt = 0.25;
    s.total = 4.;
    let run = study.source_hybrid_xppaut8(s, &cancel).unwrap();
    assert_eq!(run.outcome.termination, Termination::NumericalFailure);
    assert_eq!(run.outcome.trajectory.times, [s.t0]);
    assert_eq!(run.outcome.trajectory.rhs_evaluations, 0);

    s.t0 = f64::MAX;
    s.total = f64::MAX;
    s.dt = f64::MAX;
    assert!(study.source_hybrid_xppaut8(s, &cancel).is_err());
}

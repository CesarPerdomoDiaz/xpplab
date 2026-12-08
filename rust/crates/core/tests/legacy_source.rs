use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Method, Model};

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
    // Fresh XPPAUT initializes previous guard values to zero, skipping the first bracket.
    assert!(run.hits.is_empty());
    assert_eq!(run.outcome.trajectory.values.last(), Some(&3.));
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

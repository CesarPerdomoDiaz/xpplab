use std::sync::Arc;
use xpplab_core::{Experiment, Model};

#[test]
fn parameter_dependent_tables_regenerate_atomically_per_experiment() {
    let model=Arc::new(Model::parse("par gain=4,unrelated=3\nf(z)=sqrt(gain)*z^2\ng(z)=f(z)\ntable tab % 3 0 2 g(t)\nx'=tab(t)\nset bad {x=42,gain=-1}\ndone").unwrap());
    let mut a = Experiment::new(model.clone());
    let b = Experiment::new(model);
    assert_eq!(a.rhs(1.5, &[0.]).unwrap(), [5.]);
    a.set_parameter("gain", 9.).unwrap();
    assert_eq!(a.rhs(1.5, &[0.]).unwrap(), [7.5]);
    a.set_parameter("unrelated", 100.).unwrap();
    assert_eq!(a.rhs(-1., &[0.]).unwrap(), [-3.]);
    assert!(a.apply_set("bad").is_err());
    assert_eq!(a.initial_values(), [0.]);
    assert_eq!(a.parameter_values(), [9., 100.]);
    assert!(a.set_parameter("gain", -4.).is_err());
    assert_eq!(a.rhs(3., &[0.]).unwrap(), [21.]);
    assert_eq!(b.rhs(3., &[0.]).unwrap(), [14.]);
}

#[test]
fn frozen_table_preserves_initial_samples_and_stateful_formulas_refuse() {
    let model = Arc::new(
        Model::parse("p k=2\ntable tab % 3 -1 1 k*t\nx'=k+tab(t)\n@ autoeval=0\ndone").unwrap(),
    );
    let mut a = Experiment::new(model);
    a.set_parameter("k", 7.).unwrap();
    assert_eq!(a.rhs(2., &[0.]).unwrap(), [11.]);
    for body in ["x", "ran(1)", "tab(z)", "delay(x,1)"] {
        let source = format!("f(z)={body}\ntable tab % 9 0 2 f(t)\nx'=tab(t)\ndone");
        assert!(Model::parse(&source).is_err());
    }
}

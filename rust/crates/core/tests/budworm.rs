//! Check both reversals of the positive equilibrium branch in physical coordinates.
use std::sync::Arc;
use xpplab_core::{analysis::branch::trace_branch, Experiment, Model};

#[test]
fn budworm_folds_match_the_analytical_curve() {
    let source = include_str!("../../../../examples/classics/budworm.ode");
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let branch = trace_branch(&mut exp, "r", 0.025, 150, 1e-11, true, None).unwrap();
    let folds: Vec<_> = branch.special.iter().filter(|s| s.kind == "fold").collect();
    assert_eq!(folds.len(), 2);
    assert_eq!(exp.parameter_values(), &[0.5, 10.]);
    let first = &branch.points[0].equilibrium;
    assert!((first.state[0] - (4. - 11_f64.sqrt())).abs() < 1e-9);
    assert_eq!(first.stability, "stable");
    for (i, event) in folds.iter().enumerate() {
        let u = event.point.equilibrium.state[0];
        let r = event.point.parameter;
        let expected = 2. * u.powi(3) / (1. + u * u).powi(2);
        let capacity = 2. * u.powi(3) / (u * u - 1.);
        println!("u={u:.12}, r={r:.12}, k={capacity:.12}");
        assert!((r - expected).abs() < 1e-7);
        assert!((capacity - 10.).abs() < 2e-5);
        assert!(if i == 0 { u > 1. && u < 2. } else { u > 4. });
        let sides = &branch.points[event.after_step..=event.after_step + 1];
        assert_eq!(sides[0].equilibrium.stability == "stable", i == 0);
        assert_eq!(sides[1].equilibrium.stability == "stable", i == 1);
    }
    assert!(folds[0].point.parameter > 0.5 && folds[1].point.parameter < 0.5);
}

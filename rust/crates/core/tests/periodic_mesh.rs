use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        collocation::collocate, multiple::shoot_multiple, shoot, ShootingOptions,
    },
    Experiment, Model,
};
const CANCEL: bool = false;
fn radial(a: f64) -> Experiment {
    let s = format!("par a={a}\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone");
    Experiment::new(Arc::new(Model::parse(&s).unwrap()))
}
fn nodes(m: usize) -> Vec<Vec<f64>> {
    (0..m)
        .map(|i| {
            let v = TAU * i as f64 / m as f64;
            vec![1.001 * v.cos(), 1.001 * v.sin()]
        })
        .collect()
}

#[test]
fn segmented_correction_resolves_an_unstable_cycle_lost_by_single_shooting() {
    let exp = radial(2.5);
    let token = AtomicBool::new(CANCEL);
    let opt = ShootingOptions {
        steps: 1024,
        ..Default::default()
    };
    assert!(shoot(&exp, exp.initial_values(), 6.24, opt, &token).is_err());
    let out = shoot_multiple(
        &exp,
        exp.initial_values(),
        6.24,
        opt,
        16,
        Some(&nodes(16)),
        &token,
    )
    .unwrap();
    assert_eq!(out.termination, "completed", "{:?}", out.message);
    assert!(out.residual.unwrap() < 1e-9);
    assert!((out.period - TAU).abs() < 2e-8);
    assert!(out.scaled_condition.unwrap() < 1000.);
    assert_eq!(out.segment_matrices.len(), 16);
    let tran = out.transverse.unwrap();
    assert!((tran.log_moduli[0].unwrap() - 5. * TAU).abs() < 1e-5);
    assert!((tran.planar_divergence.unwrap() - 5. * TAU).abs() < 1e-5);
    assert_eq!(out.orbit.unwrap().stability, "unstable");
}
#[test]
fn partial_mesh_retains_last_accepted_nodes_and_does_not_mutate_experiment() {
    let exp = radial(-0.2);
    let token = AtomicBool::new(false);
    let mut opt = ShootingOptions {
        steps: 256,
        max_iterations: 1,
        ..Default::default()
    };
    let out = shoot_multiple(
        &exp,
        exp.initial_values(),
        6.,
        opt,
        8,
        Some(&nodes(8)),
        &token,
    )
    .unwrap();
    assert_eq!(out.termination, "not_converged");
    assert_eq!(out.nodes.len(), 8);
    assert!(out.residual_history[1] < out.residual_history[0]);
    assert_eq!(out.step_factors.len(), 1);
    assert_eq!(exp.initial_values(), [1.001, 0.]);
    opt.max_iterations = 12;
    assert!(shoot_multiple(&exp, exp.initial_values(), 6., opt, 3, None, &token).is_err());
    assert!(shoot_multiple(
        &exp,
        exp.initial_values(),
        6.,
        opt,
        4,
        Some(&nodes(8)),
        &token
    )
    .is_err());
    assert!(shoot_multiple(
        &exp,
        exp.initial_values(),
        6.,
        opt,
        4,
        None,
        &AtomicBool::new(true)
    )
    .is_err());
}
#[test]
fn hermite_simpson_phase_period_and_off_node_defect_refine() {
    let exp = radial(-0.2);
    let token = AtomicBool::new(false);
    let opt = ShootingOptions {
        steps: 512,
        tolerance: 1e-11,
        ..Default::default()
    };
    let result = collocate(
        &exp,
        exp.initial_values(),
        6.2,
        opt,
        (8, 2),
        Some(&nodes(8)),
        &token,
    )
    .unwrap();
    assert_eq!(
        result.solution.termination, "completed",
        "{:?}",
        result.solution.message
    );
    let levels = result.refinement;
    assert_eq!(levels.len(), 3);
    for pair in levels.windows(2) {
        assert!((pair[0].period - TAU).abs() > 12. * (pair[1].period - TAU).abs());
        assert!(pair[0].max_between_node_defect > 6. * pair[1].max_between_node_defect);
    }
    assert!(result.integrated_defect.unwrap() < 1e-5);
    assert!((result.solution.period - TAU).abs() < 2e-5);
}

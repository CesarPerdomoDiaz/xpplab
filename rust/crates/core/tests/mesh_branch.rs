use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        mesh_branch::{continue_mesh, Method},
        BranchOptions, ShootingOptions,
    },
    Experiment, Model,
};
#[test]
fn both_nodal_families_follow_analytic_orbits_through_a_fold() {
    let source = "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ndone";
    for (method, segments) in [(Method::Multiple, 8), (Method::Collocation, 32)] {
        let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
        exp.set_initial("x", ((1. + 0.2f64.sqrt()) / 2.).sqrt())
            .unwrap();
        let options = BranchOptions {
            ds: -0.025,
            points: 17,
            shooting: ShootingOptions {
                steps: 256,
                tolerance: 1e-10,
                ..Default::default()
            },
        };
        let result = continue_mesh(
            &mut exp,
            "a",
            TAU,
            method,
            segments,
            options,
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(result.termination, "completed", "{:?}", result.message);
        assert_eq!(result.fold_brackets.len(), 1);
        for point in &result.points {
            let r2 = point.nodes[0][0].powi(2) + point.nodes[0][1].powi(2);
            assert!((r2 * r2 - r2 - point.parameter).abs() < 2e-5);
            assert!((point.period - TAU).abs() < 3e-5 && point.residual < 1e-10);
            assert_eq!(point.nodes.len(), segments);
        }
        let bracket = result.fold_brackets[0];
        assert!((result.points[bracket[0]].parameter + 0.25).abs() < 0.002);
        assert_eq!(exp.parameter_values()[0], -0.2);
    }
}

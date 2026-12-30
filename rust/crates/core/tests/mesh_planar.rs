//! Independent, opt-in transverse stability checks on corrected periodic meshes.
use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        mesh_branch::{continue_mesh, Branch, MeshChange, Method},
        BranchOptions, ShootingOptions,
    },
    Experiment, Model,
};

static GO: AtomicBool = AtomicBool::new(false);

fn trace(
    source: &str,
    parameter: &str,
    ds: f64,
    points: usize,
    method: Method,
    segments: usize,
) -> Branch {
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let settings = BranchOptions {
        ds,
        points,
        shooting: ShootingOptions {
            steps: 256,
            tolerance: 1e-11,
            ..Default::default()
        },
    };
    let b = continue_mesh(&mut exp, parameter, TAU, method, segments, settings, &GO).unwrap();
    assert_eq!(b.termination, "completed", "{:?}", b.message);
    b
}

fn radial(k: f64) -> Branch {
    let source =
        format!("par w=1,k={k}\ng=k*(1-x*x-y*y)\nx'=g*x-w*y\ny'=w*x+g*y\ninit x=1,y=0\ndone");
    trace(&source, "w", 0.025, 2, Method::Collocation, 32)
}

#[test]
fn positive_negative_and_unresolved_log_multipliers() {
    // At radius 1 the normal variational equation is dR/dt = -2 k R.
    for (k, expected) in [
        (0.1, "stable"),
        (-0.7, "unstable"),
        (1e-4, "stable"),
        (-1e-4, "unstable"),
        (1e-8, "unresolved"),
        (-1e-8, "unresolved"),
    ] {
        let b = radial(k);
        let saved = b.checkpoint.as_ref().unwrap().to_bytes();
        let data = b.planar_stability(512, None, &GO).unwrap();
        assert_eq!(data.termination, "completed");
        assert_eq!(data.points.len(), 2);
        assert!(data.work_units > 0 && data.turns.is_empty());
        for (estimate, p) in data.points.iter().zip(&b.points) {
            assert_eq!(estimate.stability, expected, "{estimate:?}");
            let exact = -2. * k * TAU / p.parameter;
            let grid = estimate.fine.as_ref().unwrap();
            let margin = estimate.log_resolution_margin.unwrap();
            assert!((grid.log_multiplier - exact).abs() < margin);
            assert!((grid.projected_log_multiplier.unwrap() - exact).abs() < margin);
            assert!(margin >= 1e-6 && margin >= 32. * estimate.log_grid_difference.unwrap());
            if expected == "unresolved" {
                assert!(
                    grid.log_multiplier.abs() <= margin && estimate.transverse_multiplier.is_none()
                );
                assert!(estimate.message.as_ref().unwrap().contains("too close"));
            } else {
                assert!(estimate.message.is_none());
                assert_eq!(
                    estimate.transverse_multiplier,
                    Some(grid.log_multiplier.exp())
                );
            }
        }
        assert_eq!(saved, b.checkpoint.unwrap().to_bytes());
    }
}

#[test]
fn localized_turns_are_neutral_on_fixed_moved_and_shooting_meshes() {
    let source =
        "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ninit x=.85065080835204,y=0\ndone";
    for (method, m) in [
        (Method::Collocation, 32),
        (Method::Redistributed(2), 64),
        (Method::Multiple, 8),
    ] {
        let branch = trace(source, "a", -0.025, 10, method, m);
        let turns = branch.localize_turns(1e-6, &GO).unwrap();
        let result = branch.planar_stability(512, Some(&turns), &GO).unwrap();
        let projected = branch
            .planar_stability_with(1024, 4, Some(&turns), &GO)
            .unwrap();
        assert_eq!(projected.blocks_per_interval, 4);
        assert_eq!(projected.turns[0].stability, "unresolved");
        assert!(projected.turns[0].transverse_multiplier.is_none());
        assert!(projected.work_units > result.work_units);
        assert_eq!(result.points.len(), 10);
        assert_eq!(result.turns.len(), 1);
        for (i, p) in result.points.iter().enumerate() {
            assert_eq!(projected.points[i].stability, p.stability);
            assert_eq!(
                p.stability,
                if i <= branch.fold_brackets[0][0] {
                    "stable"
                } else {
                    "unstable"
                }
            );
        }
        let turn = &result.turns[0];
        assert_eq!(turn.stability, "unresolved");
        assert!(turn.transverse_multiplier.is_none());
        assert!(
            turn.fine.as_ref().unwrap().log_multiplier.abs() <= turn.log_resolution_margin.unwrap()
        );
        let next = branch
            .checkpoint
            .unwrap()
            .resume_with(2, MeshChange::Keep, &GO)
            .unwrap();
        let resumed = next.planar_stability(512, None, &GO).unwrap();
        assert_eq!(
            resumed.points[0].transverse_multiplier,
            result.points.last().unwrap().transverse_multiplier
        );
    }
}

#[test]
fn a_large_negative_divergence_can_have_an_unreliable_projection() {
    let b = radial(30.);
    let result = b.planar_stability(128, None, &GO).unwrap();
    let first = &result.points[0];
    let fine = first.fine.as_ref().unwrap();
    assert!(fine.log_multiplier < -300.);
    assert!(fine.projected_log_multiplier.unwrap() > 0.);
    assert!(first.log_grid_difference.unwrap() > 1.);
    assert_eq!(first.stability, "unresolved");
    assert!(first.transverse_multiplier.is_none());
    assert!(first.message.as_ref().unwrap().contains("under-resolved"));
}

#[test]
fn short_projection_blocks_resolve_contraction_but_do_not_substitute_zero_for_underflow() {
    let source = "par a=-25\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let options = BranchOptions {
        ds: -0.01,
        points: 1,
        shooting: ShootingOptions {
            steps: 8192,
            tolerance: 1e-10,
            ..Default::default()
        },
    };
    let branch = continue_mesh(&mut exp, "a", 6.24, Method::Multiple, 8, options, &GO).unwrap();
    let before = branch.checkpoint.as_ref().unwrap().to_bytes();
    let baseline = branch.planar_stability(8192, None, &GO).unwrap();
    assert_eq!(baseline.points[0].stability, "unresolved");
    let improved = branch.planar_stability_with(8192, 4, None, &GO).unwrap();
    let first = &improved.points[0];
    assert_eq!(first.stability, "stable");
    let estimate = first.transverse_multiplier.unwrap();
    let exact = -50. * TAU;
    assert!((estimate.ln() - exact).abs() < 1e-6);
    for data in [&first.coarse, &first.fine] {
        let grid = data.as_ref().unwrap();
        assert!(grid.projection_error_sum.unwrap() < 1e-3);
        assert!((grid.projected_log_multiplier.unwrap() - exact).abs() < 1e-3);
    }
    assert_eq!(before, branch.checkpoint.unwrap().to_bytes());
    exp.set_parameter("a", -60.).unwrap();
    let strong = continue_mesh(&mut exp, "a", 6.24, Method::Multiple, 16, options, &GO).unwrap();
    let result = strong.planar_stability_with(16384, 4, None, &GO).unwrap();
    let p = &result.points[0];
    assert_eq!(p.stability, "unresolved");
    assert!(p.transverse_multiplier.is_none());
    assert!((p.fine.as_ref().unwrap().log_multiplier + 120. * TAU).abs() < 1e-6);
    assert!(p.message.as_ref().unwrap().contains("binary64"));
}

#[test]
fn validation_rejects_bad_grids_nonplanar_models_and_edited_points() {
    let mut b = radial(0.1);
    for grid in [0, 63, 64, 127, 129, 160, 8193, usize::MAX] {
        assert!(b.planar_stability(grid, None, &GO).is_err());
    }
    for (fine, blocks) in [
        (16384, 1),
        (1024, 0),
        (1024, 3),
        (1024, 32),
        (1024, 16),
        (600, 4),
        (32768, 4),
        (512, usize::MAX),
    ] {
        assert!(b.planar_stability_with(fine, blocks, None, &GO).is_err());
    }
    let projected = b
        .planar_stability_with(16384, 4, None, &AtomicBool::new(true))
        .unwrap();
    assert_eq!(projected.termination, "cancelled");
    assert!(projected.points.is_empty());
    let stopped = b
        .planar_stability(512, None, &AtomicBool::new(true))
        .unwrap();
    assert_eq!(stopped.termination, "cancelled");
    assert!(stopped.points.is_empty());
    b.points[1].nodes[0][0] += 0.01;
    let unsafe_guess = b.planar_stability_with(512, 2, None, &GO).unwrap();
    assert_eq!(unsafe_guess.termination, "validation_failure");
    assert_eq!(unsafe_guess.points.len(), 1);
    let bad = b.planar_stability(512, None, &GO).unwrap();
    assert_eq!(bad.termination, "validation_failure");
    assert_eq!(bad.points.len(), 1);
    b.points[1].nodes.clear();
    let bad = b.planar_stability(512, None, &GO).unwrap();
    assert_eq!(bad.termination, "validation_failure");
    assert_eq!(bad.points.len(), 1);
    let source = "par w=1\ng=.1*(1-x*x-y*y)\nx'=g*x-w*y\ny'=w*x+g*y\nz'=-z\ninit x=1,y=0,z=0\ndone";
    let b = trace(source, "w", 0.025, 2, Method::Collocation, 32);
    assert!(b.planar_stability(512, None, &GO).is_err());
    assert!(b.planar_stability_with(512, 2, None, &GO).is_err());
}

#[test]
fn projection_blocks_preserve_endpoints_and_keep_near_neutral_orbits_unresolved() {
    for k in [0.1, -0.7, 1e-8] {
        let branch = radial(k);
        let original = branch.planar_stability(2048, None, &GO).unwrap();
        let mut last_work = 0;
        for blocks in [1, 2, 4, 8, 16] {
            let report = branch
                .planar_stability_with(2048, blocks, None, &GO)
                .unwrap();
            assert_eq!(report.blocks_per_interval, blocks);
            assert_eq!(report.termination, "completed");
            assert!(report.work_units > last_work);
            last_work = report.work_units;
            for (base, projected) in original.points.iter().zip(&report.points) {
                assert_eq!(base.stability, projected.stability);
                if k == 1e-8 {
                    assert!(projected.transverse_multiplier.is_none());
                }
                for (a, b) in [
                    (&base.coarse, &projected.coarse),
                    (&base.fine, &projected.fine),
                ] {
                    let a = a.as_ref().unwrap();
                    let b = b.as_ref().unwrap();
                    assert_eq!(a.scaled_endpoint_error, b.scaled_endpoint_error);
                    assert_eq!(a.scaled_endpoint_sum, b.scaled_endpoint_sum);
                    assert!((a.log_multiplier - b.log_multiplier).abs() < 2e-12);
                    // The unrestarted tangent is still transported over the whole interval.
                    assert!(b.neutral_transport_error + 1e-12 >= a.neutral_transport_error);
                    assert!(b.neutral_transport_sum + 1e-11 >= a.neutral_transport_sum);
                }
            }
        }
    }
}

//! Opposite-node checks on even uniform meshes.
use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        mesh_branch::{
            continue_mesh_guarded, Checkpoint, MeshChange, MeshStart, Method, SegmentGuards,
        },
        BranchOptions, ShootingOptions,
    },
    Experiment, Model,
};

static GO: AtomicBool = AtomicBool::new(false);

fn guards(target: f64) -> SegmentGuards {
    SegmentGuards {
        min_half_period_separation: Some(target),
        ..Default::default()
    }
}

fn settings(steps: usize, ds: f64) -> BranchOptions {
    BranchOptions {
        points: 8,
        ds,
        shooting: ShootingOptions {
            steps,
            tolerance: 1e-12,
            ..Default::default()
        },
    }
}

#[test]
fn a_resolved_closure_can_hide_a_repeated_parent() {
    // Use exact daughter nodes, independently of any shooting correction.
    let model = Model::parse(include_str!(
        "../../../../tools/wasm_probe/fixtures/period_doubling.ode"
    ))
    .unwrap();
    let mut exp = Experiment::new(Arc::new(model));
    for amp in [0.00025, 0.00004] {
        let r = 0.4 + amp * amp;
        exp.set_parameter("a", r * r).unwrap();
        exp.set_initial("x", r).unwrap();
        exp.set_initial("u", amp).unwrap();
        let trace = |exp: &mut Experiment, segments, guards| {
            let nodes = (0..segments)
                .map(|k| {
                    let t = TAU * k as f64 / segments as f64;
                    vec![
                        r * (2. * t).cos(),
                        r * (2. * t).sin(),
                        amp * t.cos(),
                        amp * t.sin(),
                    ]
                })
                .collect::<Vec<_>>();
            continue_mesh_guarded(
                exp,
                "a",
                2. * TAU,
                MeshStart {
                    method: Method::Collocation,
                    segments,
                    nodes: Some(&nodes),
                    knots: None,
                },
                settings(512, -amp / 5.),
                guards,
                &GO,
            )
            .unwrap()
        };
        let coarse = trace(&mut exp, 32, guards(amp));
        assert_eq!(coarse.termination, "half_period_limit");
        assert!(coarse.points.is_empty() && coarse.checkpoint.is_none());
        assert!(coarse.defect_guard.unwrap().checks[0].accepted);
        let check = coarse.half_period_guard.unwrap().checks[0];
        assert!(!check.accepted && check.maximum < amp);
        let clean = trace(&mut exp, 64, SegmentGuards::default());
        let fine = trace(&mut exp, 64, guards(amp));
        assert_eq!(fine.termination, "half_period_limit");
        assert_eq!(fine.points.len(), 3);
        assert_eq!(fine.checkpoint_index, Some(2));
        let checks = &fine.half_period_guard.as_ref().unwrap().checks;
        assert_eq!(checks.len(), 4);
        assert!((checks[0].minimum / (2. * amp) - 1.).abs() < 0.003);
        assert!(checks[..3].iter().all(|c| c.accepted));
        assert!(!checks[3].accepted);
        for (i, p) in fine.points.iter().enumerate() {
            assert_eq!(p.nodes, clean.points[i].nodes);
        }
        let bytes = fine.checkpoint.unwrap().to_bytes();
        let retry = Checkpoint::resume_from_bytes_with_guards(
            &exp,
            &bytes,
            4,
            MeshChange::Keep,
            guards(amp),
            &GO,
        )
        .unwrap();
        assert_eq!(retry.termination, "half_period_limit");
        assert_eq!(retry.points.len(), 1);
        assert_eq!(retry.checkpoint.unwrap().to_bytes(), bytes);
        let refused = Checkpoint::resume_from_bytes_with_guards(
            &exp,
            &bytes,
            2,
            MeshChange::Keep,
            guards(2. * amp),
            &GO,
        )
        .unwrap();
        assert_eq!(refused.termination, "half_period_limit");
        assert!(refused.points.is_empty() && refused.checkpoint.is_none());
    }
}

const ELLIPSE: &str = "par a=.04\ng=1+a-x*x/4-y*y\nx'=g*x-2*y\ny'=g*y+.5*x\nz'=a-z*z\ninit x=2.039607805437114,y=0,z=.2\ndone";

#[test]
fn screen_every_opposite_pair_and_the_corrected_turn_inside_a_valid_bracket() {
    // z'=a-z^2 folds at a=z=0. The ellipse has semiaxes 2 sqrt(1+a)
    // and sqrt(1+a). The minimum gap occurs a quarter cycle after the section.
    let mut exp = Experiment::new(Arc::new(Model::parse(ELLIPSE).unwrap()));
    for method in [Method::Multiple, Method::Collocation] {
        let mut trace = |target| {
            continue_mesh_guarded(
                &mut exp,
                "a",
                TAU,
                MeshStart {
                    method,
                    segments: 16,
                    nodes: None,
                    knots: None,
                },
                settings(128, -0.06),
                guards(target),
                &GO,
            )
            .unwrap()
        };
        let prefix = trace(2.01);
        assert_eq!(prefix.termination, "half_period_limit");
        assert_eq!(prefix.points.len(), 2);
        let last = prefix.half_period_guard.unwrap().checks[2];
        assert!(last.at_section > 4. && last.minimum < 2.01 && last.minimum_node == 4);
        let trace1 = trace(2.0003);
        assert_eq!(trace1.termination, "completed");
        let turns = trace1.localize_turns(1e-6, &GO).unwrap();
        assert_eq!(turns.unresolved_bracket, Some([3, 4]));
        assert!(turns.turns.is_empty() && turns.message.unwrap().contains("half-period"));
        assert!(!turns.half_period_checks[0].accepted);
        let trace2 = trace(1.999);
        let accepted = trace2.localize_turns(1e-6, &GO).unwrap();
        assert_eq!(accepted.turns.len(), 1);
        assert!(accepted.half_period_checks[0].accepted);
        assert_eq!(
            accepted.half_period_checks[0].minimum,
            turns.half_period_checks[0].minimum
        );
        assert_eq!(
            trace1.checkpoint.unwrap().to_bytes(),
            trace2.checkpoint.unwrap().to_bytes()
        );
    }
}

#[test]
fn refuse_an_unaligned_grid_or_invalid_lower_bound_on_a_new_or_resumed_segment() {
    let mut exp = Experiment::new(Arc::new(Model::parse(ELLIPSE).unwrap()));
    let mut trace = |method, segments, target| {
        continue_mesh_guarded(
            &mut exp,
            "a",
            TAU,
            MeshStart {
                method,
                segments,
                nodes: None,
                knots: None,
            },
            settings(240, -0.06),
            guards(target),
            &GO,
        )
    };
    assert!(trace(Method::Multiple, 15, 1.).is_err());
    assert!(trace(Method::Redistributed(1), 16, 1.).is_err());
    let saved = trace(Method::Collocation, 16, 1.)
        .unwrap()
        .checkpoint
        .unwrap();
    for target in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(trace(Method::Collocation, 16, target).is_err());
        assert!(saved
            .resume_with_guards(2, MeshChange::Keep, guards(target), &GO)
            .is_err());
    }
    assert!(saved
        .resume_with_guards(2, MeshChange::Intervals(15), guards(1.), &GO)
        .err()
        .unwrap()
        .message
        .contains("even uniform"));
    let fine = saved
        .resume_with_guards(2, MeshChange::Intervals(30), guards(1.), &GO)
        .unwrap();
    assert_eq!(fine.termination, "completed");
    assert_eq!(fine.half_period_guard.unwrap().checks.len(), 2);
    assert_eq!(fine.mesh_checks.last().unwrap().intervals, 30);
}

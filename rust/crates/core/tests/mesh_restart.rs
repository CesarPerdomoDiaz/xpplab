//! Oriented piecewise-polynomial restarts and refusal of unverifiable records.
use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        mesh_branch::{
            continue_mesh, continue_mesh_with, Branch, Checkpoint, MeshChange, MeshStart, Method,
            TraceOptions, MAX_CHECKPOINT_BYTES,
        },
        BranchOptions, ShootingOptions,
    },
    source_fingerprint, Experiment, Model,
};

static GO: AtomicBool = AtomicBool::new(false);
const SOURCE: &str = "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ndone";

fn experiment(model: Model) -> Experiment {
    let mut exp = Experiment::new(Arc::new(model));
    exp.set_initial("x", ((1. + 0.2f64.sqrt()) / 2.).sqrt())
        .unwrap();
    exp
}

fn trace(exp: &mut Experiment, method: Method, segments: usize, points: usize) -> Branch {
    let options = BranchOptions {
        points,
        ds: -0.025,
        shooting: ShootingOptions {
            steps: 256,
            tolerance: 1e-10,
            ..Default::default()
        },
    };
    let result = continue_mesh(exp, "a", TAU, method, segments, options, &GO).unwrap();
    assert_eq!(result.termination, "completed", "{:?}", result.message);
    assert_eq!(result.checkpoint_index, Some(points - 1));
    assert!(result.work_units > 0);
    result
}

fn compare(a: &Branch, b: &Branch, offset: usize) {
    assert_eq!(a.method, b.method);
    assert_eq!(a.normalized_edges, b.normalized_edges);
    assert_eq!(a.points.len(), b.points.len() - offset);
    assert_eq!(a.termination, "completed");
    for (p, q) in a.points.iter().zip(&b.points[offset..]) {
        assert_eq!(p.nodes, q.nodes);
        assert_eq!(p.parameter, q.parameter);
        assert_eq!(p.period, q.period);
        assert_eq!(p.tangent_parameter, q.tangent_parameter);
        assert_eq!(p.residual, q.residual);
    }
    assert_eq!(
        a.checkpoint.as_ref().unwrap().to_bytes(),
        b.checkpoint.as_ref().unwrap().to_bytes()
    );
}

#[test]
fn binary_restarts_reproduce_the_nodes_and_border_on_both_sides_of_the_turn() {
    for (method, count) in [
        (Method::Multiple, 8),
        (Method::Collocation, 32),
        (Method::Redistributed(2), 32),
    ] {
        let mut exp = experiment(Model::parse(SOURCE).unwrap());
        let whole = trace(&mut exp, method, count, 10);
        let [before, after] = whole.fold_brackets[0];
        for index in [before, after] {
            let bytes = trace(&mut exp, method, count, index + 1)
                .checkpoint
                .unwrap()
                .to_bytes();
            assert!(bytes.len() <= MAX_CHECKPOINT_BYTES);
            let fresh = experiment(Model::parse(SOURCE).unwrap());
            let tail =
                Checkpoint::resume_from_bytes(&fresh, &bytes, 10 - index, MeshChange::Keep, &GO)
                    .unwrap();
            compare(&tail, &whole, index);
            assert_eq!(
                tail.fold_brackets,
                if index == before {
                    vec![[0, 1]]
                } else {
                    vec![]
                }
            );
            assert_eq!(fresh.parameter_values(), [-0.2]);
            if method == Method::Multiple {
                assert!(whole
                    .checkpoint
                    .as_ref()
                    .unwrap()
                    .resume_guarded(2, MeshChange::Keep, 1e-4, &GO)
                    .is_err());
                assert!(Checkpoint::resume_from_bytes(
                    &fresh,
                    &bytes,
                    2,
                    MeshChange::Intervals(16),
                    &GO
                )
                .is_err());
            }
        }
    }
}

#[test]
fn supplied_nodes_start_a_repelling_orbit_and_keep_the_experiment_phase_on_restart() {
    // r' = a r (r² - 1), theta' = 1. The radial multiplier exceeds 4e13.
    let source = "par a=2.5\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let options = BranchOptions {
        points: 4,
        ds: 0.02,
        shooting: ShootingOptions {
            steps: 1024,
            tolerance: 1e-10,
            ..Default::default()
        },
    };
    for (method, count, custom, limit) in [
        (Method::Multiple, 16, false, 2e-9),
        (Method::Collocation, 32, false, 2e-5),
        (Method::Collocation, 32, true, 2e-5),
        (Method::Redistributed(1), 32, true, 2e-5),
    ] {
        let err = continue_mesh(&mut exp, "a", 6.24, method, count, options, &GO)
            .err()
            .unwrap();
        assert!(err.to_string().contains("nonfinite"));
        let times = (0..=count)
            .map(|k| {
                let t = k as f64 / count as f64;
                if custom {
                    t + 0.05 * (TAU * t).sin()
                } else {
                    t
                }
            })
            .collect::<Vec<_>>();
        // The supplied first point deliberately differs from the phase anchor.
        let nodes = times[..count]
            .iter()
            .map(|t| {
                let (s, c) = (TAU * t + 0.001).sin_cos();
                vec![1.001 * c, 1.001 * s]
            })
            .collect::<Vec<_>>();
        let start = MeshStart {
            method,
            segments: count,
            nodes: Some(&nodes),
            knots: custom.then_some(&times),
        };
        let whole = continue_mesh_with(&mut exp, "a", 6.24, start, options, &GO).unwrap();
        assert_eq!(whole.termination, "completed");
        if custom && method == Method::Collocation {
            assert_eq!(whole.normalized_edges, times);
        }
        for p in &whole.points {
            assert!((p.period - TAU).abs() < limit);
            let phi = p.nodes[0][1].atan2(p.nodes[0][0]);
            for (row, t) in p.nodes.iter().zip(&whole.normalized_edges) {
                let (s, c) = (TAU * t + phi).sin_cos();
                assert!((row[0] - c).hypot(row[1] - s) < limit);
            }
        }
        let first = continue_mesh_with(
            &mut exp,
            "a",
            6.24,
            start,
            BranchOptions {
                points: 2,
                ..options
            },
            &GO,
        )
        .unwrap();
        let bytes = first.checkpoint.unwrap().to_bytes();
        let tail = Checkpoint::resume_from_bytes(&exp, &bytes, 3, MeshChange::Keep, &GO).unwrap();
        compare(&tail, &whole, 1);
        if custom && method == Method::Collocation {
            let fine =
                Checkpoint::resume_from_bytes(&exp, &bytes, 2, MeshChange::Intervals(64), &GO)
                    .unwrap();
            assert_eq!(fine.termination, "completed");
            assert_eq!(fine.normalized_edges.len(), 65);
            assert!((fine.points[0].period - TAU).abs() < limit / 8.);
            let mut corrupted = bytes[..bytes.len() - 64].to_vec();
            // Change the second normalized boundary to zero and regenerate the checksum.
            corrupted[72 + 16 * 8..72 + 17 * 8].fill(0);
            corrupted.extend_from_slice(source_fingerprint(&corrupted).as_bytes());
            assert!(rejected(&exp, &corrupted).contains("boundaries"));
        }
    }
}

#[test]
fn invalid_node_guesses_and_time_boundaries_cannot_create_a_restart() {
    let mut exp = experiment(Model::parse(SOURCE).unwrap());
    let nodes = vec![vec![1., 0.]; 4];
    let times = [0., 0.25, 0.5, 0.75, 1.];
    let start = MeshStart {
        method: Method::Collocation,
        segments: 4,
        nodes: Some(&nodes),
        knots: Some(&times),
    };
    let mut bad = nodes.clone();
    bad[3][1] = f64::NAN;
    for input in [
        MeshStart {
            method: Method::Multiple,
            ..start
        },
        MeshStart {
            nodes: None,
            ..start
        },
        MeshStart {
            nodes: Some(&bad),
            ..start
        },
        MeshStart {
            nodes: Some(&nodes[..3]),
            ..start
        },
        MeshStart {
            knots: Some(&times[..4]),
            ..start
        },
        MeshStart {
            knots: Some(&[0., 0., 0.5, 0.75, 1.]),
            ..start
        },
        MeshStart {
            knots: Some(&[0., f64::EPSILON, 0.5, 0.75, 1.]),
            ..start
        },
        MeshStart {
            knots: Some(&[0., f64::NAN, 0.5, 0.75, 1.]),
            ..start
        },
        MeshStart {
            knots: Some(&[0., 0.5, 0.25, 0.75, 1.]),
            ..start
        },
        MeshStart {
            knots: Some(&[0., 0.25, 0.5, 0.75, 0.95]),
            ..start
        },
    ] {
        let err = continue_mesh_with(
            &mut exp,
            "a",
            TAU,
            input,
            BranchOptions {
                points: 3,
                ds: 0.01,
                shooting: ShootingOptions::default(),
            },
            &GO,
        )
        .err()
        .unwrap();
        let message = err.to_string();
        assert!(
            message.contains("seed matrix") || message.contains("knots"),
            "{message}"
        );
    }
}

#[test]
fn changing_mesh_preserves_orientation_and_resolves_the_analytic_turn() {
    // r' = r(a+r²-r⁴), theta' = 1. At the fold r²=1/2, a=-1/4.
    let mut exp = experiment(Model::parse(SOURCE).unwrap());
    for method in [Method::Collocation, Method::Redistributed(2)] {
        let start = trace(&mut exp, method, 16, 7).checkpoint.unwrap();
        let fine = Checkpoint::resume_from_bytes(
            &exp,
            &start.to_bytes(),
            2,
            MeshChange::TargetDefect(1e-6),
            &GO,
        )
        .unwrap();
        assert_eq!(fine.termination, "completed");
        assert_eq!(fine.fold_brackets, [[0, 1]]);
        assert_eq!(
            fine.mesh_checks
                .iter()
                .map(|c| c.intervals)
                .collect::<Vec<_>>(),
            [16, 32, 64]
        );
        for pair in fine.mesh_checks.windows(2) {
            assert!(pair[0].scaled_defect > 10. * pair[1].scaled_defect);
            assert!(pair[0].scaled_integrated_defect > 15. * pair[1].scaled_integrated_defect);
            assert!(pair[1].tangent_alignment > 0.99 && pair[1].correction_norm < 0.001);
        }
        let after = fine.checkpoint.as_ref().unwrap();
        let coarse = after
            .resume_with(4, MeshChange::TargetDefect(1e-5), &GO)
            .unwrap();
        assert_eq!(coarse.termination, "completed");
        assert_eq!(coarse.normalized_edges.len(), 33);
        assert!(coarse.fold_brackets.is_empty());
        assert!(coarse
            .points
            .iter()
            .all(|p| p.tangent_parameter.unwrap() > 0.));
        for p in fine.points.iter().chain(&coarse.points) {
            assert!(p.residual <= 1e-10 && (p.period - TAU).abs() < 3e-5);
            for node in &p.nodes {
                let r2 = node[0].powi(2) + node[1].powi(2);
                assert!((r2 * r2 - r2 - p.parameter).abs() < 2e-5);
            }
        }
        let last = coarse.checkpoint.as_ref().unwrap();
        let again = Checkpoint::resume_from_bytes(&exp, &last.to_bytes(), 2, MeshChange::Keep, &GO)
            .unwrap();
        compare(&again, &last.resume(2, &GO).unwrap(), 0);
        // No unwarranted success on an impossible target or incompatible grid.
        for change in [
            MeshChange::TargetDefect(1e-30),
            MeshChange::TargetDefect(f64::NAN),
            MeshChange::TargetDefect(0.),
            MeshChange::Intervals(0),
            MeshChange::Intervals(3),
            MeshChange::Intervals(33),
            MeshChange::Intervals(usize::MAX),
        ] {
            assert!(after.resume_with(2, change, &GO).is_err());
        }
        assert!(after
            .resume_with(2, MeshChange::Intervals(32), &AtomicBool::new(true))
            .is_err());
        // A failed remesh must leave the saved branch reusable.
        let again = after
            .resume_with(4, MeshChange::Intervals(32), &GO)
            .unwrap();
        compare(&again, &coarse, 0);
    }
}

#[test]
fn segment_guard_preserves_a_valid_prefix_at_the_grid_limit_and_guides_recovery() {
    // At r=1, theta' = 1 + a cos(theta). Starting at a=0, changes in
    // angular speed gradually make a fixed uniform mesh less accurate.
    let model = Model::parse(
        "par a=0\ng=.3*(1-x*x-y*y)\nw=1+a*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone\n",
    )
    .unwrap();
    let mut exp = Experiment::new(Arc::new(model));
    for (steps, suggestion) in [(64, None), (96, Some(48)), (256, Some(64))] {
        let options = BranchOptions {
            points: 12,
            ds: 0.25,
            shooting: ShootingOptions {
                steps,
                tolerance: 1e-11,
                ..Default::default()
            },
        };
        let trace = |exp: &mut Experiment, options, guard_defect| {
            continue_mesh(
                exp,
                "a",
                TAU,
                Method::Collocation,
                32,
                TraceOptions {
                    options,
                    guard_defect,
                },
                &GO,
            )
            .unwrap()
        };
        let limited = trace(&mut exp, options, Some(1e-4));
        let n = limited.points.len();
        assert_eq!(limited.termination, "defect_limit", "{:?}", limited.message);
        assert!(n > 1 && n < options.points);
        assert_eq!(limited.checkpoint_index, Some(n - 1));
        let guard = limited.defect_guard.as_ref().unwrap();
        assert_eq!(guard.checks.len(), n + 1);
        assert!(guard.checks[..n].iter().all(|c| c.accepted
            && c.scaled_defect <= guard.target
            && c.scaled_integrated_defect <= guard.target));
        let last = guard.checks[n];
        assert!(
            !last.accepted && last.scaled_defect.max(last.scaled_integrated_defect) > guard.target
        );
        assert_eq!(guard.suggested_intervals, suggestion);
        let clean = trace(
            &mut exp,
            BranchOptions {
                points: n,
                ..options
            },
            None,
        );
        assert!(limited.work_units > clean.work_units);
        compare(&clean, &limited, 0);
        let saved = limited.checkpoint.as_ref().unwrap();
        let refused = saved
            .resume_guarded(2, MeshChange::Keep, 1e-20, &GO)
            .unwrap();
        assert!(refused.points.is_empty() && refused.checkpoint.is_none());
        assert_eq!(refused.termination, "defect_limit");
        for bad in [0., -1., f64::NAN, f64::INFINITY] {
            assert!(saved.resume_guarded(1, MeshChange::Keep, bad, &GO).is_err());
        }
        let bytes = saved.to_bytes();
        let repeated = Checkpoint::resume_from_bytes_with_guard(
            &exp,
            &bytes,
            2,
            MeshChange::Keep,
            Some(1e-4),
            &GO,
        )
        .unwrap();
        assert_eq!(repeated.termination, "defect_limit");
        assert_eq!(repeated.points.len(), 1);
        assert_eq!(repeated.checkpoint.unwrap().to_bytes(), bytes);
        let Some(m) = suggestion else {
            assert!(limited.message.unwrap().contains("no finer mesh"));
            let ok = saved.resume(2, &GO).unwrap();
            assert_eq!(ok.points[1].parameter, last.parameter);
            continue;
        };
        let finer = saved
            .resume_guarded(2, MeshChange::Intervals(m), 1e-4, &GO)
            .unwrap();
        assert_eq!(finer.termination, "completed", "{:?}", finer.message);
        assert_eq!(finer.normalized_edges.len(), m + 1);
        assert!(finer.points[1].parameter > finer.points[0].parameter);
        let renewed = Checkpoint::resume_from_bytes_with_guard(
            &exp,
            &bytes,
            2,
            MeshChange::Intervals(m),
            Some(1e-4),
            &GO,
        )
        .unwrap();
        compare(&finer, &renewed, 0);
        // A 96-step grid permits 48 intervals but not 64.
        let automatic = saved
            .resume_guarded(2, MeshChange::TargetDefect(3e-5), 1e-4, &GO)
            .unwrap();
        compare(&finer, &automatic, 0);
    }
}

#[test]
fn segment_guard_checks_the_corrected_turn_inside_an_accepted_bracket() {
    // Radial fold at s=.5, a=-.25. Changing angular speed produces a
    // resolution peak between two well-resolved endpoints of this mesh.
    let model=Model::parse("par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nw=1+.55*x*exp(-12*(s-.5)^2-1.6*(s-.5))\nx'=g*x-w*y\ny'=w*x+g*y\ninit x=.85065080835204,y=0\ndone").unwrap();
    let mut exp = Experiment::new(Arc::new(model));
    let mut trace = |target| {
        let options = BranchOptions {
            points: 12,
            ds: -0.055,
            shooting: ShootingOptions {
                steps: 128,
                tolerance: 1e-11,
                ..Default::default()
            },
        };
        continue_mesh(
            &mut exp,
            "a",
            TAU,
            Method::Collocation,
            32,
            TraceOptions {
                options,
                guard_defect: Some(target),
            },
            &GO,
        )
        .unwrap()
    };
    let mut b = trace(8.4e-5);
    assert_eq!(b.termination, "completed");
    assert_eq!(b.fold_brackets, [[8, 9]]);
    let saved = b.checkpoint.as_ref().unwrap().to_bytes();
    let report = b.localize_turns(1e-6, &GO).unwrap();
    assert!(report.turns.is_empty());
    assert_eq!(report.unresolved_bracket, Some([8, 9]));
    assert!(report.message.unwrap().contains("corrected turn"));
    assert_eq!(report.defect_checks.len(), 1);
    let rejected = report.defect_checks[0];
    assert!(!rejected.accepted && rejected.scaled_defect > 8.4e-5);
    assert_eq!(saved, b.checkpoint.as_ref().unwrap().to_bytes());
    let resolved = trace(9e-5).localize_turns(1e-6, &GO).unwrap();
    assert_eq!(resolved.turns.len(), 1);
    assert_eq!(resolved.defect_checks.len(), 1);
    let accepted = resolved.defect_checks[0];
    assert!(accepted.accepted && accepted.scaled_defect < 9e-5);
    assert_eq!(accepted.parameter, resolved.turns[0].point.parameter);
    assert_eq!(accepted.scaled_defect, rejected.scaled_defect);
    assert!((accepted.parameter + 0.25).abs() < 2e-5);
    assert!(accepted.scaled_integrated_defect < 9e-5);

    // Revalidation must fail cleanly if public report data was edited.
    b.defect_guard.as_mut().unwrap().scales.clear();
    let bad = b.localize_turns(1e-6, &GO).unwrap();
    assert!(bad.turns.is_empty() && bad.message.unwrap().contains("settings"));
}

fn rejected(exp: &Experiment, bytes: &[u8]) -> String {
    Checkpoint::resume_from_bytes(exp, bytes, 1, MeshChange::Keep, &GO)
        .err()
        .expect("invalid checkpoint accepted")
        .to_string()
}

#[test]
fn reject_corruption_inconsistent_experiments_and_rechecksummed_invalid_solutions() {
    let mut exp = experiment(Model::parse(SOURCE).unwrap());
    let bytes = trace(&mut exp, Method::Redistributed(1), 16, 2)
        .checkpoint
        .unwrap()
        .to_bytes();
    for cut in [0, 1, 7, 8, 64, 136, bytes.len() - 1] {
        assert!(!rejected(&exp, &bytes[..cut]).is_empty());
    }
    assert!(rejected(&exp, &vec![0; MAX_CHECKPOINT_BYTES + 1]).contains("size"));
    let mut altered = bytes.clone();
    altered[14] ^= 1;
    assert!(rejected(&exp, &altered).contains("checksum"));
    let mut changed = exp.clone();
    changed.set_parameter("a", -0.19).unwrap();
    assert!(rejected(&changed, &bytes).contains("parameters"));
    changed = exp.clone();
    changed.set_initial("x", 0.9).unwrap();
    assert!(rejected(&changed, &bytes).contains("initial"));
    let changed = experiment(Model::parse(&format!("# variant\n{SOURCE}")).unwrap());
    assert!(rejected(&changed, &bytes).contains("source"));
    let mut model = Model::parse(SOURCE).unwrap();
    model.compile_rhs().unwrap();
    assert!(rejected(&experiment(model), &bytes).contains("evaluator"));

    // XPPMSH01 has 5 integer fields, 6 scalar settings, the two phase
    // vectors, 17 edges and two 34-element vectors after the identity.
    let end = bytes.len() - 64;
    let offset = |index: usize| 72 + 8 * index;
    for (i, bad, diagnostic) in [
        (0, u64::MAX, "parameter"),
        (1, 9, "method"),
        (2, u64::MAX, "dimensions"),
        (3, 1, "dimensions"),
        (4, 0, "iterations"),
        (5, f64::NAN.to_bits(), "nonfinite"),
        (6, 0, "arclength"),
        (7, 0, "period"),
        (8, 0, "period"),
        (9, 0, "arclength"),
        (10, 0, "tangent"),
        (11, 0, "phase"),
        (14, 0, "phase"),
        (16, 0, "boundaries"),
        (32, 0, "residual"),
        (66, 123f64.to_bits(), "unit"),
    ] {
        let mut record = bytes[..end].to_vec();
        record[offset(i)..offset(i + 1)].copy_from_slice(&bad.to_le_bytes());
        record.extend_from_slice(source_fingerprint(&record).as_bytes());
        let message = rejected(&exp, &record);
        assert!(message.contains(diagnostic), "word {i}: {message}");
        if i == 10 {
            let err = Checkpoint::resume_from_bytes_with_guard(
                &exp,
                &record,
                1,
                MeshChange::Keep,
                Some(1e-20),
                &GO,
            )
            .err()
            .unwrap();
            assert!(err.to_string().contains("tangent"));
        }
    }
    for n in [end - 1, end + 1] {
        let mut payload = bytes[..n].to_vec();
        payload.extend_from_slice(source_fingerprint(&payload).as_bytes());
        assert!(!rejected(&exp, &payload).is_empty());
    }
}

#[test]
fn exact_resource_snapshot_is_required_even_if_include_only_adds_a_comment() {
    let compiled = |a: &str| {
        let src = format!(
            "#include constants.inc\n{}",
            SOURCE.lines().skip(1).collect::<Vec<_>>().join("\n")
        );
        experiment(
            Model::parse_with_resources(&src, &[("constants.inc".into(), a.into())]).unwrap(),
        )
    };
    let mut exp = compiled("par a=-.2\n");
    let bytes = trace(&mut exp, Method::Collocation, 16, 2)
        .checkpoint
        .unwrap()
        .to_bytes();
    assert!(rejected(&compiled("# same\npar a=-.2\n"), &bytes).contains("resources"));
    let tail =
        Checkpoint::resume_from_bytes(&compiled("par a=-.2\n"), &bytes, 1, MeshChange::Keep, &GO)
            .unwrap();
    assert_eq!(tail.checkpoint.unwrap().to_bytes(), bytes);
}

#[test]
fn prism_keeps_the_finer_mesh_when_the_trial_coarsening_misses_the_target() {
    let src = include_str!("../../../../examples/studies/square-prism-galloping/prism.ode");
    let mut exp = Experiment::new(Arc::new(Model::parse(src).unwrap()));
    exp.set_parameter("wind", 45.).unwrap();
    exp.set_initial("q", 4.5).unwrap();
    let start = continue_mesh(
        &mut exp,
        "wind",
        TAU,
        Method::Redistributed(2),
        16,
        BranchOptions {
            ds: 0.4,
            points: 3,
            shooting: ShootingOptions {
                steps: 384,
                ..Default::default()
            },
        },
        &GO,
    )
    .unwrap()
    .checkpoint
    .unwrap();
    let target = 0.00272;
    let branch = start
        .resume_with(3, MeshChange::TargetDefect(target), &GO)
        .unwrap();
    assert_eq!(branch.termination, "completed");
    assert_eq!(branch.mesh_checks.len(), 2);
    let before = branch.mesh_checks[0];
    let trial = branch.mesh_checks[1];
    assert!(before.accepted && before.intervals == 16);
    assert!(before.scaled_defect <= target / 16.);
    assert!(before.scaled_integrated_defect <= target / 16.);
    assert!(!trial.accepted && trial.intervals == 8);
    assert!(trial.scaled_defect > target);
    compare(&branch, &start.resume(3, &GO).unwrap(), 0);
}

#[test]
fn localize_the_parameter_extremum_on_the_full_mesh_and_preserve_the_checkpoint() {
    let mut exp = experiment(Model::parse(SOURCE).unwrap());
    for (method, count) in [
        (Method::Multiple, 8),
        (Method::Collocation, 32),
        (Method::Redistributed(2), 64),
    ] {
        let mut branch = trace(&mut exp, method, count, 10);
        let bytes = branch.checkpoint.as_ref().unwrap().to_bytes();
        let report = branch.localize_turns(1e-6, &GO).unwrap();
        assert_eq!(report.unresolved_bracket, None, "{:?}", report.message);
        assert_eq!(report.turns.len(), 1);
        assert!(report.work_units > 0);
        let turn = &report.turns[0];
        assert_eq!(turn.bracket, branch.fold_brackets[0]);
        assert_eq!(turn.kind, "minimum");
        assert!(turn.width <= 1e-6 && turn.bisections > 10);
        assert!(turn.endpoint_slopes[0] < 0. && turn.endpoint_slopes[1] > 0.);
        let p = &turn.point;
        assert!(p.residual <= 1e-10 && p.tangent_parameter.unwrap().abs() < 1e-6);
        assert!((p.parameter + 0.25).abs() < 2e-5 && (p.period - TAU).abs() < 3e-5);
        for node in &p.nodes {
            assert!((node[0] * node[0] + node[1] * node[1] - 0.5).abs() < 2e-5);
        }
        assert!(branch.localize_turns(1e-12, &GO).is_err());
        let loose = branch.localize_turns(1., &GO).unwrap();
        assert_eq!(loose.unresolved_bracket, None);
        assert!(loose.turns[0].point.tangent_parameter.unwrap().abs() <= 1e-5);
        let cancelled = branch.localize_turns(1e-6, &AtomicBool::new(true)).unwrap();
        assert_eq!(cancelled.unresolved_bracket, Some(turn.bracket));
        assert!(cancelled.message.unwrap().contains("cancelled"));
        assert!(cancelled.turns.is_empty());
        branch.fold_brackets[0] = [0, 1];
        let unsupported = branch.localize_turns(1e-6, &GO).unwrap();
        assert_eq!(unsupported.unresolved_bracket, Some([0, 1]));
        assert!(unsupported.turns.is_empty());
        branch.fold_brackets[0] = [usize::MAX, 0];
        assert!(branch.localize_turns(1e-6, &GO).is_err());
        assert_eq!(branch.checkpoint.unwrap().to_bytes(), bytes);
    }
}

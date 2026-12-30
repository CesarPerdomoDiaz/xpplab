//! Exact time, geometry and transverse Floquet data for a variable-speed circle.
use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        collocation::{collocate, MeshPlan},
        ShootingOptions,
    },
    Experiment, Model,
};

fn circle() -> Experiment {
    let source = "g=.12*(1-x*x-y*y)\nw=1+.8*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone";
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn coupled_clock_needs_a_full_period_margin_for_a_neutral_pair() {
    // At q=z=0, (q,z) has Jacobian [-alpha, .8; -.5, -alpha].
    // Its eigenvalues are -alpha +/- i sqrt(.4). Angular speed also
    // depends on z, but the normal dynamics are independent of phase.
    let source = "par alpha=0\nq=x*x+y*y-1\ng=-.5*alpha*q+.4*z\nw=1+.8*x+.2*z\nx'=g*x-w*y\ny'=g*y+w*x\nz'=-.5*q-alpha*z\ninit x=1,y=0,z=0\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let period = TAU / 0.6;
    for (alpha, expected) in [(0., "unresolved"), (1e-4, "stable"), (-1e-4, "unstable")] {
        exp.set_parameter("alpha", alpha).unwrap();
        let modulus = (-alpha * period).exp();
        let angle = 0.4_f64.sqrt() * period;
        for redistributions in [0, 2] {
            let result = collocate(
                &exp,
                &[1., 0., 0.],
                10.4,
                ShootingOptions {
                    steps: 1024,
                    tolerance: 1e-11,
                    ..Default::default()
                },
                MeshPlan {
                    intervals: 128,
                    refinements: 0,
                    redistributions,
                },
                None,
                &AtomicBool::new(false),
            )
            .unwrap();
            let orbit = result.solution.orbit.unwrap();
            let modes = result.solution.transverse.unwrap().multipliers;
            assert!((orbit.period - period).abs() < 5e-5);
            assert_eq!(modes.len(), 2);
            for sign in [-1., 1.] {
                assert!(modes.iter().any(|&(re, im)| (re - modulus * angle.cos())
                    .hypot(im - sign * modulus * angle.sin())
                    < 5e-5));
            }
            assert_eq!(
                orbit.stability, expected,
                "alpha={alpha}, moves={redistributions}"
            );
        }
    }
}

#[test]
fn compare_equal_node_budgets_on_variable_clock() {
    let exp = circle();
    let exact = TAU / 0.6;
    let cancel = AtomicBool::new(false);
    let options = ShootingOptions {
        steps: 1024,
        tolerance: 1e-11,
        ..Default::default()
    };
    for intervals in [16, 32, 64] {
        for redistributions in [0, 2] {
            let plan = MeshPlan {
                intervals,
                refinements: 0,
                redistributions,
            };
            let start = std::time::Instant::now();
            let r = collocate(
                &exp,
                exp.initial_values(),
                10.4,
                options,
                plan,
                None,
                &cancel,
            )
            .unwrap();
            let elapsed = start.elapsed();
            let out = &r.solution;
            assert_eq!(out.termination, "completed", "{:?}", out.message);
            assert_eq!(out.nodes.len(), intervals);
            assert_eq!(r.edges.len(), intervals + 1);
            assert_eq!(r.edges[0], 0.);
            assert_eq!(r.edges[intervals], 1.);
            assert!(r.edges.windows(2).all(|p| p[1] > p[0]));
            assert_eq!(r.refinement.len(), redistributions + 1);
            assert!(r.refinement.iter().all(|l| l.aligned_node_change.is_none()));
            let orbit = out.orbit.as_ref().unwrap();
            assert!(orbit.times.windows(2).all(|p| p[1] > p[0]));
            assert_eq!(orbit.times.last(), Some(&out.period));
            for (i, node) in out.nodes.iter().enumerate() {
                let k = i * (options.steps / intervals);
                assert_eq!(&orbit.samples[k], node);
                assert!((orbit.times[k] - r.edges[i] * out.period).abs() < 1e-13);
            }
            let mut waveform = 0_f64;
            for (t, p) in orbit.times.iter().zip(&orbit.samples) {
                let (s, c) = (0.6 * t).sin_cos();
                let d = 1. - 0.8 * c;
                waveform = waveform
                    .max((p[0] - (c - 0.8) / d).abs())
                    .max((p[1] - 0.6 * s / d).abs());
            }
            let multiplier = orbit.multipliers[1 - orbit.neutral_index];
            let floquet = (multiplier.0 - (-0.24 * exact).exp()).abs();
            let period = (out.period - exact).abs();
            let defect = r.refinement.last().unwrap().max_between_node_defect;
            println!("N={intervals} move={redistributions} period={period:.6e} waveform={waveform:.6e} defect={defect:.6e} integrated={:.6e} multiplier={floquet:.6e} eval={} time={elapsed:?}",r.integrated_defect.unwrap(),out.evaluations);
            assert!(out.residual.unwrap() < 1e-11);
            assert!(out.phase_residual.unwrap() < 1e-11);
            // Equal N controls spatial resolution, not runtime. Compare
            // against the analytic waveform as well as algebraic closure.
            let scale = (16. / intervals as f64).powi(4);
            let limit = if redistributions == 0 { 0.021 } else { 0.0021 };
            assert!(period < limit * scale);
            assert!(waveform < 2. * limit * scale);
            assert!(floquet < 0.065 * limit * scale);
            assert!(multiplier.1.abs() < 1e-10);
            if redistributions > 0 {
                assert!(defect < 0.006 * (16. / intervals as f64).powi(3));
                assert!(r.integrated_defect.unwrap() < 0.00027 * scale);
                assert!(r.edges[1] < 1. / intervals as f64);
            }
        }
    }
}

#[test]
fn reject_excessive_redistribution_before_solving() {
    let e = circle();
    let plan = MeshPlan {
        intervals: 16,
        refinements: 0,
        redistributions: 5,
    };
    assert!(collocate(
        &e,
        e.initial_values(),
        10.,
        ShootingOptions::default(),
        plan,
        None,
        &AtomicBool::new(false)
    )
    .is_err());
}

#[test]
fn redistributed_family_restarts_with_physical_time_and_orientation() {
    use xpplab_core::analysis::periodic::{
        mesh_branch::{continue_mesh, Method},
        BranchOptions,
    };
    let source = "par a=.8\ng=.12*(1-x*x-y*y)\nw=1+a*x\nx'=g*x-w*y\ny'=g*y+w*x\nz'=-.3*z\ninit x=1,y=0,z=0\ndone";
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    let cancel = AtomicBool::new(false);
    let trace = |e: &mut Experiment, points| {
        continue_mesh(
            e,
            "a",
            10.4,
            Method::Redistributed(2),
            32,
            BranchOptions {
                points,
                ds: -0.07,
                shooting: ShootingOptions {
                    steps: 512,
                    tolerance: 1e-10,
                    ..Default::default()
                },
            },
            &cancel,
        )
        .unwrap()
    };
    let branch = trace(&mut exp, 7);
    let saved = trace(&mut exp, 3).checkpoint.unwrap();
    let tail = saved.resume(5, &cancel).unwrap();
    assert_eq!(branch.points.len(), 7);
    assert_eq!(tail.points.len(), 5);
    assert_eq!(tail.normalized_edges, branch.normalized_edges);
    assert!(branch.normalized_edges[1] < 0.025);
    for (a, b) in tail.points.iter().zip(&branch.points[2..]) {
        assert_eq!(a.nodes, b.nodes);
        assert_eq!(a.period, b.period);
        assert_eq!(a.parameter, b.parameter);
        assert!(a.tangent_parameter.unwrap() < 0.);
        assert!((a.period - TAU / (1. - a.parameter * a.parameter).sqrt()).abs() < 2e-4);
        for node in &a.nodes {
            assert!((node[0].hypot(node[1]) - 1.).abs() < 1e-4);
            assert_eq!(node[2], 0.);
        }
    }
}

#[test]
fn attracting_and_repelling_cycles_keep_distinct_transverse_modes() {
    let source = "s=x*x+y*y\ng=-.2+s-s*s\nx'=g*x-y\ny'=g*y+x\nz'=-.3*z\ninit x=1,y=0,z=0\ndone";
    let exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    for sign in [-1., 1.] {
        let r2 = (1. + sign * 0.2_f64.sqrt()) / 2.;
        let plan = MeshPlan {
            intervals: 32,
            refinements: 1,
            redistributions: 2,
        };
        let result = collocate(
            &exp,
            &[r2.sqrt(), 0., 0.],
            TAU,
            ShootingOptions {
                steps: 1024,
                tolerance: 1e-11,
                ..Default::default()
            },
            plan,
            None,
            &AtomicBool::new(false),
        )
        .unwrap();
        let orbit = result.solution.orbit.unwrap();
        assert_eq!(
            orbit.stability,
            if sign > 0. { "stable" } else { "unstable" }
        );
        let modes = result.solution.transverse.unwrap().multipliers;
        assert_eq!(modes.len(), 2);
        for expected in [(-0.3 * TAU).exp(), (2. * r2 * (1. - 2. * r2) * TAU).exp()] {
            assert!(modes
                .iter()
                .any(|(a, b)| (a - expected).abs() < 2e-5 && b.abs() < 1e-9));
        }
    }
}

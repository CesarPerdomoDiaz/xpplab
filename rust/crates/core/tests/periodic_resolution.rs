use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        mesh_branch::{continue_mesh, Method},
        phase, BranchOptions, ShootingOptions,
    },
    Experiment, Model,
};

static GO: AtomicBool = AtomicBool::new(false);
fn oscillator() -> Experiment {
    Experiment::new(Arc::new(
        Model::parse("par a=1\ns=x*x+y*y\nx'=(1-s)*x-y\ny'=x+(1-s)*y\ninit x=1,y=0\ndone").unwrap(),
    ))
}

#[test]
fn arclength_smaller_than_coordinate_resolution_retains_a_single_point() {
    for (method, segments) in [(Method::Multiple, 8), (Method::Collocation, 32)] {
        let mut exp = oscillator();
        let options = BranchOptions {
            points: 3,
            ds: 1e-300,
            shooting: ShootingOptions {
                steps: 128,
                ..Default::default()
            },
        };
        let result = continue_mesh(&mut exp, "a", TAU, method, segments, options, &GO).unwrap();
        assert_eq!(result.points.len(), 1);
        assert_ne!(result.termination, "completed");
        assert_eq!(exp.parameter_values(), [1.]);
    }
}

#[test]
fn recovery_preserves_the_known_phase_over_exactly_representable_whole_periods() {
    let exp = oscillator();
    let r = phase::response(
        &exp,
        &[1., 0.],
        TAU,
        ShootingOptions {
            steps: 128,
            ..Default::default()
        },
        &GO,
    )
    .unwrap();
    let chart = phase::amplitude::chart(&exp, &r, &GO).unwrap();
    let elapsed = [0., r.orbit.period * 2f64.powi(54)];
    let result = chart.recovery(&r, 32, [0., 0.], &elapsed).unwrap();
    for state in [result.phase_only, result.phase_amplitude] {
        assert!((state[0][0] - state[1][0]).hypot(state[0][1] - state[1][1]) < 1e-12);
    }
}

#[test]
fn subnormal_diffusive_coupling_retains_resolved_relative_drift_and_locks() {
    let exp = oscillator();
    let r = phase::response(
        &exp,
        &[1., 0.],
        TAU,
        ShootingOptions {
            steps: 128,
            ..Default::default()
        },
        &GO,
    )
    .unwrap();
    let tiny = f64::from_bits(16);
    let strength = 2f64.powi(1000);
    let matrix = |k| vec![vec![k, 0.], vec![0., k]];
    let ordinary = r
        .diffusive_scaled(&matrix(1.), 16, 0., tiny * strength, &GO)
        .unwrap();
    let scaled = r
        .diffusive_scaled(&matrix(tiny), 16, 0., strength, &GO)
        .unwrap();
    assert_eq!(ordinary.locks.len(), 2);
    assert_eq!(scaled.locks.len(), ordinary.locks.len());
    for (a, b) in ordinary.relative_drift.iter().zip(&scaled.relative_drift) {
        assert!((a - b).abs() < 1e-12 * (tiny * strength));
    }
}

use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{continue_orbits, shoot, BranchOptions, ShootingOptions},
    Experiment, Model,
};
static RUN: AtomicBool = AtomicBool::new(false);
fn model(src: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(src).unwrap()))
}

fn radial(a: f64, c: f64) -> Experiment {
    model(&format!(
        "par a={a},c={c}\ng=a+c*(x*x+y*y)\nx'=g*x-y\ny'=x+g*y\nz'=-.25*z\ndone\n"
    ))
}
fn near(a: f64, b: f64, e: f64) {
    assert!((a - b).abs() < e, "{a} differs from {b} by more than {e}")
}

#[test]
fn stable_and_unstable_radial_clocks_have_analytic_three_dimensional_spectra() {
    for (a, c, label) in [(0.1, -1., "stable"), (-0.1, 1., "unstable")] {
        let exp = radial(a, c);
        let seed = [a.abs().sqrt() * 1.02, 0., 0.005];
        let orbit = shoot(&exp, &seed, 6.2, ShootingOptions::default(), &RUN).unwrap();
        near(orbit.period, TAU, 3e-8);
        near(orbit.state[0].hypot(orbit.state[1]), a.abs().sqrt(), 2e-8);
        assert!(
            orbit.residual < 1e-9
                && orbit.phase_residual < 1e-9
                && orbit.neutral_error < 1e-7
                && orbit.neutral_flow_error < 1e-7
        );
        let mut got: Vec<_> = orbit
            .multipliers
            .iter()
            .map(|(r, i)| {
                assert!(i.abs() < 1e-10);
                *r
            })
            .collect();
        let mut want = [1., (-2. * a * TAU).exp(), (-0.25 * TAU).exp()];
        got.sort_by(f64::total_cmp);
        want.sort_by(f64::total_cmp);
        for (x, y) in got.into_iter().zip(want) {
            near(x, y, 3e-7);
        }
        near(orbit.divergence_integral, (-2. * a - 0.25) * TAU, 3e-7);
        assert_eq!(orbit.stability, label);
        assert_eq!(orbit.samples.len(), 257);
        assert_eq!(*orbit.times.last().unwrap(), orbit.period);
        assert!(orbit.bordered_condition.unwrap() >= 1.);
    }
}

#[test]
fn bounded_arclength_follows_both_sides_of_analytic_limit_cycle_fold() {
    let mut exp = model("par a=-.1875\ng=a+(x*x+y*y)-(x*x+y*y)^2\nx'=g*x-y\ny'=x+g*y\ndone\n");
    let opts = BranchOptions {
        shooting: ShootingOptions {
            steps: 128,
            ..Default::default()
        },
        ds: -0.02,
        points: 25,
    };
    let branch = continue_orbits(&mut exp, &[0.5, 0.], TAU, "a", opts, &RUN).unwrap();
    assert_eq!(branch.termination, "completed", "{:?}", branch.message);
    assert_eq!(branch.fold_brackets.len(), 1);
    let (a, b) = branch.fold_brackets[0];
    assert!(branch.points[a].state[0] < 0.5f64.sqrt() && branch.points[b].state[0] > 0.5f64.sqrt());
    for pt in branch.points {
        let r = pt.state[0].hypot(pt.state[1]);
        near(pt.parameter, r.powi(4) - r * r, 2e-6);
        near(pt.period, TAU, 9e-7);
    }
    assert_eq!(exp.parameter_values(), &[-0.1875]);
}

#[test]
fn equilibrium_forcing_maps_nonsmooth_models_and_invalid_settings_refuse() {
    let opts = ShootingOptions::default();
    let exp = radial(0.1, -1.);
    assert!(shoot(&exp, &[0., 0., 0.], TAU, opts, &RUN).is_err());
    assert!(shoot(&exp, &[0.3, 0., 0.], TAU, opts, &AtomicBool::new(true)).is_err());
    assert!(shoot(
        &exp,
        &[0.3, 0., 0.],
        TAU,
        ShootingOptions {
            steps: usize::MAX,
            ..opts
        },
        &RUN
    )
    .is_err());
    for src in [
        "x'=t-y\ny'=x\ndone",
        "x'=abs(x)-y\ny'=x\ndone",
        "x(t+1)=-y\ny(t+1)=x\ndone",
    ] {
        assert!(shoot(&model(src), &[1., 0.], TAU, opts, &RUN).is_err());
    }
    // A tolerance satisfied just because the supplied integration time is tiny is not an orbit.
    assert!(shoot(&exp, &[0.3, 0., 0.], 1e-14, opts, &RUN).is_err());
}

#[test]
fn conserved_oscillator_reports_unresolved_transverse_stability() {
    let exp = model("x'=y\ny'=-x\ndone");
    let orbit = shoot(
        &exp,
        &[1., 0.],
        TAU,
        ShootingOptions {
            steps: 2048,
            tolerance: 1e-8,
            ..Default::default()
        },
        &RUN,
    )
    .unwrap();
    assert_eq!(orbit.stability, "unresolved");
}

#[test]
fn branch_keeps_completed_points_at_a_parameter_domain_boundary() {
    let mut exp = model("par p=.001\ng=1-x*x-y*y\nw=1+sqrt(p)\nx'=g*x-w*y\ny'=w*x+g*y\ndone");
    let b = continue_orbits(
        &mut exp,
        &[1., 0.],
        TAU,
        "p",
        BranchOptions {
            ds: -0.08,
            points: 64,
            shooting: ShootingOptions {
                steps: 64,
                ..Default::default()
            },
        },
        &RUN,
    )
    .unwrap();
    assert_eq!(b.termination, "correction_failure");
    assert!(!b.points.is_empty() && b.points.len() < 64);
    assert!(b
        .points
        .iter()
        .all(|p| p.parameter >= 0. && p.residual <= 1e-9));
    assert!(b.message.is_some());
    assert_eq!(exp.parameter_values(), &[0.001]);
}

#[test]
fn prism_shooting_qualifies_three_coexisting_physical_cycles() {
    let mut exp = model(include_str!(
        "../../../../examples/studies/square-prism-galloping/prism.ode"
    ));
    exp.set_parameter("wind", 45.).unwrap();
    for (seed, amplitude, period, multiplier, stability) in [
        (4.5, 4.544745, 6.283295, 0.922045, "stable"),
        (8.8, 8.828441, 6.283310, 1.177795, "unstable"),
        (12., 11.988596, 6.283623, 0.522979, "stable"),
    ] {
        let orbit = shoot(
            &exp,
            &[seed, 0.],
            6.28,
            ShootingOptions {
                steps: 512,
                ..Default::default()
            },
            &RUN,
        )
        .unwrap();
        near(orbit.state[0], amplitude, 2e-6);
        near(orbit.period, period, 1e-6);
        near(
            orbit.multipliers[1 - orbit.neutral_index].0,
            multiplier,
            1e-6,
        );
        near(orbit.divergence_integral.exp(), multiplier, 1e-6);
        assert_eq!(orbit.stability, stability);
    }
}

#[test]
fn planar_hopf_resolution_and_amplitude_initialization() {
    use xpplab_core::analysis::periodic::hopf::{analyze, initialize};
    let mut exp = model(include_str!(
        "../../../../examples/studies/hopf-criticality/bautin.ode"
    ));
    exp.set_parameter("a", 0.).unwrap();
    for (c, label) in [
        (-1., "supercritical"),
        (1., "subcritical"),
        (0., "unresolved"),
        (1e-8, "unresolved"),
    ] {
        exp.set_parameter("c", c).unwrap();
        let hb = analyze(&mut exp, &[0., 0.], "a", &RUN).unwrap();
        near(hb.coefficient, c, 3e-6);
        assert_eq!(hb.classification, label);
        near(hb.crossing_speed, 1., 1e-12);
        if label == "unresolved" {
            assert!(initialize(&mut exp, &[0., 0.], "a", 0.05, Default::default(), &RUN).is_err());
        } else {
            for amplitude in [0.1, 0.05, 0.025] {
                let result = initialize(
                    &mut exp,
                    &[0., 0.],
                    "a",
                    amplitude,
                    Default::default(),
                    &RUN,
                )
                .unwrap();
                let r = result.orbit.state[0].hypot(result.orbit.state[1]);
                near(r, amplitude, 2e-6);
                near(result.parameter, r.powi(4) - c * r * r, 2e-8);
                near(result.orbit.period, TAU / 2., 3e-8);
            }
        }
        assert_eq!(exp.parameter_values()[0], 0.);
    }
}

#[test]
fn planar_hopf_normalization_survives_stretch_and_nonlinear_coordinates() {
    use xpplab_core::analysis::periodic::hopf::analyze;
    let src = "par a=0\ng=a-x*x/9-y*y\nx'=g*x-6*y\ny'=2*x/3+g*y\ndone";
    let mut exp = model(src);
    near(
        analyze(&mut exp, &[0., 0.], "a", &RUN).unwrap().coefficient,
        -0.2,
        1e-7,
    );
    let mut exp =
        model("par a=0\nv=y-.6*x*x\ng=a-x*x-v*v\ndx=g*x-v\nx'=dx\ny'=x+g*v+1.2*x*dx\ndone");
    near(
        analyze(&mut exp, &[0., 0.], "a", &RUN).unwrap().coefficient,
        -2.,
        2e-5,
    );
    let mut exp = model("par a=0\ng=a*a-x*x-y*y\nx'=g*x-y\ny'=x+g*y\ndone");
    assert!(analyze(&mut exp, &[0., 0.], "a", &RUN)
        .unwrap_err()
        .message
        .contains("transversality"));
}

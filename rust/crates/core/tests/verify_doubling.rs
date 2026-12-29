//! Generic, repeated and degenerate flip controls.
use std::{
    f64::consts::{PI, TAU},
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{
        doubling::{switch_verified, Verification, VerificationOptions},
        ShootingOptions,
    },
    Experiment, Model,
};

const SOURCE: &str = include_str!("../../../../tools/wasm_probe/fixtures/period_doubling.ode");
const DECAY: &str = "-.4-u*u-v*v";
static GO: AtomicBool = AtomicBool::new(false);

fn settings() -> VerificationOptions {
    VerificationOptions {
        shooting: ShootingOptions {
            steps: 512,
            tolerance: 1e-10,
            ..Default::default()
        },
        radius: 0.01,
    }
}

fn experiment(source: &str, a: f64) -> Experiment {
    let source = source.replace("a=-.1", "a=.16");
    let mut exp = Experiment::new(Arc::new(Model::parse(&source).unwrap()));
    exp.set_parameter("a", a).unwrap();
    exp.set_initial("x", 0.4).unwrap();
    exp
}

fn verify(source: &str, a: f64, amplitude: f64, period: f64) -> Verification {
    let exp = experiment(source, a);
    let result = switch_verified(
        &exp,
        exp.initial_values(),
        period,
        "a",
        amplitude,
        settings(),
        &GO,
    )
    .unwrap();
    assert_eq!(exp.parameter_values()[0], a);
    assert_eq!(exp.initial_values()[0], 0.4);
    result
}

#[test]
fn the_flip_mode_has_the_expected_parameter_direction_and_daughter_exponent() {
    // sigma = +1 gives saturation, sigma = -1 destabilizes the new branch.
    for (source, sigma, direction, unstable) in [
        (SOURCE.to_owned(), 1.0, 1.0, 0),
        (SOURCE.replace(DECAY, "-.4+u*u+v*v"), -1., 1., 0),
        (SOURCE.replace("rad=a-", "rad=.32-a-"), 1., -1., 0),
        (SOURCE.replace("init x=", "w'=.12*w\ninit x="), 1., 1., 1),
    ] {
        let v = verify(&source, 0.16, 0.05, TAU);
        assert_eq!(v.termination, "completed", "{:?}", v.message);
        assert_eq!(v.stage, "verified");
        assert_eq!(
            v.family,
            Some(if sigma > 0. {
                "supercritical_like"
            } else {
                "subcritical_like"
            })
        );
        assert!(v.work_units > 0 && v.work_units < 128_000_000);
        assert!(v.minimum_shift.unwrap() < 1e-6);
        assert_eq!(v.waveform_errors.len(), 3);
        assert!(v.waveform_errors.iter().all(|e| *e < 1e-6));
        for g in &v.grids {
            assert_eq!(g.parent.len(), 5);
            assert_eq!(g.daughters.len(), 3);
            assert!(g.shortest_return_ratio.unwrap() > 0.3);
            assert!((g.crossing_slopes.unwrap()[1] + direction * PI / 0.4).abs() < 0.001);
            for p in &g.parent {
                let r = (0.16 + direction * (p.parameter - 0.16)).sqrt();
                let lambda = -(TAU * (r - 0.4)).exp();
                assert!((p.multipliers[p.critical_index].0 - lambda).abs() < 2e-7);
                assert_eq!(p.unstable_complement, unstable);
            }
            for d in &g.daughters {
                let amp = d.amplitude;
                let r = 0.4 + sigma * amp * amp;
                assert!((d.point.parameter - (0.16 + direction * (r * r - 0.16))).abs() < 2e-8);
                assert!((d.minimum_separation - 2. * amp).abs() < 1e-8);
                let mu = (-4. * TAU * sigma * amp * amp).exp();
                assert!((d.point.multipliers[d.point.critical_index].0 - mu).abs() < 1e-6);
                assert!((d.multiplier_ratio.unwrap() - 1.).abs() < 0.01);
                assert_eq!(d.point.unstable_complement, unstable);
            }
        }
        let d = v.result.unwrap();
        assert_eq!(
            d.orbit.stability,
            if unstable > 0 || sigma < 0. {
                "unstable"
            } else {
                "stable"
            }
        );
        assert_eq!(d.orbit.samples.len(), 513);
        assert!((d.orbit.period - 2. * TAU).abs() < 4e-8);
    }
}

#[test]
fn shifted_repeated_touching_and_unresolved_nonlinearities_have_no_verified_orbit() {
    for (source, a, amplitude, period, stage, reason) in [
        (SOURCE.to_owned(), 0.1601, 0.05, TAU, "crossing", "offset"),
        (SOURCE.to_owned(), 0.16, 0.12, TAU, "scaling", "radius"),
        (
            SOURCE.to_owned(),
            0.16,
            0.05,
            3. * TAU,
            "parent",
            "repeated traversal",
        ),
        (
            SOURCE.to_owned(),
            0.16,
            0.00025,
            TAU,
            "scaling",
            "resolution",
        ),
        (
            SOURCE.to_owned(),
            0.16,
            0.00004,
            TAU,
            "scaling",
            "resolution",
        ),
        (
            SOURCE.replace(DECAY, "-.4"),
            0.16,
            0.05,
            TAU,
            "scaling",
            "resolution",
        ),
        (
            SOURCE.replace(DECAY, "-.4-(u*u+v*v)^2"),
            0.16,
            0.05,
            TAU,
            "scaling",
            "quadratic",
        ),
        (
            SOURCE.replace(DECAY, "-sqrt(a)+(a-.16)^2-u*u-v*v"),
            0.16,
            0.05,
            TAU,
            "crossing",
            "straddle",
        ),
        (
            SOURCE.replace(DECAY, "-sqrt(a)+100*(a-.16)^3-u*u-v*v"),
            0.16,
            0.05,
            TAU,
            "crossing",
            "slope",
        ),
        (
            SOURCE.replace(
                "init x=",
                "s'=dec*s-.5*tq+x*s+y*tq\ntq'=.5*s+dec*tq+y*s-x*tq\ninit x=",
            ),
            0.16,
            0.05,
            TAU,
            "parent",
            "unit circle",
        ),
        (
            SOURCE.replace("init x=", "w'=-.00001*w\ninit x="),
            0.16,
            0.05,
            TAU,
            "parent",
            "unit circle",
        ),
    ] {
        let v = verify(&source, a, amplitude, period);
        assert_eq!(v.termination, "unresolved", "{reason} {:?}", v.message);
        assert_eq!(v.stage, stage, "{reason} {:?}", v.message);
        assert!(
            v.message.as_ref().unwrap().contains(reason),
            "{reason} {:?}",
            v.message
        );
        assert!(v.result.is_none() && v.family.is_none());
        assert!(v.work_units > 0);
        if stage == "scaling" {
            assert_eq!(v.grids[1].daughters.len(), 3);
        }
    }
}

#[test]
fn an_eleven_fold_traversal_is_identified_before_the_daughter_work_budget() {
    let exp = experiment(SOURCE, 0.16);
    let mut options = settings();
    options.shooting.steps = 2048;
    options.radius /= 11.;
    let v = switch_verified(
        &exp,
        exp.initial_values(),
        11. * TAU,
        "a",
        0.05,
        options,
        &GO,
    )
    .unwrap();
    assert_eq!(v.termination, "unresolved");
    assert_eq!(v.stage, "parent");
    assert!(v.message.as_ref().unwrap().contains("repeated traversal"));
    assert!(v.grids[0].shortest_return_ratio.unwrap() > 0.4);
    assert!(v.grids[0]
        .higher_returns
        .iter()
        .any(|&(k, r)| k == 11 && r <= 1e-4));
    assert!(v.grids[0].daughters.is_empty() && v.result.is_none());
}

#[test]
fn cancellation_and_invalid_settings_do_not_publish_a_daughter() {
    let exp = experiment(SOURCE, 0.16);
    let run = |options, amp, cancel| {
        switch_verified(
            &exp,
            exp.initial_values(),
            TAU,
            "a",
            amp,
            options,
            &AtomicBool::new(cancel),
        )
    };
    let cancelled = run(settings(), 0.05, true).unwrap();
    assert_eq!(cancelled.termination, "cancelled");
    assert_eq!(cancelled.work_units, 0);
    assert!(cancelled.result.is_none());
    for r in [0., f64::NAN, -1., 1e-20, f64::INFINITY] {
        assert!(run(
            VerificationOptions {
                radius: r,
                ..settings()
            },
            0.05,
            false
        )
        .is_err());
    }
    for g in [64, 126, 130, 8196] {
        let mut options = settings();
        options.shooting.steps = g;
        assert!(run(options, 0.05, false).is_err());
    }
    for a in [-0.05, 1e-8, f64::NAN, f64::MAX] {
        assert!(run(settings(), a, false).is_err());
    }
}

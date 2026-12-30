use std::{
    f64::consts::TAU,
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{doubling, ShootingOptions},
    Experiment, Model,
};
#[test]
fn autonomous_flip_switches_to_the_independent_two_turn_solution() {
    let source = include_str!("../../../../tools/wasm_probe/fixtures/period_doubling.ode");
    let mut exp = Experiment::new(Arc::new(Model::parse(source).unwrap()));
    exp.set_parameter("a", 0.16).unwrap();
    let run = AtomicBool::new(false);
    for a in [0.05, 0.1] {
        let d = doubling::switch(
            &mut exp,
            &[0.4, 0., 0., 0.],
            TAU,
            "a",
            a,
            ShootingOptions {
                steps: 512,
                tolerance: 1e-10,
                ..Default::default()
            },
            &run,
        )
        .unwrap();
        let wanted = (0.4 + a * a).powi(2);
        assert!(
            (d.parameter - wanted).abs() < 2e-7,
            "{wanted} vs {}",
            d.parameter
        );
        assert!((d.orbit.period - 2. * TAU).abs() < 2e-7 && (d.separation - 2. * a).abs() < 1e-8);
        let sign = d.orbit.state[2].signum();
        for (t, row) in d.orbit.times.iter().zip(&d.orbit.samples) {
            let expected = [
                wanted.sqrt() * t.cos(),
                wanted.sqrt() * t.sin(),
                sign * a * (t / 2.).cos(),
                sign * a * (t / 2.).sin(),
            ];
            assert!(row.iter().zip(expected).all(|(p, q)| (p - q).abs() < 2e-7));
        }
        assert_eq!(exp.parameter_values()[0], 0.16);
    }
    exp.set_parameter("a", 0.25).unwrap();
    assert!(doubling::switch(
        &mut exp,
        &[0.5, 0., 0., 0.],
        TAU,
        "a",
        0.05,
        Default::default(),
        &run
    )
    .is_err());
    assert_eq!(exp.parameter_values()[0], 0.25);
}

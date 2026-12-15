//! A unit circle with nonuniform angular speed. The two phase sections have
//! a ninefold speed difference but the same period and transverse multiplier.
use std::{
    f64::consts::{PI, TAU},
    sync::{atomic::AtomicBool, Arc},
};
use xpplab_core::{
    analysis::periodic::{shoot, ShootingOptions},
    Experiment, Model,
};

#[test]
fn nonuniform_clock_recovers_waveform_and_floquet_multiplier_from_either_section() {
    // In polar coordinates rho'=.12*rho*(1-rho^2), theta'=1+.8*rho*cos(theta).
    // Integrate the angular equation on rho=1 with the tangent half-angle.
    let model =
        Model::parse("g=.12*(1-x*x-y*y)\nw=1+.8*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone")
            .unwrap();
    let exp = Experiment::new(Arc::new(model));
    let period = TAU / 0.6;
    let multiplier = (-0.24 * period).exp();
    let cancel = AtomicBool::new(false);
    for (x, shift) in [(1., 0.), (-1., PI)] {
        let mut previous = f64::INFINITY;
        for steps in [256, 512, 1024] {
            let options = ShootingOptions {
                steps,
                tolerance: 1e-11,
                ..Default::default()
            };
            let orbit = shoot(&exp, &[x, 0.], 10.4, options, &cancel).unwrap();
            let error = (orbit.period - period).abs();
            assert_eq!(orbit.samples.len(), steps + 1);
            assert_eq!(orbit.times.len(), orbit.samples.len());
            assert_eq!(orbit.multipliers.len(), 2);
            let (real, imag) = orbit.multipliers[1 - orbit.neutral_index];
            let mut waveform = 0_f64;
            for (t, state) in orbit.times.iter().zip(&orbit.samples) {
                let (s, c) = (0.6 * t + shift).sin_cos();
                let d = 1. - 0.8 * c;
                waveform = waveform
                    .max((state[0] - (c - 0.8) / d).abs())
                    .max((state[1] - 0.6 * s / d).abs());
            }
            println!(
                "x={x} steps={steps} period_error={error:e} waveform_error={waveform:e} multiplier_error={:e} neutral_error={:e}",
                (real - multiplier).abs(), orbit.neutral_error
            );
            assert_eq!(orbit.stability, "stable");
            assert!(
                orbit.residual <= options.tolerance && orbit.phase_residual <= options.tolerance
            );
            assert!(error * 10. < previous);
            previous = error;
            if steps == 1024 {
                assert!(error < 2e-8 && waveform < 3e-8);
                assert!(imag.abs() < 1e-10 && (real - multiplier).abs() < 1e-8);
                assert!(orbit.neutral_error < 1e-7);
            }
        }
    }
}

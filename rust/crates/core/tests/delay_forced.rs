//! A nonlinear forced delay equation with an exact response and a known
//! leading mode. Measure the return from the nonlinear flow, including
//! perturbations of the entire history. See qualification/delay-forced.md.
use std::f64::consts::TAU;
use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{Experiment, Model, Termination};

const SOURCE: &str = include_str!("../../../qualification/delay-forced.ode");
const EPS: f64 = 1e-5;

fn trace(sigma: f64, cells: usize, eps: f64) -> Vec<f64> {
    let mut exp = Experiment::new(Arc::new(Model::parse(SOURCE).unwrap()));
    exp.set_parameter("gain", sigma.exp() * (1. + sigma))
        .unwrap();
    exp.set_parameter("sigma", sigma).unwrap();
    exp.set_parameter("eps", eps).unwrap();
    exp.set_initial("x", eps).unwrap();
    let mut settings = exp.model().settings();
    settings.dt = 1. / cells as f64;
    let run = exp
        .run_steps(settings, 2 * cells, &AtomicBool::new(false))
        .unwrap();
    assert_eq!(run.termination, Termination::Completed);
    assert_eq!(run.trajectory.times[2 * cells], 2.);
    assert_eq!(run.trajectory.values.len(), 2 * cells + 1);
    run.trajectory.values
}

#[test]
fn forced_delay_response_and_dominant_return_converge_through_neutrality() {
    for sigma in [-0.25_f64, -1e-6, 0., 1e-6, 0.2] {
        let mut previous = [f64::INFINITY; 3];
        let mut previous_return = 0.;
        for cells in [32, 64, 128, 256] {
            let response = trace(sigma, cells, 0.);
            let plus = trace(sigma, cells, EPS);
            let minus = trace(sigma, cells, -EPS);
            let mode = |i: usize| (plus[i] - minus[i]) / (2. * EPS);
            let multiplier = mode(cells);
            let mut errors = [0., 0., (multiplier - sigma.exp()).abs()];
            for (i, &x) in response.iter().enumerate() {
                let t = i as f64 / cells as f64;
                let exact_mode = (sigma * t + 0.3 * (2. * TAU * t).sin() / TAU).exp();
                errors[0] = errors[0].max((x - (TAU * t).sin()).abs());
                errors[1] = errors[1].max((mode(i) - exact_mode).abs());
            }
            println!("sigma={sigma} cells={cells} multiplier={multiplier:.12} errors={errors:?}");
            for (fine, coarse) in errors.iter().zip(previous) {
                assert!(fine.is_finite() && *fine < coarse / 10.);
            }
            if cells == 256 {
                assert!(errors[0] < 4e-9 && errors[1] < 8e-9 && errors[2] < 3e-9);
                // Return differences are an empirical resolution check.
                // Keep the neutral control unresolved even if both estimates
                // happen to be on the same side of one.
                let distance = multiplier - 1.;
                let band = 2. * (multiplier - previous_return).abs();
                if sigma == 0. {
                    assert!(distance.abs() <= band);
                } else {
                    assert!(distance.abs() > band);
                    assert_eq!(distance.signum(), sigma.signum());
                }
            }
            previous = errors;
            previous_return = multiplier;
        }
    }
}

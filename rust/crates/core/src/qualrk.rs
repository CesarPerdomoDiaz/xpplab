//! Cash–Karp 5(4) with the scaling, endpoint clipping, and step-size
//! controller of XPPAUT's ordinary QUALRK (stiff.c, gadaptive/rkqs).
use crate::{expression::Workspace, Experiment, Settings, Termination};
use std::sync::atomic::{AtomicBool, Ordering};

const C: [f64; 6] = [0., 0.2, 0.3, 0.6, 1., 0.875];
const A: [&[f64]; 6] = [
    &[],
    &[0.2],
    &[3. / 40., 9. / 40.],
    &[0.3, -0.9, 1.2],
    &[-11. / 54., 2.5, -70. / 27., 35. / 27.],
    &[
        1631. / 55296.,
        175. / 512.,
        575. / 13824.,
        44275. / 110592.,
        253. / 4096.,
    ],
];
const B: [f64; 6] = [37. / 378., 0., 250. / 621., 125. / 594., 0., 512. / 1771.];
const E: [f64; 6] = [
    B[0] - 2825. / 27648.,
    0.,
    B[2] - 18575. / 48384.,
    B[3] - 13525. / 55296.,
    -277. / 14336.,
    B[5] - 0.25,
];
type Stop = (Termination, String);

fn failed(message: &str) -> Stop {
    (Termination::NumericalFailure, message.to_owned())
}

pub(crate) struct Stepper {
    settings: Settings,
    guess: f64,
    y: Vec<f64>,
    scale: Vec<f64>,
    stage: Vec<f64>,
    k: [Vec<f64>; 6],
    evaluator: Workspace,
    calls_limit: usize,
    pub calls: usize,
    pub accepted: usize,
}

impl Stepper {
    pub fn new(settings: Settings, n: usize, calls_limit: usize) -> Self {
        Self {
            settings,
            guess: settings.dt,
            y: vec![0.; n],
            scale: vec![0.; n],
            stage: vec![0.; n],
            k: std::array::from_fn(|_| vec![0.; n]),
            evaluator: Workspace::default(),
            calls_limit,
            calls: 0,
            accepted: 0,
        }
    }

    fn rhs(
        &mut self,
        exp: &Experiment,
        time: f64,
        stage: usize,
        cancel: &AtomicBool,
    ) -> Result<(), Stop> {
        if cancel.load(Ordering::Relaxed) {
            return Err((
                Termination::Cancelled,
                "QUALRK cancelled between RHS evaluations".into(),
            ));
        }
        if self.calls >= self.calls_limit {
            return Err(failed("QUALRK exceeded its RHS work budget"));
        }
        self.calls += 1;
        exp.evaluate(
            time,
            if stage == 0 { &self.y } else { &self.stage },
            &mut self.k[stage],
            &mut self.evaluator,
        )
        .map_err(|e| (Termination::NumericalFailure, e.to_string()))
    }

    fn trial(
        &mut self,
        exp: &Experiment,
        time: f64,
        h: f64,
        cancel: &AtomicBool,
    ) -> Result<f64, Stop> {
        for stage in 1..6 {
            for (i, dst) in self.stage.iter_mut().enumerate() {
                // Preserve the historical multiplication order for the first stage.
                let delta = if stage == 1 {
                    0.2 * h * self.k[0][i]
                } else {
                    h * A[stage]
                        .iter()
                        .zip(&self.k)
                        .map(|(a, k)| a * k[i])
                        .sum::<f64>()
                };
                *dst = self.y[i] + delta;
            }
            self.rhs(exp, time + C[stage] * h, stage, cancel)?;
        }
        let mut maximum = 0_f64;
        for (i, out) in self.stage.iter_mut().enumerate() {
            let weighted = |weights: &[f64; 6]| {
                weights
                    .iter()
                    .zip(&self.k)
                    .filter(|(w, _)| **w != 0.)
                    .map(|(w, k)| w * k[i])
                    .sum::<f64>()
            };
            *out = self.y[i] + h * weighted(&B);
            let error = (h * weighted(&E) / self.scale[i]).abs();
            if !out.is_finite() || !error.is_finite() {
                return Err(failed("nonfinite QUALRK estimate"));
            }
            maximum = maximum.max(error);
        }
        Ok(maximum / self.settings.tol)
    }

    /// State and output time are committed only after reaching the requested
    /// observation. XPPAUT retains the preceding output interval on a failure.
    pub fn interval(
        &mut self,
        exp: &Experiment,
        start: f64,
        end: f64,
        state: &mut [f64],
        cancel: &AtomicBool,
    ) -> Result<(), Stop> {
        if self.settings.dt.abs() < self.settings.dtmin {
            return Err(failed("QUALRK output DT below DTMIN"));
        }
        self.y.copy_from_slice(state);
        let mut time = start;
        let mut h = self.guess.copysign(end - start);
        for _ in 0..100_000 {
            self.rhs(exp, time, 0, cancel)?;
            // This scale is computed before endpoint clipping and is held
            // fixed across all rejected trials of the same internal step.
            for (i, scale) in self.scale.iter_mut().enumerate() {
                *scale = self.y[i].abs() + (self.k[0][i] * h).abs() + 1e-30;
                if !scale.is_finite() {
                    return Err(failed("nonfinite QUALRK error scale"));
                }
            }
            if (time + h - end) * (time + h - start) > 0. {
                h = end - time;
            }
            let error = loop {
                if time + h == time || !(time + h).is_finite() {
                    return Err(failed("QUALRK internal time cannot advance"));
                }
                let error = self.trial(exp, time, h, cancel)?;
                if error <= 1. {
                    break error;
                }
                let reduced = 0.9 * h * error.powf(-0.25);
                h = reduced.abs().max(0.1 * h.abs()).copysign(h);
            };
            time += h;
            self.accepted += 1;
            self.y.copy_from_slice(&self.stage);
            h = if error > 1.89e-4 {
                0.9 * h * error.powf(-0.2)
            } else {
                5. * h
            };
            if (time - end) * (end - start) >= 0. {
                self.guess = h.copysign(end - start);
                state.copy_from_slice(&self.y);
                return Ok(());
            }
            if h.abs() <= self.settings.dtmin {
                return Err(failed("QUALRK proposed internal step at or below DTMIN"));
            }
        }
        Err(failed(
            "QUALRK exceeded 100000 internal steps within an output interval",
        ))
    }
}

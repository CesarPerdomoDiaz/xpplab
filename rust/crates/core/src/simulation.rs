use crate::{expression::Workspace, Error, Model};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};

const MAX_STEPS: usize = 1_000_000;
const MAX_OUTPUT_VALUES: usize = 4_000_000; // Includes time, at most 32 MB of f64 samples.
const MAX_INSTRUCTIONS: u64 = 128_000_000;

#[derive(Debug)]
pub struct Trajectory {
    pub times: Vec<f64>,
    /// State values in row-major order, with model.states().len() entries per sample.
    pub values: Vec<f64>,
    pub steps: usize,
    pub rhs_evaluations: usize,
}

/// Only the immutable model is shared. Each integration starts from these owned
/// parameters and initial conditions and has its own evaluator and RK4 workspace.
#[derive(Debug)]
pub struct Experiment {
    model: Arc<Model>,
    parameters: Vec<f64>,
    initials: Vec<f64>,
}

fn set(names: &[String], target: &mut [f64], name: &str, value: f64) -> Result<(), Error> {
    let i = names
        .iter()
        .position(|v| v.eq_ignore_ascii_case(name))
        .ok_or_else(|| Error::new(format!("unknown name '{name}'")))?;
    if !value.is_finite() {
        return Err(Error::new("override value must be finite"));
    }
    target[i] = value;
    Ok(())
}

impl Experiment {
    pub fn new(model: Arc<Model>) -> Self {
        Self {
            parameters: model.parameter_values().to_vec(),
            initials: model.initial_values().to_vec(),
            model,
        }
    }

    pub fn initial_values(&self) -> &[f64] {
        &self.initials
    }
    pub fn parameter_values(&self) -> &[f64] {
        &self.parameters
    }

    pub fn set_parameter(&mut self, name: &str, value: f64) -> Result<(), Error> {
        set(self.model.parameters(), &mut self.parameters, name, value)
    }

    pub fn set_initial(&mut self, name: &str, value: f64) -> Result<(), Error> {
        set(self.model.states(), &mut self.initials, name, value)
    }

    fn evaluate(
        &self,
        time: f64,
        state: &[f64],
        out: &mut [f64],
        work: &mut Workspace,
    ) -> Result<(), Error> {
        if !time.is_finite() || state.iter().any(|v| !v.is_finite()) {
            return Err(Error::new(format!(
                "nonfinite time or state evaluating RHS at t={time}"
            )));
        }
        for (i, program) in self.model.equations.iter().enumerate() {
            out[i] = work
                .evaluate(program, time, state, &self.parameters)
                .ok_or_else(|| {
                    Error::new(format!(
                        "nonfinite expression in equation '{}' at t={time}",
                        self.model.states()[i]
                    ))
                })?;
        }
        Ok(())
    }

    /// Evaluate into caller-owned storage. On failure discard the output buffer.
    pub fn rhs_into(&self, time: f64, state: &[f64], out: &mut [f64]) -> Result<(), Error> {
        if state.len() != self.initials.len() || out.len() != state.len() {
            return Err(Error::new(
                "RHS buffer length does not match model state count",
            ));
        }
        self.evaluate(time, state, out, &mut Workspace::default())
    }

    pub fn rhs(&self, time: f64, state: &[f64]) -> Result<Vec<f64>, Error> {
        let mut out = vec![0.0; self.initials.len()];
        self.rhs_into(time, state, &mut out)?;
        Ok(out)
    }

    /// A successful run returns exactly steps + 1 complete samples. Cancellation and
    /// numerical failures discard partial output and leave the experiment reusable.
    pub fn integrate(
        &self,
        dt: f64,
        steps: usize,
        cancelled: &AtomicBool,
    ) -> Result<Trajectory, Error> {
        let n = self.initials.len();
        let settings = self.model.settings();
        if !(dt.is_finite() && dt > 0.0) {
            return Err(Error::new("forward RK4 requires a finite positive dt"));
        }
        if steps > MAX_STEPS
            || steps + 1 > settings.maxstor
            || steps + 1 > MAX_OUTPUT_VALUES / (n + 1)
            || 4 * steps as u64 * self.model.instructions_per_rhs as u64 > MAX_INSTRUCTIONS
        {
            return Err(Error::new(
                "integration exceeds step, maxstor, output or work limit",
            ));
        }
        if cancelled.load(Ordering::Relaxed) {
            return Err(Error::new("integration cancelled before step 1"));
        }
        let check_sample = |state: &[f64], step, time| {
            if let Some(i) = state
                .iter()
                .position(|v| !v.is_finite() || v.abs() > settings.bound)
            {
                Err(Error::new(format!(
                    "nonfinite or out-of-bound state '{}' at step {step}, t={time}",
                    self.model.states()[i]
                )))
            } else {
                Ok(())
            }
        };
        let mut time = settings.t0;
        let mut state = self.initials.clone();
        check_sample(&state, 0, time)?;
        let mut times = Vec::with_capacity(steps + 1);
        let mut values = Vec::with_capacity((steps + 1) * n);
        times.push(time);
        values.extend_from_slice(&state);
        let mut work = Workspace::default();
        let mut accum = vec![0.0; n];
        let mut stage = vec![0.0; n];
        let mut derivative = vec![0.0; n];

        for step in 1..=steps {
            if cancelled.load(Ordering::Relaxed) {
                return Err(Error::new(format!(
                    "integration cancelled before step {step}"
                )));
            }
            let midpoint = time + 0.5 * dt;
            let next_time = time + dt;
            if !next_time.is_finite() || next_time <= time {
                return Err(Error::new(format!(
                    "time cannot advance at step {step}, t={time}"
                )));
            }
            // Bard Ermentrout's one_step_rk4 in engine/xppaut/odesol2.c.
            // Preserve the accumulation order and the placement of the factors of 1/2.
            self.evaluate(time, &state, &mut derivative, &mut work)?;
            for i in 0..n {
                accum[i] = state[i] + dt * derivative[i] / 6.0;
                stage[i] = state[i] + dt * derivative[i] * 0.5;
            }
            self.evaluate(midpoint, &stage, &mut derivative, &mut work)?;
            for i in 0..n {
                accum[i] += dt * derivative[i] / 3.0;
                stage[i] = state[i] + 0.5 * dt * derivative[i];
            }
            self.evaluate(midpoint, &stage, &mut derivative, &mut work)?;
            for i in 0..n {
                accum[i] += dt * derivative[i] / 3.0;
                stage[i] = state[i] + dt * derivative[i];
            }
            self.evaluate(next_time, &stage, &mut derivative, &mut work)?;
            for i in 0..n {
                state[i] = accum[i] + dt * derivative[i] / 6.0;
            }
            check_sample(&state, step, next_time)?;
            time = next_time;
            times.push(time);
            values.extend_from_slice(&state);
        }
        Ok(Trajectory {
            times,
            values,
            steps,
            rhs_evaluations: steps * 4,
        })
    }
}

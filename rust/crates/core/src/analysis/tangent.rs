//! Shared work accounting and classical RK4 stages for smooth augmented systems.
use crate::{simulation::MAX_INSTRUCTIONS, Error, Experiment};
use std::sync::atomic::{AtomicBool, Ordering};

pub(super) struct Work<'a> {
    cancel: &'a AtomicBool,
    remaining: u64,
    pub evaluations: usize,
    /// Simultaneous endpoint and midpoint derivative buffers for Lobatto.
    /// Variational shooting reuses the first one for every RK4 stage.
    pub(super) jacobians: [super::dual::Jacobian; 3],
    evaluator: Option<Box<crate::RhsWorkspace>>,
}
impl<'a> Work<'a> {
    pub fn new(cancel: &'a AtomicBool) -> Self {
        Self {
            cancel,
            remaining: MAX_INSTRUCTIONS,
            evaluations: 0,
            jacobians: Default::default(),
            evaluator: None,
        }
    }
    pub fn check(&self) -> Result<(), Error> {
        if self.cancel.load(Ordering::Relaxed) {
            return Err(Error::new("variational analysis cancelled"));
        }
        if self.remaining == 0 {
            return Err(Error::new("variational analysis work budget exceeded"));
        }
        Ok(())
    }
    /// The caller charges the whole interval or stage, including any
    /// derivatives. Keep scalar scratch private to this variational solve.
    pub(super) fn autonomous_rhs(
        &mut self,
        exp: &Experiment,
        state: &[f64],
        out: &mut [f64],
    ) -> Result<(), Error> {
        let workspace = self.evaluator.get_or_insert_with(Default::default);
        exp.rhs_with_workspace(0., state, out, workspace)
    }
    /// Cost of all charged field operations, including directional derivatives.
    pub fn units(&self) -> u64 {
        MAX_INSTRUCTIONS - self.remaining
    }
    pub fn charge(&mut self, exp: &Experiment, cost: usize) -> Result<(), Error> {
        self.check()?;
        let count = exp.model().instructions_per_rhs.max(1) as u64 * cost as u64;
        if count > self.remaining {
            self.remaining = 0;
            return Err(Error::new("variational analysis work budget exceeded"));
        }
        self.remaining -= count;
        self.evaluations += 1;
        Ok(())
    }
}

pub(super) struct Rk4 {
    k: Vec<f64>,
    accum: Vec<f64>,
    temp: Vec<f64>,
}
impl Rk4 {
    pub fn new(len: usize) -> Self {
        Self {
            k: vec![0.; len],
            accum: vec![0.; len],
            temp: vec![0.; len],
        }
    }
    pub fn step(
        &mut self,
        time: f64,
        h: f64,
        y: &mut [f64],
        mut field: impl FnMut(f64, &[f64], &mut [f64]) -> Result<(), Error>,
    ) -> Result<(), Error> {
        for (stage, weight) in [(0, 1.), (1, 2.), (2, 2.), (3, 1.)] {
            let time = match stage {
                0 => time,
                3 => time + h,
                _ => time + 0.5 * h,
            };
            field(time, if stage == 0 { y } else { &self.temp }, &mut self.k)?;
            let shift = if stage == 2 { h } else { 0.5 * h };
            for (j, v) in y.iter().enumerate() {
                // Scale before summation to avoid overflowing a representable RK update.
                let increment = (weight / 6.) * (h * self.k[j]);
                if stage == 0 {
                    self.accum[j] = increment;
                } else {
                    self.accum[j] += increment;
                }
                if stage < 3 {
                    self.temp[j] = v + shift * self.k[j];
                }
            }
        }
        for (v, d) in y.iter_mut().zip(&self.accum) {
            *v += d;
        }
        if !y.iter().all(|v| v.is_finite()) {
            return Err(Error::new("nonfinite variational RK4 endpoint"));
        }
        Ok(())
    }
}

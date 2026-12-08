use super::{Error, Experiment};
use crate::{analysis::dual, expression::Workspace, simulation::MAX_INSTRUCTIONS};
use std::sync::atomic::{AtomicBool, Ordering};

pub(super) struct Work<'a> {
    pub cancel: &'a AtomicBool,
    remaining: u64,
    pub evaluations: usize,
}

impl<'a> Work<'a> {
    pub fn new(cancel: &'a AtomicBool) -> Self {
        Self {
            cancel,
            remaining: MAX_INSTRUCTIONS,
            evaluations: 0,
        }
    }

    pub fn check(&self) -> Result<(), Error> {
        if self.cancel.load(Ordering::Relaxed) {
            return Err(Error::new("periodic analysis cancelled"));
        }
        if self.remaining == 0 {
            return Err(Error::new("periodic analysis work budget exceeded"));
        }
        Ok(())
    }

    pub fn charge(&mut self, exp: &Experiment, cost: usize) -> Result<(), Error> {
        self.check()?;
        let count = exp.model().instructions_per_rhs.max(1) as u64 * cost as u64;
        if count > self.remaining {
            self.remaining = 0;
            return Err(Error::new("periodic analysis work budget exceeded"));
        }
        self.remaining -= count;
        self.evaluations += 1;
        Ok(())
    }
}

pub(super) struct Flow {
    pub end: Vec<f64>,
    pub matrix: Vec<Vec<f64>>,
    pub dperiod: Vec<f64>,
    pub divergence: f64,
    pub samples: Vec<Vec<f64>>,
}

// Integrate on s = t/T, so the mesh stays fixed as Newton varies T. In
// addition to the monodromy, differentiate the actual RK4 endpoint with
// respect to T. This differs slightly from substituting f(endpoint).
struct Field<'a, 'b> {
    exp: &'a Experiment,
    period: f64,
    n: usize,
    variational: bool,
    budget: &'a mut Work<'b>,
    evaluator: Workspace,
}

impl Field<'_, '_> {
    fn stage(&mut self, y: &[f64], out: &mut [f64]) -> Result<(), Error> {
        let n = self.n;
        self.budget
            .charge(self.exp, if self.variational { n + 1 } else { 1 })?;
        self.exp
            .evaluate(0., &y[..n], &mut out[..n], &mut self.evaluator)?;
        if self.variational {
            let jac = dual::jacobian(self.exp, 0., &y[..n])?;
            let stride = n + 1;
            for (i, row) in jac.iter().enumerate() {
                for col in 0..stride {
                    let product: f64 = row
                        .iter()
                        .enumerate()
                        .map(|(k, j)| j * y[n + k * stride + col])
                        .sum();
                    out[n + i * stride + col] =
                        self.period * product + if col == n { out[i] } else { 0. };
                }
            }
            *out.last_mut().unwrap() = self.period * (0..n).map(|i| jac[i][i]).sum::<f64>();
        }
        for f in &mut out[..n] {
            *f *= self.period;
        }
        if out.iter().all(|v| v.is_finite()) {
            Ok(())
        } else {
            Err(Error::new("nonfinite variational flow"))
        }
    }
}

pub(super) fn integrate(
    exp: &Experiment,
    state: &[f64],
    period: f64,
    steps: usize,
    variational: bool,
    budget: &mut Work<'_>,
) -> Result<Flow, Error> {
    if !period.is_finite() || period <= 0. || state.iter().any(|v| !v.is_finite()) {
        return Err(Error::new(
            "periodic integration needs finite coordinates and a positive period",
        ));
    }
    let n = state.len();
    let mut y = state.to_vec();
    if variational {
        y.resize(n + n * (n + 1) + 1, 0.);
        for i in 0..n {
            y[n + i * (n + 1) + i] = 1.;
        }
    }
    let mut field = Field {
        exp,
        period,
        n,
        variational,
        budget,
        evaluator: Workspace::default(),
    };
    let mut k = vec![0.; y.len()];
    let mut accum = k.clone();
    let mut temp = y.clone();
    let mut samples = Vec::new();
    if variational {
        samples.reserve(steps + 1);
        samples.push(state.to_vec());
    }
    let h = 1. / steps as f64;
    for _ in 0..steps {
        for (stage, weight) in [(0, 1.), (1, 2.), (2, 2.), (3, 1.)] {
            field.stage(if stage == 0 { &y } else { &temp }, &mut k)?;
            let shift = if stage == 2 { h } else { 0.5 * h };
            for j in 0..y.len() {
                // Scale before summation to avoid overflowing a representable RK update.
                let increment = (weight / 6.) * (h * k[j]);
                if stage == 0 {
                    accum[j] = increment;
                } else {
                    accum[j] += increment;
                }
                if stage < 3 {
                    temp[j] = y[j] + shift * k[j];
                }
            }
        }
        for (v, d) in y.iter_mut().zip(&accum) {
            *v += d;
        }
        if !y.iter().all(|v| v.is_finite()) {
            return Err(Error::new("nonfinite periodic RK4 endpoint"));
        }
        if variational {
            samples.push(y[..n].to_vec());
        }
    }
    let mut flow = Flow {
        end: y[..n].to_vec(),
        matrix: Vec::new(),
        dperiod: Vec::new(),
        divergence: 0.,
        samples,
    };
    if variational {
        for row in y[n..y.len() - 1].chunks_exact(n + 1) {
            flow.matrix.push(row[..n].to_vec());
            flow.dperiod.push(row[n]);
        }
        flow.divergence = *y.last().unwrap();
    }
    Ok(flow)
}

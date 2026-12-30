use super::{Error, Experiment};
use crate::analysis::tangent::{Rk4, Work};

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
}

impl Field<'_, '_> {
    fn stage(&mut self, y: &[f64], out: &mut [f64]) -> Result<(), Error> {
        let n = self.n;
        self.budget
            .charge(self.exp, if self.variational { n + 1 } else { 1 })?;
        self.budget
            .autonomous_rhs(self.exp, &y[..n], &mut out[..n])?;
        if self.variational {
            let jac = self.budget.jacobians[0].evaluate(self.exp, 0., &y[..n])?;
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
    advance(exp, state, period, steps, variational, variational, budget)
}

/// Variational flow at the interval endpoint, without a sample table.
pub(super) fn propagate_segment(
    exp: &Experiment,
    state: &[f64],
    period: f64,
    steps: usize,
    budget: &mut Work<'_>,
) -> Result<Flow, Error> {
    advance(exp, state, period, steps, true, false, budget)
}

fn advance(
    exp: &Experiment,
    state: &[f64],
    period: f64,
    steps: usize,
    variational: bool,
    retain_samples: bool,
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
    };
    let mut rk = Rk4::new(y.len());
    let mut samples = Vec::new();
    if retain_samples {
        samples.reserve(steps + 1);
        samples.push(state.to_vec());
    }
    let h = 1. / steps as f64;
    for _ in 0..steps {
        rk.step(0., h, &mut y, |_, y, out| field.stage(y, out))?;
        if retain_samples {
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

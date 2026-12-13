//! Single shooting for smooth autonomous ordinary differential equations.
//! All coordinates, periods and arclengths are in the source model's units.
use super::{norm, solve, spectrum};
use crate::{Dynamics, Error, Experiment, Method};
use std::sync::atomic::AtomicBool;

mod branch;
pub mod collocation;
pub mod doubling;
use super::dual::jacobian as dual_jacobian;
mod flow;
pub mod hopf;
pub mod mesh_branch;
pub mod multiple;
pub mod phase;
mod sparse;
use super::tangent::Work;
pub use branch::{
    continue_orbits, resume_orbits, BranchOptions, Localized, PeriodicBranch, PeriodicPoint,
    Restart, SpecialPoint,
};
use flow::{integrate, Flow};

#[derive(Debug, Copy, Clone)]
pub struct ShootingOptions {
    /// Equal classical RK4 steps per trial period.
    pub steps: usize,
    /// Absolute infinity-norm tolerance for closure, phase and arclength residuals.
    pub tolerance: f64,
    pub max_iterations: usize,
}

impl Default for ShootingOptions {
    fn default() -> Self {
        Self {
            steps: 256,
            tolerance: 1e-9,
            max_iterations: 12,
        }
    }
}

#[derive(Debug)]
pub struct PeriodicOrbit {
    pub state: Vec<f64>,
    pub period: f64,
    pub residual: f64,
    pub phase_residual: f64,
    pub iterations: usize,
    pub monodromy: Vec<Vec<f64>>,
    pub multipliers: Vec<(f64, f64)>,
    pub neutral_index: usize,
    pub neutral_error: f64,
    pub neutral_flow_error: f64,
    pub stability: &'static str,
    pub times: Vec<f64>,
    pub samples: Vec<Vec<f64>>,
    pub divergence_integral: f64,
    /// Number of field evaluations including augmented RK stages and phase checks.
    pub evaluations: usize,
    /// Directional speed through the unit phase normal.
    pub phase_slope: f64,
    /// Infinity-norm condition number of the fixed-parameter bordered system.
    pub bordered_condition: Option<f64>,
}

fn dot(x: &[f64], y: &[f64]) -> f64 {
    x.iter().zip(y).map(|(x, y)| x * y).sum()
}
fn magnitude(x: &[f64]) -> f64 {
    x.iter().fold(0.0_f64, |acc, &v| acc.hypot(v))
}
fn offset(x: &[f64], origin: &[f64], direction: &[f64]) -> f64 {
    x.iter()
        .zip(origin)
        .zip(direction)
        .map(|((v, r), d)| (v - r) * d)
        .sum()
}

#[derive(Clone)]
struct Phase {
    seed: Vec<f64>,
    normal: Vec<f64>,
}

impl Phase {
    fn new(
        exp: &Experiment,
        seed: &[f64],
        period: f64,
        options: ShootingOptions,
        work: &mut Work<'_>,
    ) -> Result<Self, Error> {
        if exp.model().dynamics() != Dynamics::Ordinary
            || exp.model().uses_time()
            || exp.model().settings().method == Method::Discrete
            || !(2..=8).contains(&seed.len())
            || seed.len() != exp.model().states().len()
        {
            return Err(Error::new(
                "shooting requires a smooth autonomous ODE with two through eight states",
            ));
        }
        if seed.iter().any(|v| !v.is_finite())
            || !period.is_finite()
            || period <= 0.
            || !(32..=8192).contains(&options.steps)
            || !(1..=24).contains(&options.max_iterations)
            || !options.tolerance.is_finite()
            || !(1e-14..=1e-3).contains(&options.tolerance)
        {
            return Err(Error::new("shooting requires a finite seed, positive period, 32..8192 steps, tolerance 1e-14..1e-3 and 1..24 iterations"));
        }
        work.charge(exp, 1)?;
        let mut normal = exp.rhs(0., seed)?;
        let speed = magnitude(&normal);
        if !speed.is_finite() || speed == 0. {
            return Err(Error::new("phase cannot be defined at an equilibrium"));
        }
        for v in &mut normal {
            *v /= speed;
        }
        Ok(Self {
            seed: seed.to_vec(),
            normal,
        })
    }
}

// A Varying field always selects the complete point's parameter before any RHS.
enum Field<'a> {
    Fixed(&'a Experiment),
    Varying(&'a mut Experiment, &'a str),
}
impl Field<'_> {
    fn at(&mut self, z: &[f64], n: usize) -> Result<&Experiment, Error> {
        match self {
            Self::Fixed(exp) => Ok(exp),
            Self::Varying(exp, name) => {
                exp.set_parameter(name, z[n + 1])?;
                Ok(exp)
            }
        }
    }
}

struct System<'a> {
    phase: &'a Phase,
    options: ShootingOptions,
    // These local bounds exclude the zero-period root. Branch predictors use
    // the previous corrected period as their local period scale.
    period_scale: f64,
    plane: Option<(&'a [f64], &'a [f64])>,
}

impl System<'_> {
    fn propagate(
        &self,
        field: &mut Field<'_>,
        z: &[f64],
        variational: bool,
        work: &mut Work<'_>,
    ) -> Result<Flow, Error> {
        let n = self.phase.seed.len();
        let period = z[n];
        if !(0.5..=2.).contains(&(period / self.period_scale)) || z.iter().any(|v| !v.is_finite()) {
            return Err(Error::new(
                "trial left the local shooting period or coordinate range",
            ));
        }
        integrate(
            field.at(z, n)?,
            &z[..n],
            period,
            self.options.steps,
            variational,
            work,
        )
    }

    fn residual(&self, z: &[f64], flow: &Flow) -> Result<Vec<f64>, Error> {
        let n = self.phase.seed.len();
        let mut r: Vec<_> = flow.end.iter().zip(z).map(|(x, start)| x - start).collect();
        r.push(offset(&z[..n], &self.phase.seed, &self.phase.normal));
        if let Some((prediction, tangent)) = self.plane {
            r.push(offset(z, prediction, tangent));
        }
        if r.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite shooting residual"));
        }
        Ok(r)
    }

    fn matrix(
        &self,
        field: &mut Field<'_>,
        z: &[f64],
        mut matrix: Vec<Vec<f64>>,
        work: &mut Work<'_>,
    ) -> Result<Vec<Vec<f64>>, Error> {
        let n = self.phase.seed.len();
        if let Some((_, tangent)) = self.plane {
            let p = z[n + 1];
            let h = f64::EPSILON.cbrt() * p.abs().max(1.);
            let mut probe = z.to_vec();
            probe[n + 1] = p + h;
            let upper = self.propagate(field, &probe, false, work)?.end;
            let hi = probe[n + 1];
            probe[n + 1] = p - h;
            let lower = self.propagate(field, &probe, false, work)?.end;
            let width = hi - probe[n + 1];
            for i in 0..n {
                matrix[i].push((upper[i] - lower[i]) / width);
            }
            matrix[n].push(0.);
            matrix.push(tangent.to_vec());
            field.at(z, n)?;
        }
        Ok(matrix)
    }

    fn correct(
        &self,
        field: &mut Field<'_>,
        mut z: Vec<f64>,
        work: &mut Work<'_>,
    ) -> Result<(Vec<f64>, Flow, usize), Error> {
        for iter in 0..=self.options.max_iterations {
            let flow = self.propagate(field, &z, true, work)?;
            let r = self.residual(&z, &flow)?;
            let score = norm(&r);
            if score <= self.options.tolerance {
                return Ok((z, flow, iter));
            }
            if iter == self.options.max_iterations {
                return Err(Error::new(format!(
                    "shooting Newton iteration limit at residual {score:e}"
                )));
            }
            let step = solve(
                self.matrix(field, &z, fixed_matrix(self.phase, &flow), work)?,
                r,
            )?;
            let mut factor = 1.;
            let mut accepted = None;
            for _ in 0..12 {
                let candidate: Vec<_> = z.iter().zip(&step).map(|(a, d)| a - factor * d).collect();
                if let Ok(trial) = self.propagate(field, &candidate, false, work) {
                    if self
                        .residual(&candidate, &trial)
                        .is_ok_and(|v| norm(&v) < score)
                    {
                        accepted = Some(candidate);
                        break;
                    }
                }
                work.check()?;
                factor *= 0.5;
            }
            z = accepted.ok_or_else(|| {
                Error::new(format!(
                    "shooting line search stalled at residual {score:e}"
                ))
            })?;
        }
        unreachable!()
    }
}

fn fixed_matrix(phase: &Phase, flow: &Flow) -> Vec<Vec<f64>> {
    let mut mat = flow.matrix.clone();
    for (i, row) in mat.iter_mut().enumerate() {
        row[i] -= 1.;
        row.push(flow.dperiod[i]);
    }
    let mut last = phase.normal.clone();
    last.push(0.);
    mat.push(last);
    mat
}

fn condition(matrix: Vec<Vec<f64>>) -> Option<f64> {
    let n = matrix.len();
    let mut inverse_rows = vec![0.; n];
    for j in 0..n {
        let mut unit = vec![0.; n];
        unit[j] = 1.;
        let col = solve(matrix.clone(), unit).ok()?;
        for (sum, v) in inverse_rows.iter_mut().zip(col) {
            *sum += v.abs();
        }
    }
    let norm_a = matrix
        .iter()
        .map(|r| r.iter().map(|v| v.abs()).sum::<f64>())
        .fold(0., f64::max);
    let value = norm_a * norm(&inverse_rows);
    value.is_finite().then_some(value)
}

fn report(
    exp: &Experiment,
    phase: &Phase,
    z: &[f64],
    flow: Flow,
    iterations: usize,
    tol: f64,
    work: &mut Work<'_>,
) -> Result<PeriodicOrbit, Error> {
    report_flow(exp, phase, z, flow, (iterations, tol), work, None)
}

struct ProjectedModes {
    multipliers: Vec<(f64, f64)>,
    peak: f64,
    sum: f64,
}

fn report_flow(
    exp: &Experiment,
    phase: &Phase,
    z: &[f64],
    flow: Flow,
    settings: (usize, f64),
    work: &mut Work<'_>,
    projected: Option<ProjectedModes>,
) -> Result<PeriodicOrbit, Error> {
    let (iterations, tol) = settings;
    let n = phase.seed.len();
    let state = z[..n].to_vec();
    let period = z[n];
    work.charge(exp, 1)?;
    let f = exp.rhs(0., &state)?;
    let speed = norm(&f);
    let phase_slope = dot(&f, &phase.normal);
    let mut extremes = [0f64; 2];
    for x in &flow.samples {
        let d = offset(x, &state, &phase.normal);
        extremes[0] = extremes[0].min(d);
        extremes[1] = extremes[1].max(d);
    }
    let threshold = 32. * tol + 128. * f64::EPSILON * norm(&state);
    if !phase_slope.is_finite()
        || phase_slope <= 1e-8 * speed
        || -extremes[0] <= threshold
        || extremes[1] <= threshold
    {
        return Err(Error::new(
            "orbit has unresolved excursion or is not transverse to the phase plane",
        ));
    }
    let residual = flow
        .end
        .iter()
        .zip(&state)
        .map(|(a, b)| (a - b).abs())
        .fold(0., f64::max);
    let segmented = projected.is_some();
    let (multipliers, local_transport, cumulative) = match projected {
        Some(modes) => (modes.multipliers, Some(modes.peak), modes.sum),
        None => (spectrum(&flow.matrix)?, None, 0.),
    };
    let error = |(r, i): (f64, f64)| (r - 1.).hypot(i);
    let neutral_index = (0..n)
        .min_by(|&i, &j| error(multipliers[i]).total_cmp(&error(multipliers[j])))
        .unwrap();
    let neutral_error = error(multipliers[neutral_index]);
    let direction: Vec<_> = f.iter().map(|x| x / speed).collect();
    let neutral_flow_error = local_transport.unwrap_or_else(|| {
        flow.matrix
            .iter()
            .zip(&direction)
            .map(|(row, d)| (dot(row, &direction) - d).abs())
            .fold(0., f64::max)
    });
    if !neutral_flow_error.is_finite() || !neutral_error.is_finite() {
        return Err(Error::new("unrepresentable Floquet diagnostic"));
    }
    // Multipliers describe a full period. Local transport errors can add
    // coherently, even when no individual segment trips the peak check.
    // This is a conservative resolution screen, not an eigenvalue bound.
    let margin = (32. * neutral_error.max(neutral_flow_error).max(cumulative))
        .max(1e-6)
        .max(128. * f64::EPSILON * flow.matrix.iter().map(|r| norm(r)).fold(0., f64::max));
    let transverse: Vec<_> = multipliers
        .iter()
        .enumerate()
        .filter(|(i, _)| *i != neutral_index)
        .map(|(_, m)| m.0.hypot(m.1))
        .collect();
    let stability = if neutral_error.max(neutral_flow_error) > 1e-4 {
        "unresolved"
    } else if transverse.iter().any(|v| *v > 1. + margin) {
        "unstable"
    } else if transverse.iter().all(|v| *v < 1. - margin) {
        "stable"
    } else {
        "unresolved"
    };
    let bordered_condition = if segmented {
        None
    } else {
        condition(fixed_matrix(phase, &flow))
    };
    let steps = flow.samples.len() - 1;
    let times = (0..=steps)
        .map(|i| (i as f64 / steps as f64) * period)
        .collect();
    Ok(PeriodicOrbit {
        period,
        residual,
        phase_residual: offset(&state, &phase.seed, &phase.normal).abs(),
        state,
        monodromy: flow.matrix,
        multipliers,
        neutral_index,
        neutral_error,
        neutral_flow_error,
        stability,
        iterations,
        samples: flow.samples,
        times,
        divergence_integral: flow.divergence,
        evaluations: work.evaluations,
        phase_slope,
        bordered_condition,
    })
}

/// Correct a periodic seed and period using an orthogonal phase condition.
/// A period seed near a multiple may return that multiple.
pub fn shoot(
    exp: &Experiment,
    seed: &[f64],
    period: f64,
    options: ShootingOptions,
    cancel: &AtomicBool,
) -> Result<PeriodicOrbit, Error> {
    shoot_with_work(exp, seed, period, options, &mut Work::new(cancel))
}

fn shoot_with_work(
    exp: &Experiment,
    seed: &[f64],
    period: f64,
    options: ShootingOptions,
    work: &mut Work<'_>,
) -> Result<PeriodicOrbit, Error> {
    let phase = Phase::new(exp, seed, period, options, work)?;
    let sys = System {
        phase: &phase,
        options,
        period_scale: period,
        plane: None,
    };
    let mut z = seed.to_vec();
    z.push(period);
    let (z, flow, iter) = sys.correct(&mut Field::Fixed(exp), z, work)?;
    report(exp, &phase, &z, flow, iter, options.tolerance, work)
}

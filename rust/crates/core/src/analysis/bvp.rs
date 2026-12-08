//! Finite-interval two-point shooting. The period and parameters are held fixed.
use crate::expression::Workspace;
use crate::simulation::{StepWorkspace, MAX_INSTRUCTIONS};
use crate::{Dynamics, Error, Experiment, Method};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Clone, Copy, Debug)]
pub struct Options {
    pub start: f64,
    pub end: f64,
    pub steps: usize,
    pub tolerance: f64,
    pub iterations: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Converged,
    Cancelled,
    WorkLimit,
    Bound,
    NumericalFailure,
    Singular,
    LineSearch,
    IterationLimit,
}
impl Status {
    pub fn name(self) -> &'static str {
        match self {
            Self::Converged => "converged",
            Self::Cancelled => "cancelled",
            Self::WorkLimit => "work_limit",
            Self::Bound => "bound",
            Self::NumericalFailure => "numerical_failure",
            Self::Singular => "singular",
            Self::LineSearch => "line_search_failed",
            Self::IterationLimit => "iteration_limit",
        }
    }
}

#[derive(Debug)]
pub struct Report {
    pub status: Status,
    pub message: Option<String>,
    pub iterations: usize,
    pub shots: usize,
    pub rhs_evaluations: usize,
    /// State of the most recent accepted shot at each physical mesh time.
    pub times: Vec<f64>,
    pub states: Vec<Vec<f64>>,
    /// Present only when that shot reached the prescribed right endpoint.
    pub residual: Option<Vec<f64>>,
}

struct Shot {
    times: Vec<f64>,
    states: Vec<Vec<f64>>,
    residual: Vec<f64>,
    failure: Option<(Status, String)>,
}

struct Driver<'a> {
    exp: &'a Experiment,
    opt: Options,
    cancel: &'a AtomicBool,
    remaining: u64,
    shots: usize,
    rhs: usize,
    work: StepWorkspace,
    boundary: Workspace,
}

impl Driver<'_> {
    fn charge(&mut self, cost: usize) -> Result<(), (Status, String)> {
        if self.cancel.load(Ordering::Relaxed) {
            return Err((Status::Cancelled, "boundary shooting cancelled".into()));
        }
        self.remaining = self.remaining.checked_sub(cost as u64).ok_or_else(|| {
            (
                Status::WorkLimit,
                "aggregate boundary shooting work limit reached".into(),
            )
        })?;
        Ok(())
    }
    fn shoot(&mut self, initial: &[f64], retain: bool) -> Shot {
        self.shots += 1;
        let mut shot = Shot {
            times: vec![],
            states: vec![],
            residual: vec![],
            failure: None,
        };
        let mut y = initial.to_vec();
        let o = self.opt;
        let h = (o.end - o.start) / o.steps as f64;
        let model = self.exp.model();
        let failure = (|| {
            for i in 0..=o.steps {
                self.charge(0)?;
                let t = if i == o.steps {
                    o.end
                } else {
                    o.start + h * i as f64
                };
                if y.iter()
                    .any(|v| !v.is_finite() || v.abs() > model.settings().bound)
                {
                    return Err((
                        Status::Bound,
                        format!("shot crossed the state bound at mesh point {i}"),
                    ));
                }
                if retain {
                    shot.times.push(t);
                    shot.states.push(y.clone());
                }
                if i < o.steps {
                    self.charge(4 * model.rhs_work_units())?;
                    self.exp
                        .advance(Method::Rk4, t, h, &mut y, &mut self.work, &mut self.rhs)
                        .map_err(|e| (Status::NumericalFailure, e.to_string()))?;
                }
            }
            // pp_shoot.c do_bc binds unprimed time/states and fixed values
            // at the left endpoint, and primed time/states at the right.
            self.charge(model.boundary_work)?;
            self.boundary.external.clone_from(&y);
            self.boundary.external.push(o.end);
            model
                .fixed_at(o.start, initial, self.exp.bindings(), &mut self.boundary)
                .map_err(|e| (Status::NumericalFailure, e.to_string()))?;
            let residual = model
                .boundaries
                .iter()
                .map(|p| {
                    model
                        .scalar(p, o.start, initial, self.exp.bindings(), &mut self.boundary)
                        .ok_or_else(|| {
                            (
                                Status::NumericalFailure,
                                "nonfinite boundary residual".into(),
                            )
                        })
                })
                .collect::<Result<Vec<_>, _>>()?;
            shot.residual = residual;
            Ok(())
        })()
        .err();
        shot.failure = failure;
        shot
    }
    fn finish(
        &self,
        shot: Shot,
        status: Status,
        message: Option<String>,
        iterations: usize,
    ) -> Report {
        Report {
            status,
            message,
            iterations,
            shots: self.shots,
            rhs_evaluations: self.rhs,
            times: shot.times,
            states: shot.states,
            residual: (!shot.residual.is_empty()).then_some(shot.residual),
        }
    }
}

/// Correct the initial values with centered endpoint sensitivities and a damped Newton step.
/// The experiment is immutable. A failed trial never replaces the last accepted trajectory.
pub fn solve(exp: &Experiment, opt: Options, cancel: &AtomicBool) -> Result<Report, Error> {
    let m = exp.model();
    let n = m.states().len();
    let span = opt.end - opt.start;
    let h = span / opt.steps as f64;
    if m.dynamics() != Dynamics::Ordinary
        || n == 0
        || n > 16
        || m.boundary_count() != n
        || !span.is_finite()
        || span == 0.
        || opt.start + h == opt.start
        || opt.end - h == opt.end
        || !(1..=16_384).contains(&opt.steps)
        || (opt.steps + 1) * n > 131_072
        || !(1..=32).contains(&opt.iterations)
        || !opt.tolerance.is_finite()
        || opt.tolerance <= 0.
    {
        return Err(Error::new("BVP needs 1..16 ordinary states, one condition per state, distinct finite endpoints, a bounded mesh and positive tolerance"));
    }
    let mut driver = Driver {
        exp,
        opt,
        cancel,
        remaining: MAX_INSTRUCTIONS,
        shots: 0,
        rhs: 0,
        work: StepWorkspace::new(n),
        boundary: Workspace::default(),
    };
    let mut guess = exp.initial_values().to_vec();
    let mut current = driver.shoot(&guess, true);
    if let Some((status, message)) = current.failure.take() {
        return Ok(driver.finish(current, status, Some(message), 0));
    }
    for iteration in 0..=opt.iterations {
        let norm = super::norm(&current.residual);
        if norm <= opt.tolerance {
            return Ok(driver.finish(current, Status::Converged, None, iteration));
        }
        if iteration == opt.iterations {
            return Ok(driver.finish(
                current,
                Status::IterationLimit,
                Some("Newton iteration limit reached".into()),
                iteration,
            ));
        }
        let mut matrix = vec![vec![0.; n]; n];
        for column in 0..n {
            let delta = f64::EPSILON.cbrt() * guess[column].abs().max(1.);
            let mut perturbed = guess.clone();
            perturbed[column] = guess[column] + delta;
            let plus = driver.shoot(&perturbed, false);
            if let Some((s, e)) = plus.failure {
                return Ok(driver.finish(current, s, Some(e), iteration));
            }
            let high = perturbed[column];
            perturbed[column] = guess[column] - delta;
            let minus = driver.shoot(&perturbed, false);
            if let Some((s, e)) = minus.failure {
                return Ok(driver.finish(current, s, Some(e), iteration));
            }
            let displacement = high - perturbed[column];
            for (row, (hi, lo)) in matrix
                .iter_mut()
                .zip(plus.residual.iter().zip(minus.residual))
            {
                row[column] = (hi - lo) / displacement;
            }
        }
        let correction = match super::solve(matrix, current.residual.iter().map(|x| -x).collect()) {
            Ok(v) => v,
            Err(e) => {
                return Ok(driver.finish(current, Status::Singular, Some(e.to_string()), iteration))
            }
        };
        let mut scale = 1.;
        let mut accepted = false;
        for _ in 0..12 {
            let trial: Vec<_> = guess
                .iter()
                .zip(&correction)
                .map(|(v, dx)| v + scale * dx)
                .collect();
            let next = driver.shoot(&trial, true);
            match next.failure {
                Some((s @ (Status::Cancelled | Status::WorkLimit), e)) => {
                    return Ok(driver.finish(current, s, Some(e), iteration))
                }
                None if super::norm(&next.residual) < norm => {
                    current = next;
                    guess = trial;
                    accepted = true;
                    break;
                }
                _ => scale *= 0.5,
            }
        }
        if !accepted {
            return Ok(driver.finish(
                current,
                Status::LineSearch,
                Some("no damped shot reduced the endpoint residual".into()),
                iteration,
            ));
        }
    }
    unreachable!()
}

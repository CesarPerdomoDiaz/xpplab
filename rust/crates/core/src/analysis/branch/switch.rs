//! Two-sided branch switching on a numerically verified affine family.
//! The orientation is a signed displacement along the state kernel. It does
//! not prescribe the direction of the parameter on either daughter arm.
use super::{coords, dot, BranchPoint, Error, Experiment, RhsBudget, Trace};
use crate::analysis::{dual, newton, norm, solve, spectrum};
use std::sync::atomic::{AtomicBool, Ordering};
mod parent;
mod reduction;

#[derive(Clone, Copy, Debug)]
pub struct SwitchOptions {
    /// Approximate critical parameter and symmetric search radius.
    pub candidate: f64,
    pub radius: f64,
    /// Outer signed kernel displacement used to initialize each arm.
    pub amplitude: f64,
    /// Positive arclength magnitude after the branch has been switched.
    pub ds: f64,
    /// Includes the outer corrected seed on each arm.
    pub points: usize,
    pub tolerance: f64,
}

#[derive(Debug)]
pub struct ParentSample {
    pub parameter: f64,
    pub state: Vec<f64>,
    pub residual: f64,
    pub eigenvalue: f64,
    /// Number of unstable modes after excluding the crossing eigenvalue.
    pub unstable_complement: usize,
}

#[derive(Debug)]
pub struct CriticalPoint {
    pub sample: ParentSample,
    pub width: f64,
    pub right: Vec<f64>,
    pub left: Vec<f64>,
    pub null_residual: f64,
    /// Symmetric eigenvalue slopes at half, quarter and eighth radius.
    pub crossing_slopes: [f64; 3],
    pub alpha: f64,
}

#[derive(Debug)]
pub struct Coefficients {
    pub amplitude: f64,
    pub quadratic: f64,
    pub cubic: f64,
    pub secant_quadratic: f64,
    pub secant_cubic: f64,
}

#[derive(Debug)]
pub struct Probe {
    pub amplitude: f64,
    pub predicted_parameter: f64,
    pub parameter: f64,
    pub state: Vec<f64>,
    pub residual: f64,
    pub parent_residual: f64,
    pub eigenvalue: f64,
    pub parameter_ratio: f64,
    pub mode_ratio: f64,
}

#[derive(Debug)]
pub struct Arm {
    /// Sign of the kernel displacement, independent of parameter direction.
    pub sign: i8,
    /// Initial parameter change from the crossing, not a tracing instruction.
    pub parameter_direction: i8,
    pub tangent_at_crossing: Vec<f64>,
    pub points: Vec<BranchPoint>,
    pub termination: &'static str,
    pub message: Option<String>,
}

#[derive(Debug)]
pub struct SwitchReport {
    pub parameter: String,
    pub options: SwitchOptions,
    /// In state order, dx/dp along the proposed affine parent.
    pub parent_slope: Vec<f64>,
    pub anchor_residual: Option<f64>,
    pub parent_samples: Vec<ParentSample>,
    pub critical: Option<CriticalPoint>,
    pub coefficients: Vec<Coefficients>,
    pub probes: Vec<Probe>,
    pub family: Option<&'static str>,
    pub arms: Vec<Arm>,
    pub stage: &'static str,
    pub termination: &'static str,
    pub message: Option<String>,
    pub work_units: u64,
    /// Cumulative work through each fully accepted pair, starting at ±A.
    pub paired_work: Vec<u64>,
}

struct Context<'a> {
    trace: Trace<'a>,
    options: SwitchOptions,
    anchor: Vec<f64>,
    origin: f64,
    slope: Vec<f64>,
    unstable_complement: Option<usize>,
}

fn length(values: &[f64]) -> f64 {
    values.iter().fold(0.0, |s, &x| s.hypot(x))
}

impl Context<'_> {
    fn parent(&self, parameter: f64) -> Result<Vec<f64>, Error> {
        let state: Vec<_> = self
            .anchor
            .iter()
            .zip(&self.slope)
            .map(|(x, slope)| x + slope * (parameter - self.origin))
            .collect();
        if !parameter.is_finite() || state.iter().any(|x| !x.is_finite()) {
            return Err(Error::new("affine parent is outside the numerical range"));
        }
        Ok(state)
    }

    fn set(&mut self, parameter: f64) -> Result<(), Error> {
        self.trace
            .exp
            .set_parameter(self.trace.parameter, parameter)
    }

    fn jacobian(&mut self, state: &[f64]) -> Result<Vec<Vec<f64>>, Error> {
        // Each state column is a separate forward AD evaluation.
        self.trace.budget.charge(state.len() as u64)?;
        dual::jacobian(self.trace.exp, self.trace.time, state)
    }

    fn displacement(&self, point: &BranchPoint, q: &[f64]) -> Result<f64, Error> {
        let base = self.parent(point.parameter)?;
        let value: f64 = point
            .equilibrium
            .state
            .iter()
            .zip(base)
            .zip(q)
            .map(|((x, b), q)| (x - b) * q)
            .sum();
        value
            .is_finite()
            .then_some(value)
            .ok_or_else(|| Error::new("unrepresentable daughter displacement"))
    }

    fn advance(&mut self, last: &BranchPoint, sign: f64, q: &[f64]) -> Result<BranchPoint, Error> {
        let z = coords(last);
        let direction = &last.tangent;
        let prior = sign * self.displacement(last, q)?;
        let mut step = self.options.ds;
        for retry in 0..=6 {
            self.trace.budget.charge(0)?;
            let predictor: Vec<_> = z.iter().zip(direction).map(|(x, t)| x + step * t).collect();
            let trial = self
                .trace
                .correct(&predictor, direction, step)
                .and_then(|p| {
                    let delta: Vec<_> = coords(&p).iter().zip(&z).map(|(a, b)| a - b).collect();
                    let progress = dot(&delta, direction);
                    let next = sign * self.displacement(&p, q)?;
                    if !progress.is_finite()
                        || progress <= 0.
                        || (progress - step).abs() > self.trace.tol * 4.
                        || length(&delta) > 1.5 * step
                        || dot(direction, &p.tangent) < 0.5
                        || next <= prior
                        || next > 2.5 * prior
                    {
                        return Err(Error::new(
                            "could not advance on the same oriented daughter arm",
                        ));
                    }
                    self.verify_regular(&p)?;
                    if parent::unstable(&last.equilibrium.eigenvalues)
                        != parent::unstable(&p.equilibrium.eigenvalues)
                    {
                        return Err(Error::new("unstable dimension changed on a daughter arm"));
                    }
                    self.parent_check(p.parameter)?;
                    Ok(p)
                });
            match trial {
                Ok(point) => return Ok(point),
                Err(e) if retry == 6 => return Err(e),
                Err(_) => step *= 0.5,
            }
        }
        unreachable!()
    }

    fn run(&mut self, out: &mut SwitchReport) -> Result<(), Error> {
        let allowance = self.trace.budget.calls;
        let cost = self.trace.exp.model().instructions_per_rhs.max(1) as u64;
        out.critical = Some(self.locate(out)?);
        let critical = out.critical.as_ref().unwrap();
        out.stage = "reduction";
        let reduction = self.reduce(critical, &mut out.coefficients)?;
        out.stage = "daughter_correction";
        // Publish neither arm unless all three nested probes on both sides
        // have passed. Keep the individual checks on an unresolved attempt.
        out.arms = self.seeds(critical, &reduction, &mut out.probes)?;
        out.family = Some(reduction.kind);
        out.stage = "continuation";
        out.paired_work
            .push((allowance - self.trace.budget.calls) * cost);
        // Alternate arms under one shared budget. Regular continuation
        // failures are local. Global cancellation or exhaustion stops both.
        for _ in 1..self.options.points {
            for arm in &mut out.arms {
                if arm.termination != "tracing" {
                    continue;
                }
                match self.advance(arm.points.last().unwrap(), arm.sign as f64, &critical.right) {
                    Ok(p) => arm.points.push(p),
                    Err(e) => {
                        self.trace.budget.charge(0)?;
                        arm.termination = "correction_failure";
                        arm.message = Some(e.to_string());
                    }
                }
            }
            if out.arms.iter().all(|a| a.termination == "tracing") {
                out.paired_work
                    .push((allowance - self.trace.budget.calls) * cost);
            } else if out.arms.iter().all(|a| a.termination != "tracing") {
                break;
            }
        }
        for arm in &mut out.arms {
            if arm.termination == "tracing" {
                arm.termination = "completed";
            }
        }
        if out.arms.iter().all(|a| a.termination == "completed") {
            out.termination = "completed";
            out.stage = "completed";
        } else {
            out.termination = "partial";
            out.message = Some("inspect each arm because one or both stopped early".into());
        }
        Ok(())
    }
}

/// Test a candidate on the affine parent through the original initial state
/// and parameter, then follow both signed arms. All input values are preserved.
/// An unresolved candidate carries diagnostics and no daughter arm.
pub fn switch_equilibrium(
    exp: &Experiment,
    parameter: &str,
    parent_slope: Option<&[f64]>,
    options: SwitchOptions,
    cancel: &AtomicBool,
) -> Result<SwitchReport, Error> {
    let n = exp.initial_values().len();
    if !(1..=8).contains(&n)
        || exp.model().dynamics() != crate::Dynamics::Ordinary
        || exp.model().uses_time()
        || exp.model().settings().method == crate::Method::Discrete
    {
        return Err(Error::new(
            "equilibrium switching requires a smooth autonomous ODE with one to eight states",
        ));
    }
    let index = exp
        .model()
        .parameters()
        .iter()
        .position(|name| name.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown switch parameter"))?;
    if !options.candidate.is_finite()
        || [options.radius, options.amplitude, options.ds]
            .iter()
            .any(|x| !x.is_finite() || *x <= 0.)
        || !(1..=128).contains(&options.points)
        || !(1e-14..=1e-6).contains(&options.tolerance)
        || (cfg!(target_arch = "wasm32") && options.points > 12)
    {
        return Err(Error::new("equilibrium switching needs a finite candidate, positive radius, amplitude and step, 1..128 points per arm and tolerance 1e-14..1e-6"));
    }
    if parent_slope.is_some_and(|s| s.len() != n || s.iter().any(|x| !x.is_finite())) {
        return Err(Error::new("supply one finite parent slope per state"));
    }
    let slope = parent_slope.map_or_else(|| vec![0.; n], <[f64]>::to_vec);
    let mut budget = RhsBudget::new(exp);
    budget.cancel = Some(cancel);
    let allowance = budget.calls;
    let cost = exp.model().instructions_per_rhs.max(1) as u64;
    let mut local = exp.clone();
    let mut context = Context {
        trace: Trace {
            exp: &mut local,
            parameter,
            time: exp.model().settings().t0,
            tol: options.tolerance.min(1e-10),
            budget,
        },
        anchor: exp.initial_values().to_vec(),
        origin: exp.parameter_values()[index],
        slope: slope.clone(),
        unstable_complement: None,
        options,
    };
    let mut out = SwitchReport {
        parameter: parameter.into(),
        options,
        parent_slope: slope,
        anchor_residual: None,
        parent_samples: vec![],
        critical: None,
        coefficients: vec![],
        probes: vec![],
        family: None,
        arms: vec![],
        stage: "parent",
        termination: "unresolved",
        message: None,
        work_units: 0,
        paired_work: vec![],
    };
    if let Err(e) = context.run(&mut out) {
        let (reason, message) = if cancel.load(Ordering::Acquire) {
            ("cancelled", "equilibrium switch cancelled".to_owned())
        } else if context.trace.budget.exhausted {
            (
                "work_limit",
                "equilibrium switching exhausted the shared analysis work budget".to_owned(),
            )
        } else {
            ("unresolved", e.to_string())
        };
        out.termination = reason;
        out.message = Some(message.clone());
        for arm in &mut out.arms {
            if arm.termination == "tracing" {
                arm.termination = if arm.points.len() == options.points {
                    "completed"
                } else {
                    reason
                };
                if arm.termination != "completed" {
                    arm.message = Some(message.clone());
                }
            }
        }
    }
    out.work_units = (allowance - context.trace.budget.calls) * cost;
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Model;
    use std::sync::Arc;

    #[test]
    fn both_arms_share_a_single_work_limit_and_retain_their_prefix() {
        let mut model = Model::parse("par a=-.4\nx'=x*(a-x*x)\ndone").unwrap();
        // Deliberately overcharge each instruction sequence, keeping the
        // production cap and stopping path intact without a 128M-op fixture.
        model.instructions_per_rhs = 250_000;
        let exp = Experiment::new(Arc::new(model));
        let out = switch_equilibrium(
            &exp,
            "a",
            None,
            SwitchOptions {
                candidate: 0.,
                radius: 0.01,
                amplitude: 0.04,
                ds: 0.025,
                points: 64,
                tolerance: 1e-10,
            },
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(out.termination, "work_limit");
        assert_eq!(out.work_units, crate::simulation::MAX_INSTRUCTIONS);
        assert!(out.paired_work.len() > 1);
        assert_eq!(out.arms.len(), 2);
        for arm in &out.arms {
            assert_eq!(arm.termination, "work_limit");
            assert!(arm.message.as_ref().unwrap().contains("shared"));
            assert!((out.paired_work.len()..=out.paired_work.len() + 1).contains(&arm.points.len()));
            assert!(arm.points.iter().all(|p| p.equilibrium.residual <= 1e-10));
        }
    }
}

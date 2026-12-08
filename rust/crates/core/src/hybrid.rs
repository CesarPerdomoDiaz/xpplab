//! Programmatic events for forward RK4 ODEs. The crossing test brackets
//! directional guard zeros at segment endpoints. Bisection re-integrates
//! from the left state; this differs from XPPAUT's secant interpolation.
mod historical;
use crate::simulation::StepWorkspace;
use crate::{Error, Experiment, Method, RunOutcome, Settings, Termination, Trajectory};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Direction {
    Rising,
    Falling,
    Either,
}
pub type Guard<'a> = dyn Fn(f64, &[f64]) -> f64 + 'a;
pub type Reset<'a> = dyn Fn(f64, &[f64], &mut [f64]) + 'a;

/// Within a reset all right-hand sides read the same immutable left state.
/// Different guards that tie are applied in declaration order.
pub struct Event<'a> {
    pub direction: Direction,
    pub guard: &'a Guard<'a>,
    pub reset: &'a Reset<'a>,
    pub terminal: bool,
}
#[derive(Debug)]
pub struct Hit {
    pub event: usize,
    pub time: f64,
    pub before: Vec<f64>,
    pub after: Vec<f64>,
}
#[derive(Debug)]
pub struct HybridRun {
    pub outcome: RunOutcome,
    pub hits: Vec<Hit>,
}

pub(crate) fn crosses(d: Direction, start: f64, end: f64) -> bool {
    let up = start < 0. && end >= 0.;
    let down = start > 0. && end <= 0.;
    match d {
        Direction::Rising => up,
        Direction::Falling => down,
        Direction::Either => up || down,
    }
}

struct Step<'a> {
    exp: &'a Experiment,
    workspace: StepWorkspace,
    evaluations: usize,
    work: usize,
    cancel: &'a AtomicBool,
}

impl Step<'_> {
    fn at(&mut self, start: f64, y: &[f64], end: f64, out: &mut [f64]) -> Result<(), Error> {
        if self.cancel.load(Ordering::Acquire) {
            return Err(Error::new("hybrid run cancelled"));
        }
        self.work = self
            .work
            .saturating_add(4 * self.exp.model().instructions_per_rhs);
        if self.work > 128_000_000 {
            return Err(Error::new("hybrid RHS work budget exceeded"));
        }
        out.copy_from_slice(y);
        self.exp.advance(
            Method::Rk4,
            start,
            end - start,
            out,
            &mut self.workspace,
            &mut self.evaluations,
        )?;
        if out.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite hybrid trial state"));
        }
        Ok(())
    }

    fn crossing(
        &mut self,
        event: &Event<'_>,
        t: f64,
        end: f64,
        y: &[f64],
        trial: &[f64],
        scratch: &mut [f64],
    ) -> Result<Option<f64>, Error> {
        let left = (event.guard)(t, y);
        let right = (event.guard)(end, trial);
        if !left.is_finite() || !right.is_finite() {
            return Err(Error::new("nonfinite event guard"));
        }
        if !crosses(event.direction, left, right) {
            return Ok(None);
        }
        let mut lo = t;
        let mut hi = end;
        for _ in 0..52 {
            let mid = lo + (hi - lo) * 0.5;
            if mid == lo || mid == hi {
                break;
            }
            self.at(t, y, mid, scratch)?;
            let value = (event.guard)(mid, scratch);
            if !value.is_finite() {
                return Err(Error::new("nonfinite event guard during refinement"));
            }
            if crosses(event.direction, left, value) {
                hi = mid;
            } else {
                lo = mid;
            }
        }
        Ok(Some(hi))
    }
}

fn save(
    exp: &Experiment,
    s: Settings,
    out: &mut RunOutcome,
    t: f64,
    y: &[f64],
) -> Result<(), Error> {
    let aux = exp.auxiliaries_at(t, y)?;
    if y.iter()
        .chain(&aux)
        .any(|x| !x.is_finite() || x.abs() > s.bound)
    {
        out.stop(
            Termination::Bound,
            format!("hybrid output exceeded BOUND at {t}"),
        );
    } else if t.abs() >= s.trans {
        if out.trajectory.times.len() == s.maxstor {
            out.stop(Termination::StorageLimit, "hybrid output reached maxstor");
        } else {
            out.trajectory.times.push(t);
            out.trajectory.values.extend_from_slice(y);
            out.trajectory.auxiliary_values.extend(aux);
        }
    }
    Ok(())
}

impl Experiment {
    /// Integrate over TOTAL with a shortened final step when necessary.
    /// Guard indices in hits and terminal status start at one. Multiple roots
    /// inside a segment require a smaller DT to resolve their crossings.
    pub fn hybrid(
        &self,
        s: Settings,
        events: &[Event<'_>],
        cancel: &AtomicBool,
    ) -> Result<HybridRun, Error> {
        self.validate_settings(s)?;
        let n = self.initial_values().len();
        let a = self.model().auxiliaries().len();
        let end = s.t0 + s.total;
        if s.method != Method::Rk4
            || s.dt <= 0.
            || !end.is_finite()
            || events.is_empty()
            || events.len() > 32
        {
            return Err(Error::new(
                "hybrid execution requires forward RK4 and 1 to 32 guards",
            ));
        }
        let count = crate::simulation::grid_intervals(s.total, s.dt)?;
        if (count / s.nout + 2).min(s.maxstor) > 4_000_000 / (n + a + 1) {
            return Err(Error::new("hybrid grid exceeds resource limit"));
        }
        let mut run = HybridRun {
            outcome: RunOutcome {
                requested_end: end,
                solver_time: s.t0,
                termination: Termination::Completed,
                message: None,
                trajectory: Trajectory {
                    times: Vec::new(),
                    values: Vec::new(),
                    auxiliary_values: Vec::new(),
                    steps: 0,
                    rhs_evaluations: 0,
                },
            },
            hits: Vec::new(),
        };
        let mut step = Step {
            exp: self,
            workspace: StepWorkspace::new(n),
            work: self.model().instructions_per_aux,
            evaluations: 0,
            cancel,
        };
        let mut t = s.t0;
        let mut y = self.initial_values().to_vec();
        let mut trial = y.clone();
        let mut scratch = y.clone();
        let mut roots = vec![None; events.len()];
        let integration = (|| -> Result<(), Error> {
            if cancel.load(Ordering::Acquire) {
                return Err(Error::new("hybrid run cancelled"));
            }
            save(self, s, &mut run.outcome, t, &y)?;
            for i in 1..=count {
                let target = if i == count {
                    end
                } else {
                    s.t0 + s.dt * i as f64
                };
                if target <= t {
                    return Err(Error::new("hybrid grid cannot advance"));
                }
                let mut splits = 0;
                while t < target && run.outcome.termination == Termination::Completed {
                    step.at(t, &y, target, &mut trial)?;
                    for (event, root) in events.iter().zip(&mut roots) {
                        *root = step.crossing(event, t, target, &y, &trial, &mut scratch)?;
                    }
                    if let Some(hit) = roots.iter().flatten().copied().min_by(f64::total_cmp) {
                        if splits == 64 || run.hits.len() >= 4096 {
                            return Err(Error::new("hybrid event limit exceeded"));
                        }
                        step.at(t, &y, hit, &mut trial)?;
                        std::mem::swap(&mut y, &mut trial);
                        t = hit;
                        splits += 1;
                        let tolerance = 8. * f64::EPSILON * t.abs().max(1.);
                        for (index, (root, event)) in roots.iter().zip(events).enumerate() {
                            if root.is_some_and(|r| (r - hit).abs() <= tolerance) {
                                if run.hits.len() >= 4096.min(4_000_000 / (2 * n)) {
                                    return Err(Error::new("hybrid event storage limit exceeded"));
                                }
                                scratch.copy_from_slice(&y);
                                (event.reset)(hit, &y, &mut scratch);
                                if scratch.iter().any(|v| !v.is_finite()) {
                                    return Err(Error::new("nonfinite event reset"));
                                }
                                run.hits.push(Hit {
                                    event: index + 1,
                                    time: hit,
                                    before: y.clone(),
                                    after: scratch.clone(),
                                });
                                std::mem::swap(&mut scratch, &mut y);
                                if event.terminal
                                    && run.outcome.termination == Termination::Completed
                                {
                                    run.outcome.termination = Termination::Event(index + 1);
                                }
                            }
                        }
                    } else {
                        std::mem::swap(&mut y, &mut trial);
                        t = target;
                    }
                    run.outcome.solver_time = t;
                    run.outcome.trajectory.steps += 1;
                    if y.iter().any(|v| v.abs() > s.bound) {
                        run.outcome.stop(
                            Termination::Bound,
                            format!("hybrid state exceeded BOUND at {t}"),
                        );
                    }
                }
                if matches!(run.outcome.termination, Termination::Event(_))
                    || (run.outcome.termination == Termination::Completed && i % s.nout == 0)
                {
                    step.work = step.work.saturating_add(self.model().instructions_per_aux);
                    if step.work > 128_000_000 {
                        return Err(Error::new("hybrid observation work budget exceeded"));
                    }
                    save(self, s, &mut run.outcome, t, &y)?;
                }
                if run.outcome.termination != Termination::Completed {
                    break;
                }
            }
            Ok(())
        })();
        run.outcome.trajectory.rhs_evaluations = step.evaluations;
        if let Err(e) = integration {
            run.outcome.stop(
                if cancel.load(Ordering::Acquire) {
                    Termination::Cancelled
                } else {
                    Termination::NumericalFailure
                },
                e.to_string(),
            );
        }
        Ok(run)
    }
}

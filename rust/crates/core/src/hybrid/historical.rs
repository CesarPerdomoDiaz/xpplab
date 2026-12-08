//! Directed fresh-load RK4 flags from XPPAUT 8.0 flags.c. This optional
//! historical route reproduces endpoint secants, the STOL displacement,
//! linear state interpolation and the original macro-step remainder.
use super::{save, Direction, Event, Hit, HybridRun};
use crate::simulation::StepWorkspace;
use crate::{Error, Experiment, Method, RunOutcome, Settings, Termination, Trajectory};
use std::sync::atomic::{AtomicBool, Ordering};

const STOL: f64 = 1e-10;

fn guard(e: &Event<'_>, t: f64, y: &[f64]) -> Result<f64, Error> {
    let f = (e.guard)(t, y);
    if f.is_finite() {
        Ok(f)
    } else {
        Err(Error::new(
            "nonfinite historical event guard or source work limit",
        ))
    }
}

impl Experiment {
    /// Simulate a fresh XPPAUT 8.0 source with directed global RK4 events.
    /// Bidirectional endpoint flags and terminal output use other conventions.
    pub fn source_hybrid_xppaut8(
        &self,
        s: Settings,
        cancel: &AtomicBool,
    ) -> Result<HybridRun, Error> {
        self.validate_settings(s)?;
        if !(s.t0 + s.total).is_finite() {
            return Err(Error::new(
                "historical event endpoint exceeds the time range",
            ));
        }
        let model = self.model();
        let summaries = crate::expression::summaries(&model.functions).map_err(|(_, e)| e)?;
        if model.events.iter().any(|e| {
            std::iter::once(&e.guard)
                .chain(e.reset.iter().map(|(_, code)| code))
                .any(|code| {
                    crate::expression::program_summary(code, &summaries)
                        .fixed_mask
                        .from(0)
                })
        }) {
            return Err(Error::new(
                "historical flag replay does not support fixed variables in guards or resets",
            ));
        }
        let count = ((s.total + 0.1 * s.dt) / s.dt).floor();
        if s.method != Method::Rk4 || s.dt <= 0. || !count.is_finite() || count > 1_000_000. {
            return Err(Error::new("historical events require forward, bounded RK4"));
        }
        let steps = (count as usize)
            .div_ceil(s.nout)
            .checked_mul(s.nout)
            .filter(|&n| n <= 1_000_000)
            .ok_or_else(|| Error::new("historical event step budget exceeded"))?;
        self.with_source_events(true, |events| {
            self.historical_grid(s, steps, events, cancel)
        })
    }

    fn historical_grid(
        &self,
        s: Settings,
        steps: usize,
        events: &[Event<'_>],
        cancel: &AtomicBool,
    ) -> Result<HybridRun, Error> {
        if events.len() > 32
            || events
                .iter()
                .any(|e| e.direction == Direction::Either || e.terminal)
        {
            return Err(Error::new(
                "historical RK4 supports directed nonterminal flags only",
            ));
        }
        let mut y = self.initial_values().to_vec();
        let rows = (steps / s.nout + 1).min(s.maxstor);
        if rows > 4_000_000 / (1 + y.len() + self.model().auxiliaries().len()) {
            return Err(Error::new("historical event output budget exceeded"));
        }
        let mut run = HybridRun {
            outcome: RunOutcome {
                requested_end: s.t0 + s.total,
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
        let mut work = StepWorkspace::new(y.len());
        let mut previous = vec![0.; events.len()];
        let mut roots = vec![2.; events.len()];
        let mut left = y.clone();
        let mut t = s.t0;
        let mut cost = 0usize;
        let result = (|| -> Result<(), Error> {
            if cancel.load(Ordering::Acquire) {
                return Err(Error::new("historical run cancelled"));
            }
            // integrate.c calls one_flag_step at t0 with identical endpoint
            // states before the first nonzero macro step, seeding every guard.
            for (p, event) in previous.iter_mut().zip(events) {
                *p = guard(event, t, &y)?;
            }
            save(self, s, &mut run.outcome, t, &y)?;
            for step in 1..=steps {
                if run.outcome.termination != Termination::Completed {
                    break;
                }
                let mut dt = s.dt;
                let mut split = 0;
                loop {
                    if cancel.load(Ordering::Acquire) {
                        return Err(Error::new("historical run cancelled"));
                    }
                    cost = cost.saturating_add(4 * self.model().instructions_per_rhs);
                    if cost > 128_000_000 {
                        return Err(Error::new("historical event work budget exceeded"));
                    }
                    left.copy_from_slice(&y);
                    let start = t;
                    let end = start + dt;
                    if !end.is_finite() || end <= start {
                        return Err(Error::new("historical event time cannot advance"));
                    }
                    self.advance(
                        Method::Rk4,
                        start,
                        dt,
                        &mut y,
                        &mut work,
                        &mut run.outcome.trajectory.rhs_evaluations,
                    )?;
                    t = end;
                    let mut fraction = 2.0_f64;
                    for (i, e) in events.iter().enumerate() {
                        let f0 = previous[i];
                        let f1 = guard(e, t, &y)?;
                        previous[i] = f1;
                        let crossing = match e.direction {
                            Direction::Rising => f0 < 0. && f1 > 0.,
                            Direction::Falling => f0 > 0. && f1 <= 0.,
                            Direction::Either => unreachable!(),
                        };
                        roots[i] = if crossing && (f1 - f0).abs() > STOL {
                            f0 / (f0 - f1)
                        } else {
                            2.
                        };
                        fraction = fraction.min(roots[i]);
                    }
                    fraction = if fraction < STOL {
                        STOL
                    } else {
                        (1. + STOL) * fraction
                    };
                    if fraction > 1. {
                        break;
                    }
                    t = start + (t - start) * fraction;
                    for (v, &old) in y.iter_mut().zip(&left) {
                        *v = old + fraction * (*v - old);
                    }
                    let mut pending = 0u32;
                    let mut seen = 0u32;
                    for (i, &root) in roots.iter().enumerate() {
                        if root != 2. {
                            seen |= 1u32 << i;
                        }
                        if root <= fraction {
                            pending |= 1u32 << i;
                        }
                    }
                    let before_guards = events
                        .iter()
                        .map(|e| guard(e, t, &y))
                        .collect::<Result<Vec<_>, _>>()?;
                    loop {
                        for (i, e) in events.iter().enumerate() {
                            if pending & (1u32 << i) == 0 {
                                continue;
                            }
                            if run.hits.len() >= 4096.min(4_000_000 / (2 * y.len())) {
                                return Err(Error::new("historical event record limit exceeded"));
                            }
                            let before = y.clone();
                            (e.reset)(t, &before, &mut y);
                            if y.iter().any(|v| !v.is_finite()) {
                                return Err(Error::new("nonfinite historical reset"));
                            }
                            run.hits.push(Hit {
                                event: i + 1,
                                time: t,
                                before,
                                after: y.clone(),
                            });
                            run.outcome.solver_time = t;
                        }
                        pending = 0;
                        for (i, e) in events.iter().enumerate() {
                            let f0 = before_guards[i];
                            let f1 = guard(e, t, &y)?;
                            previous[i] = f1;
                            if seen & (1u32 << i) == 0
                                && (f1 - f0).abs() > STOL
                                && ((e.direction == Direction::Rising && f0 <= 0. && f1 >= 0.)
                                    || (e.direction == Direction::Falling && f0 >= 0. && f1 <= 0.))
                            {
                                pending |= 1u32 << i;
                            }
                        }
                        if pending == 0 {
                            break;
                        }
                        seen |= pending;
                    }
                    split += 1;
                    if split > events.len() + 2 {
                        return Err(Error::new("historical event split limit reached"));
                    }
                    // This is the original driver formula, including after
                    // a second split in the same nominal time step.
                    dt = (1. - fraction) * s.dt;
                    if dt == 0. {
                        break;
                    }
                }
                run.outcome.solver_time = t;
                run.outcome.trajectory.steps = step;
                if y.iter().any(|v| v.abs() > s.bound) {
                    run.outcome.stop(
                        Termination::Bound,
                        format!("historical state exceeded BOUND at {t}"),
                    );
                    break;
                }
                if step % s.nout == 0 {
                    save(self, s, &mut run.outcome, t, &y)?;
                }
            }
            Ok(())
        })();
        if let Err(e) = result {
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

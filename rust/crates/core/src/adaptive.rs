//! Embedded Runge–Kutta pairs with a shared signed-time controller and bounded output.
mod dopri;
mod events;
use crate::hybrid::{Event, Hit};
use crate::{Error, Experiment, Method, RunOutcome, Settings, Termination, Trajectory};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Debug, Copy, Clone)]
pub struct AdaptiveOptions {
    pub atol: f64,
    pub rtol: f64,
    pub first_step: f64,
    pub min_step: f64,
    pub max_step: f64,
    pub max_attempts: usize,
}

impl Default for AdaptiveOptions {
    fn default() -> Self {
        Self {
            atol: 1e-9,
            rtol: 1e-6,
            first_step: 0.01,
            min_step: 1e-12,
            max_step: 1.0,
            max_attempts: 100_000,
        }
    }
}
#[derive(Debug)]
pub struct AdaptiveRun {
    pub outcome: RunOutcome,
    pub accepted: usize,
    pub rejected: usize,
    pub hits: Vec<Hit>,
}

struct Stages {
    workspace: crate::expression::Workspace,
    k: [Vec<f64>; 7],
    cached_first: bool,
    next: Vec<f64>,
    temp: Vec<f64>,
}
impl Stages {
    fn new(n: usize, order_five: bool) -> Self {
        Self {
            workspace: Default::default(),
            k: std::array::from_fn(|i| vec![0.; if i < 4 || order_five { n } else { 0 }]),
            cached_first: false,
            next: vec![0.; n],
            temp: vec![0.; n],
        }
    }
    fn trial(
        &mut self,
        exp: &Experiment,
        time: f64,
        y: &[f64],
        h: f64,
        control: AdaptiveOptions,
        evaluations: &mut usize,
    ) -> Result<f64, Error> {
        let mut rhs = |t, x: &[f64], d: &mut [f64]| {
            *evaluations += 1;
            exp.evaluate(t, x, d, &mut self.workspace)
        };
        rhs(time, y, &mut self.k[0])?;
        for (i, &yi) in y.iter().enumerate() {
            self.temp[i] = yi + 0.5 * h * self.k[0][i];
        }
        rhs(time + 0.5 * h, &self.temp, &mut self.k[1])?;
        for (i, &yi) in y.iter().enumerate() {
            self.temp[i] = yi + 0.75 * h * self.k[1][i];
        }
        rhs(time + 0.75 * h, &self.temp, &mut self.k[2])?;
        for (i, &yi) in y.iter().enumerate() {
            self.next[i] =
                yi + h * (2. / 9. * self.k[0][i] + 1. / 3. * self.k[1][i] + 4. / 9. * self.k[2][i]);
        }
        rhs(time + h, &self.next, &mut self.k[3])?;
        let mut norm = 0.0_f64;
        for (i, &yi) in y.iter().enumerate() {
            let scale = control.atol + control.rtol * yi.abs().max(self.next[i].abs());
            // Difference between the embedded second and third order formulas.
            let error = h
                * (5. / 72. * self.k[0][i] - 1. / 12. * self.k[1][i] - 1. / 9. * self.k[2][i]
                    + 1. / 8. * self.k[3][i]);
            if !scale.is_finite() || !error.is_finite() {
                return Err(Error::new("nonfinite adaptive error estimate"));
            }
            norm = norm.max((error / scale).abs());
        }
        Ok(norm)
    }
    fn interpolate(&mut self, y: &[f64], h: f64, theta: f64) {
        let t2 = theta * theta;
        let t3 = t2 * theta;
        for (i, &yi) in y.iter().enumerate() {
            self.temp[i] = (2. * t3 - 3. * t2 + 1.) * yi
                + (t3 - 2. * t2 + theta) * h * self.k[0][i]
                + (-2. * t3 + 3. * t2) * self.next[i]
                + (t3 - t2) * h * self.k[3][i];
        }
    }
}

fn save_sample(exp: &Experiment, s: Settings, out: &mut RunOutcome, t: f64, y: &[f64]) -> bool {
    if y.iter().any(|v| !v.is_finite()) {
        out.stop(
            Termination::NumericalFailure,
            format!("nonfinite observation at {t}"),
        );
        return false;
    }
    let aux = match exp.auxiliaries_at(t, y) {
        Ok(a) => a,
        Err(e) => {
            out.stop(Termination::NumericalFailure, e.to_string());
            return false;
        }
    };
    if y.iter().chain(&aux).any(|v| v.abs() > s.bound) {
        out.stop(
            Termination::Bound,
            format!("observation exceeded BOUND at {t}"),
        );
        return false;
    }
    if t.abs() >= s.trans {
        if out.trajectory.times.len() == s.maxstor {
            out.stop(Termination::StorageLimit, format!("maxstor reached at {t}"));
            return false;
        }
        out.trajectory.times.push(t);
        out.trajectory.values.extend_from_slice(y);
        out.trajectory.auxiliary_values.extend(aux);
    }
    true
}

impl Experiment {
    /// Integrate to the exact requested endpoint with a signed observation grid
    /// and embedded local error control. Accepted internal step count and RHS
    /// calls describe the adaptive method, independently of saved observations.
    pub fn adaptive(
        &self,
        settings: Settings,
        control: AdaptiveOptions,
        cancelled: &AtomicBool,
    ) -> Result<AdaptiveRun, Error> {
        self.embedded_run(settings, control, cancelled, false, &[])
    }

    /// Dormand–Prince 5(4) with FSAL reuse and Shampine's quartic continuous extension.
    pub fn dopri5(
        &self,
        settings: Settings,
        control: AdaptiveOptions,
        cancelled: &AtomicBool,
    ) -> Result<AdaptiveRun, Error> {
        if self.model().dynamics() == crate::Dynamics::Hybrid {
            return self.with_source_events(true, |events| {
                self.embedded_run(settings, control, cancelled, true, events)
            });
        }
        self.embedded_run(settings, control, cancelled, true, &[])
    }

    /// Dopri5 source events with simultaneous assignments within each reset.
    pub fn dopri5_simultaneous(
        &self,
        settings: Settings,
        control: AdaptiveOptions,
        cancelled: &AtomicBool,
    ) -> Result<AdaptiveRun, Error> {
        self.with_source_events(false, |events| {
            self.embedded_run(settings, control, cancelled, true, events)
        })
    }

    fn embedded_run(
        &self,
        settings: Settings,
        control: AdaptiveOptions,
        cancelled: &AtomicBool,
        order_five: bool,
        events: &[Event<'_>],
    ) -> Result<AdaptiveRun, Error> {
        self.validate_settings(settings)?;
        if (self.model().dynamics() != crate::Dynamics::Ordinary && events.is_empty())
            || self.model().settings().method == Method::Discrete
        {
            return Err(Error::new("adaptive integration requires ODE equations"));
        }
        let s = settings;
        if !events.is_empty() && (s.dt <= 0. || events.len() > 64) {
            return Err(Error::new(
                "adaptive source events require forward time and at most 64 guards",
            ));
        }
        if ![
            control.atol,
            control.rtol,
            control.first_step,
            control.min_step,
            control.max_step,
        ]
        .iter()
        .all(|v| v.is_finite() && *v > 0.)
            || control.min_step > control.max_step
            || control.max_attempts == 0
            || control.max_attempts > 1_000_000
        {
            return Err(Error::new(
                "invalid adaptive tolerances, step limits or attempt budget",
            ));
        }
        let sign = s.dt.signum();
        let end = s.t0 + sign * s.total;
        let spacing = s.dt.abs() * s.nout as f64;
        let intervals = crate::simulation::grid_intervals(s.total, spacing)?;
        if !end.is_finite() || !spacing.is_finite() || (end == s.t0 && s.total > 0.) {
            return Err(Error::new(
                "adaptive endpoint or observation grid is unrepresentable or over limit",
            ));
        }
        let n = self.initial_values().len();
        let naux = self.model().auxiliaries().len();
        let rows = (intervals + 1).min(s.maxstor);
        if rows > 4_000_000 / (1 + n + naux) {
            return Err(Error::new("adaptive output exceeds sample budget"));
        }
        let mut run = AdaptiveRun {
            accepted: 0,
            rejected: 0,
            hits: Vec::new(),
            outcome: RunOutcome {
                requested_end: end,
                solver_time: s.t0,
                trajectory: Trajectory {
                    steps: 0,
                    rhs_evaluations: 0,
                    times: Vec::with_capacity(rows),
                    values: Vec::with_capacity(rows * n),
                    auxiliary_values: Vec::with_capacity(rows * naux),
                },
                termination: Termination::Completed,
                message: None,
            },
        };
        if cancelled.load(Ordering::Acquire) {
            run.outcome.stop(
                Termination::Cancelled,
                "adaptive run cancelled before start",
            );
            return Ok(run);
        }
        let mut y = self.initial_values().to_vec();
        if !save_sample(self, s, &mut run.outcome, s.t0, &y) {
            return Ok(run);
        }
        let mut t = s.t0;
        let mut target_index = 1usize;
        let mut previous_target = s.t0;
        let mut hmag = control.first_step.clamp(control.min_step, control.max_step);
        let mut w = Stages::new(n, order_five);
        let mut work = self.model().instructions_per_aux;
        let trial_cost = self
            .model()
            .instructions_per_rhs
            .saturating_mul(if order_five { 7 } else { 4 });
        while t != end {
            if cancelled.load(Ordering::Acquire) {
                run.outcome
                    .stop(Termination::Cancelled, "adaptive run cancelled");
                break;
            }
            work = work.saturating_add(trial_cost);
            if run.accepted + run.rejected >= control.max_attempts || work > 128_000_000 {
                run.outcome.stop(
                    Termination::NumericalFailure,
                    "adaptive step or work budget exhausted",
                );
                break;
            }
            let remaining = (end - t).abs();
            let next = if hmag >= remaining {
                end
            } else {
                t + sign * hmag
            };
            let h = next - t;
            if next == t || !h.is_finite() {
                run.outcome.stop(
                    Termination::NumericalFailure,
                    "adaptive step cannot advance time",
                );
                break;
            }
            let trial = if order_five {
                Stages::dopri_trial
            } else {
                Stages::trial
            };
            let error = match trial(
                &mut w,
                self,
                t,
                &y,
                h,
                control,
                &mut run.outcome.trajectory.rhs_evaluations,
            ) {
                Ok(v) => v,
                Err(e) => {
                    run.outcome
                        .stop(Termination::NumericalFailure, e.to_string());
                    break;
                }
            };
            let factor = if error == 0. {
                5.0
            } else {
                (0.9 * error.powf(if order_five { -0.2 } else { -1. / 3. })).clamp(0.2, 5.)
            };
            let proposed = (h.abs() * factor).clamp(control.min_step, control.max_step);
            if error > 1.0 {
                run.rejected += 1;
                if proposed >= h.abs() {
                    run.outcome.stop(
                        Termination::NumericalFailure,
                        "cannot satisfy local tolerance at minimum step",
                    );
                    break;
                }
                hmag = proposed;
                continue;
            }
            run.accepted += 1;
            run.outcome.trajectory.steps = run.accepted;
            let crossing = if events.is_empty() {
                None
            } else {
                match w.first_crossing(events, t, next, &y, cancelled) {
                    Ok(crossing) => crossing,
                    Err(e) => {
                        run.outcome.stop(
                            if cancelled.load(Ordering::Acquire) {
                                Termination::Cancelled
                            } else {
                                Termination::NumericalFailure
                            },
                            e.to_string(),
                        );
                        break;
                    }
                }
            };
            let segment_end = crossing.as_ref().map_or(next, |(time, _)| *time);
            run.outcome.solver_time = segment_end;
            while target_index <= intervals {
                if cancelled.load(Ordering::Acquire) {
                    run.outcome.stop(
                        Termination::Cancelled,
                        "adaptive observation sampling cancelled",
                    );
                    break;
                }

                let target = if target_index == intervals {
                    end
                } else {
                    s.t0 + sign * spacing * target_index as f64
                };
                if (target - segment_end) * sign > 0.
                    || (crossing.is_some() && target == segment_end)
                {
                    break;
                }
                if (target - previous_target) * sign <= 0. {
                    run.outcome.stop(
                        Termination::NumericalFailure,
                        "observation grid cannot advance",
                    );
                    break;
                }
                work = work.saturating_add(self.model().instructions_per_aux);
                if work > 128_000_000 {
                    run.outcome.stop(
                        Termination::NumericalFailure,
                        "adaptive observation work budget exhausted",
                    );
                    break;
                }
                let ok = if target == next {
                    save_sample(self, s, &mut run.outcome, target, &w.next)
                } else {
                    let theta = (target - t) / h;
                    if order_five {
                        w.dopri_interpolate(&y, h, theta);
                    } else {
                        w.interpolate(&y, h, theta);
                    }
                    save_sample(self, s, &mut run.outcome, target, &w.temp)
                };
                if !ok {
                    break;
                }
                previous_target = target;
                target_index += 1;
            }
            if run.outcome.termination != Termination::Completed {
                break;
            }
            if let Some((hit, pending)) = crossing {
                y = w.dense_state(&y, t, next, hit).to_vec();
                let terminal = match events::apply(events, pending, hit, &mut y, &mut run.hits) {
                    Ok(terminal) => terminal,
                    Err(e) => {
                        run.outcome
                            .stop(Termination::NumericalFailure, e.to_string());
                        break;
                    }
                };
                if y.iter().any(|v| v.abs() > s.bound) {
                    run.outcome.stop(
                        Termination::Bound,
                        format!("event reset exceeded BOUND at {hit}"),
                    );
                    break;
                }
                let target = if target_index == intervals {
                    end
                } else {
                    s.t0 + spacing * target_index as f64
                };
                if (terminal.is_some() || (target_index <= intervals && target == hit))
                    && !save_sample(self, s, &mut run.outcome, hit, &y)
                {
                    break;
                }
                if target == hit {
                    target_index += 1;
                    previous_target = hit;
                }
                if let Some(index) = terminal {
                    run.outcome.termination = Termination::Event(index);
                    break;
                }
                // Discard the unused part of the continuous extension and the
                // cached endpoint derivative after every state discontinuity.
                w.cached_first = false;
                t = hit;
                hmag = proposed.min(h.abs());
                continue;
            }
            if w.next.iter().any(|v| v.abs() > s.bound) {
                run.outcome.stop(
                    Termination::Bound,
                    format!("accepted step exceeded BOUND at {next}"),
                );
                break;
            }
            if order_five {
                w.k.swap(0, 6);
            }
            std::mem::swap(&mut y, &mut w.next);
            hmag = proposed;
            t = next;
        }
        Ok(run)
    }
}

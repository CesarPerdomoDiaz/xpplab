//! Experimental method of steps for a single constant retarded delay.
//! All callbacks receive physical stage time. The lag must cover a full step.
pub use crate::source_dynamics::checkpoint::{DelayProgress, DelaySession, MAX_CHECKPOINT_BYTES};
use crate::simulation::grid_intervals;
use crate::{Error, Method, RunOutcome, Settings, Termination, Trajectory};
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, Ordering};

/// History for t < t0, in state order. Fill every output entry.
pub type History<'a> = dyn Fn(f64, &mut [f64]) + 'a;
/// Derivative f(t,y(t),y(t-lag)). Fill every derivative entry.
pub type DelayedRhs<'a> = dyn Fn(f64, &[f64], &[f64], &mut [f64]) + 'a;

pub struct ConstantDelay<'a> {
    pub lag: f64,
    pub initial: &'a [f64],
    pub history: &'a History<'a>,
    pub rhs: &'a DelayedRhs<'a>,
}

struct Node {
    t: f64,
    y: Vec<f64>,
    dy: Vec<f64>,
}

fn finite(values: &[f64]) -> bool {
    values.iter().all(|v| v.is_finite())
}

impl ConstantDelay<'_> {
    fn delayed(
        &self,
        nodes: &VecDeque<Node>,
        t0: f64,
        t: f64,
        dest: &mut [f64],
    ) -> Result<(), Error> {
        let q = t - self.lag;
        if !q.is_finite() {
            return Err(Error::new("unrepresentable delay query"));
        }
        if q < t0 {
            dest.fill(f64::NAN);
            (self.history)(q, dest);
        } else {
            let i = nodes.partition_point(|node| node.t <= q);
            if i == 0 {
                return Err(Error::new("delay query precedes retained history"));
            }
            let left = &nodes[i - 1];
            if q == left.t {
                dest.copy_from_slice(&left.y);
            } else if let Some(right) = nodes.get(i) {
                let h = right.t - left.t;
                let u = (q - left.t) / h;
                let b = u * u;
                let a = b * u;
                for (j, v) in dest.iter_mut().enumerate() {
                    *v = (2. * a - 3. * b + 1.) * left.y[j]
                        + (a - 2. * b + u) * h * left.dy[j]
                        + (-2. * a + 3. * b) * right.y[j]
                        + (a - b) * h * right.dy[j];
                }
            } else if q - left.t <= 4. * f64::EPSILON * left.t.abs().max(t.abs()).max(self.lag) {
                // With lag == dt, independent rounded sums can miss the latest
                // accepted time by an ulp. Its verified endpoint is available.
                dest.copy_from_slice(&left.y);
            } else {
                return Err(Error::new("lag query falls inside an unaccepted step"));
            }
        }
        if !finite(dest) {
            return Err(Error::new("nonfinite delay history"));
        }
        Ok(())
    }

    /// Classical RK4 with stage-relative delayed values. The last internal
    /// step is shortened to TOTAL. NOUT and TRANS select output observations.
    pub fn rk4_stage_history(&self, s: Settings, cancel: &AtomicBool) -> Result<RunOutcome, Error> {
        let n = self.initial.len();
        if s.method != Method::Rk4
            || !s.dt.is_finite()
            || s.dt <= 0.
            || !self.lag.is_finite()
            || self.lag < s.dt
            || !s.t0.is_finite()
            || !(s.t0 - self.lag).is_finite()
            || s.t0 - self.lag >= s.t0
            || !s.total.is_finite()
            || s.total < 0.
            || !s.bound.is_finite()
            || s.bound <= 0.
            || !s.trans.is_finite()
            || s.trans < 0.
            || s.nout == 0
            || s.maxstor == 0
            || !(1..=256).contains(&n)
            || !finite(self.initial)
        {
            return Err(Error::new("delay integration requires finite forward RK4, lag >= DT and 1 to 256 finite states"));
        }
        let count = grid_intervals(s.total, s.dt)?;
        let end = s.t0 + s.total;
        if !end.is_finite() || (count > 0 && end == s.t0) {
            return Err(Error::new("unrepresentable delay endpoint"));
        }
        let retained = (self.lag / s.dt).ceil().min(count as f64) as usize + 3;
        let rows = (count / s.nout + 1).min(s.maxstor);
        if retained > 4_000_000 / (2 * n) || rows > 4_000_000 / (n + 1) || count > 32_000_000 / n {
            return Err(Error::new(
                "delay history, output or work exceeds resource limit",
            ));
        }
        let mut out = RunOutcome {
            termination: Termination::Completed,
            message: None,
            requested_end: end,
            solver_time: s.t0,
            trajectory: Trajectory {
                times: Vec::new(),
                values: Vec::new(),
                auxiliary_values: Vec::new(),
                steps: 0,
                rhs_evaluations: 0,
            },
        };
        if cancel.load(Ordering::Acquire) {
            out.stop(
                Termination::Cancelled,
                "delay integration cancelled before start",
            );
            return Ok(out);
        }
        if self.initial.iter().any(|v| v.abs() > s.bound) {
            out.stop(Termination::Bound, "initial state exceeds BOUND");
            return Ok(out);
        }
        if s.t0.abs() >= s.trans {
            out.trajectory.times.push(s.t0);
            out.trajectory.values.extend_from_slice(self.initial);
        }
        if count == 0 {
            return Ok(out);
        }
        let mut lagged = vec![0.; n];
        let mut eval =
            |nodes: &VecDeque<Node>, t: f64, y: &[f64], d: &mut [f64]| -> Result<(), Error> {
                if !finite(y) {
                    return Err(Error::new("nonfinite stage state"));
                }
                self.delayed(nodes, s.t0, t, &mut lagged)?;
                d.fill(f64::NAN);
                out.trajectory.rhs_evaluations += 1;
                (self.rhs)(t, y, &lagged, d);
                if !finite(d) {
                    return Err(Error::new("nonfinite delayed derivative"));
                }
                Ok(())
            };
        let mut nodes = VecDeque::new();
        let mut trial = vec![0.; n];
        let mut k = vec![0.; n];
        let mut sum = vec![0.; n];
        if let Err(e) = eval(&nodes, s.t0, self.initial, &mut k) {
            out.stop(Termination::NumericalFailure, e.to_string());
            return Ok(out);
        }
        nodes.push_back(Node {
            t: s.t0,
            y: self.initial.to_vec(),
            dy: k.clone(),
        });
        let mut message = None;
        for i in 1..=count {
            if cancel.load(Ordering::Acquire) {
                message = Some((Termination::Cancelled, "delay integration cancelled".into()));
                break;
            }
            let current = nodes.back().expect("initial history node");
            let t = current.t;
            let target = if i == count {
                end
            } else {
                s.t0 + i as f64 * s.dt
            };
            let h = target - t;
            if !h.is_finite() || h <= 0. {
                message = Some((
                    Termination::NumericalFailure,
                    "delay grid cannot advance".into(),
                ));
                break;
            }
            let y = &current.y;
            k.copy_from_slice(&current.dy);
            sum.copy_from_slice(&k);
            let accepted = (|| -> Result<(), Error> {
                for (fraction, weight) in [(0.5, 2.), (0.5, 2.), (1., 1.)] {
                    for j in 0..n {
                        trial[j] = y[j] + fraction * h * k[j];
                    }
                    let stage = if fraction == 1. { target } else { t + 0.5 * h };
                    eval(&nodes, stage, &trial, &mut k)?;
                    for j in 0..n {
                        sum[j] += weight * k[j];
                    }
                }
                for j in 0..n {
                    trial[j] = y[j] + h * sum[j] / 6.;
                }
                // Endpoint derivatives of accepted states define the Hermite history.
                eval(&nodes, target, &trial, &mut k)
            })();
            if let Err(e) = accepted {
                message = Some((Termination::NumericalFailure, e.to_string()));
                break;
            }
            out.solver_time = target;
            out.trajectory.steps = i;
            if trial.iter().any(|v| v.abs() > s.bound) {
                message = Some((
                    Termination::Bound,
                    format!("delay state exceeds BOUND at {target}"),
                ));
                break;
            }
            if i % s.nout == 0 && target.abs() >= s.trans {
                if out.trajectory.times.len() == s.maxstor {
                    message = Some((
                        Termination::StorageLimit,
                        "delay run reached maxstor".into(),
                    ));
                    break;
                }
                out.trajectory.times.push(target);
                out.trajectory.values.extend_from_slice(&trial);
            }
            // Keep the left endpoint of the next interpolation bracket.
            let mut recycled = None;
            while nodes.get(1).is_some_and(|p| p.t <= target - self.lag) {
                recycled = nodes.pop_front();
            }
            let mut saved = recycled.unwrap_or_else(|| Node {
                t: target,
                y: vec![0.; n],
                dy: vec![0.; n],
            });
            saved.t = target;
            std::mem::swap(&mut saved.y, &mut trial);
            std::mem::swap(&mut saved.dy, &mut k);
            nodes.push_back(saved);
        }
        if let Some((reason, why)) = message {
            out.stop(reason, why);
        }
        Ok(out)
    }
}

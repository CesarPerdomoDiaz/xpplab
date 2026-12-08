//! Finite-time full spectra by tangent evolution and two-pass modified Gram–Schmidt.
//! Frame construction and QR follow XPPAUT 8.4.2 (Bard Ermentrout, GPLv2),
//! preserved in engine/upstream842/lyapunov.c. Jacobians use native forward AD.
mod householder;
use super::{
    dual,
    tangent::{Rk4, Work},
};
use crate::{simulation::grid_intervals, Dynamics, Error, Experiment, Method};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Clone, Copy, Debug)]
pub struct Options {
    pub duration: f64,
    pub transient: f64,
    /// Maximum time between orthonormalizations.
    pub interval: f64,
    /// Maximum fixed RK4 step, or one for maps.
    pub step: f64,
}

#[derive(Debug)]
pub struct Record {
    pub elapsed: f64,
    pub rates: Vec<f64>,
    pub mean_divergence: Option<f64>,
}
#[derive(Debug)]
pub struct Spectrum {
    pub rows: Vec<Record>,
    pub is_map: bool,
    pub steps: usize,
    pub max_orthogonality_error: f64,
    pub second_half_rates: Option<Vec<f64>>,
    pub second_half_start: Option<f64>,
    pub evaluations: usize,
    pub termination: &'static str,
    pub message: Option<String>,
}

fn norm(v: &[f64]) -> f64 {
    v.iter().fold(0.0_f64, |acc, &x| acc.hypot(x))
}
fn qr(frame: &mut [f64], n: usize) -> Result<Vec<f64>, Error> {
    if n > 8 {
        return householder::factor(frame, n);
    }
    let mut logs = Vec::with_capacity(n);
    for j in 0..n {
        let (previous, rest) = frame.split_at_mut(j * n);
        let v = &mut rest[..n];
        let before = norm(v);
        for _ in 0..2 {
            for q in previous.chunks_exact(n) {
                let d = q.iter().zip(v.iter()).map(|(x, y)| x * y).sum::<f64>();
                for (u, p) in v.iter_mut().zip(q) {
                    *u -= d * p;
                }
            }
        }
        let length = norm(v);
        if !before.is_finite() || !length.is_finite() || length <= 64. * f64::EPSILON * before {
            return Err(Error::new(
                "tangent frame collapsed or lost numerical rank; shorten the QR interval",
            ));
        }
        for u in v {
            *u /= length;
        }
        logs.push(length.ln());
    }
    Ok(logs)
}

fn initial(exp: &Experiment, n: usize) -> Result<Vec<f64>, Error> {
    let mut y = exp.initial_values().to_vec();
    let mut s = 12345u32;
    for _ in 0..n * n {
        s = s.wrapping_mul(1103515245).wrapping_add(12345);
        y.push(((s >> 8) & 0xffff) as f64 / 65536. - 0.5);
    }
    qr(&mut y[n..], n)?;
    y.push(0.);
    Ok(y)
}

struct Field<'a, 'b> {
    exp: &'a Experiment,
    work: &'a mut Work<'b>,
    n: usize,
    is_map: bool,
    workspace: crate::expression::Workspace,
}

impl Field<'_, '_> {
    fn evaluate(&mut self, t: f64, y: &[f64], out: &mut [f64]) -> Result<(), Error> {
        let n = self.n;
        let extra = if n > 8 {
            (n * n * n).div_ceil(self.exp.model().instructions_per_rhs.max(1))
        } else {
            0
        };
        self.work.charge(self.exp, n + 1 + extra)?;
        self.exp
            .evaluate(t, &y[..n], &mut out[..n], &mut self.workspace)?;
        let jac = dual::bounded_jacobian(self.exp, t, &y[..n], 32)?;
        for (src, dst) in y[n..n + n * n]
            .chunks_exact(n)
            .zip(out[n..n + n * n].chunks_exact_mut(n))
        {
            for (row, v) in jac.iter().zip(dst) {
                *v = row.iter().zip(src).map(|(a, b)| a * b).sum();
            }
        }
        out[n + n * n] = if self.is_map {
            0.
        } else {
            (0..n).map(|i| jac[i][i]).sum()
        };
        if out.iter().all(|v| v.is_finite()) {
            Ok(())
        } else {
            Err(Error::new("nonfinite tangent frame"))
        }
    }
}

/// Average natural-log QR growth after discarding transient growth while
/// preserving the frame. Maps report per iterate, flows per physical time unit.
pub fn measure(exp: &Experiment, options: Options, cancel: &AtomicBool) -> Result<Spectrum, Error> {
    let n = exp.model().states().len();
    let settings = exp.model().settings();
    let is_map = settings.method == Method::Discrete;
    let Options {
        duration,
        transient,
        interval,
        step,
    } = options;
    if !(1..=32).contains(&n) || exp.model().dynamics() != Dynamics::Ordinary {
        return Err(Error::new(
            "full spectra require one through 32 smooth deterministic ODE or map states",
        ));
    }
    if ![
        duration,
        transient,
        interval,
        step,
        settings.t0 + transient + duration,
    ]
    .iter()
    .all(|v| v.is_finite())
        || duration <= 0.
        || transient < 0.
        || interval <= 0.
        || step <= 0.
        || (is_map
            && (step != 1.
                || [duration, transient, interval]
                    .iter()
                    .any(|v| v.fract() != 0.)))
    {
        return Err(Error::new(
            "invalid QR settings; maps require whole iterations and a unit step",
        ));
    }
    let blocks = [
        grid_intervals(transient, interval)?,
        grid_intervals(duration, interval)?,
    ];
    if blocks.iter().sum::<usize>() > 100000
        || grid_intervals(duration + transient, step)? > 1_000_000
    {
        return Err(Error::new("QR step or interval budget exceeded"));
    }
    let bound = settings.bound;
    if exp
        .initial_values()
        .iter()
        .any(|v| !v.is_finite() || v.abs() > bound)
    {
        return Err(Error::new("initial state exceeds model bound"));
    }
    let mut y = initial(exp, n)?;
    let mut rk = Rk4::new(y.len());
    let mut buf = vec![0.; y.len()];
    let mut work = Work::new(cancel);
    let mut field = Field {
        exp,
        work: &mut work,
        n,
        is_map,
        workspace: Default::default(),
    };
    let mut sums = vec![0.; n];
    let mut result = Spectrum {
        rows: Vec::new(),
        is_map,
        steps: 0,
        evaluations: 0,
        max_orthogonality_error: 0.,
        second_half_rates: None,
        second_half_start: None,
        termination: "completed",
        message: None,
    };
    let stride = blocks[1].div_ceil(1000);
    let mut pending = None;
    let mut mid = Vec::new();
    let run = (|| -> Result<(), Error> {
        for (phase, (span, origin)) in [
            (transient, settings.t0),
            (duration, settings.t0 + transient),
        ]
        .into_iter()
        .enumerate()
        {
            y[n + n * n] = 0.;
            let mut last_elapsed = 0.;
            for block in 1..=blocks[phase] {
                let elapsed = if block == blocks[phase] {
                    span
                } else {
                    block as f64 * interval
                };
                let length = elapsed - last_elapsed;
                let left = origin + last_elapsed;
                let count = grid_intervals(length, step)?;
                let h = length / count as f64;
                let mut time = left;
                for k in 0..count {
                    let end = if k + 1 == count {
                        origin + elapsed
                    } else {
                        left + (k + 1) as f64 * h
                    };
                    if !end.is_finite() || end <= time || (is_map && end - time != 1.) {
                        return Err(Error::new("QR step is below physical time resolution"));
                    }
                    if result.steps == 1_000_000 {
                        return Err(Error::new("QR step budget exceeded"));
                    }
                    if is_map {
                        field.evaluate(time, &y, &mut buf)?;
                        std::mem::swap(&mut y, &mut buf);
                    } else {
                        rk.step(time, end - time, &mut y, |t, v, out| {
                            field.evaluate(t, v, out)
                        })?;
                    }
                    if y[..n].iter().any(|v| v.abs() > bound) {
                        return Err(Error::new(
                            "state exceeds model bound during spectrum measurement",
                        ));
                    }
                    result.steps += 1;
                    time = end;
                }
                let logs = qr(&mut y[n..n + n * n], n)?;
                let frame = &y[n..n + n * n];
                for (j, a) in frame.chunks_exact(n).enumerate() {
                    for (k, b) in frame.chunks_exact(n).take(j + 1).enumerate() {
                        let dot = a.iter().zip(b).map(|(a, b)| a * b).sum::<f64>();
                        let error = (dot - if j == k { 1. } else { 0. }).abs();
                        result.max_orthogonality_error = result.max_orthogonality_error.max(error);
                        if !error.is_finite() || error > 1e-8 {
                            return Err(Error::new("QR orthogonality unresolved"));
                        }
                    }
                }
                if phase == 1 {
                    for (s, r) in sums.iter_mut().zip(logs) {
                        *s += r;
                    }
                    if block == blocks[phase] / 2 {
                        mid.clone_from(&sums);
                        result.second_half_start = Some(elapsed);
                    } else if let Some(t) = result.second_half_start {
                        let mut rates: Vec<_> = sums
                            .iter()
                            .zip(&mid)
                            .map(|(s, m)| (s - m) / (elapsed - t))
                            .collect();
                        rates.sort_by(|x, y| y.total_cmp(x));
                        result.second_half_rates = Some(rates);
                    }
                    let mut rates: Vec<_> = sums.iter().map(|s| s / elapsed).collect();
                    let divergence = (!is_map).then(|| y[n + n * n] / elapsed);
                    if rates.iter().any(|v| !v.is_finite())
                        || divergence.is_some_and(|v| !v.is_finite())
                    {
                        return Err(Error::new(
                            "unrepresentable finite-time exponent or divergence",
                        ));
                    }
                    rates.sort_by(|x, y| y.total_cmp(x));
                    let row = Record {
                        elapsed,
                        rates,
                        mean_divergence: divergence,
                    };
                    if block % stride == 0 || block == blocks[phase] {
                        result.rows.push(row);
                        pending = None;
                    } else {
                        pending = Some(row);
                    }
                }
                last_elapsed = elapsed;
            }
        }
        Ok(())
    })();
    result.evaluations = work.evaluations;
    if let Err(e) = run {
        if let Some(row) = pending {
            result.rows.push(row);
        }
        if result.rows.is_empty() && !cancel.load(Ordering::Acquire) {
            return Err(e);
        }
        result.termination = if cancel.load(Ordering::Relaxed) {
            "cancelled"
        } else if e.message.contains("budget") {
            "work_limit"
        } else {
            "numerical_failure"
        };
        result.message = Some(e.to_string());
    }
    Ok(result)
}

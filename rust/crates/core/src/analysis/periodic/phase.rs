//! First-order phase response from the periodic adjoint boundary condition.
pub mod amplitude;
pub mod locking;
use super::{
    dot, integrate, magnitude, norm, shoot_with_work, solve, Error, Experiment, PeriodicOrbit,
    ShootingOptions, Work,
};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Debug)]
pub struct Response {
    pub orbit: PeriodicOrbit,
    /// Time-phase normalization Z(t) dot f(x(t)) = 1.
    pub adjoint: Vec<Vec<f64>>,
    pub boundary_error: f64,
    pub normalization_error: f64,
    pub evaluations: usize,
}

/// Solve the periodic left neutral covector, then propagate each discrete
/// tangent map's transpose backward. An inverse of the one-period monodromy
/// can lose the strongly contracting direction even on a well-resolved cycle.
pub fn response(
    exp: &Experiment,
    seed: &[f64],
    period: f64,
    options: ShootingOptions,
    cancel: &AtomicBool,
) -> Result<Response, Error> {
    let mut work = Work::new(cancel);
    let orbit = shoot_with_work(exp, seed, period, options, &mut work)?;
    if orbit.stability != "stable" {
        return Err(Error::new(
            "phase response requires a resolved attracting periodic orbit",
        ));
    }
    let n = seed.len();
    work.charge(exp, 1)?;
    let f = exp.rhs(0., &orbit.state)?;
    let speed = magnitude(&f);
    let mut bordered = vec![vec![0.; n + 1]; n + 1];
    for i in 0..n {
        for j in 0..n {
            bordered[i][j] = orbit.monodromy[j][i];
        }
        bordered[i][i] -= 1.;
        bordered[i][n] = f[i] / speed;
        bordered[n][i] = f[i];
    }
    let mut unit = vec![0.; n + 1];
    unit[n] = 1.;
    let solution = solve(bordered, unit)?;
    let mut adjoint = vec![vec![0.; n]; options.steps + 1];
    adjoint[options.steps].copy_from_slice(&solution[..n]);
    let h = orbit.period / options.steps as f64;
    let mut normalization_error = 0.0_f64;
    for i in (0..options.steps).rev() {
        let start = &orbit.samples[i];
        let step = integrate(exp, start, h, 1, true, &mut work)?;
        let (previous, next) = adjoint.split_at_mut(i + 1);
        for col in 0..n {
            previous[i][col] = step
                .matrix
                .iter()
                .zip(&next[0])
                .map(|(row, z)| row[col] * z)
                .sum();
        }
        work.charge(exp, 1)?;
        let f = exp.rhs(0., start)?;
        let err = (dot(&previous[i], &f) - 1.).abs();
        if !err.is_finite() {
            return Err(Error::new("unrepresentable adjoint phase normalization"));
        }
        normalization_error = normalization_error.max(err);
    }
    work.charge(exp, 1)?;
    let last = adjoint.last().unwrap();
    let end = orbit.samples.last().unwrap();
    let end_error = (dot(last, &exp.rhs(0., end)?) - 1.).abs();
    if !end_error.is_finite() {
        return Err(Error::new("unrepresentable adjoint endpoint"));
    }
    normalization_error = normalization_error.max(end_error);
    let gap: Vec<_> = adjoint[0].iter().zip(last).map(|(a, b)| a - b).collect();
    let boundary_error = norm(&gap);
    if !boundary_error.is_finite()
        || boundary_error > 1e-3 * norm(last)
        || normalization_error > 1e-3
    {
        return Err(Error::new(
            "periodic adjoint boundary/normalization unresolved on this mesh",
        ));
    }
    Ok(Response {
        orbit,
        adjoint,
        boundary_error,
        normalization_error,
        evaluations: work.evaluations,
    })
}

#[derive(Debug)]
pub struct Lock {
    /// Time-phase difference modulo the period. Positive means oscillator two leads.
    pub lag: f64,
    pub stability: &'static str,
}

#[derive(Debug)]
pub struct Interaction {
    pub lags: Vec<f64>,
    pub h: Vec<f64>,
    pub relative_drift: Vec<f64>,
    pub locks: Vec<Lock>,
    pub status: &'static str,
}

impl Response {
    /// Identical oscillators, G(x1,x2)=K*(x2-x1). The sign convention is
    /// psi'=detuning+H(-psi)-H(psi). Magnitudes of K use the model's time units.
    /// The periodic rectangle rule samples the entire orbit; all lags are exact
    /// grid shifts. Roots use a periodic Catmull–Rom interpolant.
    pub fn diffusive(
        &self,
        k: &[Vec<f64>],
        count: usize,
        detuning: f64,
        cancel: &AtomicBool,
    ) -> Result<Interaction, Error> {
        self.diffusive_scaled(k, count, detuning, 1., cancel)
    }

    /// Apply a separate scalar coupling strength after averaging H.
    pub fn diffusive_scaled(
        &self,
        k: &[Vec<f64>],
        count: usize,
        detuning: f64,
        strength: f64,
        cancel: &AtomicBool,
    ) -> Result<Interaction, Error> {
        let n = self.orbit.state.len();
        let grid = self
            .orbit
            .samples
            .len()
            .checked_sub(1)
            .ok_or_else(|| Error::new("empty phase response"))?;
        if !(2..=8).contains(&n)
            || !(8..=512).contains(&count)
            || !(32..=8192).contains(&grid)
            || grid % count != 0
            || !detuning.is_finite()
            || !strength.is_finite()
            || k.len() != n
            || k.iter()
                .any(|r| r.len() != n || r.iter().any(|x| !x.is_finite()))
            || self.adjoint.len() != grid + 1
            || self
                .adjoint
                .iter()
                .chain(&self.orbit.samples)
                .any(|s| s.len() != n)
            || !self.orbit.period.is_finite()
            || self.orbit.period <= 0.
        {
            return Err(Error::new("phase interaction needs a finite square coupling matrix and 8..512 lags dividing a complete orbit grid"));
        }
        let samples = &self.orbit.samples;
        // A subnormal K can lose every quadrature term when divided by the
        // mesh size, even if the separately supplied strength is large.
        // Lift by an exact power of two, leaving headroom for both dot products.
        let largest = |rows: &[Vec<f64>]| rows.iter().flatten().map(|v| v.abs()).fold(0., f64::max);
        let kmax = largest(k);
        let lift = if kmax > 0. && kmax < f64::MIN_POSITIVE * grid as f64 {
            let log_bound = kmax.log2()
                + largest(samples).max(1.).log2()
                + largest(&self.adjoint).max(1.).log2()
                + ((2 * n * n) as f64).log2();
            2f64.powi((1022. - log_bound).floor().clamp(0., 1022.) as i32)
        } else {
            1.
        };
        let mut projection = vec![vec![0.; n]; grid];
        for (z, p) in self.adjoint.iter().zip(&mut projection) {
            for j in 0..n {
                p[j] = k.iter().zip(z).map(|(row, zi)| (lift * row[j]) * zi).sum();
            }
        }
        let mut h = Vec::with_capacity(count);
        for lag in 0..count {
            if cancel.load(Ordering::Relaxed) {
                return Err(Error::new("phase interaction cancelled"));
            }
            let shift = lag * (grid / count);
            let mut average = 0.;
            for (i, p) in projection.iter().enumerate() {
                let next = &samples[(i + shift) % grid];
                let prior = &samples[i];
                let term: f64 = p
                    .iter()
                    .zip(next)
                    .zip(prior)
                    .map(|((w, x), y)| w * (x - y))
                    .sum();
                average += term / grid as f64;
            }
            if !average.is_finite() {
                return Err(Error::new("unrepresentable interaction average"));
            }
            h.push(average);
        }
        // The divisor restores the physical time-lag units of H in the
        // exponent-aligned classifier, before rounding the output table.
        let odd: Vec<_> = (0..count)
            .map(|i| {
                let other = h[(count - i) % count];
                let diff = h[i] - other;
                if diff.is_finite() {
                    diff * 0.5
                } else {
                    h[i] * 0.5 - other * 0.5
                }
            })
            .collect();
        let model = locking::Drift::from_odd(&odd, lift, strength, detuning)?;
        if lift != 1. {
            for value in &mut h {
                *value /= lift;
            }
        }
        let result = model.locks(cancel)?;
        let drift = model.samples();
        let lags = (0..count)
            .map(|i| (i as f64 / count as f64) * self.orbit.period)
            .collect();
        let locks = result
            .roots
            .into_iter()
            .map(|root| Lock {
                lag: root.phase * self.orbit.period,
                stability: match root.stability {
                    1 => "stable",
                    -1 => "unstable",
                    _ => "unresolved",
                },
            })
            .collect();
        let status = if result.regime == "continuum" {
            "continuum_or_below_resolution"
        } else {
            "sampled"
        };
        Ok(Interaction {
            lags,
            h,
            relative_drift: drift,
            locks,
            status,
        })
    }
}

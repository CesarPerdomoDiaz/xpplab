//! Switch a simple flip of cycles using an antisymmetric half-period condition.
use super::{
    dot, integrate, magnitude, norm, offset, report, shoot_with_work, solve, Error, Experiment,
    PeriodicOrbit, Phase, ShootingOptions, Work,
};
use crate::analysis::schur;
use std::sync::atomic::AtomicBool;

mod verification;
pub use verification::{
    switch_verified, DaughterProbe, Evidence, GridEvidence, Verification, VerificationOptions,
};

#[derive(Debug)]
pub struct DoubledOrbit {
    pub parent_period: f64,
    pub parent_multiplier: f64,
    pub parameter: f64,
    pub separation: f64,
    pub orbit: PeriodicOrbit,
}

struct Correction<'a> {
    phase: &'a Phase,
    mode: &'a [f64],
    amplitude: f64,
    parameter: &'a str,
    options: ShootingOptions,
}
impl Correction<'_> {
    fn residual(
        &self,
        exp: &mut Experiment,
        z: &[f64],
        work: &mut Work<'_>,
    ) -> Result<Vec<f64>, Error> {
        let n = self.mode.len();
        exp.set_parameter(self.parameter, z[n + 1])?;
        let half = integrate(
            exp,
            &z[..n],
            z[n] * 0.5,
            self.options.steps / 2,
            false,
            work,
        )?
        .end;
        let end = integrate(exp, &half, z[n] * 0.5, self.options.steps / 2, false, work)?.end;
        let mut f: Vec<_> = end.iter().zip(z).map(|(a, b)| a - b).collect();
        f.push(offset(&z[..n], &self.phase.seed, &self.phase.normal));
        f.push(0.5 * offset(&z[..n], &half, self.mode) - self.amplitude);
        Ok(f)
    }
    fn correct(
        &self,
        exp: &mut Experiment,
        mut z: Vec<f64>,
        work: &mut Work<'_>,
    ) -> Result<(Vec<f64>, usize), Error> {
        let n = self.mode.len();
        for it in 0..=self.options.max_iterations {
            let f = self.residual(exp, &z, work)?;
            let score = norm(&f);
            if score <= self.options.tolerance {
                return Ok((z, it));
            }
            if it == self.options.max_iterations {
                break;
            }
            let mut j = vec![vec![0.; n + 2]; n + 2];
            // The half-period equation depends on both period and vary parameter.
            // Differentiate the *discrete* constrained residual, including both.
            for k in 0..n + 2 {
                let h = f64::EPSILON.cbrt() * (1. + z[k].abs());
                let mut trial = z.clone();
                trial[k] += h;
                let plus = self.residual(exp, &trial, work)?;
                let xp = trial[k];
                trial[k] = z[k] - h;
                let minus = self.residual(exp, &trial, work)?;
                for i in 0..n + 2 {
                    j[i][k] = (plus[i] - minus[i]) / (xp - trial[k]);
                }
            }
            let step = solve(j, f)?;
            let mut damping = 1.;
            let mut accepted = None;
            for _ in 0..12 {
                let trial = z
                    .iter()
                    .zip(&step)
                    .map(|(a, b)| a - damping * b)
                    .collect::<Vec<_>>();
                if trial[n] > 0.
                    && self
                        .residual(exp, &trial, work)
                        .is_ok_and(|r| norm(&r) < score)
                {
                    accepted = Some(trial);
                    break;
                }
                work.check()?;
                damping *= 0.5;
            }
            z = accepted.ok_or_else(|| Error::new("doubled-period corrector stalled"))?;
        }
        Err(Error::new("doubled-period corrector iteration limit"))
    }
}
/// Corrected parent and its projected flip direction, reused for all
/// displacement probes on this grid.
struct Flip {
    phase: Phase,
    period: f64,
    multiplier: f64,
    mode: Vec<f64>,
}

impl Flip {
    fn new(
        exp: &Experiment,
        parent: &PeriodicOrbit,
        options: ShootingOptions,
        work: &mut Work<'_>,
    ) -> Result<Self, Error> {
        let modes = schur::modes(&parent.monodromy)?;
        let near: Vec<_> = modes
            .iter()
            .filter(|m| (m.value.0 + 1.).hypot(m.value.1) < 1e-3)
            .collect();
        if near.len() != 1 || near[0].value.1.abs() > 1e-9 {
            return Err(Error::new(
                "period-doubling requires a simple resolved real minus-one multiplier",
            ));
        }
        let m = near[0];
        let q = m
            .vector
            .as_ref()
            .filter(|_| m.relative_residual.is_some_and(|r| r < 1e-8))
            .ok_or_else(|| Error::new("flip eigenvector unresolved"))?;
        let phase = Phase::new(exp, &parent.state, parent.period, options, work)?;
        let &(a, b) = q
            .iter()
            .max_by(|u, v| u.0.hypot(u.1).total_cmp(&v.0.hypot(v.1)))
            .unwrap();
        let mut v = q
            .iter()
            .map(|(r, i)| (r * a + i * b) / a.hypot(b))
            .collect::<Vec<_>>();
        let tangent = dot(&v, &phase.normal);
        for (x, e) in v.iter_mut().zip(&phase.normal) {
            *x -= tangent * e;
        }
        let length = magnitude(&v);
        if length < 1e-8 {
            return Err(Error::new(
                "flip projection nearly parallel to orbit tangent",
            ));
        }
        for x in &mut v {
            *x /= length;
        }
        Ok(Self {
            phase,
            period: parent.period,
            multiplier: m.value.0,
            mode: v,
        })
    }

    fn daughter(
        &self,
        exp: &mut Experiment,
        parameter: &str,
        p: f64,
        amplitude: f64,
        options: ShootingOptions,
        work: &mut Work<'_>,
    ) -> Result<DoubledOrbit, Error> {
        let mut z = self
            .phase
            .seed
            .iter()
            .zip(&self.mode)
            .map(|(s, v)| s + amplitude * v)
            .collect::<Vec<_>>();
        z.extend([2. * self.period, p]);
        let correct = Correction {
            phase: &self.phase,
            mode: &self.mode,
            amplitude,
            parameter,
            options,
        };
        let (z, it) = correct.correct(exp, z, work)?;
        let n = self.mode.len();
        exp.set_parameter(parameter, z[n + 1])?;
        let flow = integrate(exp, &z[..n], z[n], options.steps, true, work)?;
        let separation = magnitude(
            &z[..n]
                .iter()
                .zip(&flow.samples[options.steps / 2])
                .map(|(a, b)| a - b)
                .collect::<Vec<_>>(),
        );
        let orbit = report(exp, &self.phase, &z, flow, it, options.tolerance, work)?;
        if orbit.residual > 4. * options.tolerance
            || separation < 1.9 * amplitude
            || (orbit.period / (2. * self.period) - 1.).abs() > 0.1
        {
            return Err(Error::new(
                "doubled orbit failed period, closure or half-period separation check",
            ));
        }
        Ok(DoubledOrbit {
            parent_period: self.period,
            parent_multiplier: self.multiplier,
            parameter: z[n + 1],
            orbit,
            separation,
        })
    }
}

/// The starting parameter must already resolve a simple minus-one crossing.
/// A nonzero projected half-period displacement excludes the repeated parent.
pub fn switch(
    exp: &mut Experiment,
    seed: &[f64],
    period: f64,
    parameter: &str,
    amplitude: f64,
    options: ShootingOptions,
    cancel: &AtomicBool,
) -> Result<DoubledOrbit, Error> {
    if !amplitude.is_finite()
        || amplitude <= 64. * options.tolerance
        || !options.steps.is_multiple_of(2)
        || options.steps < 64
    {
        return Err(Error::new("doubled-period switching needs a resolved positive amplitude and even grid of at least 64 steps"));
    }
    let i = exp
        .model()
        .parameters()
        .iter()
        .position(|p| p.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown period-doubling parameter"))?;
    let p = exp.parameter_values()[i];
    let mut work = Work::new(cancel);
    let result = (|| {
        let parent = shoot_with_work(
            exp,
            seed,
            period,
            ShootingOptions {
                steps: options.steps / 2,
                ..options
            },
            &mut work,
        )?;
        let flip = Flip::new(exp, &parent, options, &mut work)?;
        flip.daughter(exp, parameter, p, amplitude, options, &mut work)
    })();
    exp.set_parameter(parameter, p)?;
    result
}

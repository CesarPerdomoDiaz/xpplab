//! Lyapunov-Schmidt reduction at fixed critical parameter followed by
//! direct equation and signed displacement corrections on both sides.
use super::{
    dot, length, newton, norm, parent::simple_mode, solve, Arm, BranchPoint, Coefficients, Context,
    CriticalPoint, Error, Probe,
};

struct Sample {
    state: Vec<f64>,
    value: f64,
    derivative: f64,
}

pub(super) struct Reduction {
    pub kind: &'static str,
    order: i32,
    factor: f64,
    samples: Vec<[Sample; 2]>,
}

fn amplitude(state: &[f64], base: &[f64], q: &[f64]) -> f64 {
    state
        .iter()
        .zip(base)
        .zip(q)
        .map(|((x, b), v)| (x - b) * v)
        .sum()
}

/// F(x,p*) = q g(a), q^T(x-x*) = a. Differentiate this system in
/// the signed coordinate a to avoid differencing two tiny residuals.
fn derivative(mut j: Vec<Vec<f64>>, q: &[f64]) -> Result<f64, Error> {
    for (row, v) in j.iter_mut().zip(q) {
        row.push(-v);
    }
    let mut last = q.to_vec();
    last.push(0.);
    j.push(last);
    let mut rhs = vec![0.; j.len()];
    rhs[q.len()] = 1.;
    Ok(solve(j, rhs)?[q.len()])
}

fn consistent(value: f64, target: f64) -> bool {
    value.is_finite() && (value - target).abs() <= 0.1 * target.abs()
}

impl Context<'_> {
    fn range_sample(&mut self, c: &CriticalPoint, a: f64) -> Result<Sample, Error> {
        let q = &c.right;
        let base = &c.sample.state;
        let n = q.len();
        let mut seed: Vec<_> = base.iter().zip(q).map(|(x, v)| x + a * v).collect();
        seed.push(0.);
        let trace = &mut self.trace;
        let (mut state, _, _) = newton(seed, 1e-14, &mut |z| {
            let mut r = trace.budget.eval(trace.exp, trace.time, &z[..n])?;
            for (f, v) in r.iter_mut().zip(q) {
                *f -= v * z[n];
            }
            r.push(amplitude(&z[..n], base, q) - a);
            Ok(r)
        })?;
        let value = state.pop().unwrap();
        let distance = length(
            &state
                .iter()
                .zip(base)
                .map(|(x, y)| x - y)
                .collect::<Vec<_>>(),
        );
        if !distance.is_finite() || distance > 1.25 * a.abs() {
            return Err(Error::new(
                "range correction is too far from the proposed kernel displacement",
            ));
        }
        let derivative = derivative(self.jacobian(&state)?, q)?;
        Ok(Sample {
            state,
            value,
            derivative,
        })
    }

    pub(super) fn reduce(
        &mut self,
        c: &CriticalPoint,
        evidence: &mut Vec<Coefficients>,
    ) -> Result<Reduction, Error> {
        self.set(c.sample.parameter)?;
        let matrix = self.jacobian(&c.sample.state)?;
        let scale = matrix.iter().map(|r| norm(r)).fold(1., f64::max);
        let slope = derivative(matrix, &c.right)?;
        let mut samples = Vec::new();
        let smallest = self.options.amplitude * 0.25;
        if smallest <= 1e-6 * norm(&c.sample.state).max(1.) {
            return Err(Error::new(
                "nested kernel displacements are too small to resolve",
            ));
        }
        for h in [smallest, 2. * smallest, self.options.amplitude] {
            let lo = self.range_sample(c, -h)?;
            let hi = self.range_sample(c, h)?;
            let quadratic = (hi.derivative - lo.derivative) / (4. * h);
            let cubic = (hi.derivative + lo.derivative - 2. * slope) / (6. * h * h);
            let secant_quadratic = (hi.value + lo.value) / (2. * h * h);
            let secant_cubic = (hi.value - lo.value - 2. * slope * h) / (2. * h * h * h);
            if [quadratic, cubic, secant_quadratic, secant_cubic]
                .iter()
                .any(|v| !v.is_finite())
            {
                return Err(Error::new(
                    "reduced coefficients exceed the numerical range",
                ));
            }
            evidence.push(Coefficients {
                amplitude: h,
                quadratic,
                cubic,
                secant_quadratic,
                secant_cubic,
            });
            samples.push([lo, hi]);
        }
        let beta = evidence[0].quadratic;
        let gamma = evidence[0].cubic;
        let floor = 4096. * f64::EPSILON * scale / smallest;
        let negligible = evidence.iter().all(|z| {
            z.quadratic.abs() <= floor
                && z.secant_quadratic.abs() <= floor + 8e-14 / (z.amplitude * z.amplitude)
        });
        let (kind, order, coefficient) = if negligible {
            if gamma.abs() <= 256. * floor / smallest
                || !evidence
                    .iter()
                    .all(|z| consistent(z.cubic, gamma) && consistent(z.secant_cubic, gamma))
            {
                return Err(Error::new("cubic coefficient is weak, degenerate or inconsistent across nested amplitudes"));
            }
            ("pitchfork_like", 2, gamma)
        } else {
            if beta.abs() <= 256. * floor
                || !evidence
                    .iter()
                    .all(|z| consistent(z.quadratic, beta) && consistent(z.secant_quadratic, beta))
            {
                return Err(Error::new(
                    "quadratic coefficient is ambiguous or inconsistent across nested amplitudes",
                ));
            }
            ("transcritical_like", 1, beta)
        };
        Ok(Reduction {
            kind,
            order,
            factor: -coefficient / c.alpha,
            samples,
        })
    }

    fn correct_probe(
        &mut self,
        c: &CriticalPoint,
        reduction: &Reduction,
        sample: &Sample,
        a: f64,
        orientation: &[f64],
    ) -> Result<(BranchPoint, Probe), Error> {
        let q = &c.right;
        let n = q.len();
        let change = reduction.factor * a.powi(reduction.order);
        let predicted_parameter = c.sample.parameter + change;
        if !change.is_finite()
            || !predicted_parameter.is_finite()
            || change.abs() <= c.width * 32. + (1. + c.sample.parameter.abs()) * 256. * f64::EPSILON
        {
            return Err(Error::new("daughter parameter displacement is unresolved"));
        }
        let mut seed = self.parent(predicted_parameter)?;
        for ((x, y), b) in seed.iter_mut().zip(&sample.state).zip(&c.sample.state) {
            *x += y - b;
        }
        seed.push(predicted_parameter);
        let tol = self.trace.tol.min(1e-11);
        let (z, _, iterations) = newton(seed, tol, &mut |trial| {
            let mut f = self.trace.field(trial)?;
            f[n] = amplitude(&trial[..n], &self.parent(trial[n])?, q) - a;
            for x in &mut f {
                *x /= a.abs();
            }
            Ok(f)
        })?;
        let p = self.trace.point(&z, orientation, iterations, 0.)?;
        self.verify_regular(&p)?;
        let (eigenvalue, complement) = simple_mode(&self.jacobian(&p.equilibrium.state)?)?;
        if complement != c.sample.unstable_complement {
            return Err(Error::new(
                "the daughter complement changes unstable dimension",
            ));
        }
        let displacement = self.displacement(&p, q)?;
        let actual = p.parameter - c.sample.parameter;
        let parameter_ratio = actual / change;
        let mode_ratio = eigenvalue / (-(reduction.order as f64) * c.alpha * actual);
        let parent_residual = self.parent_check(p.parameter)?;
        if !parameter_ratio.is_finite()
            || !mode_ratio.is_finite()
            || (parameter_ratio - 1.).abs() > 0.15
            || (mode_ratio - 1.).abs() > 0.25
            || (displacement - a).abs() > 1e-7 * a.abs()
            || dot(&p.tangent, orientation) < 0.8
        {
            return Err(Error::new("corrected daughter disagrees with the predicted displacement, tangent or critical mode"));
        }
        let evidence = Probe {
            amplitude: a,
            predicted_parameter,
            parameter: p.parameter,
            state: p.equilibrium.state.clone(),
            residual: p.equilibrium.residual,
            parent_residual,
            eigenvalue,
            parameter_ratio,
            mode_ratio,
        };
        Ok((p, evidence))
    }

    pub(super) fn seeds(
        &mut self,
        c: &CriticalPoint,
        reduction: &Reduction,
        probes: &mut Vec<Probe>,
    ) -> Result<Vec<Arm>, Error> {
        let dp = if reduction.order == 1 {
            reduction.factor
        } else {
            0.
        };
        let mut tangent: Vec<_> = c
            .right
            .iter()
            .zip(&self.slope)
            .map(|(v, s)| v + s * dp)
            .collect();
        tangent.push(dp);
        let scale = length(&tangent);
        if !scale.is_finite() || scale == 0. {
            return Err(Error::new("daughter tangent is unresolved"));
        }
        let mut arms = Vec::new();
        for (i, pair) in reduction.samples.iter().enumerate() {
            let h = self.options.amplitude * [0.25, 0.5, 1.][i];
            for (sample, sign) in pair.iter().zip([-1_i8, 1]) {
                let orientation: Vec<_> = tangent.iter().map(|x| sign as f64 * x / scale).collect();
                let (p, check) =
                    self.correct_probe(c, reduction, sample, sign as f64 * h, &orientation)?;
                probes.push(check);
                if i == 2 {
                    arms.push(Arm {
                        sign,
                        parameter_direction: if p.parameter > c.sample.parameter {
                            1
                        } else {
                            -1
                        },
                        tangent_at_crossing: orientation,
                        points: vec![p],
                        termination: "tracing",
                        message: None,
                    });
                }
            }
        }
        Ok(arms)
    }
}

//! Locate and test a simple zero on a supplied affine equilibrium family.
use super::{
    dot, length, norm, solve, spectrum, BranchPoint, Context, CriticalPoint, Error, ParentSample,
    SwitchReport,
};

fn scale(j: &[Vec<f64>]) -> f64 {
    j.iter().map(|r| norm(r)).fold(1., f64::max)
}

pub(super) fn unstable(modes: &[(f64, f64)]) -> usize {
    modes.iter().filter(|(re, _)| *re > 0.).count()
}

/// Refuse simultaneous zeros, Hopf modes and ambiguous eigenvalue tracking.
pub(super) fn simple_mode(j: &[Vec<f64>]) -> Result<(f64, usize), Error> {
    let mut modes = spectrum(j)?;
    modes.sort_by(|a, b| a.0.hypot(a.1).total_cmp(&b.0.hypot(b.1)));
    let (critical, im) = modes[0];
    let unit = scale(j);
    if !critical.is_finite()
        || !im.is_finite()
        || im.abs() > 128. * f64::EPSILON * unit
        || modes[1..].iter().any(|(re, im)| {
            !re.is_finite() || !im.is_finite() || re.abs() <= (2. * critical.abs()).max(1e-7 * unit)
        })
    {
        return Err(Error::new(
            "an isolated simple real eigenvalue with a hyperbolic complement is required",
        ));
    }
    Ok((critical, unstable(&modes[1..])))
}

fn pinned(j: &[Vec<f64>], row: usize, col: usize) -> Option<Vec<f64>> {
    let mut a = j.to_vec();
    a[row].fill(0.);
    a[row][col] = 1.;
    let mut b = vec![0.; j.len()];
    b[row] = 1.;
    solve(a, b).ok()
}

struct Kernel {
    right: Vec<f64>,
    left: Vec<f64>,
    residual: f64,
}

/// Try all at most 64 choices of row and pinned component. Prefer the
/// pair requiring the smallest unnormalized vectors. Check both residuals
/// against the full matrix, including the rows omitted from the solves.
fn kernel(j: &[Vec<f64>]) -> Result<Kernel, Error> {
    let n = j.len();
    let transpose: Vec<Vec<_>> = (0..n)
        .map(|k| j.iter().map(|row| row[k]).collect())
        .collect();
    let mut best = None;
    let mut score = f64::INFINITY;
    for i in 0..n {
        for k in 0..n {
            let (Some(mut q), Some(mut left)) = (pinned(j, i, k), pinned(&transpose, k, i)) else {
                continue;
            };
            let nq = length(&q);
            let nl = length(&left);
            if !nq.is_finite() || !nl.is_finite() || nq * nl >= score {
                continue;
            }
            let mut largest = 0;
            for k in 1..n {
                if q[k].abs() > q[largest].abs() {
                    largest = k;
                }
            }
            let orient = q[largest].signum();
            for v in &mut q {
                *v = orient * (*v / nq);
            }
            for v in &mut left {
                *v /= nl;
            }
            let overlap = dot(&left, &q);
            if !overlap.is_finite() || overlap.abs() < 0.05 {
                continue;
            }
            for v in &mut left {
                *v /= overlap;
            }
            let mut residual = 0.0_f64;
            for row in 0..n {
                let r = dot(&j[row], &q).abs();
                let l = dot(&transpose[row], &left).abs();
                if !r.is_finite() || !l.is_finite() {
                    residual = f64::INFINITY;
                    break;
                }
                residual = residual.max(r).max(l);
            }
            if residual <= 1e-10 * scale(j) {
                score = nq * nl;
                best = Some(Kernel {
                    right: q,
                    left,
                    residual,
                });
            }
        }
    }
    best.ok_or_else(|| {
        Error::new("left and right null vectors are unresolved or nearly orthogonal")
    })
}

impl Context<'_> {
    pub(super) fn parent_check(&mut self, parameter: f64) -> Result<f64, Error> {
        let state = self.parent(parameter)?;
        self.set(parameter)?;
        let f = self
            .trace
            .budget
            .eval(self.trace.exp, self.trace.time, &state)?;
        let residual = norm(&f);
        let allowance = (32. * f64::EPSILON * norm(&state).max(1.)).min(self.trace.tol.min(1e-12));
        if f.iter().any(|x| !x.is_finite()) || residual > allowance {
            return Err(Error::new(format!("proposed affine parent is not an equilibrium at parameter {parameter}, residual {residual:e}")));
        }
        Ok(residual)
    }

    fn sample(&mut self, parameter: f64) -> Result<ParentSample, Error> {
        let residual = self.parent_check(parameter)?;
        let state = self.parent(parameter)?;
        let (eigenvalue, unstable_complement) = simple_mode(&self.jacobian(&state)?)?;
        if *self.unstable_complement.get_or_insert(unstable_complement) != unstable_complement {
            return Err(Error::new(
                "the parent complement changes unstable dimension",
            ));
        }
        Ok(ParentSample {
            parameter,
            state,
            residual,
            eigenvalue,
            unstable_complement,
        })
    }

    pub(super) fn verify_regular(&mut self, point: &BranchPoint) -> Result<(), Error> {
        let eq = &point.equilibrium;
        if !eq.stability_resolved() {
            return Err(Error::new("daughter stability is numerically unresolved"));
        }
        self.set(point.parameter)?;
        let j = self.jacobian(&eq.state)?;
        let unit = scale(&j);
        let ad_modes = spectrum(&j)?;
        if eq
            .jacobian
            .iter()
            .flatten()
            .zip(j.iter().flatten())
            .any(|(a, b)| (a - b).abs() > 1e-6 * unit)
            || eq
                .eigenvalues
                .iter()
                .chain(&ad_modes)
                .any(|(re, im)| !re.is_finite() || !im.is_finite() || re.abs() <= 1e-8 * unit)
            || unstable(&eq.eigenvalues) != unstable(&ad_modes)
            || eq.residual > self.trace.tol
        {
            return Err(Error::new(
                "daughter linearization or equilibrium residual is unresolved",
            ));
        }
        Ok(())
    }

    pub(super) fn locate(&mut self, out: &mut SwitchReport) -> Result<CriticalPoint, Error> {
        let center = self.options.candidate;
        let radius = self.options.radius;
        if center - radius >= center || center + radius <= center {
            return Err(Error::new(
                "candidate parameter bracket is not representable",
            ));
        }
        out.anchor_residual = Some(self.parent_check(self.origin)?);
        for factor in [-1., -0.5, -0.25, 0., 0.25, 0.5, 1.] {
            out.parent_samples
                .push(self.sample(center + radius * factor)?);
        }
        let samples = &out.parent_samples;
        let mut low = samples[0].parameter;
        let mut high = samples[6].parameter;
        let initial = samples[0].eigenvalue;
        let last = samples[6].eigenvalue;
        if initial == 0. || last == 0. || initial.signum() == last.signum() {
            return Err(Error::new(
                "no strict sign change of an isolated real eigenvalue in the candidate bracket",
            ));
        }
        if samples.windows(2).any(|p| {
            (p[1].eigenvalue - p[0].eigenvalue).signum() != last.signum()
                || p[1].eigenvalue == p[0].eigenvalue
        }) {
            return Err(Error::new(
                "parent eigenvalue is not monotone across the sampled bracket",
            ));
        }
        out.stage = "kernel";
        for _ in 0..64 {
            let mid = low + (high - low) * 0.5;
            if high - low <= 64. * f64::EPSILON * (1. + mid.abs()) {
                break;
            }
            let value = self.sample(mid)?.eigenvalue;
            if value == 0. {
                low = mid;
                high = mid;
                break;
            }
            if initial.signum() == value.signum() {
                low = mid;
            } else {
                high = mid;
            }
        }
        let root = low + (high - low) * 0.5;
        let width = high - low;
        if !root.is_finite()
            || (root - center).abs() > radius * 0.5
            || width > 128. * f64::EPSILON * (1. + root.abs())
        {
            return Err(Error::new(
                "critical parameter must lie in the central half of a resolved bracket",
            ));
        }
        let sample = self.sample(root)?;
        let matrix = self.jacobian(&sample.state)?;
        let kernel = kernel(&matrix)?;
        let mut crossing_slopes = [0.; 3];
        for (index, step) in [radius * 0.5, radius * 0.25, radius * 0.125]
            .into_iter()
            .enumerate()
        {
            let lower = self.sample(root - step)?;
            let upper = self.sample(root + step)?;
            crossing_slopes[index] =
                (upper.eigenvalue - lower.eigenvalue) / (upper.parameter - lower.parameter);
        }
        let alpha = crossing_slopes[2];
        if alpha.abs() * radius < 1e-7 * scale(&matrix)
            || crossing_slopes
                .iter()
                .any(|s| !s.is_finite() || (*s - alpha).abs() > 0.05 * alpha.abs())
        {
            return Err(Error::new(
                "the parent eigenvalue crossing is weak or inconsistent across three radii",
            ));
        }
        Ok(CriticalPoint {
            sample,
            width,
            right: kernel.right,
            left: kernel.left,
            null_residual: kernel.residual,
            crossing_slopes,
            alpha,
        })
    }
}

//! Bounded small-system analysis in the model's physical coordinates.
//! The caller supplies the evaluation time for vector fields and Jacobians.
use crate::{Error, Experiment};
use std::sync::atomic::{AtomicBool, Ordering};

pub mod branch;
pub mod bvp;
pub mod control;
pub mod dual;
pub mod field;
pub mod lyapunov;
pub mod periodic;
pub mod schur;
pub mod section;
mod tangent;

// Cap work across the whole operation, including Jacobian perturbations,
// Newton line searches and every point of a continuation.
struct RhsBudget<'a> {
    calls: u64,
    cancel: Option<&'a AtomicBool>,
    exhausted: bool,
}

impl RhsBudget<'_> {
    fn new(exp: &Experiment) -> Self {
        Self {
            calls: crate::simulation::MAX_INSTRUCTIONS
                / exp.model().instructions_per_rhs.max(1) as u64,
            cancel: None,
            exhausted: false,
        }
    }
    fn charge(&mut self, calls: u64) -> Result<(), Error> {
        if self.cancel.is_some_and(|c| c.load(Ordering::Acquire)) {
            return Err(Error::new("analysis cancelled"));
        }
        if self.exhausted || self.calls < calls {
            self.exhausted = true;
            return Err(Error::new("analysis RHS work budget exceeded"));
        }
        self.calls -= calls;
        Ok(())
    }
    fn eval(&mut self, exp: &Experiment, time: f64, state: &[f64]) -> Result<Vec<f64>, Error> {
        self.charge(1)?;
        exp.rhs(time, state)
    }
}

#[derive(Debug)]
pub struct Equilibrium {
    pub state: Vec<f64>,
    pub residual: f64,
    pub iterations: usize,
    /// Row-major Jacobian of the vector field at the returned point.
    pub jacobian: Vec<Vec<f64>>,
    /// Measured modes, retained even if the stability signs are unresolved.
    pub eigenvalues: Vec<(f64, f64)>,
    /// A local classification. Check this before interpreting individual signs.
    pub stability: &'static str,
}

impl Equilibrium {
    fn stability_resolved(&self) -> bool {
        matches!(self.stability, "stable" | "unstable" | "saddle")
    }
}

fn norm(v: &[f64]) -> f64 {
    v.iter().fold(0.0, |n, &x| n.max(x.abs()))
}

/// Centered differences with a coordinate-scaled step. Divide by the actual
/// representable displacement; reject points outside the expression domain.
pub fn jacobian(exp: &Experiment, time: f64, state: &[f64]) -> Result<Vec<Vec<f64>>, Error> {
    if exp.model().dynamics() != crate::Dynamics::Ordinary
        || state.len() != exp.initial_values().len()
        || state.is_empty()
        || !time.is_finite()
    {
        return Err(Error::new(
            "Jacobian needs one finite time and a complete state",
        ));
    }
    let mut budget = RhsBudget::new(exp);
    differences(state, &mut |x| budget.eval(exp, time, x))
}

fn differences(
    x: &[f64],
    f: &mut impl FnMut(&[f64]) -> Result<Vec<f64>, Error>,
) -> Result<Vec<Vec<f64>>, Error> {
    let n = x.len();
    let mut jac = vec![vec![0.0; n]; n];
    for (j, &v) in x.iter().enumerate() {
        let h = f64::EPSILON.cbrt() * v.abs().max(1.0);
        let mut trial = x.to_vec();
        trial[j] = v + h;
        let hi = f(&trial)?;
        let upper = trial[j];
        trial[j] = v - h;
        let lo = f(&trial)?;
        let width = upper - trial[j];
        for i in 0..n {
            jac[i][j] = (hi[i] - lo[i]) / width;
            if !jac[i][j].is_finite() || !width.is_finite() {
                return Err(Error::new(
                    "Jacobian difference is outside floating-point range",
                ));
            }
        }
    }
    Ok(jac)
}

// Row equilibration followed by Gaussian elimination with partial pivoting.
// The augmented Newton matrix includes one continuation coordinate.
pub(crate) fn solve(mut a: Vec<Vec<f64>>, mut b: Vec<f64>) -> Result<Vec<f64>, Error> {
    let n = b.len();
    let singular = || Error::new("singular or ill-conditioned Newton matrix");
    for (row, rhs) in a.iter_mut().zip(&mut b) {
        let scale = norm(row);
        if scale == 0.0 || !scale.is_finite() {
            return Err(singular());
        }
        for v in row {
            *v /= scale;
        }
        *rhs /= scale;
    }
    for j in 0..n {
        let pivot = (j..n)
            .max_by(|&p, &q| a[p][j].abs().total_cmp(&a[q][j].abs()))
            .unwrap();
        if a[pivot][j].abs() <= 64.0 * f64::EPSILON {
            return Err(singular());
        }
        a.swap(pivot, j);
        b.swap(pivot, j);
        for i in j + 1..n {
            let ratio = a[i][j] / a[j][j];
            for k in j + 1..n {
                a[i][k] -= ratio * a[j][k];
            }
            b[i] -= ratio * b[j];
        }
    }
    for i in (0..n).rev() {
        for j in i + 1..n {
            b[i] -= a[i][j] * b[j];
        }
        b[i] /= a[i][i];
    }
    if b.iter().any(|v| !v.is_finite()) {
        return Err(singular());
    }
    Ok(b)
}

fn newton(
    mut x: Vec<f64>,
    tol: f64,
    f: &mut impl FnMut(&[f64]) -> Result<Vec<f64>, Error>,
) -> Result<(Vec<f64>, f64, usize), Error> {
    if !tol.is_finite() || tol <= 0.0 {
        return Err(Error::new("residual tolerance must be positive and finite"));
    }
    for iteration in 0..=48 {
        let residual = f(&x)?;
        if residual.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite Newton residual"));
        }
        let magnitude = norm(&residual);
        if magnitude <= tol {
            return Ok((x, magnitude, iteration));
        }
        if iteration == 48 {
            return Err(Error::new(format!(
                "Newton iteration limit, residual {magnitude:e}"
            )));
        }
        let dx = solve(differences(&x, f)?, residual)?;
        let mut factor = 1.0;
        let mut accepted = false;
        for _ in 0..20 {
            let trial: Vec<_> = x.iter().zip(&dx).map(|(x, d)| x - factor * d).collect();
            if trial.iter().all(|v| v.is_finite())
                && f(&trial).is_ok_and(|r| r.iter().all(|v| v.is_finite()) && norm(&r) < magnitude)
            {
                x = trial;
                accepted = true;
                break;
            }
            factor *= 0.5;
        }
        if !accepted {
            return Err(Error::new(format!(
                "Newton line search stalled at residual {magnitude:e}"
            )));
        }
    }
    unreachable!()
}

fn spectrum(j: &[Vec<f64>]) -> Result<Vec<(f64, f64)>, Error> {
    if j.len() > 2 {
        return Ok(schur::modes(j)?.into_iter().map(|v| v.value).collect());
    }
    if j.len() == 1 {
        return Ok(vec![(j[0][0], 0.0)]);
    }
    let scale = j.iter().map(|r| norm(r)).fold(0.0_f64, f64::max);
    if scale == 0.0 {
        return Ok(vec![(0.0, 0.0); 2]);
    }
    let (a, b, c, d) = (
        j[0][0] / scale,
        j[0][1] / scale,
        j[1][0] / scale,
        j[1][1] / scale,
    );
    let half_trace = 0.5 * (a + d);
    let discriminant = (0.5 * (a - d)).powi(2) + b * c;
    let eig = if discriminant < 0.0 {
        let im = (-discriminant).sqrt() * scale;
        vec![(half_trace * scale, im), (half_trace * scale, -im)]
    } else {
        let q = half_trace + discriminant.sqrt().copysign(half_trace);
        let second = if q == 0.0 {
            0.0
        } else {
            a.mul_add(d, -b * c) / q
        };
        vec![(q * scale, 0.0), (second * scale, 0.0)]
    };
    if eig.iter().any(|(r, i)| !r.is_finite() || !i.is_finite()) {
        return Err(Error::new("eigenvalue exceeds numerical range"));
    }
    Ok(eig)
}

// A centered slope across a jump can give a large eigenvalue with the
// opposite stability from either side. Check convergence of one-sided slopes
// at two scales before certifying a local linearization.
fn equilibrium_jacobian(
    exp: &Experiment,
    time: f64,
    state: &[f64],
    budget: &mut RhsBudget<'_>,
) -> Result<(Vec<Vec<f64>>, f64), Error> {
    let n = state.len();
    let mut spread = [0.; 8];
    let center = budget.eval(exp, time, state)?;
    let mut jac = vec![vec![0.; n]; n];
    for (j, &x) in state.iter().enumerate() {
        let h = f64::EPSILON.cbrt() * x.abs().max(1.);
        let mut slopes = |step: f64| -> Result<Vec<(f64, f64, f64)>, Error> {
            let mut probe = state.to_vec();
            probe[j] = x + step;
            let right_width = probe[j] - x;
            let upper = budget.eval(exp, time, &probe)?;
            probe[j] = x - step;
            let left_width = x - probe[j];
            let lower = budget.eval(exp, time, &probe)?;
            Ok((0..n)
                .map(|i| {
                    let right = (upper[i] - center[i]) / right_width;
                    let left = (center[i] - lower[i]) / left_width;
                    let noise = (32.
                        * f64::EPSILON
                        * center[i].abs().max(upper[i].abs()).max(lower[i].abs()))
                        / left_width.min(right_width);
                    (left, right, noise)
                })
                .collect())
        };
        let coarse = slopes(h)?;
        let fine = slopes(h * 0.5)?;
        for i in 0..n {
            let (l, r, r0) = coarse[i];
            let (ll, rr, r1) = fine[i];
            let outer = 0.5 * l + 0.5 * r;
            let inner = 0.5 * ll + 0.5 * rr;
            let scale = l.abs().max(r.abs()).max(ll.abs()).max(rr.abs());
            let allowance = 1e-4 * scale + 64. * f64::EPSILON.cbrt().powi(2) + r0 + r1;
            let gap = (l - r).abs();
            if ![outer, inner, allowance, gap].iter().all(|v| v.is_finite())
                || (ll - rr).abs() > 0.75 * gap + allowance
                || (inner - outer).abs() > 0.05 * scale + allowance
            {
                return Err(Error::new(
                    "one-sided derivatives do not resolve an equilibrium Jacobian",
                ));
            }
            jac[i][j] = inner;
            spread[i] += (inner - outer).abs();
        }
    }
    Ok((jac, norm(&spread)))
}

// Preserve the closed-form spectra for one and two states. In the 2x2
// complex Schur form the off-diagonal magnitude follows from invariance
// of the Frobenius norm. Bound the inverse on the imaginary axis as in
// schur::separates_axis, allowing a factor two for the change of basis.
fn small_axis_clearance(j: &[Vec<f64>], modes: &[(f64, f64)], error: f64) -> bool {
    let first = modes[0].0.abs();
    if j.len() == 1 {
        return error < first;
    }
    let second = modes[1].0.abs();
    let coupling = if modes[0].1 == 0. {
        (j[0][1] - j[1][0]).abs()
    } else {
        (j[0][0] - j[1][1]).hypot(j[0][1] + j[1][0])
    };
    2. * error * (1. + coupling / first.max(second)) < first.min(second)
}

/// Local Newton search. A small residual alone does not establish uniqueness.
/// For time-dependent fields a stationary point at one instant is insufficient.
pub fn equilibrium(exp: &Experiment, seed: &[f64], tol: f64) -> Result<Equilibrium, Error> {
    equilibrium_with_budget(exp, seed, tol, &mut RhsBudget::new(exp))
}

fn equilibrium_with_budget(
    exp: &Experiment,
    seed: &[f64],
    tol: f64,
    budget: &mut RhsBudget<'_>,
) -> Result<Equilibrium, Error> {
    if !(1..=8).contains(&seed.len()) || seed.len() != exp.initial_values().len() {
        return Err(Error::new("equilibrium supports one to eight states"));
    }
    if exp.model().dynamics() != crate::Dynamics::Ordinary
        || exp.model().uses_time()
        || exp.model().settings().method == crate::Method::Discrete
    {
        return Err(Error::new(
            "equilibrium requires an autonomous continuous vector field",
        ));
    }
    let time = exp.model().settings().t0;
    let (state, residual, iterations) =
        newton(seed.to_vec(), tol, &mut |x| budget.eval(exp, time, x))?;
    let (jacobian, spread) = equilibrium_jacobian(exp, time, &state, budget)?;
    let scale = jacobian.iter().map(|r| norm(r)).fold(1.0_f64, f64::max);
    // Compare independent state derivatives. Charge one AD pass per column.
    // The observed spread and roundoff allowance estimate local numerical error.
    // Truncation error and distance to an exact root remain unknown.
    budget.charge(state.len() as u64)?;
    let error = spread
        + 64. * f64::EPSILON * state.len() as f64 * scale
        + dual::equilibrium_error(exp, time, &state, &jacobian).unwrap_or(f64::INFINITY);
    let (eigenvalues, separated) = if state.len() <= 2 {
        let modes = spectrum(&jacobian)?;
        let clear = small_axis_clearance(&jacobian, &modes, error);
        (modes, clear)
    } else {
        let (modes, clear) = schur::checked_modes(&jacobian, Some(error))?;
        (modes.into_iter().map(|m| m.value).collect(), clear)
    };
    let band = 2.0 * f64::EPSILON.cbrt().powi(2) * scale;
    let stability = if !separated || eigenvalues.iter().any(|(re, _)| re.abs() <= band) {
        "nonhyperbolic_or_unresolved"
    } else if eigenvalues.iter().all(|(re, _)| *re < 0.0) {
        "stable"
    } else if eigenvalues.iter().all(|(re, _)| *re > 0.0) {
        "unstable"
    } else {
        "saddle"
    };
    Ok(Equilibrium {
        state,
        residual,
        iterations,
        jacobian,
        eigenvalues,
        stability,
    })
}

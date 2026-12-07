//! Bounded scalar and planar analysis in the model's physical coordinates.
//! The caller supplies the evaluation time for vector fields and Jacobians.
use crate::{Error, Experiment};

pub mod branch;
pub mod field;

#[derive(Debug)]
pub struct Equilibrium {
    pub state: Vec<f64>,
    pub residual: f64,
    pub iterations: usize,
    /// Row-major Jacobian of the vector field at the returned point.
    pub jacobian: Vec<Vec<f64>>,
    pub eigenvalues: Vec<(f64, f64)>,
    pub stability: &'static str,
}

fn norm(v: &[f64]) -> f64 {
    v.iter().fold(0.0, |n, &x| n.max(x.abs()))
}

/// Centered differences with a coordinate-scaled step. Divide by the actual
/// representable displacement; reject points outside the expression domain.
pub fn jacobian(exp: &Experiment, time: f64, state: &[f64]) -> Result<Vec<Vec<f64>>, Error> {
    if state.len() != exp.initial_values().len() || state.is_empty() || !time.is_finite() {
        return Err(Error::new(
            "Jacobian needs one finite time and a complete state",
        ));
    }
    differences(state, &mut |x| exp.rhs(time, x))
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
// The matrices here have at most three rows (two states and one parameter).
fn solve(mut a: Vec<Vec<f64>>, mut b: Vec<f64>) -> Result<Vec<f64>, Error> {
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

/// Local Newton search. A small residual alone does not establish uniqueness.
/// For time-dependent fields a stationary point at one instant is insufficient.
pub fn equilibrium(exp: &Experiment, seed: &[f64], tol: f64) -> Result<Equilibrium, Error> {
    if !(1..=2).contains(&seed.len()) || seed.len() != exp.initial_values().len() {
        return Err(Error::new("equilibrium supports one or two states"));
    }
    if exp.model().uses_time() || exp.model().settings().method == crate::Method::Discrete {
        return Err(Error::new(
            "equilibrium requires an autonomous continuous vector field",
        ));
    }
    let time = exp.model().settings().t0;
    let (state, residual, iterations) = newton(seed.to_vec(), tol, &mut |x| exp.rhs(time, x))?;
    let jacobian = jacobian(exp, time, &state)?;
    let eigenvalues = spectrum(&jacobian)?;
    // Near the imaginary axis finite differences cannot certify hyperbolicity.
    let scale = jacobian.iter().map(|r| norm(r)).fold(1.0_f64, f64::max);
    let band = 2.0 * f64::EPSILON.cbrt().powi(2) * scale;
    let stability = if eigenvalues.iter().any(|(re, _)| re.abs() <= band) {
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

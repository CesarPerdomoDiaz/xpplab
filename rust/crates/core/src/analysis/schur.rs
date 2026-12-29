//! Small dense real problems. Orthogonal Hessenberg reduction, complex shifted
//! QR and triangular back substitution. The returned vectors are right modes.
use super::Error;
use std::ops::{Add, Div, Mul, Neg, Sub};

#[derive(Clone, Copy, Debug, Default)]
pub(super) struct C {
    pub(super) r: f64,
    pub(super) i: f64,
}
impl C {
    pub(super) fn real(r: f64) -> Self {
        Self { r, i: 0. }
    }
    pub(super) fn conj(self) -> Self {
        Self {
            r: self.r,
            i: -self.i,
        }
    }
    pub(super) fn abs(self) -> f64 {
        self.r.hypot(self.i)
    }
    pub(super) fn scale(self, s: f64) -> Self {
        Self {
            r: self.r * s,
            i: self.i * s,
        }
    }
    fn divide_real(self, d: f64) -> Self {
        Self {
            r: self.r / d,
            i: self.i / d,
        }
    }
    fn sqrt(self) -> Self {
        if self.i == 0. && self.r == 0. {
            return self;
        }
        let s = ((self.abs() + self.r.abs()) * 0.5).sqrt();
        if self.r >= 0. {
            Self {
                r: s,
                i: self.i / (2. * s),
            }
        } else {
            Self {
                r: self.i.abs() / (2. * s),
                i: s.copysign(self.i),
            }
        }
    }
}
impl Add for C {
    type Output = Self;
    fn add(self, b: Self) -> Self {
        Self {
            r: self.r + b.r,
            i: self.i + b.i,
        }
    }
}
impl Sub for C {
    type Output = Self;
    fn sub(self, b: Self) -> Self {
        self + (-b)
    }
}
impl Neg for C {
    type Output = Self;
    fn neg(self) -> Self {
        self.scale(-1.)
    }
}
impl Mul for C {
    type Output = Self;
    fn mul(self, b: Self) -> Self {
        Self {
            r: self.r * b.r - self.i * b.i,
            i: self.i * b.r + self.r * b.i,
        }
    }
}
impl Div for C {
    type Output = Self;
    fn div(self, b: Self) -> Self {
        let v = b.abs();
        (self * b.scale(1. / v).conj()).scale(1. / v)
    }
}

#[derive(Debug, Clone)]
pub struct Mode {
    pub value: (f64, f64),
    /// Unit vector in original coordinates. Clustered eigenvalues do not
    /// individually define a well-conditioned basis.
    pub vector: Option<Vec<(f64, f64)>>,
    pub relative_residual: Option<f64>,
}

type Matrix = Vec<Vec<C>>;

fn rotate_columns(m: &mut Matrix, k: usize, a: C, b: C) {
    for row in m {
        let (x, y) = (row[k], row[k + 1]);
        row[k] = x * a.conj() + y * b.conj();
        row[k + 1] = -x * b + y * a;
    }
}

fn hessenberg(h: &mut Matrix, q: &mut Matrix) {
    let n = h.len();
    for col in 0..n.saturating_sub(2) {
        for j in (col + 2..n).rev() {
            let k = j - 1;
            let (x, y) = (h[k][col], h[j][col]);
            let norm = x.abs().hypot(y.abs());
            if norm == 0. {
                continue;
            }
            let (a, b) = (x.conj().divide_real(norm), y.conj().divide_real(norm));
            for i in col..n {
                let (u, v) = (h[k][i], h[j][i]);
                h[k][i] = a * u + b * v;
                h[j][i] = -b.conj() * u + a.conj() * v;
            }
            h[j][col] = C::default();
            rotate_columns(h, k, a, b);
            rotate_columns(q, k, a, b);
        }
    }
}

fn decomposition(original: &[Vec<f64>], scale: f64) -> Result<(Matrix, Matrix), Error> {
    let n = original.len();
    let mut h: Matrix = original
        .iter()
        .map(|r| r.iter().map(|v| C::real(v / scale)).collect())
        .collect();
    let mut q: Matrix = (0..n)
        .map(|i| (0..n).map(|j| C::real(f64::from(i == j))).collect())
        .collect();
    hessenberg(&mut h, &mut q);
    let mut end = n - 1;
    let mut iterations = 0;
    while end > 0 {
        let mut lo = end;
        while lo > 0 {
            let local = h[lo][lo].abs() + h[lo - 1][lo - 1].abs();
            let threshold = (16. * f64::EPSILON * local).max(f64::MIN_POSITIVE);
            if h[lo][lo - 1].abs() <= threshold {
                h[lo][lo - 1] = C::default();
                break;
            }
            lo -= 1;
        }
        if lo == end {
            end -= 1;
            iterations = 0;
            continue;
        }
        iterations += 1;
        if iterations > 128 {
            return Err(Error::new("eigenvalue QR iteration limit"));
        }
        let a = h[end - 1][end - 1];
        let d = h[end][end];
        let half = (a - d).scale(0.5);
        let center = (a + d).scale(0.5);
        let root = (half * half + h[end - 1][end] * h[end][end - 1]).sqrt();
        let candidates = [center + root, center - root];
        let mut shift = *candidates
            .iter()
            .min_by(|x, y| (**x - d).abs().total_cmp(&(**y - d).abs()))
            .unwrap();
        if iterations % 24 == 0 {
            shift = d + C::real(0.75 * h[end][end - 1].abs());
        }
        for k in lo..end {
            let (x, y) = if k == lo {
                (h[k][k] - shift, h[k + 1][k])
            } else {
                (h[k][k - 1], h[k + 1][k - 1])
            };
            let norm = x.abs().hypot(y.abs());
            if norm == 0. {
                continue;
            }
            let (a, b) = (x.conj().divide_real(norm), y.conj().divide_real(norm));
            for j in k.saturating_sub(1)..n {
                let (u, v) = (h[k][j], h[k + 1][j]);
                h[k][j] = a * u + b * v;
                h[k + 1][j] = -b.conj() * u + a.conj() * v;
            }
            if k > lo {
                h[k + 1][k - 1] = C::default();
            }
            rotate_columns(&mut h, k, a, b);
            rotate_columns(&mut q, k, a, b);
        }
    }
    Ok((h, q))
}

// Work in the same scaled Schur form as the reported eigenvalues. Bound
// ||Q^-1||∞ by ||Q*||∞ / (1 - ||I-Q*Q||∞) and include the measured
// decomposition error AQ-QH as well as a perturbation in the input matrix.
fn separates_axis(a: &[Vec<f64>], scale: f64, h: &Matrix, q: &Matrix, error: f64) -> bool {
    let n = a.len();
    let mut norm = 0.0_f64;
    let mut adjoint = 0.0_f64;
    let mut defect = 0.0_f64;
    let mut orthogonality = 0.0_f64;
    for i in 0..n {
        norm = norm.max(q[i].iter().map(|x| x.abs()).sum());
        adjoint = adjoint.max(q.iter().map(|row| row[i].abs()).sum());
        let (mut row, mut gram) = (0., 0.);
        for j in 0..n {
            let mut residual = C::default();
            let mut inner = C::real(-f64::from(i == j));
            for k in 0..n {
                residual = residual + q[k][j].scale(a[i][k] / scale) - q[i][k] * h[k][j];
                inner = inner + q[k][i].conj() * q[k][j];
            }
            row += residual.abs();
            gram += inner.abs();
        }
        if !row.is_finite() || !gram.is_finite() {
            return false;
        }
        defect = defect.max(row);
        orthogonality = orthogonality.max(gram);
    }
    if orthogonality >= 1. {
        return false;
    }
    let radius = adjoint * (defect + norm * (error / scale)) / (1. - orthogonality);
    if !radius.is_finite() {
        return false;
    }

    // Back substitution bounds every row sum of (iyI-H)^-1 on each
    // half-axis. A pole on the opposite side is at least |lambda| away.
    // Product below one keeps the entire perturbation path off the axis.
    for side in [-1., 1.] {
        let mut rows = [0.; 8];
        for i in (0..n).rev() {
            let d = h[i][i];
            let distance = if side * d.i < 0. { d.abs() } else { d.r.abs() };
            let mut sum = 1.;
            for (j, bound) in rows.iter().enumerate().take(n).skip(i + 1) {
                sum += h[i][j].abs() * bound;
            }
            rows[i] = sum / distance;
            if !rows[i].is_finite() || rows[i] * radius >= 1. {
                return false;
            }
        }
    }
    true
}

/// Complex right eigenpairs for a finite square matrix with one to eight states.
pub fn modes(matrix: &[Vec<f64>]) -> Result<Vec<Mode>, Error> {
    Ok(checked_modes(matrix, None)?.0)
}

pub(super) fn checked_modes(
    matrix: &[Vec<f64>],
    error: Option<f64>,
) -> Result<(Vec<Mode>, bool), Error> {
    let n = matrix.len();
    if !(1..=8).contains(&n)
        || matrix
            .iter()
            .any(|r| r.len() != n || r.iter().any(|v| !v.is_finite()))
    {
        return Err(Error::new(
            "modes require a finite square matrix of order 1 to 8",
        ));
    }
    let scale = matrix.iter().flatten().map(|v| v.abs()).fold(0., f64::max);
    let scale = if scale == 0. { 1. } else { scale };
    let (h, q) = decomposition(matrix, scale)?;
    let mut modes = Vec::new();
    for j in 0..n {
        let lambda = h[j][j];
        let ev = lambda.scale(scale);
        if !ev.abs().is_finite() {
            return Err(Error::new("nonfinite eigenvalue"));
        }
        let mut mode = Mode {
            value: (ev.r, ev.i),
            vector: None,
            relative_residual: None,
        };
        let isolated =
            (0..n).all(|k| k == j || (h[k][k] - lambda).abs() > 1e-8 * (1. + lambda.abs()));
        if isolated {
            let mut y = vec![C::default(); n];
            y[j] = C::real(1.);
            for k in (0..j).rev() {
                let sum = (k + 1..=j)
                    .map(|l| h[k][l] * y[l])
                    .fold(C::default(), |a, b| a + b);
                y[k] = sum / (lambda - h[k][k]);
            }
            let mut x: Vec<_> = q
                .iter()
                .map(|r| r.iter().zip(&y).fold(C::default(), |s, (&a, &b)| s + a * b))
                .collect();
            let norm = x.iter().fold(0.0_f64, |s, v| s.hypot(v.abs()));
            if !norm.is_finite() || norm == 0. {
                return Err(Error::new("unresolved eigenvector norm"));
            }
            for v in &mut x {
                *v = v.divide_real(norm);
            }
            let residual = matrix
                .iter()
                .zip(&x)
                .map(|(row, &xi)| {
                    let ax = row
                        .iter()
                        .zip(&x)
                        .fold(C::default(), |s, (&a, &v)| s + v.scale(a / scale));
                    (ax - lambda * xi).abs()
                })
                .fold(0., f64::max)
                / (1. + lambda.abs());
            if !residual.is_finite() || residual > 1e-8 {
                return Err(Error::new("eigenvector residual exceeds budget"));
            }
            mode.relative_residual = Some(residual);
            mode.vector = Some(x.iter().map(|v| (v.r, v.i)).collect());
        }
        modes.push(mode);
    }
    let separated = error.is_some_and(|e| separates_axis(matrix, scale, &h, &q, e));
    Ok((modes, separated))
}

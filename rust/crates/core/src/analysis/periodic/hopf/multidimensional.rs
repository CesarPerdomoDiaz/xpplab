//! Kuznetsov's unit-right-eigenvector first Lyapunov coefficient.
//! Directional differences of source AD Jacobians contract the multilinear
//! forms without constructing third-order derivative tensors.
use super::{
    dual, magnitude, norm, schur, solve, Dynamics, Error, Experiment, HopfPoint, Method, Work,
};
use schur::C;

type Matrix = Vec<Vec<f64>>;

fn jac(exp: &Experiment, x: &[f64], work: &mut Work<'_>) -> Result<Matrix, Error> {
    work.charge(exp, x.len())?;
    dual::jacobian(exp, 0., x)
}

fn row_action(a: &Matrix, x: &[C]) -> Vec<C> {
    a.iter()
        .map(|row| {
            row.iter()
                .zip(x)
                .fold(C::default(), |s, (a, b)| s + b.scale(*a))
        })
        .collect()
}

fn resolvent(a: &Matrix, rhs: &[C], freq: f64) -> Result<Vec<C>, Error> {
    // At zero solve A x = b. Otherwise solve (i freq I - A) x = b.
    let n = a.len();
    let mut m = vec![vec![0.; 2 * n]; 2 * n];
    for i in 0..n {
        for j in 0..n {
            let v = if freq == 0. { a[i][j] } else { -a[i][j] };
            m[i][j] = v;
            m[n + i][n + j] = v;
        }
        m[i][n + i] = -freq;
        m[n + i][i] = freq;
    }
    let b: Vec<_> = rhs
        .iter()
        .map(|v| v.r)
        .chain(rhs.iter().map(|v| v.i))
        .collect();
    // Bound the inverse infinity norm on these small (at most 16x16) systems.
    let mut sums = vec![0.; 2 * n];
    for j in 0..2 * n {
        let mut unit = vec![0.; 2 * n];
        unit[j] = 1.;
        for (sum, v) in sums.iter_mut().zip(solve(m.clone(), unit)?) {
            *sum += v.abs();
        }
    }
    let cond = norm(&sums)
        * m.iter()
            .map(|r| r.iter().map(|v| v.abs()).sum())
            .fold(0., f64::max);
    if !cond.is_finite() || cond > 1e10 {
        return Err(Error::new("Hopf resolvent ill-conditioned"));
    }
    let v = solve(m, b)?;
    Ok((0..n)
        .map(|i| C {
            r: v[i],
            i: v[n + i],
        })
        .collect())
}

struct Projection<'a> {
    exp: &'a Experiment,
    x: &'a [f64],
    j: &'a Matrix,
    q: &'a [C],
    left: &'a [C],
    omega: f64,
}
impl Projection<'_> {
    fn coefficient(&self, h: f64, work: &mut Work<'_>) -> Result<(f64, f64), Error> {
        let n = self.x.len();
        let mut first = vec![vec![C::default(); n]; n];
        let mut lap = vec![vec![0.; n]; n];
        let mut scale = 0f64;
        for imag in [false, true] {
            let shift = |sign: f64| {
                self.x
                    .iter()
                    .zip(self.q)
                    .map(|(x, q)| x + sign * h * if imag { q.i } else { q.r })
                    .collect::<Vec<_>>()
            };
            let plus = jac(self.exp, &shift(1.), work)?;
            let minus = jac(self.exp, &shift(-1.), work)?;
            for i in 0..n {
                for j in 0..n {
                    let (p, m, c) = (plus[i][j], minus[i][j], self.j[i][j]);
                    let d = (p - m) / (2. * h);
                    if imag {
                        first[i][j].i = d;
                    } else {
                        first[i][j].r = d;
                    }
                    lap[i][j] += ((p - c) + (m - c)) / (h * h);
                    scale = scale.max(p.abs()).max(m.abs()).max(c.abs());
                }
            }
        }
        let b = |z: &[C], conjugate: bool| {
            first
                .iter()
                .map(|row| {
                    row.iter().zip(z).fold(C::default(), |s, (a, b)| {
                        s + (if conjugate { a.conj() } else { *a }) * *b
                    })
                })
                .collect::<Vec<_>>()
        };
        let qbar: Vec<_> = self.q.iter().map(|q| q.conj()).collect();
        let term0 = row_action(&lap, self.q);
        let term1 = b(&resolvent(self.j, &b(&qbar, false), 0.)?, false);
        let term2 = b(
            &resolvent(self.j, &b(self.q, false), 2. * self.omega)?,
            true,
        );
        let projection = (0..n).fold(C::default(), |sum, i| {
            sum + self.left[i] * (term0[i] - term1[i].scale(2.) + term2[i])
        });
        let coefficient = projection.r / (2. * self.omega);
        let roundoff = 128. * f64::EPSILON * scale * self.left.iter().map(|z| z.abs()).sum::<f64>()
            / (h * h * self.omega);
        if !coefficient.is_finite() || !roundoff.is_finite() {
            return Err(Error::new("nonfinite Hopf projection"));
        }
        Ok((coefficient, roundoff))
    }
}
fn real_at(
    exp: &mut Experiment,
    name: &str,
    p: f64,
    seed: &[f64],
    omega: f64,
    work: &mut Work<'_>,
) -> Result<f64, Error> {
    exp.set_parameter(name, p)?;
    let mut x = seed.to_vec();
    for _ in 0..10 {
        work.charge(exp, 1)?;
        let f = exp.rhs(0., &x)?;
        let j = jac(exp, &x, work)?;
        if norm(&f) <= 1e-12 * (1. + norm(&x)) {
            return schur::modes(&j)?
                .into_iter()
                .filter(|m| m.value.1 > 0.)
                .min_by(|a, b| {
                    (a.value.1 - omega)
                        .abs()
                        .total_cmp(&(b.value.1 - omega).abs())
                })
                .filter(|m| (m.value.1 - omega).abs() < 0.05 * omega)
                .map(|m| m.value.0)
                .ok_or_else(|| Error::new("parameter stencil lost its critical Hopf pair"));
        }
        for (xi, d) in x.iter_mut().zip(solve(j, f)?) {
            *xi -= d;
        }
    }
    Err(Error::new("neighboring Hopf equilibrium did not converge"))
}
pub(super) fn inspect(
    exp: &mut Experiment,
    x: &[f64],
    name: &str,
    p: f64,
    work: &mut Work<'_>,
) -> Result<HopfPoint, Error> {
    let n = x.len();
    if !(3..=8).contains(&n)
        || exp.model().states().len() != n
        || exp.model().uses_time()
        || exp.model().dynamics() != Dynamics::Ordinary
        || exp.model().settings().method == Method::Discrete
        || x.iter().any(|v| !v.is_finite())
    {
        return Err(Error::new(
            "higher-dimensional Hopf requires a smooth autonomous ODE with 3..8 states",
        ));
    }
    let j = jac(exp, x, work)?;
    let modes = schur::modes(&j)?;
    let critical = modes
        .iter()
        .filter(|m| m.value.1 > 0. && m.value.0.abs() <= 1e-6 * m.value.1)
        .collect::<Vec<_>>();
    if critical.len() != 1 {
        return Err(Error::new("Hopf requires a single isolated imaginary pair"));
    }
    let m = critical[0];
    let (real_part, omega) = m.value;
    if modes
        .iter()
        .filter(|m| m.value.0.abs() <= 1e-6 * omega)
        .count()
        != 2
    {
        return Err(Error::new("additional near-neutral Hopf modes unresolved"));
    }
    work.charge(exp, 1)?;
    let equilibrium_residual = magnitude(&exp.rhs(0., x)?);
    if equilibrium_residual > 1e-8 * omega * (1. + norm(x)) {
        return Err(Error::new("point does not resolve a Hopf equilibrium"));
    }
    let vec = |m: &schur::Mode| -> Result<Vec<C>, Error> {
        m.vector
            .as_ref()
            .filter(|_| m.relative_residual.is_some_and(|r| r < 1e-8))
            .map(|v| v.iter().map(|&(r, i)| C { r, i }).collect())
            .ok_or_else(|| Error::new("critical Hopf eigenvector unresolved"))
    };
    let mut q = vec(m)?;
    let pivot = *q.iter().max_by(|a, b| a.abs().total_cmp(&b.abs())).unwrap();
    let rotation = pivot.conj().scale(1. / pivot.abs());
    for v in &mut q {
        *v = *v * rotation;
    }
    let transposed = (0..n)
        .map(|i| j.iter().map(|r| r[i]).collect())
        .collect::<Matrix>();
    // A^T l = +i omega l gives the unconjugated left row directly.
    let left_modes = schur::modes(&transposed)?;
    let left = left_modes
        .iter()
        .find(|m| (m.value.1 - omega).hypot(m.value.0 - real_part) < 1e-7 * omega)
        .ok_or_else(|| Error::new("left Hopf mode unresolved"))?;
    let mut left = vec(left)?;
    let inner = left
        .iter()
        .zip(&q)
        .fold(C::default(), |s, (a, b)| s + *a * *b);
    if inner.abs() < 1e-8 {
        return Err(Error::new("ill-conditioned left/right Hopf projection"));
    }
    for l in &mut left {
        *l = *l / inner;
    }
    let projection = Projection {
        exp,
        x,
        j: &j,
        q: &q,
        left: &left,
        omega,
    };
    let h = 0.0005 * (1. + norm(x));
    let (coarse, _) = projection.coefficient(4. * h, work)?;
    let (medium, _) = projection.coefficient(2. * h, work)?;
    let (fine, roundoff) = projection.coefficient(h, work)?;
    let resolution = roundoff.max(2. * (fine - medium).abs().max((medium - coarse).abs()));
    let step = f64::EPSILON.cbrt() * (1. + p.abs());
    let mut slope = |h: f64| -> Result<f64, Error> {
        let a = real_at(exp, name, p + h, x, omega, work)?;
        let b = real_at(exp, name, p - h, x, omega, work)?;
        Ok((a - b) / ((p + h) - (p - h)))
    };
    let s0 = slope(2. * step)?;
    let crossing_speed = slope(step)?;
    let floor = 4. * (s0 - crossing_speed).abs() + 128. * f64::EPSILON * omega / step;
    if !floor.is_finite() || !resolution.is_finite() || crossing_speed.abs() <= floor {
        return Err(Error::new(
            "Hopf transversality or coefficient resolution unresolved",
        ));
    }
    let classification = if fine.abs() <= resolution {
        "unresolved"
    } else if fine < 0. {
        "supercritical"
    } else {
        "subcritical"
    };
    Ok(HopfPoint {
        real_part,
        omega,
        equilibrium_residual,
        crossing_speed,
        resolution,
        coefficient: fine,
        coefficients: [coarse, medium, fine],
        classification,
        eigenvector: q.into_iter().map(|v| (v.r, v.i)).collect(),
    })
}

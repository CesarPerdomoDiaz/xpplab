//! First Lyapunov coefficient in the unit right-eigenvector
//! convention of the retained XPPAUT Kuznetsov projection.
use super::{
    magnitude, norm, report, solve, Error, Experiment, Field, PeriodicOrbit, Phase,
    ShootingOptions, System, Work,
};
use crate::{
    analysis::{dual, schur},
    Dynamics, Method,
};
use std::sync::atomic::AtomicBool;

#[derive(Debug)]
pub struct HopfPoint {
    pub omega: f64,
    pub real_part: f64,
    pub equilibrium_residual: f64,
    pub crossing_speed: f64,
    pub coefficient: f64,
    pub resolution: f64,
    /// Coarse, medium, fine.
    pub coefficients: [f64; 3],
    pub classification: &'static str,
    pub eigenvector: Vec<(f64, f64)>,
}

pub struct HopfOrbit {
    pub hopf: HopfPoint,
    pub parameter: f64,
    pub orbit: PeriodicOrbit,
}

mod multidimensional;
type Matrix = [[f64; 2]; 2];

fn mul(a: Matrix, b: Matrix) -> Matrix {
    std::array::from_fn(|i| std::array::from_fn(|j| a[i][0] * b[0][j] + a[i][1] * b[1][j]))
}

fn inverse(a: Matrix) -> Result<Matrix, Error> {
    let d = a[0][0] * a[1][1] - a[1][0] * a[0][1];
    if !d.is_finite() || d.abs() < 1e-8 {
        return Err(Error::new("Hopf eigenbasis ill-conditioned"));
    }
    Ok([[a[1][1] / d, -a[0][1] / d], [-a[1][0] / d, a[0][0] / d]])
}

fn parameter(exp: &Experiment, name: &str) -> Result<f64, Error> {
    exp.model()
        .parameters()
        .iter()
        .position(|v| v.eq_ignore_ascii_case(name))
        .map(|i| exp.parameter_values()[i])
        .ok_or_else(|| Error::new("unknown Hopf parameter"))
}

fn basis(vector: &[(f64, f64)]) -> Matrix {
    let s = std::f64::consts::SQRT_2;
    [
        [s * vector[0].0, -s * vector[0].1],
        [s * vector[1].0, -s * vector[1].1],
    ]
}

fn jac(exp: &Experiment, x: &[f64], work: &mut Work<'_>) -> Result<Matrix, Error> {
    work.charge(exp, 2)?;
    let j = dual::jacobian(exp, 0., x)?;
    Ok([[j[0][0], j[0][1]], [j[1][0], j[1][1]]])
}

struct Canonical<'a> {
    exp: &'a Experiment,
    x: &'a [f64],
    b: Matrix,
    inverse: Matrix,
    omega: f64,
}

impl Canonical<'_> {
    // Conjugate the physical Jacobian by the real Hopf eigenspace basis.
    fn jacobian(&self, du: f64, dv: f64, work: &mut Work<'_>) -> Result<Matrix, Error> {
        let mut x = [0.; 2];
        for (i, v) in x.iter_mut().enumerate() {
            *v = self.x[i] + self.b[i][0] * du + self.b[i][1] * dv;
        }
        Ok(mul(self.inverse, mul(jac(self.exp, &x, work)?, self.b)))
    }
    fn coefficient(&self, h: f64, work: &mut Work<'_>) -> Result<(f64, f64), Error> {
        let j = self.jacobian(0., 0., work)?;
        let u = self.jacobian(h, 0., work)?;
        let v = self.jacobian(0., h, work)?;
        let um = self.jacobian(-h, 0., work)?;
        let vm = self.jacobian(0., -h, work)?;
        let du = |i: usize, k: usize| (u[i][k] - um[i][k]) / (2. * h);
        let dv = |i: usize, k: usize| (v[i][k] - vm[i][k]) / (2. * h);
        // Laplacian of the divergence gives P_uuu + P_uvv + Q_uuv + Q_vvv.
        let cubic = (0..2)
            .map(|i| {
                (u[i][i] - j[i][i])
                    + (um[i][i] - j[i][i])
                    + (v[i][i] - j[i][i])
                    + (vm[i][i] - j[i][i])
            })
            .sum::<f64>()
            / (h * h);
        let (fxx, fxy, fyy) = (du(0, 0), dv(0, 0), dv(0, 1));
        let (gxx, gxy, gyy) = (du(1, 0), du(1, 1), dv(1, 1));
        let quadratic = fxy * (fxx + fyy) - gxy * (gxx + gyy) - fxx * gxx + fyy * gyy;
        let l1 = (cubic + quadratic / self.omega) / (8. * self.omega);
        let jac_scale = [u, v, um, vm, j]
            .iter()
            .flatten()
            .map(|r| norm(r))
            .fold(0., f64::max);
        let roundoff = 128.
            * f64::EPSILON
            * jac_scale
            * self.inverse.iter().map(|r| norm(r)).fold(1., f64::max)
            / (self.omega * h * h);
        if !l1.is_finite() || !roundoff.is_finite() {
            return Err(Error::new("nonfinite Hopf coefficient"));
        }
        Ok((l1, roundoff))
    }
}

// Follow the nearby equilibrium as the parameter moves. A partial derivative
// of the trace at a fixed state would classify a different crossing.
fn real_at(
    exp: &mut Experiment,
    parameter: &str,
    p: f64,
    seed: &[f64],
    work: &mut Work<'_>,
) -> Result<f64, Error> {
    exp.set_parameter(parameter, p)?;
    let mut x = seed.to_vec();
    for _ in 0..8 {
        work.charge(exp, 1)?;
        let f = exp.rhs(0., &x)?;
        let j = jac(exp, &x, work)?;
        if norm(&f) <= 1e-12 {
            let eig = super::spectrum(&[j[0].to_vec(), j[1].to_vec()])?;
            if eig[0].1 == 0. {
                return Err(Error::new("parameter stencil lost its complex Hopf pair"));
            }
            return Ok((j[0][0] + j[1][1]) * 0.5);
        }
        let dx = solve(vec![j[0].to_vec(), j[1].to_vec()], f)?;
        for (x, d) in x.iter_mut().zip(dx) {
            *x -= d;
        }
    }
    Err(Error::new(
        "neighboring equilibrium for Hopf crossing did not converge",
    ))
}

fn inspect(
    exp: &mut Experiment,
    x: &[f64],
    name: &str,
    p: f64,
    work: &mut Work<'_>,
) -> Result<HopfPoint, Error> {
    if x.len() > 2 {
        return multidimensional::inspect(exp, x, name, p, work);
    }
    if x.len() != 2
        || exp.model().states().len() != 2
        || exp.model().uses_time()
        || exp.model().dynamics() != Dynamics::Ordinary
        || exp.model().settings().method == Method::Discrete
        || x.iter().any(|v| !v.is_finite())
    {
        return Err(Error::new(
            "Hopf criticality requires a smooth planar autonomous ODE equilibrium",
        ));
    }
    let j = jac(exp, x, work)?;
    let mode = schur::modes(&[j[0].to_vec(), j[1].to_vec()])?
        .into_iter()
        .find(|m| m.value.1 > 0.)
        .ok_or_else(|| Error::new("Hopf requires a complex conjugate eigenpair"))?;
    let (real_part, omega) = mode.value;
    work.charge(exp, 1)?;
    let equilibrium_residual = magnitude(&exp.rhs(0., x)?);
    if real_part.abs() > 1e-6 * omega || equilibrium_residual > 1e-8 * omega * (1. + norm(x)) {
        return Err(Error::new(
            "point does not resolve a Hopf equilibrium and imaginary pair",
        ));
    }
    let mut q = mode
        .vector
        .ok_or_else(|| Error::new("critical Hopf eigenvector unresolved"))?;
    // Fix the eigenvector phase by making its largest component real-positive.
    let &(a, b) = q
        .iter()
        .max_by(|u, v| u.0.hypot(u.1).total_cmp(&v.0.hypot(v.1)))
        .unwrap();
    let length = a.hypot(b);
    for v in &mut q {
        *v = ((v.0 * a + v.1 * b) / length, (v.1 * a - v.0 * b) / length);
    }
    let b = basis(&q);
    let canonical = Canonical {
        exp,
        x,
        b,
        inverse: inverse(b)?,
        omega,
    };
    let h = 0.0005 * (1. + norm(x));
    let (coarse, _) = canonical.coefficient(4. * h, work)?;
    let (medium, _) = canonical.coefficient(2. * h, work)?;
    let (fine, roundoff) = canonical.coefficient(h, work)?;
    let resolution = roundoff.max(2. * (fine - medium).abs().max((medium - coarse).abs()));
    if !resolution.is_finite() {
        return Err(Error::new(
            "Hopf coefficient resolution exceeded numerical range",
        ));
    }
    let step = f64::EPSILON.cbrt() * (1. + p.abs());
    let mut derivative = |h: f64| -> Result<f64, Error> {
        let plus = real_at(exp, name, p + h, x, work)?;
        let minus = real_at(exp, name, p - h, x, work)?;
        Ok((plus - minus) / ((p + h) - (p - h)))
    };
    let coarse_slope = derivative(2. * step)?;
    let crossing_speed = derivative(step)?;
    let slope_resolution =
        4. * (crossing_speed - coarse_slope).abs() + 128. * f64::EPSILON * omega / step;
    if !crossing_speed.is_finite()
        || !slope_resolution.is_finite()
        || crossing_speed.abs() <= slope_resolution
    {
        return Err(Error::new("Hopf parameter transversality unresolved"));
    }
    let classification = if fine.abs() <= resolution {
        "unresolved"
    } else if fine < 0. {
        "supercritical"
    } else {
        "subcritical"
    };
    Ok(HopfPoint {
        omega,
        real_part,
        equilibrium_residual,
        crossing_speed,
        coefficient: fine,
        resolution,
        coefficients: [coarse, medium, fine],
        classification,
        eigenvector: q,
    })
}

/// Evaluate a supplied Hopf equilibrium in the experiment's current parameter
/// slice. The finite-difference spread is an empirical resolution estimate.
pub fn analyze(
    exp: &mut Experiment,
    equilibrium: &[f64],
    name: &str,
    cancel: &AtomicBool,
) -> Result<HopfPoint, Error> {
    let p = parameter(exp, name)?;
    let result = inspect(exp, equilibrium, name, p, &mut Work::new(cancel));
    exp.set_parameter(name, p)?;
    result
}

/// Correct a nonzero amplitude, unknown parameter and period from the critical
/// eigenvector. The amplitude is the first coordinate in the real Hopf basis.
pub fn initialize(
    exp: &mut Experiment,
    equilibrium: &[f64],
    name: &str,
    amplitude: f64,
    options: ShootingOptions,
    cancel: &AtomicBool,
) -> Result<HopfOrbit, Error> {
    let p = parameter(exp, name)?;
    let mut work = Work::new(cancel);
    let result = (|| -> Result<HopfOrbit, Error> {
        let hopf = inspect(exp, equilibrium, name, p, &mut work)?;
        if hopf.classification == "unresolved" || !amplitude.is_finite() || amplitude <= 0. {
            return Err(Error::new(
                "Hopf initialization needs resolved criticality and positive finite amplitude",
            ));
        }
        let n = equilibrium.len();
        let re: Vec<_> = hopf
            .eigenvector
            .iter()
            .map(|v| std::f64::consts::SQRT_2 * v.0)
            .collect();
        let im: Vec<_> = hopf
            .eigenvector
            .iter()
            .map(|v| -std::f64::consts::SQRT_2 * v.1)
            .collect();
        let gram = inverse([
            [super::dot(&re, &re), super::dot(&re, &im)],
            [super::dot(&im, &re), super::dot(&im, &im)],
        ])?;
        let mut plane: Vec<_> = re
            .iter()
            .zip(&im)
            .map(|(r, i)| gram[0][0] * r + gram[0][1] * i)
            .collect();
        plane.extend([0., 0.]);
        let x: Vec<_> = equilibrium
            .iter()
            .zip(&re)
            .map(|(v, r)| v + r * amplitude)
            .collect();
        let period = std::f64::consts::TAU / hopf.omega;
        // The unit-q convention gives radial cubic coefficient omega*l1/2.
        let prediction =
            p - 0.5 * hopf.omega * hopf.coefficient * amplitude * amplitude / hopf.crossing_speed;
        exp.set_parameter(name, prediction)?;
        let phase = Phase::new(exp, &x, period, options, &mut work)?;
        let mut base = x;
        base.extend([period, prediction]);
        let system = System {
            phase: &phase,
            options,
            period_scale: period,
            plane: Some((&base, &plane)),
        };
        let (z, flow, iterations) =
            system.correct(&mut Field::Varying(exp, name), base.clone(), &mut work)?;
        exp.set_parameter(name, z[n + 1])?;
        let orbit = report(
            exp,
            &phase,
            &z,
            flow,
            iterations,
            options.tolerance,
            &mut work,
        )?;
        Ok(HopfOrbit {
            hopf,
            parameter: z[n + 1],
            orbit,
        })
    })();
    exp.set_parameter(name, p)?;
    result
}

//! Bordered pseudo-arclength continuation in physical state/parameter coordinates.
use super::{
    differences, equilibrium_with_budget, newton, solve, Equilibrium, Error, Experiment, RhsBudget,
};
pub mod switch;

#[derive(Debug)]
pub struct BranchPoint {
    pub parameter: f64,
    pub equilibrium: Equilibrium,
    pub corrector_iterations: usize,
    /// Oriented unit tangent in state coordinates followed by parameter.
    pub tangent: Vec<f64>,
    pub step_size: f64,
}

#[derive(Debug)]
pub struct SpecialPoint {
    /// A regular turning point, or a spectral crossing requiring nonlinear classification.
    pub kind: &'static str,
    pub after_step: usize,
    pub point: BranchPoint,
    pub bracket_width: f64,
}
#[derive(Debug)]
pub struct Branch {
    pub points: Vec<BranchPoint>,
    pub special: Vec<SpecialPoint>,
}

fn dot(x: &[f64], y: &[f64]) -> f64 {
    x.iter().zip(y).map(|(a, b)| a * b).sum()
}
fn coords(p: &BranchPoint) -> Vec<f64> {
    let mut z = p.equilibrium.state.clone();
    z.push(p.parameter);
    z
}

struct Trace<'a> {
    exp: &'a mut Experiment,
    parameter: &'a str,
    time: f64,
    tol: f64,
    budget: RhsBudget<'a>,
}
impl Trace<'_> {
    fn field(&mut self, z: &[f64]) -> Result<Vec<f64>, Error> {
        let n = z.len() - 1;
        self.exp.set_parameter(self.parameter, z[n])?;
        let mut f = self.budget.eval(self.exp, self.time, &z[..n])?;
        f.push(0.);
        Ok(f)
    }
    fn point(
        &mut self,
        z: &[f64],
        previous: &[f64],
        iterations: usize,
        step_size: f64,
    ) -> Result<BranchPoint, Error> {
        let n = z.len() - 1;
        let mut matrix = differences(z, &mut |p| self.field(p))?;
        matrix[n].copy_from_slice(previous);
        let mut rhs = vec![0.; n + 1];
        rhs[n] = 1.;
        let mut tangent = solve(matrix, rhs)
            .map_err(|_| Error::new("undefined or ill-conditioned continuation tangent"))?;
        let length = tangent.iter().fold(0.0_f64, |acc, &v| acc.hypot(v));
        if !length.is_finite() || length == 0. {
            return Err(Error::new("unrepresentable continuation tangent"));
        }
        for x in &mut tangent {
            *x /= length;
        }
        self.exp.set_parameter(self.parameter, z[n])?;
        let equilibrium = equilibrium_with_budget(self.exp, &z[..n], self.tol, &mut self.budget)?;
        Ok(BranchPoint {
            parameter: z[n],
            equilibrium,
            corrector_iterations: iterations,
            tangent,
            step_size,
        })
    }
    fn correct(
        &mut self,
        prediction: &[f64],
        direction: &[f64],
        ds: f64,
    ) -> Result<BranchPoint, Error> {
        let n = prediction.len() - 1;
        let tol = self.tol;
        let (z, _, iterations) = newton(prediction.to_vec(), tol, &mut |z| {
            let mut r = self.field(z)?;
            r[n] = z
                .iter()
                .zip(prediction)
                .zip(direction)
                .map(|((v, p), t)| (v - p) * t)
                .sum();
            Ok(r)
        })?;
        self.point(&z, direction, iterations, ds)
    }
}

fn indicator(p: &BranchPoint, kind: &str) -> Option<f64> {
    if kind == "fold" {
        return p.tangent.last().copied();
    }
    let modes = &p.equilibrium.eigenvalues;
    let scale = modes.iter().fold(1.0_f64, |s, (r, i)| s.max(r.hypot(*i)));
    if kind == "oscillatory_spectral_crossing" {
        // Only one distinct positive-frequency pair may participate. Multiple
        // pairs require mode tracking beyond this bounded detector.
        let mut pairs = modes.iter().filter(|(_, im)| *im > 1e-7 * scale);
        let first = pairs.next()?.0;
        return if pairs.next().is_none() {
            Some(first)
        } else {
            None
        };
    }
    // A real sign change of det(J) is a zero eigenvalue candidate. Do not
    // assign branch switching or nondegeneracy from this scalar alone.
    Some(
        modes
            .iter()
            .map(|(r, i)| {
                if i.abs() < 1e-8 * scale {
                    r / scale
                } else {
                    r.hypot(*i) / scale
                }
            })
            .product(),
    )
}

fn crosses(a: f64, b: f64) -> bool {
    a != 0. && (b == 0. || a.is_sign_negative() != b.is_sign_negative())
}

// Require resolved signs on both sides of a spectral crossing. One
// sample can land on the axis itself. Check its two neighbors without
// spanning a fold, then localize in the original adjacent interval.
fn crossing_interval(points: &[BranchPoint], next: &BranchPoint, kind: &str) -> Option<usize> {
    let index = points.len().checked_sub(1)?;
    let last = &points[index];
    let a = indicator(last, kind)?;
    let b = indicator(next, kind)?;
    if kind != "fold" {
        if !next.equilibrium.stability_resolved() {
            return None;
        }
        if !last.equilibrium.stability_resolved() {
            let previous = &points[index.checked_sub(1)?];
            let before = indicator(previous, kind)?;
            if !previous.equilibrium.stability_resolved()
                || crosses(indicator(previous, "fold")?, indicator(last, "fold")?)
                || !crosses(before, b)
            {
                return None;
            }
            if crosses(before, a) {
                return Some(index - 1);
            }
        }
    }
    crosses(a, b).then_some(index)
}

fn localize(
    trace: &mut Trace<'_>,
    left: &BranchPoint,
    right: &BranchPoint,
    step: usize,
    kind: &'static str,
) -> Result<SpecialPoint, Error> {
    let mut lo = coords(left);
    let mut hi = coords(right);
    let mut low = indicator(left, kind).ok_or_else(|| Error::new("unresolved initial spectrum"))?;
    let mut width;
    for _ in 0..52 {
        let chord: Vec<_> = hi.iter().zip(&lo).map(|(a, b)| a - b).collect();
        width = dot(&chord, &chord).sqrt();
        if width == 0. || !width.is_finite() {
            return Err(Error::new("unrepresentable special-point bracket"));
        }
        let direction: Vec<_> = chord.iter().map(|v| v / width).collect();
        let mid: Vec<_> = lo.iter().zip(&chord).map(|(l, d)| l + d * 0.5).collect();
        let point = trace.correct(&mid, &direction, 0.)?;
        let val = indicator(&point, kind)
            .ok_or_else(|| Error::new("special-point spectrum became ambiguous"))?;
        let z = coords(&point);
        if width <= 1e-7 * (1. + super::norm(&z)) || val == 0. {
            return Ok(SpecialPoint {
                kind,
                after_step: step,
                point,
                bracket_width: if val == 0. { 0. } else { width },
            });
        }
        if crosses(low, val) {
            hi = z;
        } else {
            lo = z;
            low = val;
        }
    }
    Err(Error::new(
        "special-point localization exceeded iteration limit",
    ))
}

/// Stable Cycle II entry point for a fixed number of fixed-arclength steps.
pub fn continue_equilibria(
    exp: &mut Experiment,
    parameter: &str,
    ds: f64,
    steps: usize,
    tol: f64,
) -> Result<Vec<BranchPoint>, Error> {
    Ok(trace_branch(exp, parameter, ds, steps, tol, false, None)?.points)
}

/// Optional restart tangent follows a saved regular point. Set the experiment's
/// initials and parameter to that point before resuming the branch.
pub fn trace_branch(
    exp: &mut Experiment,
    parameter: &str,
    ds: f64,
    steps: usize,
    tol: f64,
    adaptive: bool,
    restart: Option<&[f64]>,
) -> Result<Branch, Error> {
    if !ds.is_finite() || ds == 0. || !(1..=512).contains(&steps) {
        return Err(Error::new(
            "continuation needs a finite nonzero arclength and 1 to 512 steps",
        ));
    }
    let index = exp
        .model()
        .parameters()
        .iter()
        .position(|p| p.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown continuation parameter"))?;
    let original = exp.parameter_values()[index];
    let time = exp.model().settings().t0;
    let budget = RhsBudget::new(exp);
    let mut trace = Trace {
        exp,
        parameter,
        time,
        tol,
        budget,
    };
    let result = trace_inner(&mut trace, original, ds, steps, adaptive, restart);
    trace.exp.set_parameter(parameter, original)?;
    result
}

fn trace_inner(
    trace: &mut Trace<'_>,
    start: f64,
    ds: f64,
    steps: usize,
    adaptive: bool,
    restart: Option<&[f64]>,
) -> Result<Branch, Error> {
    let eq = equilibrium_with_budget(
        trace.exp,
        trace.exp.initial_values(),
        trace.tol,
        &mut trace.budget,
    )?;
    let mut z = eq.state;
    z.push(start);
    let n = z.len() - 1;
    let mut initial = vec![0.; n + 1];
    initial[n] = ds.signum();
    if let Some(t) = restart {
        if t.len() != n + 1 || t.iter().any(|v| !v.is_finite()) || (dot(t, t) - 1.).abs() > 1e-6 {
            return Err(Error::new("restart tangent must be a finite unit vector"));
        }
        initial.copy_from_slice(t);
    }
    let mut points = vec![trace.point(&z, &initial, 0, 0.)?];
    let mut special = Vec::new();
    let mut length = ds.abs();
    for step in 1..=steps {
        let last = points.last().unwrap();
        let t = &last.tangent;
        let p = loop {
            let prediction: Vec<_> = z.iter().zip(t).map(|(x, t)| x + length * t).collect();
            match trace.correct(&prediction, t, length) {
                Ok(p) => break p,
                Err(_) if adaptive && length > ds.abs() / 64. => length *= 0.5,
                Err(e) => return Err(Error::new(format!("continuation step {step}: {e}"))),
            }
        };
        let next = coords(&p);
        let progress: f64 = next
            .iter()
            .zip(&z)
            .zip(t)
            .map(|((a, b), t)| (a - b) * t)
            .sum();
        if !progress.is_finite() || progress <= 0. {
            return Err(Error::new(format!(
                "arclength cannot advance at step {step}"
            )));
        }
        if adaptive {
            let kinds = [
                "fold",
                "oscillatory_spectral_crossing",
                "real_zero_candidate",
            ];
            for kind in kinds {
                if let Some(i) = crossing_interval(&points, &p, kind) {
                    let right = points.get(i + 1).unwrap_or(&p);
                    special.push(localize(trace, &points[i], right, i, kind)?);
                    if kind == "fold" {
                        break;
                    }
                }
            }
            if p.corrector_iterations <= 3 && dot(t, &p.tangent) > 0.98 {
                length = (length * 1.25).min(ds.abs() * 2.);
            } else if p.corrector_iterations > 6 || dot(t, &p.tangent) < 0.8 {
                length = (length * 0.5).max(ds.abs() / 64.);
            }
        }
        points.push(p);
        z = next;
    }
    Ok(Branch { points, special })
}

//! Fixed-arclength continuation of regular scalar and planar equilibrium branches.
use super::{differences, equilibrium_with_budget, newton, norm, Error, Experiment, RhsBudget};

#[derive(Debug)]
pub struct BranchPoint {
    pub parameter: f64,
    pub equilibrium: super::Equilibrium,
    pub corrector_iterations: usize,
}

/// Positive ds initially points towards increasing parameter. Subsequent
/// tangents follow the oriented branch, including through simple folds.
pub fn continue_equilibria(
    exp: &mut Experiment,
    parameter: &str,
    ds: f64,
    steps: usize,
    tol: f64,
) -> Result<Vec<BranchPoint>, Error> {
    if !ds.is_finite() || ds == 0.0 || !(1..=512).contains(&steps) {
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
    let result = trace(exp, parameter, original, ds, steps, tol);
    exp.set_parameter(parameter, original)?;
    result
}

fn trace(
    exp: &mut Experiment,
    parameter: &str,
    start: f64,
    ds: f64,
    steps: usize,
    tol: f64,
) -> Result<Vec<BranchPoint>, Error> {
    let mut budget = RhsBudget::new(exp);
    let first = equilibrium_with_budget(exp, exp.initial_values(), tol, &mut budget)?;
    let n = first.state.len();
    let time = exp.model().settings().t0;
    let mut z = first.state.clone();
    z.push(start);
    let mut branch = vec![BranchPoint {
        parameter: start,
        equilibrium: first,
        corrector_iterations: 0,
    }];
    let mut previous = vec![0.0; n + 1];
    previous[n] = ds.signum();
    for step in 1..=steps {
        // The extra row is zero and used only to size the rectangular derivative.
        let mut f = |point: &[f64]| {
            exp.set_parameter(parameter, point[n])?;
            let mut field = budget.eval(exp, time, &point[..n])?;
            field.push(0.0);
            Ok(field)
        };
        let mut j = differences(&z, &mut f)?;
        for row in &mut j[..n] {
            let scale = norm(row);
            if scale == 0.0 {
                return Err(Error::new("continuation tangent is singular"));
            }
            for v in row {
                *v /= scale;
            }
        }
        let mut tangent = if n == 1 {
            vec![-j[0][1], j[0][0]]
        } else {
            let (a, b) = (&j[0], &j[1]);
            vec![
                a[1] * b[2] - a[2] * b[1],
                a[2] * b[0] - a[0] * b[2],
                a[0] * b[1] - a[1] * b[0],
            ]
        };
        let length = tangent.iter().map(|t| t * t).sum::<f64>().sqrt();
        let dot = tangent
            .iter()
            .zip(&previous)
            .map(|(a, b)| a * b)
            .sum::<f64>();
        if length <= 64.0 * f64::EPSILON || dot.abs() <= 64.0 * f64::EPSILON * length {
            return Err(Error::new(format!(
                "undefined continuation direction at step {step}"
            )));
        }
        for t in &mut tangent {
            *t *= dot.signum() / length;
        }
        let prediction: Vec<_> = z
            .iter()
            .zip(&tangent)
            .map(|(x, t)| x + ds.abs() * t)
            .collect();
        let (corrected, _, iterations) = newton(prediction.clone(), tol, &mut |point| {
            let mut r = f(point)?;
            r[n] = point
                .iter()
                .zip(&prediction)
                .zip(&tangent)
                .map(|((v, p), t)| (v - p) * t)
                .sum();
            Ok(r)
        })
        .map_err(|e| Error::new(format!("continuation step {step}: {e}")))?;
        let progress: f64 = corrected
            .iter()
            .zip(&z)
            .zip(&tangent)
            .map(|((next, old), dir)| (next - old) * dir)
            .sum();
        if !progress.is_finite() || progress <= 0. {
            return Err(Error::new(format!(
                "arclength cannot advance at step {step}"
            )));
        }
        exp.set_parameter(parameter, corrected[n])?;
        let eq = equilibrium_with_budget(exp, &corrected[..n], tol, &mut budget)?;
        branch.push(BranchPoint {
            parameter: corrected[n],
            equilibrium: eq,
            corrector_iterations: iterations,
        });
        z = corrected;
        previous = tangent;
    }
    Ok(branch)
}

//! Fourth-order Lobatto IIIA (Hermite–Simpson) collocation on a bounded periodic mesh.
//! Algebraically eliminating the midpoint stages leaves two adjacent state blocks per interval.
use super::{
    dual_jacobian, integrate,
    multiple::{self, Interval, MeshEquations, MeshOrbit},
    Error, Experiment, Phase, ShootingOptions, Work,
};
use std::sync::atomic::{AtomicBool, Ordering};

pub(super) struct Lobatto;
fn midpoint(x: &[f64], y: &[f64], a: &[f64], b: &[f64], h: f64) -> Vec<f64> {
    (0..x.len())
        .map(|i| 0.5 * x[i] + 0.5 * y[i] + h * (a[i] - b[i]) / 8.)
        .collect()
}

impl MeshEquations for Lobatto {
    fn interval(
        &self,
        exp: &Experiment,
        x: &[f64],
        y: &[f64],
        h: f64,
        derivative: bool,
        work: &mut Work<'_>,
    ) -> Result<Interval, Error> {
        let n = x.len();
        work.charge(exp, 3 * (if derivative { n + 1 } else { 1 }))?;
        let a = exp.rhs(0., x)?;
        let b = exp.rhs(0., y)?;
        let mid = midpoint(x, y, &a, &b, h);
        let c = exp.rhs(0., &mid)?;
        let quadrature: Vec<_> = (0..n).map(|i| (a[i] + 4. * c[i] + b[i]) / 6.).collect();
        let defect = (0..n).map(|i| x[i] - y[i] + h * quadrature[i]).collect();
        let (mut left, mut right, mut duration) = (vec![], vec![], vec![]);
        if derivative {
            let jx = dual_jacobian(exp, 0., x)?;
            let jy = dual_jacobian(exp, 0., y)?;
            let jm = dual_jacobian(exp, 0., &mid)?;
            left = vec![vec![0.; n]; n];
            right = left.clone();
            duration = quadrature;
            for i in 0..n {
                for j in 0..n {
                    let unit = f64::from(i == j);
                    let cj = h / 8. * (0..n).map(|k| jm[i][k] * jx[k][j]).sum::<f64>();
                    let dj = h / 8. * (0..n).map(|k| jm[i][k] * jy[k][j]).sum::<f64>();
                    left[i][j] = unit + h / 6. * (jx[i][j] + 2. * jm[i][j] + 4. * cj);
                    right[i][j] = -unit + h / 6. * (jy[i][j] + 2. * jm[i][j] - 4. * dj);
                }
                duration[i] += h / 12. * (0..n).map(|k| jm[i][k] * (a[k] - b[k])).sum::<f64>();
            }
        }
        Ok(Interval {
            defect,
            left,
            right,
            duration,
            flow: None,
        })
    }
}
#[derive(Debug)]
pub struct Refinement {
    pub intervals: usize,
    pub period: f64,
    pub max_collocation_defect: f64,
    pub max_between_node_defect: f64,
    pub period_change: Option<f64>,
    pub aligned_node_change: Option<f64>,
}
#[derive(Debug)]
pub struct CollocationOrbit {
    pub solution: MeshOrbit,
    pub refinement: Vec<Refinement>,
    pub integrated_defect: Option<f64>,
}
fn check_mesh(
    exp: &Experiment,
    nodes: &[Vec<f64>],
    period: f64,
    work: &mut Work<'_>,
) -> Result<(Vec<Vec<f64>>, f64), Error> {
    let h = period / nodes.len() as f64;
    let mut doubled = Vec::with_capacity(nodes.len() * 2);
    let mut max = 0.0_f64;
    for (i, x) in nodes.iter().enumerate() {
        let y = &nodes[(i + 1) % nodes.len()];
        work.charge(exp, 4)?;
        let a = exp.rhs(0., x)?;
        let b = exp.rhs(0., y)?;
        doubled.push(x.clone());
        doubled.push(midpoint(x, y, &a, &b, h));
        for s in [0.25, 0.75] {
            let cubic: Vec<_> = (0..x.len())
                .map(|j| {
                    x[j] + s * s * (3. - 2. * s) * (y[j] - x[j])
                        + h * s * (1. - s) * ((1. - s) * a[j] - s * b[j])
                })
                .collect();
            let f = exp.rhs(0., &cubic)?;
            for j in 0..x.len() {
                let deriv = 6. * s * (1. - s) * (y[j] - x[j]) / h
                    + (1. - s) * (1. - 3. * s) * a[j]
                    + s * (3. * s - 2.) * b[j];
                let defect = (deriv - f[j]).abs();
                if !defect.is_finite() {
                    return Err(Error::new("nonfinite collocation interpolation defect"));
                }
                max = max.max(defect);
            }
        }
    }
    Ok((doubled, max))
}

pub fn collocate(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    mesh: (usize, usize),
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<CollocationOrbit, Error> {
    let (intervals, refinements) = mesh;
    let n = exp.model().states().len();
    if refinements > 3 || !(4..=256).contains(&intervals) {
        return Err(Error::new(
            "collocation needs 4..256 intervals and zero through three uniform refinements",
        ));
    }
    let largest = intervals << refinements;
    if largest > 256
        || largest * n > 512
        || !options.steps.is_multiple_of(largest)
        || options.steps / largest < 2
    {
        return Err(Error::new("collocation needs at most 512 free state coordinates and a divisible validation grid with at least two RK4 steps per final interval"));
    }
    let mut work = Work::new(cancel);
    let phase = Phase::new(
        exp,
        nodes.and_then(|v| v.first()).map_or(initial, Vec::as_slice),
        period,
        options,
        &mut work,
    )?;
    let nodes = multiple::seed(exp, initial, period, options, intervals, nodes, &mut work)?;
    let (sys, out) = multiple::start(exp, nodes, period, options, phase);
    let mut result = CollocationOrbit {
        solution: out,
        refinement: vec![],
        integrated_defect: None,
    };
    let out = &mut result.solution;
    let solve = (|| -> Result<(), Error> {
        let mut previous: Option<(Vec<Vec<f64>>, f64)> = None;
        for level in 0..=refinements {
            sys.correct(&Lobatto, out, &mut work)?;
            let m = out.nodes.len();
            let (doubled, defect) = check_mesh(exp, &out.nodes, out.period, &mut work)?;
            let change = previous.as_ref().map(|(old, _)| {
                old.iter()
                    .zip(out.nodes.iter().step_by(2))
                    .flat_map(|(a, b)| a.iter().zip(b).map(|(x, y)| (x - y).abs()))
                    .fold(0., f64::max)
            });
            result.refinement.push(Refinement {
                intervals: m,
                period: out.period,
                max_collocation_defect: out.residual.unwrap(),
                max_between_node_defect: defect,
                period_change: previous.as_ref().map(|(_, t)| (out.period - t).abs()),
                aligned_node_change: change,
            });
            if level == refinements {
                break;
            }
            previous = Some((std::mem::replace(&mut out.nodes, doubled), out.period));
            out.residual = None;
            out.phase_residual = None;
            out.segment_residuals.clear();
            out.scaled_condition = None;
            out.smallest_pivot = None;
            out.jacobian_nonzeros = 0;
        }
        let m = out.nodes.len();
        let mut flows = Vec::with_capacity(m);
        let mut verification = 0.0_f64;
        for (i, x) in out.nodes.iter().enumerate() {
            let flow = integrate(
                exp,
                x,
                out.period / m as f64,
                options.steps / m,
                true,
                &mut work,
            )?;
            verification = flow
                .end
                .iter()
                .zip(&out.nodes[(i + 1) % m])
                .map(|(a, b)| (a - b).abs())
                .fold(verification, f64::max);
            out.segment_matrices.push(flow.matrix.clone());
            flows.push(flow);
        }
        result.integrated_defect = Some(verification);
        multiple::finish(&sys, out, flows, &mut work)
    })();
    if let Err(e) = solve {
        out.termination = if cancel.load(Ordering::Acquire) {
            "cancelled"
        } else {
            "not_converged"
        };
        out.message = Some(e.to_string());
    }
    out.evaluations = work.evaluations;
    Ok(result)
}

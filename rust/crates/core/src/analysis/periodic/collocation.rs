//! Fourth-order Lobatto IIIA (Hermite–Simpson) collocation on a bounded periodic mesh.
//! Algebraically eliminating the midpoint stages leaves two adjacent state blocks per interval.
use super::{
    integrate,
    multiple::{self, Interval, MeshEquations, MeshInput, MeshOrbit, MeshSystem},
    Error, Experiment, Phase, ShootingOptions, Work,
};
use std::sync::atomic::{AtomicBool, Ordering};

pub(super) struct Lobatto;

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
        // Phase::new checks the eight-state bound before any mesh work.
        // These four stage vectors never outlive a single interval.
        let mut stages = [[0.; 8]; 4];
        let [a, b, mid, c] = &mut stages;
        work.autonomous_rhs(exp, x, &mut a[..n])?;
        work.autonomous_rhs(exp, y, &mut b[..n])?;
        for i in 0..n {
            mid[i] = 0.5 * x[i] + 0.5 * y[i] + h * (a[i] - b[i]) / 8.;
        }
        work.autonomous_rhs(exp, &mid[..n], &mut c[..n])?;
        let quadrature: Vec<_> = (0..n).map(|i| (a[i] + 4. * c[i] + b[i]) / 6.).collect();
        let defect = (0..n).map(|i| x[i] - y[i] + h * quadrature[i]).collect();
        let (mut left, mut right, mut duration) = (vec![], vec![], vec![]);
        if derivative {
            let [start, end, center] = &mut work.jacobians;
            let jx = start.evaluate(exp, 0., x)?;
            let jy = end.evaluate(exp, 0., y)?;
            let jm = center.evaluate(exp, 0., &mid[..n])?;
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
    /// Time boundaries divided by the period, including the closing endpoint.
    pub edges: Vec<f64>,
    pub solution: MeshOrbit,
    pub refinement: Vec<Refinement>,
    pub integrated_defect: Option<f64>,
}
/// Perform ordinary uniform refinements first, then move nodes at fixed size.
#[derive(Clone, Copy, Debug)]
pub struct MeshPlan {
    pub intervals: usize,
    pub refinements: usize,
    pub redistributions: usize,
}
impl From<(usize, usize)> for MeshPlan {
    fn from((intervals, refinements): (usize, usize)) -> Self {
        Self {
            intervals,
            refinements,
            redistributions: 0,
        }
    }
}

pub(super) struct Defects {
    pub slopes: Vec<Vec<f64>>,
    pub masses: Vec<f64>,
    pub maximum: f64,
    /// Largest sampled h |p' - f(p)| divided by the component scale.
    pub scaled: f64,
}

fn hermite(x: &[f64], y: &[f64], a: &[f64], b: &[f64], h: f64, s: f64) -> Vec<f64> {
    (0..x.len())
        .map(|j| {
            x[j] + s * s * (3. - 2. * s) * (y[j] - x[j])
                + h * s * (1. - s) * ((1. - s) * a[j] - s * b[j])
        })
        .collect()
}

pub(super) fn check_mesh(
    sys: &MeshSystem<'_>,
    out: &MeshOrbit,
    work: &mut Work<'_>,
) -> Result<Defects, Error> {
    let exp = sys.exp;
    let m = out.nodes.len();
    let mut slopes = Vec::with_capacity(m);
    for node in &out.nodes {
        work.charge(exp, 1)?;
        slopes.push(exp.rhs(0., node)?);
    }
    let mut masses = Vec::with_capacity(m);
    let mut maximum = 0.0_f64;
    let mut scaled = 0.0_f64;
    for (i, x) in out.nodes.iter().enumerate() {
        let next = (i + 1) % m;
        let y = &out.nodes[next];
        let (a, b) = (&slopes[i], &slopes[next]);
        let h = sys.span(out.period, i, m);
        let mut local = 0.0_f64;
        for s in [0.25, 0.75] {
            work.charge(exp, 1)?;
            let cubic = hermite(x, y, a, b, h, s);
            let f = exp.rhs(0., &cubic)?;
            for j in 0..x.len() {
                let deriv = 6. * s * (1. - s) * (y[j] - x[j]) / h
                    + (1. - s) * (1. - 3. * s) * a[j]
                    + s * (3. * s - 2.) * b[j];
                let defect = (deriv - f[j]).abs();
                if !defect.is_finite() {
                    return Err(Error::new("nonfinite collocation interpolation defect"));
                }
                maximum = maximum.max(defect);
                local = local.max(defect / sys.scales[j]);
            }
        }
        // A cubic has an O(h^3) derivative defect in a smooth resolved
        // interval. Its integrated defect is a monitor, not an error bound.
        masses.push(h.sqrt().sqrt() * local.sqrt().sqrt());
        scaled = scaled.max(h * local);
    }
    Ok(Defects {
        slopes,
        masses,
        maximum,
        scaled,
    })
}

pub(super) fn uniform(m: usize) -> Vec<f64> {
    (0..=m).map(|i| i as f64 / m as f64).collect()
}

pub(super) fn valid_knots(x: &[f64], intervals: usize) -> bool {
    x.len() == intervals + 1
        && x[0] == 0.
        && x[intervals] == 1.
        && x.windows(2)
            .all(|pair| pair[1] - pair[0] > 64. * f64::EPSILON)
}

/// Invert the piecewise-linear cumulative monitor. A floor retains some
/// resolution in slow parts and bounds jumps in successive mesh densities.
pub(super) fn redistribute(edges: &[f64], masses: &[f64], count: usize) -> Result<Vec<f64>, Error> {
    let m = masses.len();
    let peak = masses.iter().copied().fold(0., f64::max);
    if peak == 0. {
        return Ok(if count == m {
            edges.to_vec()
        } else {
            uniform(count)
        });
    }
    let mut cdf = vec![0.];
    for mass in masses {
        cdf.push(cdf.last().unwrap() + (mass / peak).max(0.1));
    }
    let mut next = vec![0.];
    let mut j = 0;
    for i in 1..count {
        let target = cdf[m] * (i as f64 / count as f64);
        while j + 1 < m && cdf[j + 1] < target {
            j += 1;
        }
        let s = (target - cdf[j]) / (cdf[j + 1] - cdf[j]);
        next.push(edges[j] + s * (edges[j + 1] - edges[j]));
    }
    next.push(1.);
    if next
        .windows(2)
        .any(|p| !p[1].is_finite() || p[1] - p[0] <= 64. * f64::EPSILON)
    {
        return Err(Error::new("unresolved collocation mesh spacing"));
    }
    Ok(next)
}

/// Cyclic Hermite interpolation includes the final interval back to node zero.
pub(super) fn interpolate(
    out: &MeshOrbit,
    slopes: &[Vec<f64>],
    edges: &[f64],
    next: &[f64],
) -> Vec<Vec<f64>> {
    let mut i = 0;
    let mut nodes = vec![out.nodes[0].clone()];
    for &t in &next[1..next.len() - 1] {
        while edges[i + 1] <= t {
            i += 1;
        }
        let j = (i + 1) % out.nodes.len();
        let delta = edges[i + 1] - edges[i];
        nodes.push(hermite(
            &out.nodes[i],
            &out.nodes[j],
            &slopes[i],
            &slopes[j],
            delta * out.period,
            (t - edges[i]) / delta,
        ));
    }
    nodes
}

pub fn collocate(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    mesh: impl Into<MeshPlan>,
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<CollocationOrbit, Error> {
    collocate_from(
        exp,
        initial,
        period,
        options,
        mesh.into(),
        MeshInput::single(initial, nodes),
        cancel,
    )
}

pub(super) fn collocate_from(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    mesh: MeshPlan,
    input: MeshInput<'_>,
    cancel: &AtomicBool,
) -> Result<CollocationOrbit, Error> {
    let MeshPlan {
        intervals,
        refinements,
        redistributions,
    } = mesh;
    if redistributions > 4 {
        return Err(Error::new("at most four collocation mesh redistributions"));
    }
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
    if let Some(knots) = input.knots {
        if input.nodes.is_none() || refinements != 0 || !valid_knots(knots, intervals) {
            return Err(Error::new("mesh knots require supplied nodes and one more increasing time fraction than intervals, from 0 to 1"));
        }
    }
    let mut work = Work::new(cancel);
    let phase = Phase::new(exp, input.phase_at, period, options, &mut work)?;
    let nodes = multiple::seed(
        exp,
        initial,
        period,
        options,
        intervals,
        input.nodes,
        &mut work,
    )?;
    let (mut sys, out) = multiple::start(exp, nodes, period, options, phase);
    if let Some(knots) = input.knots {
        sys.edges = knots.into();
    }
    let mut result = CollocationOrbit {
        edges: input
            .knots
            .map_or_else(|| uniform(intervals), <[f64]>::to_vec),
        solution: out,
        refinement: vec![],
        integrated_defect: None,
    };
    let out = &mut result.solution;
    let solve = (|| -> Result<(), Error> {
        let mut previous: Option<(Vec<Vec<f64>>, f64)> = None;
        for level in 0..=refinements + redistributions {
            sys.correct(&Lobatto, out, &mut work)?;
            let m = out.nodes.len();
            let defects = check_mesh(&sys, out, &mut work)?;
            let change = previous
                .as_ref()
                .filter(|_| level <= refinements)
                .map(|(old, _)| {
                    old.iter()
                        .zip(out.nodes.iter().step_by(2))
                        .flat_map(|(a, b)| a.iter().zip(b).map(|(x, y)| (x - y).abs()))
                        .fold(0., f64::max)
                });
            result.refinement.push(Refinement {
                intervals: m,
                period: out.period,
                max_collocation_defect: out.residual.unwrap(),
                max_between_node_defect: defects.maximum,
                period_change: previous.as_ref().map(|(_, t)| (out.period - t).abs()),
                aligned_node_change: change,
            });
            if level == refinements + redistributions {
                break;
            }
            let next = if level < refinements {
                uniform(2 * m)
            } else {
                redistribute(&result.edges, &defects.masses, m)?
            };
            let seed = interpolate(out, &defects.slopes, &result.edges, &next);
            previous = Some((std::mem::replace(&mut out.nodes, seed), out.period));
            if level >= refinements {
                sys.edges = next.as_slice().into();
            }
            result.edges = next;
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
                sys.span(out.period, i, m),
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
        multiple::finish(&sys, out, flows, &mut work)?;
        if let Some(orbit) = out.orbit.as_mut().filter(|_| !sys.edges.is_empty()) {
            // Validation takes the same number of RK steps per segment.
            // These samples are not equispaced in physical time.
            let steps = options.steps / m;
            for (i, pair) in result.edges.windows(2).enumerate() {
                for j in 0..steps {
                    orbit.times[i * steps + j] =
                        out.period * (pair[0] + (pair[1] - pair[0]) * (j as f64 / steps as f64));
                }
            }
        }
        Ok(())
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
    out.work_units = work.units();
    Ok(result)
}

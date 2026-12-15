//! Block-cyclic periodic multiple shooting. Each node is an independent unknown.
use super::{
    dot, integrate, magnitude, norm, offset,
    sparse::{put, Factor, Row},
    Error, Experiment, Flow, PeriodicOrbit, Phase, ShootingOptions, Work,
};
use std::sync::atomic::{AtomicBool, Ordering};

#[derive(Debug)]
pub struct MeshOrbit {
    pub nodes: Vec<Vec<f64>>,
    pub period: f64,
    pub residual: Option<f64>,
    pub phase_residual: Option<f64>,
    pub residual_history: Vec<f64>,
    pub step_factors: Vec<f64>,
    pub segment_residuals: Vec<f64>,
    pub segment_matrices: Vec<Vec<Vec<f64>>>,
    pub scaled_condition: Option<f64>,
    pub smallest_pivot: Option<f64>,
    pub jacobian_nonzeros: usize,
    pub evaluations: usize,
    /// Model instructions charged to the variational work budget.
    pub work_units: u64,
    pub termination: &'static str,
    pub message: Option<String>,
    pub orbit: Option<PeriodicOrbit>,
    pub transverse: Option<Transverse>,
}

#[derive(Debug)]
pub struct Transverse {
    pub multipliers: Vec<(f64, f64)>,
    pub projected_multipliers: Vec<(f64, f64)>,
    pub log_moduli: Vec<Option<f64>>,
    pub neutral_transport_error: f64,
    /// Sum over one orbit of the maximum scaled tangent error on each segment.
    pub neutral_transport_sum: f64,
    pub planar_divergence: Option<f64>,
}

pub(super) struct Interval {
    pub defect: Vec<f64>,
    pub left: Vec<Vec<f64>>,
    pub right: Vec<Vec<f64>>,
    pub duration: Vec<f64>,
    pub flow: Option<Flow>,
}
pub(super) trait MeshEquations {
    fn interval(
        &self,
        exp: &Experiment,
        x: &[f64],
        next: &[f64],
        duration: f64,
        derivative: bool,
        work: &mut Work<'_>,
    ) -> Result<Interval, Error>;
}
pub(super) struct Shooting {
    pub grid: usize,
}
impl MeshEquations for Shooting {
    fn interval(
        &self,
        exp: &Experiment,
        x: &[f64],
        next: &[f64],
        duration: f64,
        derivative: bool,
        work: &mut Work<'_>,
    ) -> Result<Interval, Error> {
        let flow = integrate(exp, x, duration, self.grid, derivative, work)?;
        let n = x.len();
        let defect = flow.end.iter().zip(next).map(|(a, b)| a - b).collect();
        let mut right = vec![];
        if derivative {
            right = vec![vec![0.; n]; n];
            for (i, r) in right.iter_mut().enumerate() {
                r[i] = -1.;
            }
        }
        Ok(Interval {
            defect,
            left: flow.matrix.clone(),
            right,
            duration: flow.dperiod.clone(),
            flow: Some(flow),
        })
    }
}
pub(super) struct MeshSystem<'a> {
    pub exp: &'a Experiment,
    pub phase: Phase,
    pub scales: Vec<f64>,
    pub period_scale: f64,
    /// Normalized time boundaries including 0 and 1, empty for a uniform mesh.
    pub edges: std::sync::Arc<[f64]>,
    pub options: ShootingOptions,
}
impl MeshSystem<'_> {
    pub(super) fn span(&self, period: f64, i: usize, m: usize) -> f64 {
        if self.edges.is_empty() {
            period / m as f64
        } else {
            period * (self.edges[i + 1] - self.edges[i])
        }
    }

    pub(super) fn evaluate(
        &self,
        method: &impl MeshEquations,
        nodes: &[Vec<f64>],
        period: f64,
        derivatives: bool,
        work: &mut Work<'_>,
    ) -> Result<(Vec<Interval>, Vec<f64>), Error> {
        if !(0.5..=2.).contains(&(period / self.period_scale))
            || nodes.iter().flatten().any(|v| !v.is_finite())
        {
            return Err(Error::new(
                "trial left the local period or coordinate range",
            ));
        }
        let m = nodes.len();
        let mut blocks = Vec::with_capacity(m);
        let mut residual = Vec::with_capacity(m * self.scales.len() + 1);
        for (i, node) in nodes.iter().enumerate() {
            let block = method.interval(
                self.exp,
                node,
                &nodes[(i + 1) % m],
                self.span(period, i, m),
                derivatives,
                work,
            )?;
            residual.extend_from_slice(&block.defect);
            blocks.push(block);
        }
        residual.push(offset(&nodes[0], &self.phase.seed, &self.phase.normal));
        if residual.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite periodic mesh defect"));
        }
        Ok((blocks, residual))
    }
    pub(super) fn rows(&self, blocks: &[Interval]) -> Vec<Row> {
        let m = blocks.len();
        let n = self.scales.len();
        let last = m * n;
        let mut rows = vec![Row::new(); last + 1];
        for (i, b) in blocks.iter().enumerate() {
            let next = (i + 1) % m;
            for k in 0..n {
                let row = &mut rows[i * n + k];
                for (j, &scale) in self.scales.iter().enumerate() {
                    put(row, i * n + j, b.left[k][j] * scale);
                    put(row, next * n + j, b.right[k][j] * scale);
                }
                put(
                    row,
                    last,
                    b.duration[k] * self.span(self.period_scale, i, m),
                );
            }
        }
        for (j, (&normal, &scale)) in self.phase.normal.iter().zip(&self.scales).enumerate() {
            put(&mut rows[last], j, normal * scale);
        }
        rows
    }
    fn matrix(&self, blocks: &[Interval]) -> Result<Factor, Error> {
        Factor::new(self.rows(blocks))
    }
    pub(super) fn correct(
        &self,
        method: &impl MeshEquations,
        out: &mut MeshOrbit,
        work: &mut Work<'_>,
    ) -> Result<Vec<Interval>, Error> {
        let n = self.scales.len();
        for iter in 0..=self.options.max_iterations {
            let (blocks, residual) = self.evaluate(method, &out.nodes, out.period, true, work)?;
            let score = norm(&residual);
            out.residual = Some(score);
            out.phase_residual = residual.last().map(|x| x.abs());
            out.segment_residuals = blocks.iter().map(|b| norm(&b.defect)).collect();
            out.segment_matrices = blocks
                .iter()
                .filter_map(|b| b.flow.as_ref().map(|f| f.matrix.clone()))
                .collect();
            out.residual_history.push(score);
            let factor = self.matrix(&blocks);
            if let Ok(ref f) = factor {
                out.smallest_pivot = Some(f.min_pivot);
                out.jacobian_nonzeros = f.nonzeros;
            }
            if score <= self.options.tolerance {
                out.scaled_condition = factor.ok().and_then(|f| f.condition());
                return Ok(blocks);
            }
            if iter == self.options.max_iterations {
                return Err(Error::new("periodic mesh Newton iteration limit"));
            }
            let delta = factor?.solve(&residual)?;
            let mut damping = 1.;
            let mut accepted = None;
            for _ in 0..12 {
                work.check()?;
                let nodes: Vec<Vec<f64>> = out
                    .nodes
                    .iter()
                    .enumerate()
                    .map(|(i, row)| {
                        row.iter()
                            .enumerate()
                            .map(|(j, x)| x - damping * self.scales[j] * delta[i * n + j])
                            .collect()
                    })
                    .collect();
                let period = out.period - damping * self.period_scale * delta[delta.len() - 1];
                if let Ok((_, trial)) = self.evaluate(method, &nodes, period, false, work) {
                    if norm(&trial) < score {
                        accepted = Some((nodes, period, trial));
                        break;
                    }
                }
                damping *= 0.5;
            }
            let (nodes, period, trial) =
                accepted.ok_or_else(|| Error::new("periodic mesh line search stalled"))?;
            out.nodes = nodes;
            out.period = period;
            out.step_factors.push(damping);
            out.residual = Some(norm(&trial));
            out.phase_residual = trial.last().map(|x| x.abs());
            out.segment_residuals = trial[..trial.len() - 1].chunks_exact(n).map(norm).collect();
            out.segment_matrices.clear();
            out.smallest_pivot = None;
            out.scaled_condition = None;
            out.jacobian_nonzeros = 0;
        }
        unreachable!()
    }
}

fn identity(n: usize) -> Vec<Vec<f64>> {
    (0..n)
        .map(|i| (0..n).map(|j| f64::from(i == j)).collect())
        .collect()
}
fn product(a: &[Vec<f64>], b: &[Vec<f64>]) -> Result<Vec<Vec<f64>>, Error> {
    let n = a.len();
    let mut out = vec![vec![0.; n]; n];
    for (row, v) in a.iter().zip(&mut out) {
        for (k, &x) in row.iter().enumerate() {
            for (j, s) in v.iter_mut().enumerate() {
                *s += x * b[k][j];
            }
        }
    }
    if out.iter().flatten().any(|v| !v.is_finite()) {
        return Err(Error::new("segmented variational product overflow"));
    }
    Ok(out)
}
fn frame(f: &[f64]) -> Result<Vec<Vec<f64>>, Error> {
    let n = f.len();
    let speed = magnitude(f);
    if !speed.is_finite() || speed == 0. {
        return Err(Error::new("unresolved flow direction at periodic node"));
    }
    let mut direction: Vec<_> = f.iter().map(|x| x / speed).collect();
    direction[0] += if direction[0] >= 0. { 1. } else { -1. };
    let d = dot(&direction, &direction);
    let mut basis = identity(n);
    for (i, col) in basis.iter_mut().enumerate() {
        for (j, v) in col.iter_mut().enumerate() {
            *v -= 2. * direction[i] * direction[j] / d;
        }
    }
    Ok(basis)
}
pub(super) fn finish(
    sys: &MeshSystem<'_>,
    out: &mut MeshOrbit,
    flows: Vec<Flow>,
    work: &mut Work<'_>,
) -> Result<(), Error> {
    let n = sys.scales.len();
    let m = out.nodes.len();
    let mut matrix = identity(n);
    let mut trans = identity(n - 1);
    let mut divergence = 0.;
    let mut samples = Vec::new();
    let mut fields = Vec::new();
    let mut frames = Vec::new();
    for node in &out.nodes {
        work.charge(sys.exp, 1)?;
        let f = sys.exp.rhs(0., node)?;
        frames.push(frame(&f)?);
        fields.push(f);
    }
    let mut neutral = 0.0_f64;
    let mut transport_sum = 0.;
    let mut last_end = vec![];
    for (i, flow) in flows.into_iter().enumerate() {
        let next = (i + 1) % m;
        let speed = magnitude(&fields[next]);
        let mut segment_error = 0.0_f64;
        for (r, &f) in flow.matrix.iter().zip(&fields[next]) {
            let error = ((dot(r, &fields[i]) - f) / speed).abs();
            if !error.is_finite() {
                return Err(Error::new("nonfinite segment tangent transport"));
            }
            segment_error = segment_error.max(error);
        }
        neutral = neutral.max(segment_error);
        transport_sum += segment_error;
        let mut section = vec![vec![0.; n - 1]; n - 1];
        for (j, dir) in frames[i][1..].iter().enumerate() {
            let carried: Vec<_> = flow.matrix.iter().map(|r| dot(r, dir)).collect();
            for (row, basis) in section.iter_mut().zip(&frames[next][1..]) {
                row[j] = dot(basis, &carried);
            }
        }
        trans = product(&section, &trans)?;
        matrix = product(&flow.matrix, &matrix)?;
        divergence += flow.divergence;
        let take = flow.samples.len() - 1;
        samples.extend(flow.samples.into_iter().take(take));
        last_end = flow.end;
    }
    if !divergence.is_finite() || !transport_sum.is_finite() {
        return Err(Error::new("nonfinite segmented stability diagnostic"));
    }
    samples.push(last_end.clone());
    let projected_multipliers = if n == 2 {
        vec![(trans[0][0], 0.)]
    } else {
        super::spectrum(&trans)?
    };
    let (modes, log_moduli) = if n == 2 {
        let value = divergence.exp();
        if !value.is_finite() {
            return Err(Error::new("planar multiplier exceeds binary64 range"));
        }
        (vec![(value, 0.)], vec![Some(divergence)])
    } else {
        let logs = projected_multipliers
            .iter()
            .map(|&(x, y)| {
                let r = x.hypot(y);
                (r > 0.).then(|| r.ln()).filter(|v| v.is_finite())
            })
            .collect();
        (projected_multipliers.clone(), logs)
    };
    out.transverse = Some(Transverse {
        multipliers: modes.clone(),
        projected_multipliers,
        log_moduli,
        neutral_transport_error: neutral,
        neutral_transport_sum: transport_sum,
        planar_divergence: (n == 2).then_some(divergence),
    });
    let f = Flow {
        end: last_end,
        matrix,
        dperiod: vec![0.; n],
        divergence,
        samples,
    };
    let mut z = out.nodes[0].clone();
    z.push(out.period);
    let mut resolved = vec![(1., 0.)];
    resolved.extend(modes);
    out.orbit = Some(super::report_flow(
        sys.exp,
        &sys.phase,
        &z,
        f,
        (out.step_factors.len(), sys.options.tolerance),
        work,
        Some(super::ProjectedModes {
            multipliers: resolved,
            peak: neutral,
            sum: transport_sum,
        }),
    )?);
    Ok(())
}

pub(super) fn start(
    exp: &Experiment,
    nodes: Vec<Vec<f64>>,
    period: f64,
    options: ShootingOptions,
    phase: Phase,
) -> (MeshSystem<'_>, MeshOrbit) {
    let n = phase.seed.len();
    let scales = (0..n)
        .map(|j| nodes.iter().map(|r| r[j].abs()).fold(1., f64::max))
        .collect();
    (
        MeshSystem {
            exp,
            phase,
            scales,
            period_scale: period,
            edges: Default::default(),
            options,
        },
        MeshOrbit {
            nodes,
            period,
            residual: None,
            phase_residual: None,
            residual_history: vec![],
            step_factors: vec![],
            segment_residuals: vec![],
            segment_matrices: vec![],
            scaled_condition: None,
            smallest_pivot: None,
            jacobian_nonzeros: 0,
            evaluations: 0,
            work_units: 0,
            termination: "completed",
            message: None,
            orbit: None,
            transverse: None,
        },
    )
}

pub(super) fn seed(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    m: usize,
    nodes: Option<&[Vec<f64>]>,
    work: &mut Work<'_>,
) -> Result<Vec<Vec<f64>>, Error> {
    if let Some(nodes) = nodes {
        if nodes.len() != m
            || nodes
                .iter()
                .any(|r| r.len() != initial.len() || r.iter().any(|x| !x.is_finite()))
        {
            return Err(Error::new(
                "periodic seed matrix shape or coordinate is invalid",
            ));
        }
        return Ok(nodes.to_vec());
    }
    let mut values = vec![initial.to_vec()];
    for i in 1..m {
        let flow = integrate(
            exp,
            &values[i - 1],
            period / m as f64,
            options.steps / m,
            false,
            work,
        )?;
        values.push(flow.end);
    }
    Ok(values)
}

/// A separate phase anchor lets continuation use the original experiment's
/// section even when all Newton guesses come from another orbit.
#[derive(Clone, Copy)]
pub(super) struct MeshInput<'a> {
    pub phase_at: &'a [f64],
    pub nodes: Option<&'a [Vec<f64>]>,
    pub knots: Option<&'a [f64]>,
}

impl<'a> MeshInput<'a> {
    pub fn single(initial: &'a [f64], nodes: Option<&'a [Vec<f64>]>) -> Self {
        Self {
            phase_at: nodes.and_then(|v| v.first()).map_or(initial, Vec::as_slice),
            nodes,
            knots: None,
        }
    }
}

pub fn shoot_multiple(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    segments: usize,
    nodes: Option<&[Vec<f64>]>,
    cancel: &AtomicBool,
) -> Result<MeshOrbit, Error> {
    shoot_from(
        exp,
        initial,
        period,
        options,
        segments,
        MeshInput::single(initial, nodes),
        cancel,
    )
}

pub(super) fn shoot_from(
    exp: &Experiment,
    initial: &[f64],
    period: f64,
    options: ShootingOptions,
    segments: usize,
    input: MeshInput<'_>,
    cancel: &AtomicBool,
) -> Result<MeshOrbit, Error> {
    if input.knots.is_some() {
        return Err(Error::new("mesh knots require collocation"));
    }
    if !(2..=32).contains(&segments)
        || !options.steps.is_multiple_of(segments)
        || options.steps / segments < 2
    {
        return Err(Error::new("multiple shooting needs 2..32 segments and a divisible total grid with at least two steps per segment"));
    }
    let mut work = Work::new(cancel);
    let phase = Phase::new(exp, input.phase_at, period, options, &mut work)?;
    let nodes = seed(
        exp,
        initial,
        period,
        options,
        segments,
        input.nodes,
        &mut work,
    )?;
    let (sys, mut out) = start(exp, nodes, period, options, phase);
    let result = sys
        .correct(
            &Shooting {
                grid: options.steps / segments,
            },
            &mut out,
            &mut work,
        )
        .and_then(|blocks| {
            finish(
                &sys,
                &mut out,
                blocks.into_iter().map(|b| b.flow.unwrap()).collect(),
                &mut work,
            )
        });
    if let Err(e) = result {
        out.termination = if cancel.load(Ordering::Acquire) {
            "cancelled"
        } else {
            "not_converged"
        };
        out.message = Some(e.to_string());
    }
    out.evaluations = work.evaluations;
    out.work_units = work.units();
    Ok(out)
}

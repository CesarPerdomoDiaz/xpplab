//! Pseudo-arclength continuation with all collocation or shooting node states
//! retained as unknowns. The arclength metric averages state displacement
//! over mesh nodes and uses physical period and parameter coordinates.
use super::{
    collocation::{collocate_from, Lobatto, MeshPlan},
    dot, magnitude,
    multiple::{shoot_from, MeshEquations, MeshInput, MeshSystem, Shooting},
    norm,
    sparse::{put, Factor, Row},
    BranchOptions, Error, Experiment, Phase, Work,
};
mod checkpoint;
mod planar;
mod remesh;
mod turns;
pub use checkpoint::MAX_CHECKPOINT_BYTES;
pub use planar::{PlanarEstimate, PlanarGrid, PlanarReport};
pub use remesh::{DefectGuard, MeshChange, MeshCheck};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
pub use turns::{LocalizedTurn, TurnReport};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Method {
    Multiple,
    Collocation,
    /// Equidistribute on the corrected seed, then keep the normalized
    /// boundaries fixed until an explicit mesh change at restart.
    Redistributed(usize),
}

/// Per-call tracing controls. The optional defect screen also checks the
/// corrected seed. Repeat the guard on restart if the limit still applies.
pub struct TraceOptions {
    pub options: BranchOptions,
    pub guard_defect: Option<f64>,
}

impl From<BranchOptions> for TraceOptions {
    fn from(options: BranchOptions) -> Self {
        Self {
            options,
            guard_defect: None,
        }
    }
}
pub struct Point {
    pub nodes: Vec<Vec<f64>>,
    pub period: f64,
    pub parameter: f64,
    pub residual: f64,
    pub tangent_parameter: Option<f64>,
}
/// Oriented restart. The owned experiment binds this point to its model,
/// auxiliary data and parameters, independent of edits to the caller's experiment.
/// Keep the incoming border: recomputing with the parameter axis can reverse
/// direction at a fold and even a fresh tangent can change roundoff.
#[derive(Clone)]
pub struct Checkpoint {
    experiment: Experiment,
    parameter: String,
    phase: Phase,
    method: Method,
    settings: BranchOptions,
    period_guess: f64,
    period_scale: f64,
    edges: Arc<[f64]>,
    coordinates: Vec<f64>,
    border: Vec<f64>,
    length: f64,
    tangent_parameter: Option<f64>,
}

pub struct Branch {
    pub parameter: String,
    pub period_guess: f64,
    pub settings: BranchOptions,
    pub method: Method,
    pub normalized_edges: Vec<f64>,
    /// Last point with a resolved tangent, including on partial return.
    pub checkpoint: Option<Checkpoint>,
    pub checkpoint_index: Option<usize>,
    /// Resolution checks at a requested mesh change, in trial order.
    pub mesh_checks: Vec<MeshCheck>,
    /// Resolution checks for this segment, including a rejected final trial.
    pub defect_guard: Option<DefectGuard>,
    /// Model instructions charged to seed, validation, adaptation and tracing.
    pub work_units: u64,
    pub points: Vec<Point>,
    pub fold_brackets: Vec<[usize; 2]>,
    pub termination: &'static str,
    pub message: Option<String>,
}

impl Branch {
    fn stop(&mut self, err: Error, failure: &'static str) {
        self.termination = if err.message.contains("cancelled") {
            "cancelled"
        } else if err.message.contains("budget") {
            "work_limit"
        } else {
            failure
        };
        self.message = Some(err.to_string());
    }
}

struct Family<'a, M> {
    parameter: &'a str,
    phase: Phase,
    method: M,
    edges: &'a Arc<[f64]>,
    settings: BranchOptions,
    segments: usize,
    period_scale: f64,
}
impl<M: MeshEquations> Family<'_, M> {
    fn evaluate(
        &self,
        e: &mut Experiment,
        z: &[f64],
        matrix: bool,
        work: &mut Work<'_>,
    ) -> Result<(Vec<f64>, Vec<Row>), Error> {
        let last = z.len() - 2;
        e.set_parameter(self.parameter, z[last + 1])?;
        let n = self.phase.seed.len();
        let sys = MeshSystem {
            exp: e,
            edges: self.edges.clone(),
            phase: self.phase.clone(),
            scales: vec![1.; n],
            period_scale: self.period_scale,
            options: self.settings.shooting,
        };
        let nodes = z[..last]
            .chunks_exact(n)
            .map(|p| p.to_vec())
            .collect::<Vec<_>>();
        let (blocks, res) = sys.evaluate(&self.method, &nodes, z[last], matrix, work)?;
        let mut rows = if matrix {
            sys.rows(&blocks)
        } else {
            Vec::new()
        };
        // The fixed-parameter solver scales its period column; this family
        // uses the physical period throughout the prediction and correction.
        for row in &mut rows {
            if let Some(v) = row.get_mut(&last) {
                *v /= self.period_scale;
            }
        }
        Ok((res, rows))
    }
    fn bordered(
        &self,
        e: &mut Experiment,
        z: &[f64],
        normal: &[f64],
        mut rows: Vec<Row>,
        work: &mut Work<'_>,
    ) -> Result<Factor, Error> {
        let col = z.len() - 1;
        let h = f64::EPSILON.cbrt() * (1. + z[col].abs());
        let mut trial = z.to_vec();
        trial[col] += h;
        let plus = self.evaluate(e, &trial, false, work)?.0;
        let p = trial[col];
        trial[col] = z[col] - h;
        let minus = self.evaluate(e, &trial, false, work)?.0;
        e.set_parameter(self.parameter, z[col])?;
        for ((r, a), b) in rows.iter_mut().zip(plus).zip(minus) {
            put(r, col, (a - b) / (p - trial[col]));
        }
        let mut row = Row::new();
        for (i, &v) in normal.iter().enumerate() {
            put(&mut row, i, v * self.weight(i, col + 1));
        }
        rows.push(row);
        Factor::new(rows)
    }
    fn weight(&self, i: usize, len: usize) -> f64 {
        if i < len - 2 {
            if self.edges.is_empty() {
                return 1. / self.segments as f64;
            }
            // Periodic trapezoidal weight on the physical time fraction.
            let k = i / self.phase.seed.len();
            let prev = (k + self.segments - 1) % self.segments;
            0.5 * ((self.edges[k + 1] - self.edges[k]) + (self.edges[prev + 1] - self.edges[prev]))
        } else {
            1.
        }
    }
    fn delta(&self, x: &[f64], y: &[f64], d: &[f64]) -> f64 {
        let len = x.len();
        x.iter()
            .zip(y)
            .zip(d)
            .enumerate()
            .map(|(i, ((x, y), d))| (x - y) * d * self.weight(i, len))
            .sum()
    }
    fn length(&self, v: &[f64]) -> f64 {
        v.iter().enumerate().fold(0f64, |acc, (i, &x)| {
            acc.hypot(x * self.weight(i, v.len()).sqrt())
        })
    }
    fn checked(
        &self,
        exp: &mut Experiment,
        z: &[f64],
        work: &mut Work<'_>,
    ) -> Result<(f64, Vec<Row>), Error> {
        let (residual, rows) = self.evaluate(exp, z, true, work)?;
        let score = norm(&residual);
        if score > self.settings.shooting.tolerance {
            return Err(Error::new(format!(
                "mesh closure or phase residual {score:e} exceeds the requested tolerance"
            )));
        }
        let n = self.phase.seed.len();
        if z[..z.len() - 2].chunks_exact(n).all(|x| x == &z[..n]) {
            return Err(Error::new("constant mesh has no resolved periodic orbit"));
        }
        work.charge(exp, 1)?;
        let velocity = exp.rhs(0., &z[..n])?;
        let crossing = dot(&velocity, &self.phase.normal).abs() / magnitude(&velocity);
        if !crossing.is_finite() || crossing <= f64::EPSILON.sqrt() {
            return Err(Error::new(
                "unresolved crossing of the periodic phase section",
            ));
        }
        Ok((score, rows))
    }

    fn tangent(
        &self,
        exp: &mut Experiment,
        z: &[f64],
        direction: &[f64],
        rows: Vec<Row>,
        work: &mut Work<'_>,
    ) -> Result<Vec<f64>, Error> {
        if (self.length(direction) - 1.).abs() > 8. * direction.len() as f64 * f64::EPSILON {
            return Err(Error::new(
                "mesh continuation border must be a unit direction",
            ));
        }
        let mut rhs = vec![0.; z.len()];
        rhs[z.len() - 1] = 1.;
        let mut tangent = self.bordered(exp, z, direction, rows, work)?.solve(&rhs)?;
        let len = self.length(&tangent);
        if len == 0. || !len.is_finite() {
            return Err(Error::new("unresolved mesh family tangent"));
        }
        for v in &mut tangent {
            *v /= len;
        }
        Ok(tangent)
    }
    fn correct(
        &self,
        e: &mut Experiment,
        pred: &[f64],
        t: &[f64],
        ds: f64,
        work: &mut Work<'_>,
    ) -> Result<(Vec<f64>, usize), Error> {
        let mut z = pred.to_vec();
        for it in 0..=self.settings.shooting.max_iterations {
            let (mut res, rows) = self.evaluate(e, &z, true, work)?;
            res.push(self.delta(&z, pred, t));
            let score = norm(&res);
            if score <= self.settings.shooting.tolerance {
                let d = z.iter().zip(pred).map(|(a, b)| a - b).collect::<Vec<_>>();
                if self.length(&d) > ds {
                    return Err(Error::new("mesh corrector left predictor neighborhood"));
                }
                return Ok((z, it));
            }
            if it == self.settings.shooting.max_iterations {
                break;
            }
            let step = self.bordered(e, &z, t, rows, work)?.solve(&res)?;
            let mut damping = 1.;
            let mut accepted = None;
            for _ in 0..10 {
                work.check()?;
                let candidate = z
                    .iter()
                    .zip(&step)
                    .map(|(a, b)| a - damping * b)
                    .collect::<Vec<_>>();
                if let Ok((f, _)) = self.evaluate(e, &candidate, false, work) {
                    if norm(&f).max(self.delta(&candidate, pred, t).abs()) < score {
                        accepted = Some(candidate);
                        break;
                    }
                }
                damping *= 0.5;
            }
            z = accepted.ok_or_else(|| Error::new("mesh arclength line search stalled"))?;
        }
        Err(Error::new("mesh arclength corrector iteration limit"))
    }
    fn trace(
        &self,
        e: &mut Experiment,
        start: &Checkpoint,
        guard_defect: Option<f64>,
        work: &mut Work<'_>,
    ) -> Result<Branch, Error> {
        let mut z = start.coordinates.clone();
        let mut result = Branch {
            parameter: start.parameter.clone(),
            period_guess: start.period_guess,
            settings: self.settings,
            method: start.method,
            normalized_edges: if self.edges.is_empty() {
                (0..=self.segments)
                    .map(|i| i as f64 / self.segments as f64)
                    .collect()
            } else {
                self.edges.to_vec()
            },
            checkpoint: None,
            checkpoint_index: None,
            mesh_checks: vec![],
            defect_guard: guard_defect
                .map(|target| DefectGuard::new(start, target))
                .transpose()?,
            work_units: 0,
            points: vec![],
            fold_brackets: vec![],
            termination: "completed",
            message: None,
        };
        let n = self.phase.seed.len();
        let pcol = z.len() - 1;
        let mut direction = start.border.clone();
        let mut length = start.length;
        loop {
            let (residual, rows) = match self.checked(e, &z, work) {
                Ok(pair) => pair,
                Err(err) if !result.points.is_empty() => {
                    result.stop(err, "correction_failure");
                    break;
                }
                Err(err) => return Err(err),
            };
            let index = result.points.len();
            if let Some(guard) = &mut result.defect_guard {
                match guard.screen(start, e, &z, work) {
                    Ok(None) => {}
                    Ok(Some(reason)) => {
                        // Even a refused anchor must not mask a forged slope.
                        if index == 0 && start.tangent_parameter.is_some() {
                            let tangent = self.tangent(e, &z, &direction, rows, work)?;
                            start.check_orientation(tangent[pcol])?;
                        }
                        result.termination = "defect_limit";
                        result.message = Some(reason);
                        break;
                    }
                    Err(err) if index > 0 => {
                        result.stop(err, "resolution_failure");
                        break;
                    }
                    Err(err) => return Err(err),
                }
            }
            result.points.push(Point {
                nodes: z[..pcol - 1].chunks_exact(n).map(|v| v.to_vec()).collect(),
                period: z[pcol - 1],
                parameter: z[pcol],
                residual,
                tangent_parameter: None,
            });
            let step = (|| -> Result<Option<Vec<f64>>, Error> {
                let tangent = self.tangent(e, &z, &direction, rows, work)?;
                if index == 0 {
                    start.check_orientation(tangent[pcol])?;
                }
                if index > 0 && direction[pcol].signum() != tangent[pcol].signum() {
                    result.fold_brackets.push([index - 1, index]);
                }
                result.points[index].tangent_parameter = Some(tangent[pcol]);
                result.checkpoint_index = Some(index);
                result.checkpoint = Some(Checkpoint {
                    coordinates: z.clone(),
                    tangent_parameter: Some(tangent[pcol]),
                    border: std::mem::replace(&mut direction, tangent),
                    length,
                    edges: start.edges.clone(),
                    experiment: start.experiment.clone(),
                    parameter: start.parameter.clone(),
                    phase: start.phase.clone(),
                    method: start.method,
                    settings: self.settings,
                    period_guess: start.period_guess,
                    period_scale: start.period_scale,
                });
                if result.points.len() == self.settings.points {
                    return Ok(None);
                }
                loop {
                    work.check()?;
                    let pred = z
                        .iter()
                        .zip(&direction)
                        .map(|(a, b)| a + length * b)
                        .collect::<Vec<_>>();
                    if self.delta(&pred, &z, &direction) <= 0. {
                        return Err(Error::new(
                            "mesh predictor cannot advance at coordinate precision",
                        ));
                    }
                    match self.correct(e, &pred, &direction, length, work) {
                        Ok((trial, it)) => {
                            if self.delta(&trial, &z, &direction) <= 0. {
                                return Err(Error::new(
                                    "corrected mesh point did not advance along the tangent",
                                ));
                            }
                            if it <= 4 {
                                length = (length * 1.25).min(self.settings.ds.abs());
                            }
                            return Ok(Some(trial));
                        }
                        Err(_) if length > self.settings.ds.abs() / 64. => length *= 0.5,
                        Err(err) => return Err(err),
                    }
                }
            })();
            match step {
                Ok(Some(next)) => z = next,
                Ok(None) => break,
                Err(err) => {
                    if index == 0
                        && start.tangent_parameter.is_some()
                        && result.checkpoint.is_none()
                    {
                        // Never expose an unverified restart as a corrected point.
                        return Err(err);
                    }
                    result.stop(err, "correction_failure");
                    break;
                }
            }
        }
        result.work_units = work.units();
        Ok(result)
    }
}

pub fn continue_mesh(
    exp: &mut Experiment,
    parameter: &str,
    period: f64,
    method: Method,
    segments: usize,
    options: impl Into<TraceOptions>,
    cancel: &AtomicBool,
) -> Result<Branch, Error> {
    continue_mesh_with(
        exp,
        parameter,
        period,
        MeshStart {
            method,
            segments,
            nodes: None,
            knots: None,
        },
        options,
        cancel,
    )
}

/// Optional state guesses at each left boundary. Collocation can use a
/// nonuniform grid of normalized times, including both endpoints 0 and 1.
/// The last endpoint shares the first state. Omit knots for uniform times.
#[derive(Clone, Copy)]
pub struct MeshStart<'a> {
    pub method: Method,
    pub segments: usize,
    pub nodes: Option<&'a [Vec<f64>]>,
    pub knots: Option<&'a [f64]>,
}

/// Empirical screen for newly node-seeded collocation. A small algebraic
/// residual alone can accompany order-one interval or integration defects.
pub const DEFAULT_SEEDED_DEFECT: f64 = 1e-3;

/// Correct a fresh branch on the supplied mesh. The phase section remains
/// anchored at the experiment's initial state, including on portable restart.
/// Supplied guesses never replace the closure, tangent or resolution checks.
/// With supplied collocation nodes, guard_defect defaults to 1e-3. Explicit
/// limits override this screen. As with all guards, repeat it on restart.
pub fn continue_mesh_with(
    exp: &mut Experiment,
    parameter: &str,
    period: f64,
    start: MeshStart<'_>,
    options: impl Into<TraceOptions>,
    cancel: &AtomicBool,
) -> Result<Branch, Error> {
    let MeshStart {
        method,
        segments,
        nodes,
        knots,
    } = start;
    let TraceOptions {
        options,
        guard_defect,
    } = options.into();
    let guard_defect = guard_defect
        .or((nodes.is_some() && method != Method::Multiple).then_some(DEFAULT_SEEDED_DEFECT));
    let seed = exp.initial_values().to_vec();
    let method = match method {
        Method::Redistributed(0) => Method::Collocation,
        other => other,
    };
    if !(1..=128).contains(&options.points)
        || !options.ds.is_finite()
        || options.ds == 0.
        || segments.saturating_mul(seed.len()) > 511
        || cancel.load(Ordering::Relaxed)
    {
        return Err(Error::new("mesh continuation requires a finite nonzero arclength, 1..128 points and at most 511 nodal unknowns, or was cancelled"));
    }
    let i = exp
        .model()
        .parameters()
        .iter()
        .position(|k| k.eq_ignore_ascii_case(parameter))
        .ok_or_else(|| Error::new("unknown mesh continuation parameter"))?;
    let p = exp.parameter_values()[i];
    let mut edges = Arc::default();
    let input = MeshInput {
        phase_at: &seed,
        nodes,
        knots,
    };
    let orbit = match method {
        Method::Multiple => shoot_from(
            exp,
            &seed,
            period,
            options.shooting,
            segments,
            input,
            cancel,
        )?,
        Method::Collocation | Method::Redistributed(_) => {
            let redistributions = if let Method::Redistributed(passes) = method {
                passes
            } else {
                0
            };
            let orbit = collocate_from(
                exp,
                &seed,
                period,
                options.shooting,
                MeshPlan {
                    intervals: segments,
                    refinements: 0,
                    redistributions,
                },
                input,
                cancel,
            )?;
            if redistributions > 0 || knots.is_some() {
                edges = orbit.edges.into();
            }
            orbit.solution
        }
    };
    if orbit.termination != "completed" {
        return Err(Error::new(
            orbit
                .message
                .unwrap_or_else(|| "initial mesh failed to close".into()),
        ));
    }
    let mut work = Work::new(cancel);
    let phase = Phase::new(exp, &seed, period, options.shooting, &mut work)?;
    let mut z = orbit.nodes.into_iter().flatten().collect::<Vec<_>>();
    z.extend([orbit.period, p]);
    let mut border = vec![0.; z.len()];
    *border.last_mut().unwrap() = options.ds.signum();
    let start = Checkpoint {
        edges,
        experiment: exp.clone(),
        parameter: parameter.to_owned(),
        phase,
        method,
        settings: options,
        period_guess: period,
        period_scale: orbit.period,
        coordinates: z,
        border,
        length: options.ds.abs(),
        tangent_parameter: None,
    };
    let mut branch = start.run(options.points, guard_defect, &mut work)?;
    branch.work_units += orbit.work_units;
    Ok(branch)
}

impl Checkpoint {
    /// Continue with the saved discretization, phase, orientation and step.
    /// The first point repeats the checkpoint, just as in single shooting.
    pub fn resume(&self, points: usize, cancel: &AtomicBool) -> Result<Branch, Error> {
        self.resume_with(points, MeshChange::Keep, cancel)
    }

    /// Optionally correct the saved anchor on a different collocation mesh.
    /// Every returned point then uses that one mesh, including the anchor.
    pub fn resume_with(
        &self,
        points: usize,
        change: MeshChange,
        cancel: &AtomicBool,
    ) -> Result<Branch, Error> {
        self.restart(points, change, None, &mut Work::new(cancel))
    }

    /// Stop before the first under-resolved point, preserving the last
    /// accepted checkpoint. The limit applies only to the current segment.
    pub fn resume_guarded(
        &self,
        points: usize,
        change: MeshChange,
        guard_defect: f64,
        cancel: &AtomicBool,
    ) -> Result<Branch, Error> {
        self.restart(points, change, Some(guard_defect), &mut Work::new(cancel))
    }

    fn restart(
        &self,
        points: usize,
        change: MeshChange,
        guard_defect: Option<f64>,
        work: &mut Work<'_>,
    ) -> Result<Branch, Error> {
        if !(1..=128).contains(&points) {
            return Err(Error::new(
                "mesh restart needs 1..128 points including its anchor",
            ));
        }
        work.check()?;
        if matches!(change, MeshChange::Keep) {
            return self.run(points, guard_defect, work);
        }
        let (anchor, checks) = self.remesh(change, work)?;
        let mut result = anchor.run(points, guard_defect, work)?;
        result.mesh_checks = checks;
        Ok(result)
    }

    fn check_orientation(&self, slope: f64) -> Result<(), Error> {
        if let Some(expected) = self.tangent_parameter {
            if slope.signum() != expected.signum() || (slope - expected).abs() > f64::EPSILON.sqrt()
            {
                return Err(Error::new(
                    "mesh checkpoint tangent no longer agrees with the model",
                ));
            }
        }
        Ok(())
    }

    fn segments(&self) -> usize {
        (self.coordinates.len() - 2) / self.phase.seed.len()
    }

    fn family<M>(&self, method: M, points: usize) -> Family<'_, M> {
        Family {
            edges: &self.edges,
            parameter: &self.parameter,
            phase: self.phase.clone(),
            method,
            settings: BranchOptions {
                points,
                ..self.settings
            },
            segments: self.segments(),
            period_scale: self.period_scale,
        }
    }

    fn run(
        &self,
        points: usize,
        guard_defect: Option<f64>,
        work: &mut Work<'_>,
    ) -> Result<Branch, Error> {
        let mut exp = self.experiment.clone();
        match self.method {
            Method::Multiple => self
                .family(
                    Shooting {
                        grid: self.settings.shooting.steps / self.segments(),
                    },
                    points,
                )
                .trace(&mut exp, self, guard_defect, work),
            Method::Collocation | Method::Redistributed(_) => {
                self.family(Lobatto, points)
                    .trace(&mut exp, self, guard_defect, work)
            }
        }
    }
}

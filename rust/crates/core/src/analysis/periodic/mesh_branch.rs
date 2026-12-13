//! Pseudo-arclength continuation with all collocation or shooting node states
//! retained as unknowns. The arclength metric averages state displacement
//! over mesh nodes and uses physical period and parameter coordinates.
use super::{
    collocation::{collocate, Lobatto, MeshPlan},
    multiple::{shoot_multiple, MeshEquations, MeshSystem, Shooting},
    norm,
    sparse::{put, Factor, Row},
    BranchOptions, Error, Experiment, Phase, Work,
};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};

#[derive(Clone, Copy)]
pub enum Method {
    Multiple,
    Collocation,
    /// Equidistribute on the corrected seed, then keep the normalized
    /// boundaries fixed during continuation and restart.
    Redistributed(usize),
}
pub struct Point {
    pub nodes: Vec<Vec<f64>>,
    pub period: f64,
    pub parameter: f64,
    pub residual: f64,
    pub tangent_parameter: Option<f64>,
}
/// In-memory restart. The owned experiment binds this point to its model,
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
    period_scale: f64,
    edges: Arc<[f64]>,
    coordinates: Vec<f64>,
    border: Vec<f64>,
    length: f64,
}

pub struct Branch {
    pub normalized_edges: Vec<f64>,
    /// Last point with a resolved tangent, including on partial return.
    pub checkpoint: Option<Checkpoint>,
    pub points: Vec<Point>,
    pub fold_brackets: Vec<[usize; 2]>,
    pub termination: &'static str,
    pub message: Option<String>,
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
        work: &mut Work<'_>,
    ) -> Result<Branch, Error> {
        let mut z = start.coordinates.clone();
        let mut result = Branch {
            normalized_edges: if self.edges.is_empty() {
                (0..=self.segments)
                    .map(|i| i as f64 / self.segments as f64)
                    .collect()
            } else {
                self.edges.to_vec()
            },
            checkpoint: None,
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
            let (res, rows) = match self.evaluate(e, &z, true, work) {
                Ok(pair) => pair,
                Err(err) if !result.points.is_empty() => {
                    result.termination = if err.message.contains("cancelled") {
                        "cancelled"
                    } else if err.message.contains("budget") {
                        "work_limit"
                    } else {
                        "correction_failure"
                    };
                    result.message = Some(err.to_string());
                    break;
                }
                Err(err) => return Err(err),
            };
            let index = result.points.len();
            result.points.push(Point {
                nodes: z[..pcol - 1].chunks_exact(n).map(|v| v.to_vec()).collect(),
                period: z[pcol - 1],
                parameter: z[pcol],
                residual: norm(&res),
                tangent_parameter: None,
            });
            let step = (|| -> Result<Option<Vec<f64>>, Error> {
                let mut rhs = vec![0.; z.len()];
                rhs[pcol] = 1.;
                let mut tangent = self.bordered(e, &z, &direction, rows, work)?.solve(&rhs)?;
                let len = self.length(&tangent);
                if len == 0. || !len.is_finite() {
                    return Err(Error::new("unresolved mesh family tangent"));
                }
                for v in &mut tangent {
                    *v /= len;
                }
                if index > 0 && direction[pcol].signum() != tangent[pcol].signum() {
                    result.fold_brackets.push([index - 1, index]);
                }
                result.points[index].tangent_parameter = Some(tangent[pcol]);
                result.checkpoint = Some(Checkpoint {
                    coordinates: z.clone(),
                    border: std::mem::replace(&mut direction, tangent),
                    length,
                    edges: start.edges.clone(),
                    experiment: start.experiment.clone(),
                    parameter: start.parameter.clone(),
                    phase: start.phase.clone(),
                    method: start.method,
                    settings: self.settings,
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
                    result.termination = if err.message.contains("cancelled") {
                        "cancelled"
                    } else if err.message.contains("budget") {
                        "work_limit"
                    } else {
                        "correction_failure"
                    };
                    result.message = Some(err.to_string());
                    break;
                }
            }
        }
        Ok(result)
    }
}

pub fn continue_mesh(
    exp: &mut Experiment,
    parameter: &str,
    period: f64,
    method: Method,
    segments: usize,
    options: BranchOptions,
    cancel: &AtomicBool,
) -> Result<Branch, Error> {
    let seed = exp.initial_values().to_vec();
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
    let orbit = match method {
        Method::Multiple => {
            shoot_multiple(exp, &seed, period, options.shooting, segments, None, cancel)?
        }
        Method::Collocation | Method::Redistributed(_) => {
            let redistributions = if let Method::Redistributed(passes) = method {
                passes
            } else {
                0
            };
            let orbit = collocate(
                exp,
                &seed,
                period,
                options.shooting,
                MeshPlan {
                    intervals: segments,
                    refinements: 0,
                    redistributions,
                },
                None,
                cancel,
            )?;
            if redistributions > 0 {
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
        period_scale: orbit.period,
        coordinates: z,
        border,
        length: options.ds.abs(),
    };
    start.run(options.points, &mut work)
}

impl Checkpoint {
    /// Continue with the saved discretization, phase, orientation and step.
    /// The first point repeats the checkpoint, just as in single shooting.
    pub fn resume(&self, points: usize, cancel: &AtomicBool) -> Result<Branch, Error> {
        if !(1..=128).contains(&points) {
            return Err(Error::new(
                "mesh restart needs 1..128 points including its anchor",
            ));
        }
        let mut work = Work::new(cancel);
        work.check()?;
        self.run(points, &mut work)
    }

    fn run(&self, points: usize, work: &mut Work<'_>) -> Result<Branch, Error> {
        let segments = (self.coordinates.len() - 2) / self.phase.seed.len();
        let mut exp = self.experiment.clone();
        let settings = BranchOptions {
            points,
            ..self.settings
        };
        match self.method {
            Method::Multiple => Family {
                edges: &self.edges,
                parameter: &self.parameter,
                phase: self.phase.clone(),
                method: Shooting {
                    grid: settings.shooting.steps / segments,
                },
                settings,
                segments,
                period_scale: self.period_scale,
            }
            .trace(&mut exp, self, work),
            Method::Collocation | Method::Redistributed(_) => Family {
                edges: &self.edges,
                parameter: &self.parameter,
                phase: self.phase.clone(),
                method: Lobatto,
                settings,
                segments,
                period_scale: self.period_scale,
            }
            .trace(&mut exp, self, work),
        }
    }
}

//! Transfer an oriented collocation anchor to another time mesh. Changing
//! the discretization can move a fold. The continuation parameter remains
//! free during the correction, even when starting close to a reversal.
use super::{checkpoint::valid_size, Checkpoint, Error, Lobatto, Method, Work};
use crate::analysis::periodic::{
    collocation::{check_mesh, interpolate, redistribute, uniform, Defects},
    integrate, multiple,
};

#[derive(Clone, Copy, Debug)]
pub enum MeshChange {
    Keep,
    /// Correct once on this many intervals, then continue there.
    Intervals(usize),
    /// Seek a scaled interpolation and local integration defect at the anchor.
    /// The rest of the resumed branch uses the chosen mesh.
    TargetDefect(f64),
}

#[derive(Clone, Copy, Debug)]
pub struct MeshCheck {
    pub intervals: usize,
    pub parameter: f64,
    pub period: f64,
    pub scaled_defect: f64,
    pub scaled_integrated_defect: f64,
    pub correction_norm: f64,
    pub tangent_alignment: f64,
    /// False for a rejected coarsening, branch point or corrected turn.
    pub accepted: bool,
}

impl MeshCheck {
    pub(super) fn score(&self) -> f64 {
        self.scaled_defect.max(self.scaled_integrated_defect)
    }
}

/// Per-segment resolution checks. A rejected final trial is retained here
/// for diagnosis but never appended to the branch or its checkpoint.
pub struct DefectGuard {
    pub target: f64,
    pub scales: Vec<f64>,
    pub checks: Vec<MeshCheck>,
    pub suggested_intervals: Option<usize>,
}

impl DefectGuard {
    pub(super) fn new(start: &Checkpoint, target: f64) -> Result<Self, Error> {
        if start.method == Method::Multiple || !target.is_finite() || target <= 0. {
            return Err(Error::new(
                "a segment defect limit requires collocation and a finite positive target",
            ));
        }
        Ok(Self {
            target,
            scales: start.scales(),
            checks: Vec::new(),
            suggested_intervals: None,
        })
    }

    pub(super) fn check(
        &self,
        start: &Checkpoint,
        exp: &super::Experiment,
        z: &[f64],
        work: &mut Work<'_>,
    ) -> Result<MeshCheck, Error> {
        // A public Branch can be edited before localize_turns is called.
        if self.scales.len() != start.phase.seed.len()
            || self.scales.iter().any(|s| !s.is_finite() || *s < 1.)
            || !self.target.is_finite()
            || self.target <= 0.
            || start.method == Method::Multiple
        {
            return Err(Error::new("invalid collocation segment defect settings"));
        }
        let (_, _, mut check) = start.measure(exp, z, &self.scales, work)?;
        check.accepted = check.score() <= self.target;
        Ok(check)
    }

    pub(super) fn screen(
        &mut self,
        start: &Checkpoint,
        exp: &super::Experiment,
        z: &[f64],
        work: &mut Work<'_>,
    ) -> Result<Option<String>, Error> {
        let check = self.check(start, exp, z, work)?;
        self.checks.push(check);
        if check.accepted {
            return Ok(None);
        }
        self.suggested_intervals = start.finer_mesh();
        let recovery = match self.suggested_intervals {
            Some(m) => format!("try {m} intervals"),
            None => "no finer mesh fits the saved grid and dimension limits".to_owned(),
        };
        Ok(Some(format!(
            "candidate point {} has scaled defect {:.6e} above the segment limit {:e} at {} intervals, {recovery}",
            self.checks.len(), check.score(), self.target, check.intervals
        )))
    }
}

struct Trial {
    mesh: multiple::MeshOrbit,
    defects: Defects,
    tangent: Vec<f64>,
    check: MeshCheck,
}

// The transferred tangent only defines the arclength plane. Re-solve the
// bordered tangent equations on the corrected mesh before advancing.
fn plane(tangent: &[f64], n: usize, old: &[f64], new: &[f64]) -> Vec<f64> {
    let mut result = Vec::with_capacity(n * (new.len() - 1) + 2);
    let mut i = 0;
    for &t in &new[..new.len() - 1] {
        while old[i + 1] <= t {
            i += 1;
        }
        let j = (i + 1) % (old.len() - 1);
        let s = (t - old[i]) / (old[i + 1] - old[i]);
        for k in 0..n {
            result.push((1. - s) * tangent[n * i + k] + s * tangent[n * j + k]);
        }
    }
    result.extend_from_slice(&tangent[tangent.len() - 2..]);
    result
}

impl Checkpoint {
    fn scales(&self) -> Vec<f64> {
        let n = self.phase.seed.len();
        let mut scales = vec![1.0_f64; n];
        for row in self.coordinates[..n * self.segments()].chunks_exact(n) {
            for (s, x) in scales.iter_mut().zip(row) {
                *s = s.max(x.abs());
            }
        }
        scales
    }

    // Prefer doubling. If the grid or dimension cap prevents it, use the
    // closest compatible count below twice the size, then the next above.
    fn finer_mesh(&self) -> Option<usize> {
        let m = self.segments();
        (m + 1..=2 * m).rev().chain(2 * m + 1..=256).find(|&k| {
            valid_size(
                self.method,
                k,
                self.phase.seed.len(),
                self.settings.shooting,
            )
        })
    }

    fn assess(&self, scales: &[f64], work: &mut Work<'_>) -> Result<Trial, Error> {
        let mut exp = self.experiment.clone();
        let family = self.family(Lobatto, 1);
        let z = &self.coordinates;
        let (_, rows) = family.checked(&mut exp, z, work)?;
        let tangent = family.tangent(&mut exp, z, &self.border, rows, work)?;
        self.check_orientation(tangent[z.len() - 1])?;
        let (mesh, defects, check) = self.measure(&exp, z, scales, work)?;
        Ok(Trial {
            mesh,
            defects,
            tangent,
            check,
        })
    }

    fn measure(
        &self,
        exp: &super::Experiment,
        z: &[f64],
        scales: &[f64],
        work: &mut Work<'_>,
    ) -> Result<(multiple::MeshOrbit, Defects, MeshCheck), Error> {
        let n = scales.len();
        let m = self.segments();
        let nodes = z[..n * m].chunks_exact(n).map(|p| p.to_vec()).collect();
        let period = z[n * m];
        let (mut sys, mesh) = multiple::start(
            exp,
            nodes,
            period,
            self.settings.shooting,
            self.phase.clone(),
        );
        sys.edges = self.edges.clone();
        sys.scales.copy_from_slice(scales);
        let defects = check_mesh(&sys, &mesh, work)?;
        let mut mismatch = 0.0_f64;
        for (i, node) in mesh.nodes.iter().enumerate() {
            let flow = integrate(
                exp,
                node,
                sys.span(period, i, m),
                sys.options.steps / m,
                false,
                work,
            )?;
            for ((x, y), scale) in flow.end.iter().zip(&mesh.nodes[(i + 1) % m]).zip(scales) {
                mismatch = mismatch.max((x - y).abs() / scale);
            }
        }
        if !defects.scaled.is_finite() || !mismatch.is_finite() {
            return Err(Error::new("nonfinite mesh resolution estimate"));
        }
        let check = MeshCheck {
            intervals: m,
            parameter: z[n * m + 1],
            period,
            scaled_defect: defects.scaled,
            scaled_integrated_defect: mismatch,
            correction_norm: 0.,
            tangent_alignment: 1.,
            accepted: true,
        };
        Ok((mesh, defects, check))
    }

    fn project(
        &self,
        trial: &Trial,
        target: usize,
        scales: &[f64],
        work: &mut Work<'_>,
    ) -> Result<(Self, Trial), Error> {
        let n = scales.len();
        let (old, next) = if self.edges.is_empty() {
            (uniform(self.segments()), uniform(target))
        } else {
            (
                self.edges.to_vec(),
                redistribute(&self.edges, &trial.defects.masses, target)?,
            )
        };
        let mut candidate = self.clone();
        if !self.edges.is_empty() {
            candidate.edges = next.as_slice().into();
        }
        let mut pred: Vec<f64> = interpolate(&trial.mesh, &trial.defects.slopes, &old, &next)
            .into_iter()
            .flatten()
            .collect();
        pred.extend([trial.check.period, trial.check.parameter]);
        candidate.coordinates = pred;
        candidate.tangent_parameter = None;
        let mut border = plane(&trial.tangent, n, &old, &next);
        let family = candidate.family(Lobatto, 1);
        let len = family.length(&border);
        if !len.is_finite() || len <= f64::EPSILON.sqrt() {
            return Err(Error::new("unresolved tangent after mesh transfer"));
        }
        for x in &mut border {
            *x /= len;
        }
        let mut exp = self.experiment.clone();
        let (z, _) =
            family.correct(&mut exp, &candidate.coordinates, &border, self.length, work)?;
        let delta: Vec<f64> = z
            .iter()
            .zip(&candidate.coordinates)
            .map(|(x, y)| x - y)
            .collect();
        let correction = family.length(&delta);
        candidate.coordinates = z;
        candidate.border = border;
        let mut after = candidate.assess(scales, work)?;
        let f = candidate.family(Lobatto, 1);
        let alignment: f64 = after
            .tangent
            .iter()
            .zip(&candidate.border)
            .enumerate()
            .map(|(i, (x, y))| x * y * f.weight(i, after.tangent.len()))
            .sum();
        let slope = after.tangent[n * target + 1];
        if !alignment.is_finite()
            || alignment < 0.5
            || slope.signum() != trial.tangent[n * self.segments() + 1].signum()
        {
            return Err(Error::new(
                "mesh transfer changed orientation or crossed a possible fold",
            ));
        }
        candidate.tangent_parameter = Some(slope);
        after.check.tangent_alignment = alignment;
        after.check.correction_norm = correction;
        Ok((candidate, after))
    }

    pub(super) fn remesh(
        &self,
        change: MeshChange,
        work: &mut Work<'_>,
    ) -> Result<(Self, Vec<MeshCheck>), Error> {
        if self.method == Method::Multiple {
            return Err(Error::new("mesh changes require collocation"));
        }
        let n = self.phase.seed.len();
        let valid = |m| valid_size(self.method, m, n, self.settings.shooting);
        match change {
            MeshChange::Intervals(m) if !valid(m) => return Err(Error::new(
                "mesh change needs 4..256 intervals, at most 511 nodal values and a divisible grid with two or more steps per interval"
            )),
            MeshChange::TargetDefect(t) if !t.is_finite() || t <= 0. => return Err(Error::new("mesh defect target must be positive and finite")),
            _ => {}
        }
        // Keep the anchor's physical scales fixed while comparing all trials.
        let scales = self.scales();
        let mut current = self.clone();
        let mut trial = self.assess(&scales, work)?;
        let mut checks = vec![trial.check];
        loop {
            let count = current.segments();
            let next = match change {
                MeshChange::Intervals(m) if m != count => m,
                MeshChange::TargetDefect(target) if trial.check.score() > target => {
                    current.finer_mesh().ok_or_else(||Error::new(format!(
                        "mesh defect {:.6e} exceeds target {target:e} at {count} intervals, no finer mesh fits the saved grid and dimension limits",
                        trial.check.score()
                    )))?
                }
                // A smooth cubic typically gives h |p' - f| of order h^4.
                // Always measure the coarser candidate before accepting it.
                MeshChange::TargetDefect(target)
                    if checks.len() == 1
                        && trial.check.score() <= target / 16.
                        && count.is_multiple_of(2)
                        && valid(count / 2) =>
                {
                    count / 2
                }
                _ => break,
            };
            let (candidate, mut after) = current.project(&trial, next, &scales, work)?;
            if let MeshChange::TargetDefect(target) = change {
                if next < count && after.check.score() > target {
                    after.check.accepted = false;
                    checks.push(after.check);
                    break;
                }
            }
            checks.push(after.check);
            current = candidate;
            trial = after;
            if next < count {
                break;
            }
        }
        Ok((current, checks))
    }
}

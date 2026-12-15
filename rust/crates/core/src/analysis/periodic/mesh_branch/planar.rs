//! Planar transverse multiplier estimates on a fixed corrected branch.
//! Integrate independently from each mesh node to avoid carrying an
//! expanding mode over a full period. Both grids sample the same orbit.
use super::{
    AtomicBool, Branch, Checkpoint, Error, Experiment, Lobatto, Method, Point, Shooting,
    TurnReport, Work,
};
use crate::analysis::periodic::{dot, flow::propagate_segment, magnitude};

/// One independent variational integration on all physical mesh intervals.
#[derive(Debug)]
pub struct PlanarGrid {
    /// Integral of the trace of the state Jacobian.
    pub log_multiplier: f64,
    /// Sum of logarithms of consistently oriented normal projections.
    pub projected_log_multiplier: Option<f64>,
    /// Sum of absolute local log differences after correcting for speed.
    pub projection_error_sum: Option<f64>,
    pub scaled_endpoint_error: f64,
    pub scaled_endpoint_sum: f64,
    pub neutral_transport_error: f64,
    pub neutral_transport_sum: f64,
}

/// Both grids remain available even when a classification is withheld.
#[derive(Debug)]
pub struct PlanarEstimate {
    pub coarse: Option<PlanarGrid>,
    pub fine: Option<PlanarGrid>,
    pub log_grid_difference: Option<f64>,
    /// Empirical resolution threshold, not a bound on the true error.
    pub log_resolution_margin: Option<f64>,
    pub transverse_multiplier: Option<f64>,
    pub stability: &'static str,
    pub message: Option<String>,
}

/// Array order follows the original trace and corrected turn report.
pub struct PlanarReport {
    pub fine_grid: usize,
    pub points: Vec<PlanarEstimate>,
    pub turns: Vec<PlanarEstimate>,
    pub termination: &'static str,
    pub message: Option<String>,
    pub work_units: u64,
}

fn normal(field: &[f64]) -> Result<[f64; 2], Error> {
    let speed = magnitude(field);
    if !speed.is_finite() || speed == 0. {
        return Err(Error::new("zero or nonfinite speed on the periodic mesh"));
    }
    Ok([-field[1] / speed, field[0] / speed])
}

impl Checkpoint {
    fn planar_grid(
        &self,
        exp: &Experiment,
        point: &Point,
        fields: &[[f64; 2]],
        grid: usize,
        work: &mut Work<'_>,
    ) -> Result<PlanarGrid, Error> {
        let n = self.segments();
        let mut scales = [1.0_f64; 2];
        for node in &point.nodes {
            for j in 0..2 {
                scales[j] = scales[j].max(node[j].abs());
            }
        }
        let mut out = PlanarGrid {
            log_multiplier: 0.,
            projected_log_multiplier: Some(0.),
            projection_error_sum: Some(0.),
            scaled_endpoint_error: 0.,
            scaled_endpoint_sum: 0.,
            neutral_transport_error: 0.,
            neutral_transport_sum: 0.,
        };
        for i in 0..n {
            let next = (i + 1) % n;
            let duration = if self.edges.is_empty() {
                point.period / n as f64
            } else {
                point.period * (self.edges[i + 1] - self.edges[i])
            };
            let flow = propagate_segment(exp, &point.nodes[i], duration, grid / n, work)?;
            let speed = magnitude(&fields[next]);
            let (left, right) = (normal(&fields[i])?, normal(&fields[next])?);
            let mut endpoint = 0.0_f64;
            let mut transport = 0.0_f64;
            let mut image = [0.; 2];
            let mut scale = 0.0_f64;
            for j in 0..2 {
                let row = &flow.matrix[j];
                let end = (flow.end[j] - point.nodes[next][j]).abs() / scales[j];
                let error = (dot(row, &fields[i]) - fields[next][j]).abs() / speed;
                if !end.is_finite() || !error.is_finite() {
                    return Err(Error::new(
                        "nonfinite planar transport or endpoint discrepancy",
                    ));
                }
                endpoint = endpoint.max(end);
                transport = transport.max(error);
                image[j] = dot(row, &left);
                scale = scale.max(magnitude(row));
            }
            out.scaled_endpoint_error = out.scaled_endpoint_error.max(endpoint);
            out.scaled_endpoint_sum += endpoint;
            out.neutral_transport_error = out.neutral_transport_error.max(transport);
            out.neutral_transport_sum += transport;
            out.log_multiplier += flow.divergence;
            // P f_i = f_{i+1}. In consistently oriented tangent-normal
            // frames, det(P) = (speed_{i+1}/speed_i) * projection.
            let projected = dot(&right, &image);
            if projected.is_finite() && projected > 128. * f64::EPSILON * scale {
                let log = projected.ln();
                let difference =
                    (log + speed.ln() - magnitude(&fields[i]).ln() - flow.divergence).abs();
                if let Some(total) = &mut out.projected_log_multiplier {
                    *total += log;
                }
                if let Some(total) = &mut out.projection_error_sum {
                    *total += difference;
                }
            } else {
                out.projected_log_multiplier = None;
                out.projection_error_sum = None;
            }
        }
        if !out.log_multiplier.is_finite()
            || !out.neutral_transport_sum.is_finite()
            || !out.scaled_endpoint_sum.is_finite()
            || out.projected_log_multiplier.is_some_and(|x| !x.is_finite())
            || out.projection_error_sum.is_some_and(|x| !x.is_finite())
        {
            return Err(Error::new(
                "nonfinite accumulated planar stability diagnostic",
            ));
        }
        Ok(out)
    }

    fn assess_planar(
        &self,
        exp: &mut Experiment,
        point: &Point,
        grid: usize,
        is_turn: bool,
        work: &mut Work<'_>,
    ) -> Result<PlanarEstimate, Error> {
        // Recheck the public point and the original experiment. A report
        // edited by the caller is not evidence that an orbit still closes.
        let z = self.family(Lobatto, 1).coordinates(point)?;
        match self.method {
            Method::Multiple => self
                .family(
                    Shooting {
                        grid: self.settings.shooting.steps / self.segments(),
                    },
                    1,
                )
                .checked(exp, &z, work)?,
            _ => self.family(Lobatto, 1).checked(exp, &z, work)?,
        };
        let mut fields = Vec::with_capacity(point.nodes.len());
        for node in &point.nodes {
            work.charge(exp, 1)?;
            let mut field = [0.; 2];
            work.autonomous_rhs(exp, node, &mut field)?;
            fields.push(field);
        }
        let mut estimate = PlanarEstimate::default();
        for steps in [grid / 2, grid] {
            match self.planar_grid(exp, point, &fields, steps, work) {
                Ok(data) if steps == grid => estimate.fine = Some(data),
                Ok(data) => estimate.coarse = Some(data),
                Err(err) => {
                    // A model or integrator failure applies to this orbit
                    // only. Cancellation and budget exhaustion stop the run.
                    work.check()?;
                    estimate.message = Some(format!("planar grid of {steps} steps: {err}"));
                }
            }
        }
        estimate.classify(self.settings.shooting.tolerance, is_turn);
        Ok(estimate)
    }
}

impl Default for PlanarEstimate {
    fn default() -> Self {
        Self {
            coarse: None,
            fine: None,
            log_grid_difference: None,
            log_resolution_margin: None,
            transverse_multiplier: None,
            stability: "unresolved",
            message: None,
        }
    }
}

impl PlanarEstimate {
    fn classify(&mut self, tolerance: f64, is_turn: bool) {
        let (Some(coarse), Some(fine)) = (&self.coarse, &self.fine) else {
            return;
        };
        let delta = (coarse.log_multiplier - fine.log_multiplier).abs();
        if !delta.is_finite() {
            self.message = Some("nonfinite change between planar grids".into());
            return;
        }
        self.log_grid_difference = Some(delta);
        let mut worst = delta.max(tolerance);
        let mut failure = None;
        for (grid, g) in [("coarse", coarse), ("fine", fine)] {
            let Some(projection) = g.projection_error_sum else {
                self.message = Some(format!(
                    "transverse projection lost its sign or numerical resolution on the {grid} grid"
                ));
                return;
            };
            for (quantity, value, limit) in [
                ("scaled endpoint error", g.scaled_endpoint_error, 1e-4),
                ("neutral transport error", g.neutral_transport_error, 1e-4),
                ("sum of scaled endpoint errors", g.scaled_endpoint_sum, 1e-3),
                (
                    "sum of neutral transport errors",
                    g.neutral_transport_sum,
                    1e-3,
                ),
                ("sum of log projection errors", projection, 1e-3),
            ] {
                worst = worst.max(value);
                if value > limit && failure.is_none() {
                    failure=Some(format!("under-resolved on the {grid} grid with {quantity} {value:.6e} above {limit:e}"));
                }
            }
        }
        let margin = (32. * worst).max(1e-6);
        if !margin.is_finite() {
            self.message = Some("planar resolution margin exceeds binary64 range".into());
            return;
        }
        self.log_resolution_margin = Some(margin);
        if failure.is_some() {
            self.message = failure;
            return;
        }
        let log = fine.log_multiplier;
        let msg = if delta > 1e-3 {
            "under-resolved because the two log multipliers differ by more than 1e-3"
        } else if log.abs() <= margin {
            "transverse log multiplier is too close to zero at this resolution"
        } else if is_turn {
            "a non-neutral estimate at a geometric turn needs independent verification"
        } else {
            let value = log.exp();
            if value.is_finite() && value > 0. {
                self.transverse_multiplier = Some(value);
                self.stability = if log < 0. { "stable" } else { "unstable" };
                return;
            }
            "transverse multiplier is outside the positive finite binary64 range"
        };
        self.message = Some(msg.into());
    }
}

impl Branch {
    /// Compare planar transverse multiplier estimates on two RK4 grids.
    /// The finer grid uses `grid` steps per period. Both grids start each
    /// interval at the existing node, with no change to the saved mesh.
    pub fn planar_stability(
        &self,
        grid: usize,
        turns: Option<&TurnReport>,
        cancel: &AtomicBool,
    ) -> Result<PlanarReport, Error> {
        let anchor = self
            .checkpoint
            .as_ref()
            .ok_or_else(|| Error::new("planar stability requires an oriented branch"))?;
        if anchor.phase.seed.len() != 2 {
            return Err(Error::new(
                "planar stability requires a smooth autonomous two-state ODE",
            ));
        }
        let count = anchor.segments();
        if !(64..=8192).contains(&grid)
            || grid < 4 * count
            || !grid.is_multiple_of(2 * count)
            || (cfg!(target_arch = "wasm32") && grid > 1024)
        {
            return Err(Error::new("planar stability needs a fine grid of 64..8192 steps, divisible by twice the interval count with at least four steps per interval"));
        }
        let turns = turns.map_or(&[][..], |report| report.turns.as_slice());
        if self.points.len() > 128
            || turns.len() >= 128
            || turns
                .iter()
                .any(|t| !self.fold_brackets.contains(&t.bracket))
        {
            return Err(Error::new("invalid planar stability branch or turn list"));
        }
        let mut work = Work::new(cancel);
        let mut exp = anchor.experiment.clone();
        let mut result = PlanarReport {
            fine_grid: grid,
            points: vec![],
            turns: vec![],
            termination: "completed",
            message: None,
            work_units: 0,
        };
        for (point, is_turn) in self
            .points
            .iter()
            .map(|p| (p, false))
            .chain(turns.iter().map(|t| (&t.point, true)))
        {
            match anchor.assess_planar(&mut exp, point, grid, is_turn, &mut work) {
                Ok(value) if is_turn => result.turns.push(value),
                Ok(value) => result.points.push(value),
                Err(err) => {
                    result.termination = if err.message.contains("cancelled") {
                        "cancelled"
                    } else if err.message.contains("budget") {
                        "work_limit"
                    } else {
                        "validation_failure"
                    };
                    result.message = Some(err.to_string());
                    break;
                }
            }
        }
        result.work_units = work.units();
        Ok(result)
    }
}
